"""What the node-agent tells the backend about exo, the engine that runs language models on this Mac."""

from pydantic import BaseModel


class InferenceEngineStatusResponse(BaseModel):
    # Whoever ran setup-mac.sh node on this Mac chose whether it runs language models.
    runs_language_models: bool
    # exo answers on its port on this Mac.
    is_running: bool
    # exo's own id for this Mac, which its placements and state use. None while exo does not answer.
    exo_node_id: str | None = None
    # Why exo is not usable, in plain words; None when it runs.
    problem: str | None = None
