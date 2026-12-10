"""Settings read from environment variables (see deploy/docker-compose.yml and deploy/.env.example)."""

from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    redis_url: str
    supabase_auth_url: str
    supabase_jwt_secret: str
    supabase_service_role_key: str
    site_url: str

    # The code in the first-admin setup link (/setup?code=...), created by setup-core-services.sh.
    # Empty turns the setup page off. It also stops working by itself once an admin exists.
    first_admin_setup_code: str = ""

    # The first join code for Macs (setup-mac.sh node), created by setup-core-services.sh. The backend
    # saves it in the database the first time it is needed; admins can replace it in the portal.
    # Empty: the backend makes up a code, which admins see in the portal.
    node_join_code: str = ""

    # The restricted account on each Mac that ssh could pass through to reach a private VM (ssh -J).
    # Kept for now, but the portal no longer offers it: private instances are reached from their own Mac.
    ssh_jump_username: str = "trinity-jump"

    # A Hugging Face access token, for gated models (such as Llama) whose terms its account accepted.
    # Empty: public models only; adding a gated model is refused with the reason.
    hugging_face_token: str = ""

    # json: one JSON object per line, for the servers. console: readable coloured lines, for development.
    log_format: Literal["json", "console"] = "json"
    # The least important lines written: DEBUG, INFO, WARNING or ERROR.
    log_level: str = "INFO"

    @property
    def async_database_url(self) -> str:
        """The same database url, with the asyncpg driver that SQLAlchemy needs for async sessions."""
        return self.database_url.replace("postgresql://", "postgresql+asyncpg://", 1)


@lru_cache
def get_settings() -> Settings:
    return Settings()
