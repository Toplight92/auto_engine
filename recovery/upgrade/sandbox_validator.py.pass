"""Sandboxed validation layer for Auto Engine upgrades.

This module performs safe pre-activation validation. It does not install,
import, or execute untrusted upgrade code.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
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

        self._check_target_identity(result, target)
        self._check_artifact_location(result, artifact_path)
        self._check_source_available(result, artifact_path, source_text)
        self._check_forbidden_patterns(result, source_text)
        self._check_restricted_imports(result, source_text)
        self._check_path_safety(result, artifact_path)

        result.safe = (
            bool(result.checks)
            and all(check.passed for check in result.checks)
        )

        if result.safe:
            result.decision = "sandbox_pass"
            result.quarantined = False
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

        passed = path.exists() and path.is_file()

        self._add_check(
            result,
            "artifact_location",
            passed,
            (
                "Artifact exists and is a regular file."
                if passed
                else "Artifact path is missing or is not a regular file."
            ),
        )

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

            if path.exists() and path.is_file():
                try:
                    source_text = path.read_text(
                        encoding="utf-8",
                    )
                    passed = bool(source_text.strip())
                except (OSError, UnicodeDecodeError):
                    passed = False
            else:
                passed = False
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
            passed = resolved.is_file()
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
