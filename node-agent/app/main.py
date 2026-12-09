"""Trinity node-agent: the FastAPI app, and the heartbeat that runs next to it.

Run on the Mac Studio, from the node-agent folder:
    AGENT_TOKEN=... NODE_ID=... BACKEND_URL=http://<backend address> \
        uv run uvicorn app.main:app --host 0.0.0.0 --port 7070
"""

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.core.errors import register_error_handlers
from app.modules.node_status.dependencies import get_node_status_service
from app.modules.node_status.router import router as node_status_router
from app.modules.virtual_machines.router import router as virtual_machines_router

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    heartbeat_task = asyncio.create_task(get_node_status_service().send_heartbeats_forever())
    yield
    heartbeat_task.cancel()


app = FastAPI(title="Trinity node-agent", lifespan=lifespan)

register_error_handlers(app)

app.include_router(node_status_router)
app.include_router(virtual_machines_router)
