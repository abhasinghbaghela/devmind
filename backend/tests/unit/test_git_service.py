import subprocess
from pathlib import Path

import pytest

from app.services.git_service import (
    MAX_FILE_SIZE_BYTES,
    GitCloneError,
    cloned_repository,
    collect_source_files,
    read_git_metadata,
)


def test_collect_source_files_filters_noise_and_normalizes_paths(tmp_path: Path) -> None:
    """Walks supported source files while skipping ignored dirs, binaries, and huge files."""
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "main.py").write_text("def hello():\n    return 'hi'\n", encoding="utf-8")
    (tmp_path / "src" / "App.tsx").write_text("export function App() { return <div /> }\n", encoding="utf-8")

    # Ignored directories
    (tmp_path / "node_modules" / "pkg").mkdir(parents=True)
    (tmp_path / "node_modules" / "pkg" / "index.js").write_text("console.log(1)\n", encoding="utf-8")
    (tmp_path / "__pycache__").mkdir()
    (tmp_path / "__pycache__" / "cached.py").write_text("x = 1\n", encoding="utf-8")

    # Unsupported extension, binary null bytes, and oversized file
    (tmp_path / "README.md").write_text("# Docs\n", encoding="utf-8")
    (tmp_path / "src" / "binary.py").write_bytes(b"def x():\x00pass")
    (tmp_path / "src" / "huge.py").write_text("a" * (MAX_FILE_SIZE_BYTES + 10), encoding="utf-8")

    files = collect_source_files(tmp_path)

    assert [(f.path, f.language, f.loc) for f in files] == [
        ("src/App.tsx", "tsx", 1),
        ("src/main.py", "python", 2),
    ]


def test_read_git_metadata_returns_branch_and_sha(tmp_path: Path) -> None:
    """Reads branch name and 40-char commit SHA from a local git repository."""
    (tmp_path / "hello.py").write_text("print('ok')\n", encoding="utf-8")
    subprocess.run(["git", "init"], cwd=tmp_path, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.name", "Test User"], cwd=tmp_path, check=True)
    subprocess.run(["git", "add", "."], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-m", "initial commit"], cwd=tmp_path, check=True, capture_output=True)

    branch, sha = read_git_metadata(tmp_path)

    assert branch != ""
    assert len(sha) == 40


def test_cloned_repository_raises_git_clone_error_on_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Failed git clone raises GitCloneError cleanly without hanging."""

    def fake_run(*args, **kwargs):
        return subprocess.CompletedProcess(
            args=args[0],
            returncode=128,
            stdout="",
            stderr="fatal: repository not found",
        )

    monkeypatch.setattr("app.services.git_service.subprocess.run", fake_run)

    with pytest.raises(GitCloneError, match="repository not found"):
        with cloned_repository("https://github.com/missing/repo"):
            pass


def test_collect_source_files_rejects_oversized_file_count_and_total_bytes(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Aborts cleanly with GitCloneError when file count or cumulative size limits are exceeded."""
    for idx in range(3):
        (tmp_path / f"mod_{idx}.py").write_text("x = 123456\n", encoding="utf-8")

    # Exceeding file count aborts instead of returning a partial snapshot
    monkeypatch.setenv("INGESTION_MAX_FILES", "2")
    with pytest.raises(GitCloneError, match="limit of 2 source files"):
        collect_source_files(tmp_path)

    # Exceeding cumulative byte limit aborts cleanly
    monkeypatch.setenv("INGESTION_MAX_FILES", "10")
    monkeypatch.setenv("INGESTION_MAX_TOTAL_BYTES", "20")
    with pytest.raises(GitCloneError, match="total source size of 20 bytes"):
        collect_source_files(tmp_path)
