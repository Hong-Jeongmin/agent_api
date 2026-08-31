from __future__ import annotations

import mimetypes
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from backend.app.api.deps import get_db
from backend.app.core.config import get_settings
from backend.app.core.db import Artifact
from backend.app.core.serializers import artifact_dict as _artifact_dict

router = APIRouter(tags=["artifacts"])


@router.get("/threads/{thread_id}/artifacts")
def list_artifacts(thread_id: str, db: Session = Depends(get_db)) -> list[dict]:
    artifacts = db.query(Artifact).filter(Artifact.thread_id == thread_id).order_by(Artifact.created_at.desc()).all()
    return [_artifact_dict(a) for a in artifacts]


@router.get("/artifacts/{artifact_id}")
def get_artifact(artifact_id: str, db: Session = Depends(get_db)) -> dict:
    artifact = db.get(Artifact, artifact_id)
    if artifact is None:
        raise HTTPException(404, "Artifact not found")
    return _artifact_dict(artifact)


@router.get("/artifacts/{artifact_id}/file")
def download_artifact_file(artifact_id: str, db: Session = Depends(get_db)) -> FileResponse:
    """Serves the underlying file for Image/File artifacts (wafer map PNGs,
    exported DOCX reports, ...) — Table/JSON artifacts have no file and are
    read via their `preview` field instead."""
    artifact = db.get(Artifact, artifact_id)
    if artifact is None:
        raise HTTPException(404, "Artifact not found")
    if not artifact.path:
        raise HTTPException(404, "This artifact has no file — it is a Table/JSON artifact, use its preview instead")

    path = Path(artifact.path).resolve()
    simulation_root = get_settings().simulation_dir.resolve()
    try:
        path.relative_to(simulation_root)
    except ValueError:
        raise HTTPException(403, "Artifact path is outside the allowed simulation directory")
    if not path.exists():
        raise HTTPException(404, "Artifact file missing on disk")

    media_type = mimetypes.guess_type(str(path))[0] or "application/octet-stream"
    return FileResponse(path, media_type=media_type, filename=path.name)
