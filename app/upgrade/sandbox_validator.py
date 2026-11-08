"""Sandboxed validation layer for Auto Engine upgrades.

This module performs safe pre-activation validation. It does not install,
import, or execute untrusted upgrade code.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import shutil
import subprocess
import tempfile
from typing import List, Optional


@dataclass
class SandboxCheck:
    """Result of one sandbox validation check."""

    name: str
    passed: bool
    reason: str


@dataclass
class SandboxValidationResult:
    """Structured result of sandbox validation."""

    target: str
    checks: List[SandboxCheck] = field(default_factory=list)
    safe: bool = False
    quarantined: bool = False
    decision: str = "reject"
    warnings: List[str] = field(default_factory=list)

    @property
    def passed_checks(self) -> int:
        return sum(check.passed for check in self.checks)

    @property
    def failed_checks(self) -> int:
        return sum(not check.passed for check in self.checks)


class SandboxValidator:
    """Validate upgrade artifacts without executing untrusted code."""

    name = "sandbox_validator"

    # Never allow these patterns to pass the static safety layer.
    FORBIDDEN_PATTERNS = (
        "os.system(",
        "subprocess.run(",
        "subprocess.Popen(",
        "subprocess.call(",
        "eval(",
        "exec(",
        "__import__(",
        "importlib.import_module(",
        "shutil.rmtree(",
    )

    # These imports require stronger isolated runtime validation later.
    RESTRICTED_IMPORTS = (
        "subprocess",
        "socket",
        "ctypes",
        "pickle",
        "marshal",
    )

    def validate(
        self,
        target: str,
        artifact_path: Optional[str] = None,
        source_text: Optional[str] = None,
    ) -> SandboxValidationResult:
        """Perform conservative pre-activation validation."""

        result = SandboxValidationResult(target=target)

        if source_text is None and artifact_path:
            source_text = self._read_artifact_source(artifact_path)

        self._check_target_identity(result, target)
        self._check_artifact_location(result, artifact_path)
        self._check_source_available(result, artifact_path, source_text)
        self._check_forbidden_patterns(result, source_text)
        self._check_restricted_imports(result, source_text)
        self._check_path_safety(result, artifact_path)
        self._check_malware_scan(result, artifact_path, source_text)

        result.safe = (
            bool(result.checks)
            and all(check.passed for check in result.checks)
        )

        if result.safe:
            result.decision = "pre_activation_checks_pass"
            result.quarantined = False
            result.warnings.append(
                "Static analysis and malware scanning do not replace isolated runtime testing or human approval."
            )
        else:
            result.decision = "quarantine"
            result.quarantined = True
            result.warnings.append(
                "Artifact must not be activated until all sandbox checks pass."
            )

        return result

    @staticmethod
    def _add_check(
        result: SandboxValidationResult,
        name: str,
        passed: bool,
        reason: str,
    ) -> None:
        result.checks.append(
            SandboxCheck(
                name=name,
                passed=passed,
                reason=reason,
            )
        )

    def _check_target_identity(
        self,
        result: SandboxValidationResult,
        target: str,
    ) -> None:
        passed = bool(target.strip())

        self._add_check(
            result,
            "target_identity",
            passed,
            (
                "Upgrade target is identified."
                if passed
                else "Upgrade target is missing."
            ),
        )

    def _check_artifact_location(
        self,
        result: SandboxValidationResult,
        artifact_path: Optional[str],
    ) -> None:
        if not artifact_path:
            self._add_check(
                result,
                "artifact_location",
                True,
                "No local artifact was supplied; metadata-only validation.",
            )
            return

        path = Path(artifact_path)

        passed = path.exists() and (path.is_file() or path.is_dir())

        self._add_check(
            result,
            "artifact_location",
            passed,
            (
                "Artifact exists and is a regular file or directory."
                if passed
                else "Artifact path is missing or is not a regular file."
            ),
        )

    @staticmethod
    def _read_artifact_source(artifact_path: str) -> Optional[str]:
        """Read bounded Python source from a file or upgrade directory."""

        path = Path(artifact_path)
        try:
            if path.is_file():
                data = path.read_bytes()
                if len(data) > 1_000_000:
                    return None
                return data.decode("utf-8")

            if not path.is_dir():
                return None

            source_files = sorted(path.rglob("*.py"))
            if not source_files or len(source_files) > 500:
                return None

            chunks = []
            total_bytes = 0
            for source_file in source_files:
                data = source_file.read_bytes()
                total_bytes += len(data)
                if len(data) > 1_000_000 or total_bytes > 10_000_000:
                    return None
                chunks.append(data.decode("utf-8"))

            return "\n".join(chunks)
        except (OSError, UnicodeDecodeError):
            return None

    def _check_source_available(
        self,
        result: SandboxValidationResult,
        artifact_path: Optional[str],
        source_text: Optional[str],
    ) -> None:
        if source_text is not None:
            passed = bool(source_text.strip())
        elif artifact_path:
            path = Path(artifact_path)

            source_text = self._read_artifact_source(artifact_path)
            passed = bool(source_text and source_text.strip())
        else:
            # Metadata-only integrations such as an API provider do not
            # require source inspection.
            passed = True

        self._add_check(
            result,
            "source_inspection_available",
            passed,
            (
                "Artifact source is available for inspection."
                if passed
                else "Artifact source could not be safely inspected."
            ),
        )

    def _check_forbidden_patterns(
        self,
        result: SandboxValidationResult,
        source_text: Optional[str],
    ) -> None:
        if source_text is None:
            self._add_check(
                result,
                "forbidden_pattern_scan",
                True,
                "No executable source supplied; pattern scan not required.",
            )
            return

        source_lower = source_text.lower()

        matches = [
            pattern
            for pattern in self.FORBIDDEN_PATTERNS
            if pattern.lower() in source_lower
        ]

        passed = not matches

        self._add_check(
            result,
            "forbidden_pattern_scan",
            passed,
            (
                "No prohibited execution patterns detected."
                if passed
                else "Prohibited execution pattern detected: "
                + ", ".join(matches)
            ),
        )

    def _check_restricted_imports(
        self,
        result: SandboxValidationResult,
        source_text: Optional[str],
    ) -> None:
        if source_text is None:
            self._add_check(
                result,
                "restricted_import_scan",
                True,
                "No executable source supplied; import scan not required.",
            )
            return

        matches: List[str] = []

        for restricted in self.RESTRICTED_IMPORTS:
            if (
                f"import {restricted}" in source_text
                or f"from {restricted} " in source_text
            ):
                matches.append(restricted)

        if matches:
            self._add_check(
                result,
                "restricted_import_scan",
                False,
                "Restricted imports detected: " + ", ".join(matches),
            )
            return

        self._add_check(
            result,
            "restricted_import_scan",
            True,
            "No restricted imports detected.",
        )

    def _check_malware_scan(
        self,
        result: SandboxValidationResult,
        artifact_path: Optional[str],
        source_text: Optional[str],
    ) -> None:
        """Scan supplied executable artifacts with ClamAV.

        Metadata-only proposals have no executable artifact to scan. When
        source or a file is supplied, absence or failure of ClamAV fails
        closed and keeps the artifact quarantined.
        """

        if not artifact_path and source_text is None:
            self._add_check(
                result,
                "malware_scan",
                True,
                "No executable artifact supplied; malware scan is not applicable.",
            )
            return

        scanner = shutil.which("clamscan")
        if not scanner:
            self._add_check(
                result,
                "malware_scan",
                False,
                "ClamAV (clamscan) is unavailable; executable artifact remains quarantined.",
            )
            return

        temporary_path = None
        scan_target = artifact_path

        try:
            if not scan_target and source_text is not None:
                with tempfile.NamedTemporaryFile(
                    mode="w",
                    encoding="utf-8",
                    suffix=".py",
                    delete=False,
                ) as temporary_file:
                    temporary_file.write(source_text)
                    temporary_path = temporary_file.name
                scan_target = temporary_path

            scan_command = [scanner, "--no-summary"]
            if Path(scan_target).is_dir():
                scan_command.append("--recursive")
            scan_command.append(scan_target)

            completed = subprocess.run(
                scan_command,
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )

            if completed.returncode == 0:
                self._add_check(
                    result,
                    "malware_scan",
                    True,
                    "ClamAV completed the scan and reported no detection.",
                )
            elif completed.returncode == 1:
                self._add_check(
                    result,
                    "malware_scan",
                    False,
                    "ClamAV detected a potentially malicious artifact; quarantine is required.",
                )
            else:
                self._add_check(
                    result,
                    "malware_scan",
                    False,
                    "ClamAV could not complete the scan; artifact remains quarantined.",
                )
        except (OSError, subprocess.TimeoutExpired):
            self._add_check(
                result,
                "malware_scan",
                False,
                "ClamAV scan failed or timed out; artifact remains quarantined.",
            )
        finally:
            if temporary_path:
                try:
                    Path(temporary_path).unlink(missing_ok=True)
                except OSError:
                    pass

    def _check_path_safety(
        self,
        result: SandboxValidationResult,
        artifact_path: Optional[str],
    ) -> None:
        if not artifact_path:
            self._add_check(
                result,
                "path_safety",
                True,
                "No local artifact path supplied.",
            )
            return

        try:
            resolved = Path(artifact_path).resolve()
            passed = resolved.exists() and (resolved.is_file() or resolved.is_dir())
        except OSError:
            passed = False

        self._add_check(
            result,
            "path_safety",
            passed,
            (
                "Artifact resolves to a regular file."
                if passed
                else "Artifact path could not be safely resolved."
            ),
        )


sandbox_validator = SandboxValidator()
