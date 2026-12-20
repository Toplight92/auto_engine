"""Isolated execution runner for untrusted capability-upgrade tests.

The runner requires a locally available, digest-pinned Docker image. It never
pulls images, mounts the Docker socket, exposes network access, or passes host
environment variables into the container. The artifact directory is mounted
read-only and execution is resource-limited.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re
import shutil
import subprocess
from typing import Optional


@dataclass
class IsolatedSandboxResult:
    """Outcome of an isolated test execution."""

    artifact_dir: str
    image: str
    available: bool = False
    executed: bool = False
    passed: bool = False
    quarantined: bool = True
    exit_code: Optional[int] = None
    output: str = ""
    reason: str = ""


class IsolatedSandboxRunner:
    """Run a Python test suite inside a restricted Docker container."""

    name = "isolated_sandbox_runner"
    IMAGE_DIGEST = re.compile(r"^.+@sha256:[0-9a-f]{64}$")

    def __init__(self, *, timeout_seconds: int = 120) -> None:
        if timeout_seconds < 1 or timeout_seconds > 600:
            raise ValueError("Sandbox timeout must be between 1 and 600 seconds.")
        self.timeout_seconds = timeout_seconds

    def run_tests(
        self,
        artifact_dir: str,
        *,
        image: str,
    ) -> IsolatedSandboxResult:
        """Execute pytest without network or writable host mounts.

        A digest-pinned image must already exist locally. Missing Docker,
        an unpinned image, an unavailable image, a timeout, or any test
        failure results in quarantine.
        """

        result = IsolatedSandboxResult(
            artifact_dir=str(artifact_dir),
            image=image,
        )

        if not self.IMAGE_DIGEST.fullmatch(image.strip()):
            result.reason = "Sandbox image must be pinned by an immutable sha256 digest."
            return result

        raw_path = Path(artifact_dir)
        if raw_path.is_symlink():
            result.reason = "Artifact directory must not itself be a symbolic link."
            return result

        try:
            resolved_path = raw_path.resolve(strict=True)
        except OSError:
            result.reason = "Artifact directory could not be resolved."
            return result

        if not resolved_path.is_dir():
            result.reason = "Artifact path must be an existing directory."
            return result

        if "," in str(resolved_path):
            result.reason = "Artifact path contains a character unsupported by Docker mount syntax."
            return result

        docker = shutil.which("docker")
        if not docker:
            result.reason = "Docker is unavailable; executable upgrade remains quarantined."
            return result

        result.available = True

        try:
            image_check = subprocess.run(
                [docker, "image", "inspect", image],
                capture_output=True,
                text=True,
                timeout=15,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            result.reason = "Could not verify the locally cached sandbox image."
            return result

        if image_check.returncode != 0:
            result.reason = "Digest-pinned sandbox image is not available locally; image pulls are disabled."
            return result

        command = [
            docker,
            "run",
            "--rm",
            "--pull=never",
            "--network=none",
            "--read-only",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges:true",
            "--pids-limit=64",
            "--memory=256m",
            "--cpus=1",
            "--user=65534:65534",
            "--tmpfs=/tmp:rw,noexec,nosuid,nodev,size=16m",
            "--mount",
            f"type=bind,source={resolved_path},target=/workspace,readonly",
            "--workdir=/workspace",
            "--env=HOME=/tmp",
            "--env=TMPDIR=/tmp",
            "--env=PYTHONDONTWRITEBYTECODE=1",
            image,
            "python",
            "-I",
            "-m",
            "pytest",
            "-q",
            "-p",
            "no:cacheprovider",
        ]

        try:
            completed = subprocess.run(
                command,
                capture_output=True,
                text=True,
                timeout=self.timeout_seconds,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            result.executed = True
            result.reason = "Isolated test execution timed out; artifact remains quarantined."
            result.output = self._bounded_output(exc.stdout, exc.stderr)
            return result
        except OSError:
            result.reason = "Docker failed to start isolated test execution."
            return result

        result.executed = True
        result.exit_code = completed.returncode
        result.output = self._bounded_output(
            completed.stdout,
            completed.stderr,
        )

        if completed.returncode == 0:
            result.passed = True
            result.quarantined = False
            result.reason = "Isolated test suite completed successfully."
        else:
            result.reason = "Isolated test suite failed; artifact remains quarantined."

        return result

    @staticmethod
    def _bounded_output(stdout: object, stderr: object) -> str:
        """Keep diagnostic output bounded before storing it in upgrade state."""

        combined = f"{stdout or ''}\n{stderr or ''}".strip()
        return combined[-12000:]


isolated_sandbox_runner = IsolatedSandboxRunner()
