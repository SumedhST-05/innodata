"""Security validation helpers and exceptions for repository ingestion."""

from pathlib import Path, PurePosixPath
import re
import shutil
import zipfile

GITHUB_URL_PATTERN = re.compile(
    r"^https://github\.com/(?P<owner>[A-Za-z0-9_.-]+)/(?P<repo>[A-Za-z0-9_.-]+?)(?:\.git)?/?$"
)

SECRET_FILE_EXACT = {
    ".env",
    ".npmrc",
    ".pypirc",
    "id_rsa",
    "id_dsa",
    "id_ecdsa",
    "id_ed25519",
    "credentials.json",
}

SECRET_FILE_EXTENSIONS = {".pem", ".key", ".p12", ".pfx", ".jks"}

SAFE_ENV_TEMPLATES = {".env.example", ".env.sample", ".env.template", ".env.dist"}

SECRET_TEXT_PATTERNS = [
    re.compile(r"sk-[A-Za-z0-9_-]{16,}"),
    re.compile(r"ghp_[A-Za-z0-9]{20,}"),
    re.compile(r"github_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"AIza[0-9A-Za-z_-]{25,}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----"),
]


class IngestionError(Exception):
    """Base error raised during repository ingestion with an HTTP status code."""

    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class InvalidSourceError(IngestionError):
    """Raised when a repository URL, path, or structure is invalid."""

    def __init__(self, message: str) -> None:
        super().__init__(message, status_code=400)


class UnauthorizedSourceError(IngestionError):
    """Raised when local repository import is disabled or outside allowed roots."""

    def __init__(self, message: str) -> None:
        super().__init__(message, status_code=403)


class PayloadTooLargeError(IngestionError):
    """Raised when an uploaded archive or extracted repository exceeds limits."""

    def __init__(self, message: str) -> None:
        super().__init__(message, status_code=413)


class UnsafeArchiveError(IngestionError):
    """Raised when a ZIP archive contains path traversal, symlinks, or corruption."""

    def __init__(self, message: str) -> None:
        super().__init__(message, status_code=400)


def validate_github_url(url: str) -> tuple[str, str]:
    """Validate a public HTTPS GitHub repository URL and return (normalized_url, repo_name)."""
    cleaned = url.strip()
    if not cleaned or cleaned.startswith("-"):
        raise InvalidSourceError("Invalid GitHub repository URL.")

    match = GITHUB_URL_PATTERN.fullmatch(cleaned)
    if not match:
        raise InvalidSourceError(
            "Only public HTTPS GitHub URLs (https://github.com/<owner>/<repo>) are supported."
        )

    owner = match.group("owner")
    repo = match.group("repo")
    if owner in {".", ".."} or repo in {".", ".."}:
        raise InvalidSourceError("Invalid GitHub owner or repository name.")

    normalized = f"https://github.com/{owner}/{repo}.git"
    return normalized, repo


def validate_local_repo_path(
    path_str: str,
    *,
    allow_local: bool,
    allowed_roots: list[str],
) -> Path:
    """Validate an authorized local directory path."""
    if not allow_local:
        raise UnauthorizedSourceError(
            "Local repository path import is disabled in this environment."
        )

    raw = path_str.strip()
    if not raw:
        raise InvalidSourceError("Local repository path cannot be empty.")

    candidate = Path(raw).expanduser().resolve()
    if not candidate.exists() or not candidate.is_dir():
        raise InvalidSourceError("Local repository path does not exist or is not a directory.")

    if allowed_roots:
        resolved_roots = [Path(root).expanduser().resolve() for root in allowed_roots]
        if not any(candidate == root or candidate.is_relative_to(root) for root in resolved_roots):
            raise UnauthorizedSourceError(
                "Local repository path is outside the allowed workspace roots."
            )

    return candidate


def is_secret_file(path: Path) -> bool:
    """Return True if the filename indicates credentials or environment secrets."""
    name_lower = path.name.lower()
    if name_lower in SAFE_ENV_TEMPLATES:
        return False
    if name_lower in SECRET_FILE_EXACT or name_lower.startswith(".env."):
        return True
    if name_lower.startswith("service-account") and name_lower.endswith(".json"):
        return True
    if path.suffix.lower() in SECRET_FILE_EXTENSIONS:
        return True
    return False


def redact_secrets(text: str) -> str:
    """Scrub recognizable secret token patterns from extracted text."""
    redacted = text
    for pattern in SECRET_TEXT_PATTERNS:
        redacted = pattern.sub("[REDACTED_SECRET]", redacted)
    return redacted


def sanitize_remote_url(url: str | None) -> str | None:
    """Strip embedded credentials from Git remote URLs if present."""
    if not url:
        return None
    return re.sub(r"(https?://)([^/@\s]+@)", r"\1", url.strip())


def _is_zip_symlink(info: zipfile.ZipInfo) -> bool:
    unix_mode = (info.external_attr >> 16) & 0o170000
    return unix_mode == 0o120000


def _validate_zip_member_name(name: str) -> PurePosixPath:
    if "\x00" in name or "\\" in name:
        raise UnsafeArchiveError("Archive contains invalid path characters.")
    if name.startswith("/") or re.match(r"^[A-Za-z]:", name):
        raise UnsafeArchiveError("Archive contains absolute path entries.")

    posix = PurePosixPath(name)
    if ".." in posix.parts:
        raise UnsafeArchiveError("Archive contains path traversal sequences ('..').")
    return posix


def safe_extract_zip(
    zip_path: Path,
    dest_dir: Path,
    *,
    max_extracted_bytes: int,
    max_files: int,
) -> None:
    """Safely extract a ZIP archive into dest_dir with traversal and zip-bomb checks."""
    dest_root = dest_dir.resolve()
    dest_root.mkdir(parents=True, exist_ok=True)

    try:
        zf = zipfile.ZipFile(zip_path, "r")
    except zipfile.BadZipFile as exc:
        raise UnsafeArchiveError("Uploaded file is not a valid ZIP archive.") from exc

    with zf:
        members = zf.infolist()
        if not members:
            raise InvalidSourceError("Uploaded ZIP archive is empty.")

        file_count = 0
        total_bytes = 0

        for info in members:
            if _is_zip_symlink(info):
                raise UnsafeArchiveError("Archive contains symbolic links, which are disallowed.")

            rel_posix = _validate_zip_member_name(info.filename)
            if not rel_posix.parts:
                continue

            if info.is_dir():
                target_dir = (dest_root / Path(*rel_posix.parts)).resolve()
                if not target_dir.is_relative_to(dest_root):
                    raise UnsafeArchiveError("Archive directory escapes target workspace.")
                target_dir.mkdir(parents=True, exist_ok=True)
                continue

            file_count += 1
            if file_count > max_files:
                raise PayloadTooLargeError(
                    f"Archive exceeds maximum allowed file count ({max_files})."
                )

            if info.file_size > max_extracted_bytes:
                raise PayloadTooLargeError("Archive member exceeds maximum extracted size limit.")

            target_file = (dest_root / Path(*rel_posix.parts)).resolve()
            if not target_file.is_relative_to(dest_root):
                raise UnsafeArchiveError("Archive entry escapes target workspace.")

            target_file.parent.mkdir(parents=True, exist_ok=True)

            with zf.open(info, "r") as src, target_file.open("wb") as dst:
                while True:
                    chunk = src.read(64 * 1024)
                    if not chunk:
                        break
                    total_bytes += len(chunk)
                    if total_bytes > max_extracted_bytes:
                        raise PayloadTooLargeError(
                            "Extracted archive contents exceed maximum allowed size."
                        )
                    dst.write(chunk)

        if file_count == 0:
            raise InvalidSourceError("Uploaded ZIP archive contains no files.")

    _unwrap_single_root_directory(dest_root)


def _unwrap_single_root_directory(dest_root: Path) -> None:
    """Unwrap a single outer folder (e.g. GitHub's repo-main/) when no root files exist."""
    entries = list(dest_root.iterdir())
    if len(entries) == 1 and entries[0].is_dir() and entries[0].name != ".git":
        outer = entries[0]
        for child in list(outer.iterdir()):
            shutil.move(str(child), str(dest_root / child.name))
        outer.rmdir()
