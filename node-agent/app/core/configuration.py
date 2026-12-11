"""Settings read from environment variables (or a .env file next to pyproject.toml).

    AGENT_TOKEN   the token the backend showed once when this Mac was registered
    NODE_ID       this Mac's id in the backend
    BACKEND_URL   where the backend is, for example http://192.168.1.20
"""

import tomllib
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


def read_agent_version() -> str:
    """The Trinity version this node-agent belongs to: the version in its pyproject.toml,
    which setup/release.sh sets when it makes a version. Sent to the backend with every heartbeat."""
    pyproject_file = Path(__file__).resolve().parents[2] / "pyproject.toml"
    with pyproject_file.open("rb") as file:
        return tomllib.load(file)["project"]["version"]


AGENT_VERSION = read_agent_version()


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    agent_token: str
    node_id: str
    backend_url: str

    heartbeat_interval_in_seconds: int = 30
    # The tart program. Only changed for testing.
    tart_command: str = "tart"
    # Where instances' VMs join the network. Empty: Tart's private network inside this Mac, reached
    # through the trinity-jump account. A network interface such as en0 (Ethernet): bridged, so each VM
    # joins the office network with its own address and is reached directly. Set by setup-mac.sh node.
    bridged_network_interface: str = ""
    # Extra arguments for `tart run`. Only for testing.
    tart_run_arguments: list[str] = []
    # Where each VM's console output is written, one file per VM.
    virtual_machine_log_folder: Path = Path.home() / ".trinity" / "logs"
    # The disk whose size is reported to the backend: the one holding Tart's VMs.
    tart_storage_folder: Path = Path.home() / ".tart"
    # exo, which runs language models. setup-mac.sh installs it there (one folder per version, its start
    # script and launchd file); the node-agent starts it when language models are switched on for this
    # Mac in the portal, and writes its settings (exo.env) and the Hugging Face token there.
    inference_engine_folder: Path = Path.home() / ".trinity" / "exo"
    # Where the models are, one folder each, as exo expects them. The node-agent downloads them (pinned to
    # the revision the library checked) or copies them from another Mac; exo never downloads by itself.
    language_models_folder: Path = Path.home() / ".trinity" / "models"
    # How often the node-agent asks the backend which models this Mac should have, and reports. While a model
    # is downloading or copying, it reports every 2 seconds instead.
    language_model_files_interval_in_seconds: int = 5
    # Hugging Face, where models are downloaded from. Only changed for testing.
    hugging_face_url: str = "https://huggingface.co"
    # exo's API on this Mac. It has no login: only the node-agent talks to it, on localhost.
    inference_engine_url: str = "http://127.0.0.1:52415"
    # People's own accounts on this Mac: the root-owned helper setup-mac.sh installs, which this user may run
    # with sudo (and nothing else). Only changed for testing.
    mac_accounts_command: list[str] = ["/usr/bin/sudo", "-n", "/usr/local/libexec/trinity-mac-accounts"]
    # How often the node-agent asks the backend which accounts this Mac should have, and reports.
    mac_accounts_interval_in_seconds: int = 30
    # The launchctl program. Only changed for testing.
    launchctl_command: str = "launchctl"
    # json: one JSON object per line, as the backend writes. console: readable coloured lines, for development.
    log_format: Literal["json", "console"] = "json"
    # The least important lines written: DEBUG, INFO, WARNING or ERROR.
    log_level: str = "INFO"


@lru_cache
def get_settings() -> Settings:
    return Settings()
