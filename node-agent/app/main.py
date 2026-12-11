"""Trinity node-agent: the FastAPI app, and the heartbeat, language model files and Mac accounts loops that run next to it.

Run on the Mac Studio, from the node-agent folder:
    AGENT_TOKEN=... NODE_ID=... BACKEND_URL=http://<backend address> \
        uv run uvicorn app.main:app --host 0.0.0.0 --port 7070
"""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.core.errors import register_error_handlers
from app.core.logging import RequestLoggingMiddleware, configure_logging
from app.modules.inference_engine.router import router as inference_engine_router
from app.modules.language_model_files.dependencies import get_language_model_files_service
from app.modules.language_model_files.router import router as language_model_files_router
from app.modules.mac_accounts.dependencies import get_mac_account_service
from app.modules.mac_accounts.router import router as mac_accounts_router
from app.modules.node_status.dependencies import get_node_status_service
from app.modules.node_status.router import router as node_status_router
from app.modules.virtual_machines.router import router as virtual_machines_router

configure_logging()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    heartbeat_task = asyncio.create_task(get_node_status_service().send_heartbeats_forever())
    files_task = asyncio.create_task(get_language_model_files_service().keep_files_in_step_forever())
    accounts_task = asyncio.create_task(get_mac_account_service().keep_accounts_in_step_forever())
    yield
    heartbeat_task.cancel()
    files_task.cancel()
    accounts_task.cancel()


app = FastAPI(title="Trinity node-agent", lifespan=lifespan)

register_error_handlers(app)
app.add_middleware(RequestLoggingMiddleware)

app.include_router(node_status_router)
app.include_router(virtual_machines_router)
app.include_router(inference_engine_router)
app.include_router(language_model_files_router)
app.include_router(mac_accounts_router)
