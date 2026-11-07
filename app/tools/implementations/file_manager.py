"""Controlled project file-management implementation for Auto Engine."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict

from app.core.config import PROJECTS_DIR


def _project_root(project_id: str) -> Path:
    """Return the filesystem root for a project."""

    if not project_id or not project_id.strip():
        raise ValueError("Project ID cannot be empty.")

    root = (PROJECTS_DIR / project_id).resolve()
    projects_root = PROJECTS_DIR.resolve()

    if root == projects_root or projects_root not in root.parents:
        raise ValueError("Invalid project path.")

    root.mkdir(parents=True, exist_ok=True)
    return root


def _safe_path(project_id: str, relative_path: str) -> Path:
    """Resolve a path while preventing traversal outside the project."""

    if not relative_path or not relative_path.strip():
        raise ValueError("File path cannot be empty.")

    root = _project_root(project_id)
    target = (root / relative_path).resolve()

    if target != root and root not in target.parents:
        raise ValueError("Path escapes the project directory.")

    return target


def write_file(
    project_id: str,
    path: str,
    content: str,
) -> Dict[str, Any]:
    """Create or replace a text file inside a project."""

    target = _safe_path(project_id, path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")

    return {
        "success": True,
        "operation": "write",
        "project_id": project_id,
        "path": path,
        "size": len(content),
    }


def read_file(
    project_id: str,
    path: str,
) -> Dict[str, Any]:
    """Read a text file from inside a project."""

    target = _safe_path(project_id, path)

    if not target.exists():
        raise FileNotFoundError(f"File does not exist: {path}")

    if not target.is_file():
        raise ValueError(f"Path is not a file: {path}")

    return {
        "success": True,
        "operation": "read",
        "project_id": project_id,
        "path": path,
        "content": target.read_text(encoding="utf-8"),
    }


def list_files(
    project_id: str,
) -> Dict[str, Any]:
    """List files contained inside a project."""

    root = _project_root(project_id)

    files = [
        str(item.relative_to(root))
        for item in root.rglob("*")
        if item.is_file()
    ]

    return {
        "success": True,
        "operation": "list",
        "project_id": project_id,
        "files": sorted(files),
    }


def create_directory(
    project_id: str,
    path: str,
) -> Dict[str, Any]:
    """Create a directory inside a project."""

    target = _safe_path(project_id, path)
    target.mkdir(parents=True, exist_ok=True)

    return {
        "success": True,
        "operation": "mkdir",
        "project_id": project_id,
        "path": path,
    }


def file_manager(
    operation: str,
    project_id: str,
    path: str = "",
    content: str = "",
) -> Dict[str, Any]:
    """Dispatch a controlled file-management operation."""

    operation = operation.strip().lower()

    if operation == "write":
        return write_file(
            project_id=project_id,
            path=path,
            content=content,
        )

    if operation == "read":
        return read_file(
            project_id=project_id,
            path=path,
        )

    if operation == "list":
        return list_files(
            project_id=project_id,
        )

    if operation == "mkdir":
        return create_directory(
            project_id=project_id,
            path=path,
        )

    raise ValueError(
        "Unsupported file-manager operation: "
        f"{operation}"
    )


def register_file_manager_implementations(executor: Any) -> None:
    """Register the file-manager implementation with a ToolExecutor."""

    executor.register_implementation(
        "file_manager",
        file_manager,
    )
