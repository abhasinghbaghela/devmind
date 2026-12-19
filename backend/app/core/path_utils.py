import posixpath
import re

_DRIVE_PREFIX_RE = re.compile(r"^[A-Za-z]:")


def normalize_slashes(raw_path: str) -> str:
    """Trim whitespace and convert Windows backslashes to POSIX forward slashes."""
    return raw_path.strip().replace("\\", "/")


def normalize_repo_path(
    raw_path: str,
    *,
    reject_traversal: bool = False,
) -> str:
    """
    Normalize a repository-relative path to POSIX form (e.g. 'app/api/auth.py').

    - Converts backslashes to forward slashes.
    - Strips leading './' and collapses redundant '.' / inner '..' segments.
    - Rejects null bytes, drive prefixes, and parent-directory escapes ('../').
      When reject_traversal=True, raises ValueError on unsafe/absolute paths;
      otherwise returns '' so untrusted lookups fail safely.
    """
    if "\x00" in raw_path:
        if reject_traversal:
            raise ValueError("Unsafe null byte in repository path")
        return ""

    cleaned = normalize_slashes(raw_path)
    if not cleaned:
        return ""

    if _DRIVE_PREFIX_RE.match(cleaned):
        if reject_traversal:
            raise ValueError(f"Drive-letter path is not allowed: {raw_path}")
        return ""

    if cleaned.startswith("/"):
        if reject_traversal:
            raise ValueError(f"Absolute path is not allowed: {raw_path}")
        cleaned = cleaned.lstrip("/")

    while cleaned.startswith("./"):
        cleaned = cleaned[2:]

    if not cleaned:
        return ""

    normalized = posixpath.normpath(cleaned)
    if normalized == ".":
        return ""

    if normalized == ".." or normalized.startswith("../"):
        if reject_traversal:
            raise ValueError(f"Path traversal is not allowed: {raw_path}")
        return ""

    return normalized
