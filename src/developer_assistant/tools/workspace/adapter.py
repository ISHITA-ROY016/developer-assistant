from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Any

from developer_assistant.config import Settings
from developer_assistant.core.exceptions import (
    LocalWorkspaceConfigurationError,
    LocalWorkspaceError,
    LocalWorkspaceGitError,
    LocalWorkspaceLimitError,
    LocalWorkspaceNotFoundError,
    LocalWorkspacePermissionError,
    LocalWorkspaceValidationError,
)


class LocalWorkspaceAdapter:
    """Read-only access to multiple projects under one configured workspace.

    A project is identified by common build/project markers, or by a Git
    repository root. Git operations are available only for Git-backed projects.
    Project identifiers are paths relative to WORKSPACE_ROOT.

    Discovery intentionally returns the outermost detected project and prunes
    its descendants. This avoids reporting every Maven/Gradle module inside a
    monorepo as a separate project. A nested independent repository is treated
    as its own project only when it is not inside an already-detected project.
    """

    IGNORED_DIRECTORIES = {
        ".git", ".venv", "venv", "__pycache__", ".pytest_cache",
        ".mypy_cache", ".ruff_cache", "node_modules", "dist", "build",
        ".next", ".idea", ".gradle", "target", "vendor", "coverage",
    }
    PROJECT_MARKERS = {
        "pom.xml": "maven",
        "build.gradle": "gradle",
        "build.gradle.kts": "gradle-kotlin",
        "settings.gradle": "gradle",
        "settings.gradle.kts": "gradle-kotlin",
        "package.json": "node",
        "pyproject.toml": "python",
        "requirements.txt": "python",
        "Pipfile": "python",
        "Cargo.toml": "rust",
        "go.mod": "go",
        "composer.json": "php",
        "Gemfile": "ruby",
        "*.sln": "dotnet",
        "*.csproj": "dotnet",
    }
    SENSITIVE_NAMES = {
        ".env",
        ".env.local",
        ".env.development",
        ".env.production",
        ".npmrc",
        ".pypirc",
        ".netrc",
        ".git-credentials",
        "id_rsa",
        "id_ed25519",
        "credentials",
        "secrets.json",
    }
    SENSITIVE_SUFFIXES = {".pem", ".key", ".p12", ".pfx", ".keystore"}

    def __init__(self, settings: Settings) -> None:
        if settings.workspace_root is None:
            raise LocalWorkspaceConfigurationError(
                "Workspace root is missing. Configure WORKSPACE_ROOT in .env."
            )
        try:
            self.root = Path(settings.workspace_root).expanduser().resolve(strict=True)
        except FileNotFoundError as exc:
            raise LocalWorkspaceConfigurationError("Configured workspace root does not exist.") from exc
        except OSError as exc:
            raise LocalWorkspacePermissionError("Configured workspace root cannot be accessed.") from exc
        if not self.root.is_dir():
            raise LocalWorkspaceConfigurationError("WORKSPACE_ROOT must be a directory.")

        self.max_file_size_bytes = settings.workspace_max_file_size_bytes
        self.max_files = settings.workspace_max_files
        self.max_depth = settings.workspace_max_depth
        self.max_repositories = settings.workspace_max_repositories
        self.max_scan_directories = settings.workspace_max_scan_directories
        self.max_git_output_chars = settings.workspace_max_git_output_chars
        self.git_timeout_seconds = settings.workspace_git_timeout_seconds

    # -------------------------- Discovery --------------------------

    def _project_type(self, directory: Path) -> str | None:
        if self._is_git_root(directory):
            return "git"
        for marker, kind in self.PROJECT_MARKERS.items():
            if "*" in marker:
                if any(directory.glob(marker)):
                    return kind
            elif (directory / marker).is_file():
                return kind
        return None

    @staticmethod
    def _is_git_root(directory: Path) -> bool:
        marker = directory / ".git"
        return marker.is_dir() or marker.is_file()

    def _metadata(self, directory: Path, project_type: str) -> dict[str, Any]:
        relative = directory.relative_to(self.root).as_posix() or "."
        return {
            "name": directory.name if directory != self.root else self.root.name,
            "path": relative,
            "absolute_path": str(directory),
            "project_type": project_type,
            "is_git_repository": self._is_git_root(directory),
        }

    def discover_projects(self) -> list[dict[str, Any]]:
        """Discover likely project roots, including folders without Git."""
        projects: list[dict[str, Any]] = []
        scanned = 0

        root_type = self._project_type(self.root)
        if root_type:
            projects.append(self._metadata(self.root, root_type))
            return projects

        for current_root, directory_names, _ in os.walk(self.root, topdown=True, followlinks=False):
            current = Path(current_root)
            depth = len(current.relative_to(self.root).parts)
            directory_names[:] = [
                name for name in directory_names
                if name not in self.IGNORED_DIRECTORIES
                and not name.startswith(".")
                and not (current / name).is_symlink()
            ]
            if depth >= self.max_depth:
                directory_names[:] = []

            project_type = self._project_type(current)
            if project_type:
                projects.append(self._metadata(current, project_type))
                # Treat detected project roots as boundaries; this prevents
                # nested build modules from becoming duplicate projects.
                directory_names[:] = []
                if len(projects) >= self.max_repositories:
                    break

            scanned += 1
            if scanned >= self.max_scan_directories:
                break

        projects.sort(key=lambda item: item["path"].casefold())
        return projects

    def discover_repositories(self) -> list[dict[str, Any]]:
        """Backward-compatible Git-only discovery helper."""
        return [p for p in self.discover_projects() if p["is_git_repository"]]

    # ---------------------- Project/path safety ----------------------

    def _resolve_project(self, project: str) -> Path:
        if not isinstance(project, str) or not project.strip() or "\x00" in project:
            raise LocalWorkspaceValidationError("A project path is required. Call discover_projects() first.")
        normalized = project.replace("\\", "/")
        parts = normalized.split("/")
        if normalized.startswith("/") or any(part == ".." for part in parts):
            raise LocalWorkspaceValidationError("Project path must stay inside WORKSPACE_ROOT.")
        candidate = self.root if normalized in {"", "."} else self.root.joinpath(*[p for p in parts if p not in {"", "."}])
        try:
            resolved = candidate.resolve(strict=True)
        except FileNotFoundError as exc:
            raise LocalWorkspaceNotFoundError("Requested project was not found.") from exc
        except OSError as exc:
            raise LocalWorkspacePermissionError("Project cannot be accessed.") from exc
        if not resolved.is_relative_to(self.root) or not resolved.is_dir():
            raise LocalWorkspacePermissionError("Requested project is outside the configured workspace or is not a directory.")
        if resolved != self.root and self._project_type(resolved) is None:
            raise LocalWorkspaceValidationError("Selected folder is not a detected project. Call discover_projects() first.")
        return resolved

    def _resolve_project_path(self, project_root: Path, relative_path: str = "") -> Path:
        if not isinstance(relative_path, str) or "\x00" in relative_path:
            raise LocalWorkspaceValidationError("Path must be a valid string.")
        normalized = relative_path.replace("\\", "/")
        # Never expose Git metadata, even when requested directly.
        path_parts = [
            part for part in normalized.split("/")
            if part not in {"", "."}
        ]

        if any(part.casefold() == ".git" for part in path_parts):
            raise LocalWorkspacePermissionError(
                "Access to Git metadata is blocked."
            )
        if normalized.startswith("/") or any(part == ".." for part in normalized.split("/")):
            raise LocalWorkspaceValidationError("Absolute paths and traversal are not allowed.")
        candidate = project_root.joinpath(*[p for p in normalized.split("/") if p not in {"", "."}])
        try:
            resolved = candidate.resolve(strict=True)
        except FileNotFoundError as exc:
            raise LocalWorkspaceNotFoundError(f"Workspace path was not found: {relative_path or '.'}") from exc
        except PermissionError as exc:
            raise LocalWorkspacePermissionError("Workspace path cannot be accessed.") from exc
        except OSError as exc:
            raise LocalWorkspaceError("Could not resolve workspace path.") from exc
        if not resolved.is_relative_to(project_root) or not resolved.is_relative_to(self.root):
            raise LocalWorkspacePermissionError("Requested path resolves outside the selected project.")
        return resolved

    @classmethod
    def _is_sensitive_file(cls, path: Path) -> bool:
        name = path.name.lower()
        parts = {part.lower() for part in path.parts}

        if name in cls.SENSITIVE_NAMES:
            return True

        if name.startswith(".env."):
            return True

        if path.suffix.lower() in cls.SENSITIVE_SUFFIXES:
            return True

        # Block common credential directories/files.
        if ".aws" in parts:
            return True

        if ".ssh" in parts:
            return True

        if ".docker" in parts and name == "config.json":
            return True

        return False

    # ------------------------- Filesystem -------------------------

    def list_files(self, project: str, path: str = "", include_hidden: bool = False) -> list[dict[str, Any]]:
        project_root = self._resolve_project(project)
        target = self._resolve_project_path(project_root, path)
        if not target.is_dir():
            raise LocalWorkspaceValidationError("Requested path is not a directory.")

        results: list[dict[str, Any]] = []
        base_depth = len(Path(path.replace("\\", "/")).parts) if path else 0
        for current_root, directory_names, file_names in os.walk(target, topdown=True, followlinks=False):
            current = Path(current_root)
            depth = len(current.relative_to(project_root).parts)
            directory_names[:] = [
                name for name in directory_names
                if name not in self.IGNORED_DIRECTORIES
                and (include_hidden or not name.startswith("."))
                and not (current / name).is_symlink()
                and not self._is_git_root(current / name)
            ]
            if depth - base_depth >= self.max_depth:
                directory_names[:] = []
            for file_name in file_names:
                file_path = current / file_name
                if (not include_hidden and file_name.startswith(".")) or self._is_sensitive_file(file_path) or file_path.is_symlink():
                    continue
                try:
                    resolved = file_path.resolve(strict=True)
                    if not resolved.is_relative_to(project_root) or not resolved.is_file():
                        continue
                    size = resolved.stat().st_size
                except OSError:
                    continue
                results.append({"path": resolved.relative_to(project_root).as_posix(), "size_bytes": size})
                if len(results) >= self.max_files:
                    return results
        return results

    def read_file(self, project: str, path: str) -> dict[str, Any]:
        project_root = self._resolve_project(project)
        target = self._resolve_project_path(project_root, path)
        if not target.is_file():
            raise LocalWorkspaceValidationError("Requested path is not a file.")
        if self._is_sensitive_file(target):
            raise LocalWorkspacePermissionError("Reading this file is blocked because it may contain secrets.")
        try:
            size = target.stat().st_size
            if size > self.max_file_size_bytes:
                raise LocalWorkspaceLimitError(f"File exceeds the {self.max_file_size_bytes}-byte reading limit.")
            with target.open("rb") as handle:
                raw = handle.read(self.max_file_size_bytes + 1)
        except LocalWorkspaceLimitError:
            raise
        except PermissionError as exc:
            raise LocalWorkspacePermissionError("File cannot be accessed.") from exc
        except OSError as exc:
            raise LocalWorkspacePermissionError("File could not be read.") from exc
        if len(raw) > self.max_file_size_bytes:
            raise LocalWorkspaceLimitError("File exceeded the configured size limit.")
        try:
            content = raw.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise LocalWorkspaceValidationError("File is not valid UTF-8 text; binary files are not supported.") from exc
        return {
            "project": project_root.relative_to(self.root).as_posix() or ".",
            "path": target.relative_to(project_root).as_posix(),
            "size_bytes": len(raw),
            "content": content,
        }

    # -------------------------- Git operations --------------------------

    def _resolve_git_project(self, project: str) -> Path:
        project_root = self._resolve_project(project)
        if not self._is_git_root(project_root):
            raise LocalWorkspaceValidationError("This project is not a Git repository; Git operations are unavailable.")
        result = self._run_git(["rev-parse", "--show-toplevel"], cwd=project_root)
        try:
            actual_root = Path(result.stdout.strip()).resolve(strict=True)
        except OSError as exc:
            raise LocalWorkspaceGitError("Could not determine repository root.") from exc
        if actual_root != project_root:
            raise LocalWorkspaceValidationError("Selected project is not the Git repository root.")
        return project_root


    def get_git_status(self, project: str) -> dict[str, Any]:
        root = self._resolve_git_project(project)

        output = self._run_git(
            ["status", "--short", "--branch", "--untracked-files=all"],
            cwd=root,
        ).stdout

        return {
            "project": project,
            "status": output[:self.max_git_output_chars],
            "truncated": len(output) > self.max_git_output_chars,
        }
    

    def get_recent_commits(self, project: str, limit: int = 10) -> list[dict[str, str]]:
        root = self._resolve_git_project(project)
        if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= 100:
            raise LocalWorkspaceValidationError("Commit limit must be between 1 and 100.")
        separator, record_separator = "%x1f", "%x1e"
        pretty = separator.join(["%H", "%h", "%an", "%aI", "%s"]) + record_separator
        output = self._run_git(["log", f"-{limit}", f"--pretty=format:{pretty}"], cwd=root).stdout
        commits = []
        for record in output.split("\x1e"):
            record = record.strip("\n\r")
            fields = record.split("\x1f", maxsplit=4) if record else []
            if len(fields) == 5:
                commits.append(dict(zip(["commit", "short_commit", "author", "date", "subject"], fields)))
        return commits

    def get_diff(self, project: str, staged: bool = False) -> dict[str, Any]:
        root = self._resolve_git_project(project)
        if not isinstance(staged, bool):
            raise LocalWorkspaceValidationError("staged must be a boolean.")
        command = ["diff", "--no-ext-diff", "--no-textconv", "--no-color", "--unified=3"]
        if staged:
            command.append("--cached")
        command.extend([
            "--", ".", ":(exclude).env", ":(exclude)**/.env*", ":(exclude)**/*.pem",
            ":(exclude)**/*.key", ":(exclude)**/*.p12", ":(exclude)**/*.pfx",
            ":(exclude)**/*.keystore", ":(exclude)**/id_rsa", ":(exclude)**/id_ed25519",
            ":(exclude)**/credentials", ":(exclude)**/secrets.json",
        ])
        output = self._run_git(command, cwd=root).stdout
        return {"project": project, "staged": staged, "diff": output[:self.max_git_output_chars], "truncated": len(output) > self.max_git_output_chars}

    def _run_git(self, arguments: list[str], *, cwd: Path) -> subprocess.CompletedProcess[str]:
        try:
            result = subprocess.run(
                ["git", "--no-pager", "-c", "core.fsmonitor=false", *arguments],
                cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                timeout=self.git_timeout_seconds, check=False, shell=False,
                env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_PAGER": "cat"},
            )
        except FileNotFoundError as exc:
            raise LocalWorkspaceGitError("Git executable was not found. Install Git and ensure it is on PATH.") from exc
        except subprocess.TimeoutExpired as exc:
            raise LocalWorkspaceGitError("Git command timed out.") from exc
        except OSError as exc:
            raise LocalWorkspaceGitError("Could not execute Git command.") from exc
        if result.returncode != 0:
            raise LocalWorkspaceGitError((result.stderr.strip() or "Git command failed.")[:1000])
        return result
