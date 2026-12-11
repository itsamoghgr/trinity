"""The plan the backend sends (GET /api/language-models/copies/plan), the reports sent back, and the list of
files another Mac copies. Matches backend/app/modules/language_models/schemas.py."""

from enum import StrEnum

from pydantic import BaseModel


class CopyState(StrEnum):
    WAITING = "waiting"
    DOWNLOADING = "downloading"
    COPYING = "copying"
    READY = "ready"
    FAILED = "failed"


class CopySource(StrEnum):
    HUGGING_FACE = "hugging_face"
    MAC = "mac"
    WAIT = "wait"


class CopyInstruction(BaseModel):
    hugging_face_repository: str
    revision: str
    source: CopySource
    copy_url: str | None = None
    copy_ticket: str | None = None
    copy_ticket_expires_at: int | None = None


class CopyPlan(BaseModel):
    copies: list[CopyInstruction]
    # Every model in the library: folders this node-agent made for any other model are deleted.
    keep: list[CopyInstruction]


class CopyReport(BaseModel):
    hugging_face_repository: str
    state: CopyState
    bytes_done: int = 0
    bytes_total: int | None = None
    problem: str | None = None


class ModelFile(BaseModel):
    """One file of a model, and how to check it: Hugging Face's SHA-256 for large (LFS) files, and the git
    blob SHA-1 for the others."""

    path: str
    size: int
    sha256: str | None = None
    git_sha1: str | None = None


class ModelFiles(BaseModel):
    """.trinity-files.json in a finished model folder, and what another Mac asks for before copying it."""

    hugging_face_repository: str
    revision: str
    files: list[ModelFile]
