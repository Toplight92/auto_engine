"""Execute approved capability artifacts inside a restricted Docker container.

Generated Python is never imported into the Auto Engine host process. The
artifact snapshot is verified before each invocation and mounted read-only
into a digest-pinned, network-isolated container.
"""

from __future__ import annotations

import json
from pathlib import Path
import re
import shutil
import subprocess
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
import sys

response_stream = sys.stdout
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
    result = handler(**request.get("kwargs", {}))
json.dump({"ok": True, "result": result}, response_stream, ensure_ascii=False)
"""


class SandboxedArtifactImplementation:
    """Callable host proxy for an approved artifact executed only in Docker."""

    IMAGE_DIGEST = re.compile(r"^.+@sha256:[0-9a-f]{64}$")
    MAX_INPUT_BYTES = 64 * 1024
    MAX_OUTPUT_BYTES = 1024 * 1024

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
        self.timeout_seconds = timeout_seconds

        if not all((
            self.tool_name,
            self.capability,
            self.version,
            self.approval_request_id,
        )):
            raise ValueError("Tool, capability, version, and approval request are required.")

    def __call__(self, **kwargs: Any) -> Any:
        """Invoke the approved entrypoint without loading it into the host."""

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
            self.image,
            "python",
            "-I",
            "-c",
            _BOOTSTRAP,
        ]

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
