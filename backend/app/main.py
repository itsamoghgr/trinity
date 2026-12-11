"""FastAPI application: sets up logging, registers every module's router and the error handlers."""

from fastapi import FastAPI

from app.core.errors import register_error_handlers
from app.core.logging import RequestLoggingMiddleware, configure_logging
from app.modules.access_requests.router import router as access_requests_router
from app.modules.api_keys.router import router as api_keys_router
from app.modules.audit_logs.router import router as audit_logs_router
from app.modules.auth.router import router as auth_router
from app.modules.client_logs.router import router as client_logs_router
from app.modules.conversations.router import router as conversations_router
from app.modules.inference.router import gateway_router
from app.modules.inference.router import router as inference_router
from app.modules.instances.router import router as instances_router
from app.modules.language_models.router import router as language_models_router
from app.modules.mac_accounts.router import router as mac_accounts_router
from app.modules.nodes.router import router as nodes_router
from app.modules.roles.router import router as roles_router
from app.modules.ssh_keys.router import router as ssh_keys_router
from app.modules.system_settings.router import router as system_settings_router
from app.modules.users.router import router as users_router

configure_logging()

app = FastAPI(
    title="Trinity",
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
)

register_error_handlers(app)
app.add_middleware(RequestLoggingMiddleware)

app.include_router(auth_router)
app.include_router(users_router)
app.include_router(roles_router)
app.include_router(ssh_keys_router)
app.include_router(instances_router)
app.include_router(nodes_router)
app.include_router(access_requests_router)
app.include_router(audit_logs_router)
app.include_router(client_logs_router)
app.include_router(system_settings_router)
app.include_router(language_models_router)
app.include_router(inference_router)
app.include_router(api_keys_router)
app.include_router(gateway_router)
app.include_router(conversations_router)
app.include_router(mac_accounts_router)


@app.get("/api/health", tags=["health"])
async def health() -> dict[str, str]:
    return {"status": "ok"}
