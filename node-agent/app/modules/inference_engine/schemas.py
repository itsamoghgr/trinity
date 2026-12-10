"""What the node-agent tells the backend about exo, the engine that runs language models on this Mac.
Matches InferenceEngineReport in backend/app/modules/nodes/schemas.py."""

from enum import StrEnum

from pydantic import BaseModel


class InferenceEngineState(StrEnum):
    NOT_INSTALLED = "not_installed"  # setup-mac.sh has not installed exo on this Mac yet
    OFF = "off"  # language models are switched off for this Mac in the portal
    STARTING = "starting"
    RUNNING = "running"
    FAILED = "failed"  # switched on, but exo does not answer; problem says why


class InferenceEngineStatusResponse(BaseModel):
    """Sent in every heartbeat, and shown by GET /inference-engine/status."""

    state: InferenceEngineState
    # The installed exo version; None when it is not installed.
    version: str | None = None
    # Why exo is not usable, in plain words; None when it runs or is switched off.
    problem: str | None = None
    # exo's own id for this Mac, which its placements and state use. None while exo does not answer.
    exo_node_id: str | None = None


class InferenceEngineSettings(BaseModel):
    """What the backend gives this Mac's exo (GET /api/language-models/inference-engine-settings). Secrets."""

    cluster_key: str
    hugging_face_token: str
