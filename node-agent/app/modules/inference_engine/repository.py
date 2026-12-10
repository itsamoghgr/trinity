"""Talks to exo on this Mac, over HTTP on localhost. Only InferenceEngineService uses this repository.

exo is this module's data source, the way tart is for virtual_machines. Its API has no login, so it is
only ever reached here, on this Mac; setup-mac.sh's firewall rule keeps the office network away from it.
"""

from collections.abc import AsyncIterator
from dataclasses import dataclass

import httpx

from app.core.configuration import Settings
from app.core.errors import InferenceEngineError

QUICK_REQUEST_TIMEOUT_IN_SECONDS = 5
# A long answer from a big model can stream for many minutes; only connecting must be quick.
FORWARDED_REQUEST_TIMEOUT = httpx.Timeout(connect=5, read=15 * 60, write=60, pool=5)
# Headers passed through each way. Others (such as the agent token, or hop-by-hop headers) are not.
FORWARDED_REQUEST_HEADERS = {"content-type", "accept", "x-request-id"}
FORWARDED_RESPONSE_HEADERS = {"content-type", "cache-control", "retry-after"}


@dataclass
class ForwardedResponse:
    """exo's answer: its status and headers now, its body as it arrives (chat answers stream)."""

    status_code: int
    headers: dict[str, str]
    body: AsyncIterator[bytes]


class InferenceEngineRepository:
    def __init__(self, settings: Settings) -> None:
        self.inference_engine_url = settings.inference_engine_url.rstrip("/")

    async def get_exo_node_id(self) -> str | None:
        """exo's id for this Mac, or None when exo does not answer."""
        try:
            async with httpx.AsyncClient(timeout=QUICK_REQUEST_TIMEOUT_IN_SECONDS) as client:
                response = await client.get(f"{self.inference_engine_url}/node_id")
        except httpx.HTTPError:
            return None
        if not response.is_success:
            return None
        # exo answers with the id as a JSON string.
        return response.text.strip().strip('"') or None

    async def forward(
        self, method: str, path: str, query: str, headers: dict[str, str], body: bytes
    ) -> ForwardedResponse:
        """Sends one request to exo as it came, and gives back exo's answer while it streams."""
        url = f"{self.inference_engine_url}/{path.lstrip('/')}" + (f"?{query}" if query else "")
        request_headers = {name: value for name, value in headers.items() if name.lower() in FORWARDED_REQUEST_HEADERS}
        client = httpx.AsyncClient(timeout=FORWARDED_REQUEST_TIMEOUT)
        try:
            response = await client.send(
                client.build_request(method, url, headers=request_headers, content=body), stream=True
            )
        except httpx.HTTPError as error:
            await client.aclose()
            raise InferenceEngineError(f"exo on this Mac does not answer: {error}") from error

        async def stream_body() -> AsyncIterator[bytes]:
            try:
                async for chunk in response.aiter_raw():
                    yield chunk
            finally:
                await response.aclose()
                await client.aclose()

        return ForwardedResponse(
            status_code=response.status_code,
            headers={
                name: value for name, value in response.headers.items() if name.lower() in FORWARDED_RESPONSE_HEADERS
            },
            body=stream_body(),
        )
