import pytest

from app.core.path_utils import normalize_repo_path, normalize_slashes


def test_normalize_slashes_converts_windows_paths() -> None:
    """Converts Windows backslashes and trims outer whitespace while keeping root slash."""
    assert normalize_slashes(r"  C:\repo\app\main.py  ") == "C:/repo/app/main.py"
    assert normalize_slashes("/workspace/backend/app/auth.py") == "/workspace/backend/app/auth.py"


def test_normalize_repo_path_handles_windows_unix_and_relative_paths() -> None:
    """Produces consistent POSIX repository-relative paths across platforms."""
    assert normalize_repo_path(r"app\services\auth_service.py") == "app/services/auth_service.py"
    assert normalize_repo_path("./frontend/src/App.tsx") == "frontend/src/App.tsx"
    assert normalize_repo_path("././app//api/./chat.py") == "app/api/chat.py"
    assert normalize_repo_path("src/utils/../main.py") == "src/main.py"
    assert normalize_repo_path("") == ""
    assert normalize_repo_path("./") == ""


def test_normalize_repo_path_blocks_traversal_and_unsafe_paths() -> None:
    """Rejects '..' escapes, absolute paths, drive letters, and null bytes."""
    assert normalize_repo_path("../../etc/passwd") == ""
    assert normalize_repo_path("app/../../secret.txt") == ""
    assert normalize_repo_path(r"C:\Windows\System32\cmd.exe") == ""
    assert normalize_repo_path("app/bad\x00.py") == ""

    with pytest.raises(ValueError, match="Path traversal"):
        normalize_repo_path("../secret.env", reject_traversal=True)

    with pytest.raises(ValueError, match="Absolute path"):
        normalize_repo_path("/etc/passwd", reject_traversal=True)

    with pytest.raises(ValueError, match="Drive-letter"):
        normalize_repo_path(r"D:\repo\main.py", reject_traversal=True)
