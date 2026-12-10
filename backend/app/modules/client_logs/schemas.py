"""What the portal in the browser may report: errors and warnings, each part with a size limit."""

from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints


class ClientLogLevel(StrEnum):
    ERROR = "error"
    WARNING = "warning"


LogMessage = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2_000)]
# Only the path, such as /instances/123: never the ?query or #part, where codes and login tokens travel.
PagePath = Annotated[str, StringConstraints(max_length=500, pattern=r"^/[^?#]*$")]
ErrorName = Annotated[str, StringConstraints(max_length=200)]
StackTrace = Annotated[str, StringConstraints(max_length=8_000)]
# The X-Request-ID of a backend answer that failed, so the browser's report can be matched with the backend's lines.
RequestId = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{16}$")]


class ClientLogRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    level: ClientLogLevel
    message: LogMessage
    page_path: PagePath
    error_name: ErrorName | None = None
    stack: StackTrace | None = None
    failed_request_id: RequestId | None = None
