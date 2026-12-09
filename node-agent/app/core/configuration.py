"""Settings read from environment variables (or a .env file next to pyproject.toml).

    AGENT_TOKEN   the token the backend showed once when this Mac was registered
    NODE_ID       this Mac's id in the backend
    BACKEND_URL   where the backend is, for example http://192.168.1.20
"""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

AGENT_VERSION = "0.1.0"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    agent_token: str
    node_id: str
    backend_url: str

    heartbeat_interval_in_seconds: int = 30
    # The tart program. Only changed for testing.
    tart_command: str = "tart"
    # Extra arguments for `tart run`, for example ["--net-bridged=en0"] once we choose the network setup.
    tart_run_arguments: list[str] = []
    # Where each VM's console output is written, one file per VM.
    virtual_machine_log_folder: Path = Path.home() / ".trinity" / "logs"
    # The disk whose size is reported to the backend: the one holding Tart's VMs.
    tart_storage_folder: Path = Path.home() / ".tart"


@lru_cache
def get_settings() -> Settings:
    return Settings()
