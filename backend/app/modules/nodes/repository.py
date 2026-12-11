"""Data access for nodes: the nodes table, and HTTP calls to each Mac's node-agent.

Only NodeService uses this repository. The node-agent is to this module what Supabase Auth is
to the auth module: an outside data source reached over HTTP.
"""

import uuid
from collections.abc import AsyncIterator
from typing import Any
from urllib.parse import urlencode

import httpx
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError, ExternalServiceError
from app.core.logging import REQUEST_ID_HEADER, get_request_id
from app.modules.nodes.models import Node, NodeJoinCode
from app.modules.nodes.schemas import InferenceEngineAnswer

AGENT_REQUEST_TIMEOUT_IN_SECONDS = 30
# A long answer from a big model streams for many minutes; only connecting must be quick.
STREAMED_ANSWER_TIMEOUT = httpx.Timeout(connect=10, read=15 * 60, write=60, pool=10)


class NodeRepository:
    def __init__(self, database_session: AsyncSession) -> None:
        self.database_session = database_session

    # ── Database ─────────────────────────────────────────────────────────────

    async def list_nodes(self) -> list[Node]:
        result = await self.database_session.scalars(select(Node).order_by(Node.name))
        return list(result)

    async def get_node_by_id(self, node_id: uuid.UUID) -> Node | None:
        return await self.database_session.get(Node, node_id)

    async def get_node_by_id_for_update(self, node_id: uuid.UUID) -> Node | None:
        """Locks the row until the transaction ends, so capacity changes do not overlap."""
        return await self.database_session.scalar(select(Node).where(Node.id == node_id).with_for_update())

    async def list_nodes_with_status_for_update(self, status: str) -> list[Node]:
        result = await self.database_session.scalars(
            select(Node).where(Node.status == status).order_by(Node.name).with_for_update()
        )
        return list(result)

    async def add_node(self, node: Node) -> Node:
        self.database_session.add(node)
        await self._save_changes(conflict_message=f"A node named '{node.name}' already exists.")
        return node

    async def save_node(self, node: Node) -> Node:
        await self._save_changes(conflict_message=f"A node named '{node.name}' already exists.")
        return node

    async def delete_node(self, node: Node) -> None:
        await self.database_session.delete(node)
        await self.database_session.flush()

    async def get_join_code(self) -> NodeJoinCode | None:
        return await self.database_session.get(NodeJoinCode, 1)

    async def save_join_code(self, join_code: NodeJoinCode) -> NodeJoinCode:
        """Adds the row the first time; after that the same row is changed."""
        self.database_session.add(join_code)
        await self.database_session.flush()
        return join_code

    async def _save_changes(self, conflict_message: str) -> None:
        try:
            await self.database_session.flush()
        except IntegrityError as error:
            raise ConflictError(conflict_message) from error

    # ── Node-agent on the Mac ────────────────────────────────────────────────

    async def get_agent_status(self, node: Node) -> dict[str, Any]:
        return await self._send_to_agent(node, "GET", "/status")

    async def create_virtual_machine(self, node: Node, specification: dict[str, Any]) -> dict[str, Any]:
        return await self._send_to_agent(node, "POST", "/vms", json=specification)

    async def start_virtual_machine(self, node: Node, virtual_machine_name: str) -> dict[str, Any]:
        return await self._send_to_agent(node, "POST", f"/vms/{virtual_machine_name}/start")

    async def stop_virtual_machine(self, node: Node, virtual_machine_name: str) -> dict[str, Any]:
        return await self._send_to_agent(node, "POST", f"/vms/{virtual_machine_name}/stop")

    async def delete_virtual_machine(self, node: Node, virtual_machine_name: str) -> None:
        await self._send_to_agent(node, "DELETE", f"/vms/{virtual_machine_name}", missing_is_fine=True)

    async def replace_ssh_keys(self, node: Node, virtual_machine_name: str, replacement: dict[str, Any]) -> None:
        await self._send_to_agent(node, "PUT", f"/vms/{virtual_machine_name}/ssh-keys", json=replacement)

    async def replace_open_ports(self, node: Node, virtual_machine_name: str, ports: list[int]) -> None:
        await self._send_to_agent(node, "PUT", f"/vms/{virtual_machine_name}/open-ports", json={"ports": ports})

    async def restart_inference_engine(self, node: Node) -> None:
        await self._send_to_agent(node, "POST", "/inference-engine/restart")

    async def ask_inference_engine(
        self, node: Node, method: str, path: str, query: list[tuple[str, str]], json: dict[str, Any] | None
    ) -> dict[str, Any]:
        query_text = f"?{urlencode(query)}" if query else ""
        exo_path = f"/inference-engine/exo/{path.lstrip('/')}{query_text}"
        return await self._send_to_agent(node, method, exo_path, json=json)

    async def stream_from_inference_engine(
        self, node: Node, path: str, json: dict[str, Any]
    ) -> InferenceEngineAnswer:
        """POSTs to exo on that Mac and hands back its answer as it streams. Raises ExternalServiceError when
        the node-agent cannot be reached; exo's own errors come back as they are, with their status."""
        client = httpx.AsyncClient(base_url=node.agent_url, timeout=STREAMED_ANSWER_TIMEOUT)
        request = client.build_request(
            "POST", f"/inference-engine/exo/{path.lstrip('/')}", json=json, headers=self._agent_headers(node)
        )
        try:
            response = await client.send(request, stream=True)
        except httpx.HTTPError as error:
            await client.aclose()
            raise ExternalServiceError(f"Could not reach the node-agent on {node.name}: {error}") from error

        async def body() -> AsyncIterator[bytes]:
            try:
                async for chunk in response.aiter_raw():
                    yield chunk
            except httpx.HTTPError as error:
                raise ExternalServiceError(f"The answer from {node.name} broke off: {error}") from error
            finally:
                await response.aclose()
                await client.aclose()

        return InferenceEngineAnswer(
            status_code=response.status_code,
            content_type=response.headers.get("content-type", "application/json"),
            body=body(),
        )

    async def get_virtual_machine(self, node: Node, virtual_machine_name: str) -> dict[str, Any] | None:
        response = await self._send_to_agent(node, "GET", f"/vms/{virtual_machine_name}", missing_is_fine=True)
        return response or None

    async def _send_to_agent(
        self,
        node: Node,
        method: str,
        path: str,
        json: dict[str, Any] | None = None,
        missing_is_fine: bool = False,
    ) -> dict[str, Any]:
        headers = self._agent_headers(node)
        try:
            async with httpx.AsyncClient(
                base_url=node.agent_url, timeout=AGENT_REQUEST_TIMEOUT_IN_SECONDS
            ) as client:
                response = await client.request(method, path, json=json, headers=headers)
        except httpx.HTTPError as error:
            raise ExternalServiceError(f"Could not reach the node-agent on {node.name}: {error}") from error

        if response.status_code == 404 and missing_is_fine:
            return {}
        if not response.is_success:
            raise ExternalServiceError(
                f"The node-agent on {node.name} refused the request ({response.status_code}): {response.text}"
            )
        return response.json() if response.content else {}

    @staticmethod
    def _agent_headers(node: Node) -> dict[str, str]:
        headers = {"Authorization": f"Bearer {node.agent_token}"}
        # So the node-agent's log lines for this call carry the same request id as the backend's.
        request_id = get_request_id()
        if request_id:
            headers[REQUEST_ID_HEADER] = request_id
        return headers
