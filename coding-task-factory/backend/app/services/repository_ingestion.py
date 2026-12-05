"""Repository ingestion service handling GitHub clones, ZIP uploads, and local paths."""

import logging
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import uuid

from fastapi import UploadFile
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.repository import Repository
from app.schemas.repository import RepositoryAnalysis, RepositoryImportResponse, RepositorySummary
from app.services.repository_analyzer import RepositoryAnalyzer, SKIP_DIRS
from app.services.repository_security import (
    IngestionError,
    InvalidSourceError,
    PayloadTooLargeError,
    is_secret_file,
    safe_extract_zip,
    validate_github_url,
    validate_local_repo_path,
)

logger = logging.getLogger(__name__)


class RepositoryIngestionService:
    """Safely ingest repositories from GitHub, ZIP uploads, or local paths."""

    def __init__(self, settings: Settings, analyzer: RepositoryAnalyzer | None = None) -> None:
        self._settings = settings
        self._analyzer = analyzer or RepositoryAnalyzer()

    def _storage_root(self) -> Path:
        root = self._settings.repositories_storage_dir.resolve()
        root.mkdir(parents=True, exist_ok=True)
        return root

    def _validate_non_empty_repository(self, analysis: RepositoryAnalysis) -> None:
        if analysis.file_count == 0 or (
            not analysis.languages and not analysis.dependency_files
        ):
            raise InvalidSourceError(
                "Repository does not contain recognizable source files or dependency manifests."
            )

    def _persist_repository(
        self,
        db: Session,
        *,
        repo_id: str,
        name: str,
        source_type: str,
        source_location: str,
        workspace_dir: Path,
        analysis: RepositoryAnalysis,
    ) -> RepositoryImportResponse:
        record = Repository(
            id=repo_id,
            name=name,
            source_type=source_type,
            source_location=source_location,
            storage_path=str(workspace_dir),
            status="ready",
            primary_language=analysis.language,
            framework=analysis.framework,
            test_framework=analysis.test_framework,
            metadata_json=analysis.model_dump(mode="json"),
        )
        db.add(record)
        db.commit()
        db.refresh(record)
        return RepositoryImportResponse(
            repository=self.to_summary(record),
            analysis=analysis,
        )

    @staticmethod
    def to_summary(record: Repository) -> RepositorySummary:
        """Map an ORM Repository row into a RepositorySummary schema."""
        modules = record.metadata_json.get("modules", []) if record.metadata_json else []
        return RepositorySummary(
            id=record.id,
            name=record.name,
            source_type=record.source_type,  # type: ignore[arg-type]
            source_location=record.source_location,
            status=record.status,
            primary_language=record.primary_language,
            framework=record.framework,
            test_framework=record.test_framework,
            modules=modules,
            created_at=record.created_at,
            updated_at=record.updated_at,
        )

    def import_github_url(
        self,
        db: Session,
        *,
        url: str,
        name: str | None = None,
    ) -> RepositoryImportResponse:
        """Validate and shallow-clone a public HTTPS GitHub repository."""
        normalized_url, inferred_name = validate_github_url(url)
        repo_name = (name or inferred_name).strip()
        repo_id = str(uuid.uuid4())
        workspace_dir = self._storage_root() / repo_id

        try:
            env = {
                **os.environ,
                "GIT_TERMINAL_PROMPT": "0",
                "GIT_ASKPASS": "echo",
            }
            cmd = [
                "git",
                "-c",
                "core.symlinks=false",
                "-c",
                "core.hooksPath=/dev/null",
                "clone",
                "--depth",
                "1",
                "--single-branch",
                normalized_url,
                str(workspace_dir),
            ]
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=self._settings.git_clone_timeout_seconds,
                env=env,
                check=False,
            )
            if result.returncode != 0:
                stderr = (result.stderr or "").strip()
                logger.warning("Git clone failed for %s: %s", normalized_url, stderr)
                raise InvalidSourceError(
                    "Unable to clone GitHub repository. Verify the repository exists and is public."
                )

            analysis = self._analyzer.analyze(workspace_dir, repository_name=repo_name)
            self._validate_non_empty_repository(analysis)
            return self._persist_repository(
                db,
                repo_id=repo_id,
                name=repo_name,
                source_type="github_url",
                source_location=normalized_url,
                workspace_dir=workspace_dir,
                analysis=analysis,
            )
        except subprocess.TimeoutExpired as exc:
            shutil.rmtree(workspace_dir, ignore_errors=True)
            raise IngestionError("Repository clone timed out.", status_code=504) from exc
        except Exception:
            shutil.rmtree(workspace_dir, ignore_errors=True)
            raise

    async def import_zip_upload(
        self,
        db: Session,
        *,
        upload_file: UploadFile,
        name: str | None = None,
    ) -> RepositoryImportResponse:
        """Stream-validate and safely extract an uploaded ZIP repository archive."""
        filename = upload_file.filename or "repository.zip"
        if not filename.lower().endswith(".zip"):
            raise InvalidSourceError("Only .zip archives are supported for file uploads.")

        inferred_name = Path(filename).stem or "uploaded-repository"
        repo_name = (name or inferred_name).strip()
        repo_id = str(uuid.uuid4())
        workspace_dir = self._storage_root() / repo_id

        temp_fd, temp_path_str = tempfile.mkstemp(suffix=".zip")
        temp_zip = Path(temp_path_str)
        os.close(temp_fd)

        try:
            max_bytes = self._settings.max_upload_size_bytes
            received = 0
            with temp_zip.open("wb") as out:
                while True:
                    chunk = await upload_file.read(64 * 1024)
                    if not chunk:
                        break
                    received += len(chunk)
                    if received > max_bytes:
                        raise PayloadTooLargeError(
                            f"Uploaded archive exceeds maximum size limit of {max_bytes} bytes."
                        )
                    out.write(chunk)

            if received == 0:
                raise InvalidSourceError("Uploaded ZIP file is empty.")

            safe_extract_zip(
                temp_zip,
                workspace_dir,
                max_extracted_bytes=self._settings.max_extracted_size_bytes,
                max_files=self._settings.max_archive_files,
            )

            analysis = self._analyzer.analyze(workspace_dir, repository_name=repo_name)
            self._validate_non_empty_repository(analysis)
            return self._persist_repository(
                db,
                repo_id=repo_id,
                name=repo_name,
                source_type="zip_upload",
                source_location=filename,
                workspace_dir=workspace_dir,
                analysis=analysis,
            )
        except Exception:
            shutil.rmtree(workspace_dir, ignore_errors=True)
            raise
        finally:
            temp_zip.unlink(missing_ok=True)

    def import_local_path(
        self,
        db: Session,
        *,
        local_path: str,
        name: str | None = None,
    ) -> RepositoryImportResponse:
        """Copy an authorized local repository into managed storage and analyze it."""
        source_dir = validate_local_repo_path(
            local_path,
            allow_local=self._settings.allow_local_repo_import,
            allowed_roots=self._settings.allowed_local_repo_roots,
        )
        repo_name = (name or source_dir.name).strip()
        repo_id = str(uuid.uuid4())
        workspace_dir = self._storage_root() / repo_id

        try:
            self._copy_local_repo_safely(source_dir, workspace_dir)
            analysis = self._analyzer.analyze(
                workspace_dir,
                repository_name=repo_name,
                git_source_path=source_dir,
            )
            self._validate_non_empty_repository(analysis)
            return self._persist_repository(
                db,
                repo_id=repo_id,
                name=repo_name,
                source_type="local_path",
                source_location=str(source_dir),
                workspace_dir=workspace_dir,
                analysis=analysis,
            )
        except Exception:
            shutil.rmtree(workspace_dir, ignore_errors=True)
            raise

    def _copy_local_repo_safely(self, source_dir: Path, dest_dir: Path) -> None:
        """Copy repository source files without symlinks, heavy caches, or secret files."""
        dest_dir.mkdir(parents=True, exist_ok=True)
        total_bytes = 0
        file_count = 0

        for current_root, dirnames, filenames in os.walk(source_dir, followlinks=False):
            dirnames[:] = [
                d
                for d in dirnames
                if d not in SKIP_DIRS and not (Path(current_root) / d).is_symlink()
            ]
            current = Path(current_root)
            rel_dir = current.relative_to(source_dir)
            target_subdir = dest_dir / rel_dir
            target_subdir.mkdir(parents=True, exist_ok=True)

            for filename in filenames:
                src_file = current / filename
                if src_file.is_symlink() or is_secret_file(src_file):
                    continue
                file_count += 1
                if file_count > self._settings.max_archive_files:
                    raise PayloadTooLargeError(
                        f"Repository exceeds maximum file limit ({self._settings.max_archive_files})."
                    )
                size = src_file.stat().st_size
                total_bytes += size
                if total_bytes > self._settings.max_extracted_size_bytes:
                    raise PayloadTooLargeError(
                        "Repository contents exceed maximum allowed workspace size."
                    )
                shutil.copy2(src_file, target_subdir / filename)
