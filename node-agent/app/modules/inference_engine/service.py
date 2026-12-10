"""Business rules for exo, the engine that runs language models on this Mac.

The backend reaches exo only through here, with this Mac's agent token: exo's own API has no login.
"""

from app.core.errors import InferenceEngineError
from app.modules.inference_engine.repository import ForwardedResponse, InferenceEngineRepository
from app.modules.inference_engine.schemas import InferenceEngineStatusResponse

NOT_CHOSEN_MESSAGE = "This Mac does not run language models: setup-mac.sh node was told not to install exo here."


class InferenceEngineService:
    def __init__(self, inference_engine_repository: InferenceEngineRepository, runs_language_models: bool) -> None:
        self.inference_engine_repository = inference_engine_repository
        self.runs_language_models = runs_language_models

    async def get_status(self) -> InferenceEngineStatusResponse:
        if not self.runs_language_models:
            return InferenceEngineStatusResponse(
                runs_language_models=False, is_running=False, problem=NOT_CHOSEN_MESSAGE
            )
        exo_node_id = await self.inference_engine_repository.get_exo_node_id()
        if exo_node_id is None:
            return InferenceEngineStatusResponse(
                runs_language_models=True,
                is_running=False,
                problem="exo does not answer. See ~/.trinity/logs/exo.log on this Mac.",
            )
        return InferenceEngineStatusResponse(runs_language_models=True, is_running=True, exo_node_id=exo_node_id)

    async def forward_to_exo(
        self, method: str, path: str, query: str, headers: dict[str, str], body: bytes
    ) -> ForwardedResponse:
        if not self.runs_language_models:
            raise InferenceEngineError(NOT_CHOSEN_MESSAGE)
        return await self.inference_engine_repository.forward(method, path, query, headers, body)
