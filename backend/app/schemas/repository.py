import re
import uuid
from datetime import datetime
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, field_validator

GITHUB_SEGMENT_RE = re.compile(r"^[A-Za-z0-9._-]+$")


def parse_github_repo(raw_url: str) -> tuple[str, str]:
    """Validate an HTTPS GitHub repo URL and return (normalized_url, 'owner/repo')."""
    cleaned = raw_url.strip()
    parsed = urlparse(cleaned)

    if parsed.scheme != "https":
        raise ValueError("Repository URL must use HTTPS (e.g. https://github.com/owner/repo)")

    if parsed.netloc.lower() not in {"github.com", "www.github.com"}:
        raise ValueError("Only public github.com repositories are supported right now")

    if parsed.query or parsed.fragment or parsed.params:
        raise ValueError("Repository URL must not include query parameters or fragments")

    path = parsed.path.strip("/")
    if path.endswith(".git"):
        path = path[:-4]

    parts = path.split("/")
    if len(parts) != 2:
        raise ValueError("URL must point to a repository root: https://github.com/owner/repo")

    owner, repo = parts
    for segment in (owner, repo):
        if (
            segment in {".", ".."}
            or segment.startswith("-")
            or not GITHUB_SEGMENT_RE.match(segment)
        ):
            raise ValueError("Invalid GitHub owner or repository name")

    normalized_url = f"https://github.com/{owner}/{repo}"
    return normalized_url, f"{owner}/{repo}"


class RepositoryCreate(BaseModel):
    """Incoming payload to register a public GitHub repository."""

    github_url: str = Field(max_length=500)

    @field_validator("github_url")
    @classmethod
    def validate_github_url(cls, value: str) -> str:
        """Ensure URL is a clean HTTPS GitHub repository URL."""
        normalized_url, _ = parse_github_repo(value)
        return normalized_url


class RepositoryResponse(BaseModel):
    """Public repository representation returned by API endpoints."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    name: str
    github_url: str
    status: str
    default_branch: str | None = None
    commit_sha: str | None = None
    last_indexed_at: datetime | None = None
    error_message: str | None = None
    created_at: datetime
