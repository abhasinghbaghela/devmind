import os
import shutil
import stat
import subprocess
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from tempfile import mkdtemp
from typing import Iterator

IGNORED_DIRS = frozenset({
    ".git",
    "node_modules",
    "__pycache__",
    ".venv",
    "venv",
    "dist",
    "build",
    ".next",
    ".pytest_cache",
    "coverage",
    ".idea",
    ".vscode",
})

EXTENSION_TO_LANGUAGE: dict[str, str] = {
    ".py": "python",
    ".js": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".jsx": "javascript",
    ".ts": "typescript",
    ".tsx": "tsx",
}

MAX_FILE_SIZE_BYTES = 250_000
CLONE_TIMEOUT_SECONDS = 60


@dataclass(frozen=True)
class RepoFileData:
    """Normalized source file collected from a cloned repository."""

    path: str
    language: str
    loc: int
    content: str


@dataclass(frozen=True)
class ClonedRepoSnapshot:
    """Metadata and source files extracted from a repository snapshot."""

    branch: str
    commit_sha: str
    files: list[RepoFileData]


class GitCloneError(RuntimeError):
    """Raised when cloning or inspecting a Git repository fails."""


def _remove_readonly(func, path: str, _exc: BaseException) -> None:
    """Clear Windows read-only attributes (e.g. .git pack files) before deleting."""
    os.chmod(path, stat.S_IWRITE)
    func(path)


@contextmanager
def cloned_repository(github_url: str) -> Iterator[Path]:
    """Shallow-clone a public GitHub URL into an isolated temporary folder."""
    temp_dir = Path(mkdtemp(prefix="devmind_repo_"))
    try:
        env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
        command = [
            "git",
            "-c",
            f"core.hooksPath={os.devnull}",
            "clone",
            "--depth",
            "1",
            "--single-branch",
            "--",
            github_url,
            str(temp_dir),
        ]
        try:
            result = subprocess.run(
                command,
                env=env,
                capture_output=True,
                text=True,
                timeout=CLONE_TIMEOUT_SECONDS,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise GitCloneError(
                f"Repository clone timed out after {CLONE_TIMEOUT_SECONDS}s"
            ) from exc

        if result.returncode != 0:
            stderr = result.stderr.strip() or "Failed to clone repository"
            raise GitCloneError(stderr)

        yield temp_dir
    finally:
        shutil.rmtree(temp_dir, onexc=_remove_readonly)


def read_git_metadata(repo_dir: Path) -> tuple[str, str]:
    """Return (branch_name, commit_sha) from an already-cloned repository."""
    branch_res = subprocess.run(
        ["git", "-C", str(repo_dir), "rev-parse", "--abbrev-ref", "HEAD"],
        capture_output=True,
        text=True,
        check=False,
    )
    sha_res = subprocess.run(
        ["git", "-C", str(repo_dir), "rev-parse", "HEAD"],
        capture_output=True,
        text=True,
        check=False,
    )
    if branch_res.returncode != 0 or sha_res.returncode != 0:
        raise GitCloneError("Could not read branch or commit SHA from repository")

    return branch_res.stdout.strip(), sha_res.stdout.strip()


def collect_source_files(repo_dir: Path) -> list[RepoFileData]:
    """Walk repo_dir (DFS), skipping ignored folders, symlinks, binaries, and huge files."""
    repo_root = repo_dir.resolve()
    collected: list[RepoFileData] = []

    for current_root, dir_names, file_names in os.walk(repo_root, followlinks=False):
        # Prune ignored directories and symlinks in-place so os.walk never enters them
        dir_names[:] = sorted(
            d
            for d in dir_names
            if d not in IGNORED_DIRS and not (Path(current_root) / d).is_symlink()
        )

        for file_name in sorted(file_names):
            file_path = Path(current_root) / file_name
            if file_path.is_symlink():
                continue

            language = EXTENSION_TO_LANGUAGE.get(file_path.suffix.lower())
            if language is None:
                continue

            resolved_path = file_path.resolve()
            if not resolved_path.is_relative_to(repo_root):
                continue

            if resolved_path.stat().st_size > MAX_FILE_SIZE_BYTES:
                continue

            raw_bytes = resolved_path.read_bytes()
            if b"\x00" in raw_bytes:
                continue

            try:
                content = raw_bytes.decode("utf-8")
            except UnicodeDecodeError:
                continue

            relative_posix = resolved_path.relative_to(repo_root).as_posix()
            loc = len(content.splitlines())
            collected.append(
                RepoFileData(
                    path=relative_posix,
                    language=language,
                    loc=loc,
                    content=content,
                )
            )

    return collected


def clone_and_scan_repository(github_url: str) -> ClonedRepoSnapshot:
    """Clone a repository temporarily and return its branch, SHA, and source files."""
    with cloned_repository(github_url) as repo_dir:
        branch, commit_sha = read_git_metadata(repo_dir)
        files = collect_source_files(repo_dir)
        return ClonedRepoSnapshot(
            branch=branch,
            commit_sha=commit_sha,
            files=files,
        )
