"""Execute approved capability artifacts in a restricted Docker container.

Generated Python is never imported into the Auto Engine host process. The
artifact snapshot is verified before each invocation and mounted read-only.
Optional external requests cross a narrow Unix-socket broker; the container
has no network access and never receives provider credentials.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import tempfile
import threading
from typing import Any, Dict, Optional

from app.upgrade.approval_manager import (
    ApprovalManager,
    approval_manager as default_approval_manager,
)
from app.upgrade.artifact_store import (
    ArtifactStore,
    artifact_store as default_artifact_store,
)


_BOOTSTRAP = r"""
import contextlib
import importlib.util
import json
import socket
import sys

response_stream = sys.stdout
broker_socket = None
broker_stream = None
try:
    broker_socket = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    broker_socket.connect("/run/auto_engine_broker/broker.sock")
    broker_stream = broker_socket.makefile("rwb")
except OSError:
    if broker_socket is not None:
        broker_socket.close()
    broker_socket = None
    broker_stream = None

def host_request(action, **params):
    if broker_stream is None:
        raise RuntimeError("The host execution broker is unavailable.")
    message = json.dumps(
        {"action": action, "params": params},
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode("utf-8") + b"\n"
    broker_stream.write(message)
    broker_stream.flush()
    line = broker_stream.readline()
    if not line:
        raise RuntimeError("The host execution broker closed the connection.")
    response = json.loads(line.decode("utf-8"))
    if not isinstance(response, dict) or response.get("ok") is not True:
        raise RuntimeError("The host execution broker denied the request.")
    return response.get("result")

with contextlib.redirect_stdout(sys.stderr):
    spec = importlib.util.spec_from_file_location(
        "_auto_engine_approved_capability",
        "/workspace/auto_engine_entrypoint.py",
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("Capability entrypoint is unavailable.")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    handler = getattr(module, "handle", None)
    if not callable(handler):
        raise RuntimeError("Capability entrypoint must expose handle(**kwargs).")
    request = json.load(sys.stdin)
    kwargs = request.get("kwargs", {})
    if not isinstance(kwargs, dict) or "host_request" in kwargs:
        raise ValueError("Capability input is invalid.")
    if broker_stream is not None:
        kwargs["host_request"] = host_request
    result = handler(**kwargs)

if broker_stream is not None:
    broker_stream.close()
if broker_socket is not None:
    broker_socket.close()
json.dump({"ok": True, "result": result}, response_stream, ensure_ascii=False)
"""


class SandboxedArtifactImplementation:
    """Callable host proxy for an approved artifact executed only in Docker."""

    IMAGE_DIGEST = re.compile(r"^.+@sha256:[0-9a-f]{64}$")
    MAX_INPUT_BYTES = 64 * 1024
    MAX_OUTPUT_BYTES = 1024 * 1024
    MAX_BROKER_MESSAGE_BYTES = 1_100_000
    MAX_BROKER_REQUESTS = 20

    def __init__(
        self,
        *,
        tool_name: str,
        capability: str,
        version: str,
        artifact_digest: str,
        approval_request_id: str,
        image: str,
        artifact_store: Optional[ArtifactStore] = None,
        approval_manager: Optional[ApprovalManager] = None,
        execution_broker: Optional[Any] = None,
        timeout_seconds: int = 30,
    ) -> None:
        if not self.IMAGE_DIGEST.fullmatch(image.strip()):
            raise ValueError("Runtime image must be pinned by an immutable sha256 digest.")
        if timeout_seconds < 1 or timeout_seconds > 120:
            raise ValueError("Capability execution timeout must be between 1 and 120 seconds.")
        if not re.fullmatch(r"[0-9a-f]{64}", artifact_digest):
            raise ValueError("A lowercase SHA-256 artifact digest is required.")

        self.tool_name = tool_name.strip()
        self.capability = capability.strip().lower()
        self.version = version.strip()
        self.artifact_digest = artifact_digest
        self.approval_request_id = approval_request_id.strip()
        self.image = image.strip()
        self.artifact_store = artifact_store or default_artifact_store
        self.approval_manager = approval_manager or default_approval_manager
        self.execution_broker = execution_broker
        self.timeout_seconds = timeout_seconds

        if not all((
            self.tool_name,
            self.capability,
            self.version,
            self.approval_request_id,
        )):
            raise ValueError("Tool, capability, version, and approval request are required.")

    def _start_broker_server(self, *, write_authorized: bool):
        """Expose only the contract broker through a per-invocation Unix socket."""
        if self.execution_broker is None:
            return None

        directory = tempfile.TemporaryDirectory(prefix="auto-engine-broker-")
        os.chmod(directory.name, 0o755)
        socket_path = str(Path(directory.name) / "broker.sock")
        if "," in socket_path:
            directory.cleanup()
            raise RuntimeError("Broker socket path contains an unsupported Docker mount character.")

        server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            server.bind(socket_path)
            os.chmod(socket_path, 0o666)
            server.listen(1)
            server.settimeout(self.timeout_seconds + 5)
        except OSError:
            server.close()
            directory.cleanup()
            raise

        def serve() -> None:
            try:
                connection, _ = server.accept()
            except (OSError, TimeoutError):
                return
            with connection:
                connection.settimeout(self.timeout_seconds)
                stream = connection.makefile("rwb")
                request_count = 0
                while True:
                    try:
                        line = stream.readline(self.MAX_BROKER_MESSAGE_BYTES + 1)
                        if not line:
                            break
                        request_count += 1
                        if request_count > self.MAX_BROKER_REQUESTS:
                            response = {
                                "ok": False,
                                "error": "Broker request count exceeds the per-invocation limit.",
                            }
                        elif len(line) > self.MAX_BROKER_MESSAGE_BYTES:
                            response = {
                                "ok": False,
                                "error": "Broker message exceeds the configured size limit.",
                            }
                        else:
                            try:
                                message = json.loads(line.decode("utf-8"))
                                if not isinstance(message, dict):
                                    raise ValueError("Invalid broker request.")
                                action = message.get("action")
                                params = message.get("params", {})
                                if not isinstance(params, dict):
                                    raise ValueError("Invalid broker parameters.")
                                result = self.execution_broker.handle(
                                    action,
                                    write_authorized=write_authorized,
                                    **params,
                                )
                                response = {"ok": True, "result": result}
                            except Exception:
                                response = {
                                    "ok": False,
                                    "error": "External request denied or failed.",
                                }
                        encoded = json.dumps(
                            response,
                            ensure_ascii=False,
                            separators=(",", ":"),
                        ).encode("utf-8") + b"\n"
                        stream.write(encoded)
                        stream.flush()
                    except (OSError, ValueError):
                        break
                stream.close()

        thread = threading.Thread(target=serve, name="auto-engine-broker", daemon=True)
        thread.start()
        return directory, server, thread, directory.name

    @staticmethod
    def _stop_broker_server(context) -> None:
        if context is None:
            return
        directory, server, thread, _ = context
        try:
            server.close()
        except OSError:
            pass
        thread.join(timeout=2)
        directory.cleanup()

    def __call__(
        self,
        *,
        execution_approval: Optional[Any] = None,
        **kwargs: Any,
    ) -> Any:
        """Invoke the approved entrypoint without loading it into the host."""
        if "host_request" in kwargs:
            raise ValueError("host_request is reserved for the sandbox broker.")

        if not self.approval_manager.is_approved_for(
            self.approval_request_id,
            action="register_implementation",
            target=self.tool_name,
            version=self.version,
            artifact_digest=self.artifact_digest,
        ):
            raise PermissionError("A current approval for this exact artifact is required.")

        snapshot = self.artifact_store.verify_snapshot(
            self.capability,
            self.version,
        )
        if snapshot.digest != self.artifact_digest:
            raise PermissionError("Stored artifact digest does not match the approved digest.")

        entrypoint = Path(snapshot.path) / "auto_engine_entrypoint.py"
        if entrypoint.is_symlink() or not entrypoint.is_file():
            raise ValueError("Approved artifact must contain auto_engine_entrypoint.py.")

        try:
            request_payload = json.dumps(
                {"kwargs": kwargs},
                ensure_ascii=False,
                separators=(",", ":"),
            )
        except (TypeError, ValueError) as exc:
            raise ValueError("Capability input must contain JSON-compatible values.") from exc

        if len(request_payload.encode("utf-8")) > self.MAX_INPUT_BYTES:
            raise ValueError("Capability input exceeds the configured size limit.")

        docker = shutil.which("docker")
        if not docker:
            raise RuntimeError("Docker is unavailable; capability execution is blocked.")
        if "," in snapshot.path:
            raise RuntimeError("Artifact path contains a character unsupported by Docker mounts.")

        image_check = subprocess.run(
            [docker, "image", "inspect", self.image],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        if image_check.returncode != 0:
            raise RuntimeError("The pinned capability runtime image is not available locally.")

        # Registration approval authorizes attaching an artifact, not
        # external writes. Only the distinct per-execution ToolApproval type
        # may authorize write requests through the host broker.
        from app.tools.executor import ToolApproval

        write_authorized = bool(
            isinstance(execution_approval, ToolApproval)
            and execution_approval.is_valid_for(self.tool_name)
        )
        broker_context = self._start_broker_server(
            write_authorized=write_authorized,
        )
        command = [
            docker,
            "run",
            "-i",
            "--rm",
            "--pull=never",
            "--network=none",
            "--read-only",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges:true",
            "--pids-limit=32",
            "--memory=128m",
            "--cpus=1",
            "--user=65534:65534",
            "--tmpfs=/tmp:rw,noexec,nosuid,nodev,size=8m",
            "--mount",
            f"type=bind,source={snapshot.path},target=/workspace,readonly",
            "--workdir=/workspace",
            "--env=HOME=/tmp",
            "--env=PYTHONDONTWRITEBYTECODE=1",
        ]
        if broker_context is not None:
            broker_directory = broker_context[3]
            command.extend([
                "--mount",
                f"type=bind,source={broker_directory},target=/run/auto_engine_broker",
            ])
        command.extend([
            self.image,
            "python",
            "-I",
            "-c",
            _BOOTSTRAP,
        ])

        try:
            completed = subprocess.run(
                command,
                input=request_payload,
                capture_output=True,
                text=True,
                timeout=self.timeout_seconds,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError("Approved capability execution timed out.") from exc
        except OSError as exc:
            raise RuntimeError("Docker could not start the approved capability.") from exc
        finally:
            self._stop_broker_server(broker_context)

        if completed.returncode != 0:
            raise RuntimeError("Approved capability execution failed inside the sandbox.")

        output = completed.stdout or ""
        if len(output.encode("utf-8")) > self.MAX_OUTPUT_BYTES:
            raise RuntimeError("Capability output exceeded the configured size limit.")

        try:
            response: Dict[str, Any] = json.loads(output)
        except json.JSONDecodeError as exc:
            raise RuntimeError("Sandbox returned an invalid response.") from exc

        if not isinstance(response, dict) or response.get("ok") is not True:
            raise RuntimeError("Sandbox did not confirm successful capability execution.")

        return response.get("result")
