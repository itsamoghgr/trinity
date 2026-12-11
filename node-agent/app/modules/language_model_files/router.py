"""Finished models, for the other Macs to copy over Thunderbolt. Endpoints only call LanguageModelFilesService.

    GET /language-model-files/{folder}/files          the model's files and checksums
    GET /language-model-files/{folder}/files/{path}   one file (Range requests resume a copy)

No agent token here: the other Mac sends a copy ticket the backend signed with this Mac's agent token, good
for one model and revision, for a few hours.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Header
from fastapi.responses import FileResponse

from app.modules.language_model_files.dependencies import get_language_model_files_service
from app.modules.language_model_files.schemas import ModelFiles
from app.modules.language_model_files.service import LanguageModelFilesService

router = APIRouter(prefix="/language-model-files", tags=["language_model_files"])

LanguageModelFilesServiceDependency = Annotated[LanguageModelFilesService, Depends(get_language_model_files_service)]
CopyTicket = Annotated[str, Header(alias="X-Trinity-Copy-Ticket")]
CopyTicketExpiresAt = Annotated[str, Header(alias="X-Trinity-Copy-Expires")]
CopyRevision = Annotated[str, Header(alias="X-Trinity-Copy-Revision")]


@router.get("/{folder_name}/files", response_model=ModelFiles)
def get_files(
    folder_name: str,
    ticket: CopyTicket,
    expires_at: CopyTicketExpiresAt,
    revision: CopyRevision,
    language_model_files_service: LanguageModelFilesServiceDependency,
):
    return language_model_files_service.get_files_for_another_mac(folder_name, ticket, expires_at, revision)


@router.get("/{folder_name}/files/{file_path:path}")
def get_file(
    folder_name: str,
    file_path: str,
    ticket: CopyTicket,
    expires_at: CopyTicketExpiresAt,
    revision: CopyRevision,
    language_model_files_service: LanguageModelFilesServiceDependency,
):
    path = language_model_files_service.get_file_for_another_mac(folder_name, file_path, ticket, expires_at, revision)
    return FileResponse(path, media_type="application/octet-stream")
