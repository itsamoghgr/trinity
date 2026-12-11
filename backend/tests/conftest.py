"""Shared setup for the backend tests.

The tests run against a real Postgres database, trinity_test, so they check the same SQL that production runs.
Each test runs inside one transaction that is rolled back at the end, so tests never see each other's data.

Outside services are replaced by fakes that remember what was asked of them:
    FakeAuthRepository        Supabase Auth (invite links, bans, 2FA factors)
    FakeNodeAgent             the node-agent on a Mac (creating, starting, stopping, deleting VMs)
    FakeHuggingFace           the Hugging Face API (model information and config.json files)
    queued_jobs               Celery jobs, recorded instead of sent to Redis

Running the tests, from the backend folder, with the development Postgres started:
    uv run pytest

The database address comes from TEST_DATABASE_URL, or else is built from deploy/.env
(TRINITY_BACKEND_DATABASE_PASSWORD) as postgresql://trinity_backend:...@localhost:5432/trinity_test.
Create the database once with:
    docker exec trinity-postgres-1 psql -U postgres -c "CREATE DATABASE trinity_test OWNER trinity_backend;"
"""

import asyncio
import base64
import json as json_module
import os
import struct
import subprocess
import sys
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs

import jwt
import pytest
from dotenv import dotenv_values

BACKEND_FOLDER = Path(__file__).resolve().parent.parent
DEPLOY_ENVIRONMENT_FILE = BACKEND_FOLDER.parent / "deploy" / ".env"
TEST_DATABASE_NAME = "trinity_test"
TEST_JWT_SECRET = "a-secret-used-only-by-the-backend-tests-0123456789"
TEST_SITE_URL = "http://trinity.test"
TEST_FIRST_ADMIN_SETUP_CODE = "setup-code-used-only-by-the-tests"
TEST_NODE_JOIN_CODE = "join-code-used-only-by-the-tests"


def find_test_database_url() -> str:
    test_database_url = os.environ.get("TEST_DATABASE_URL")
    if test_database_url is None:
        deploy_settings = dotenv_values(DEPLOY_ENVIRONMENT_FILE) if DEPLOY_ENVIRONMENT_FILE.exists() else {}
        password = deploy_settings.get("TRINITY_BACKEND_DATABASE_PASSWORD")
        if not password:
            raise RuntimeError(
                "Set TEST_DATABASE_URL, or fill in TRINITY_BACKEND_DATABASE_PASSWORD in deploy/.env."
            )
        test_database_url = f"postgresql://trinity_backend:{password}@localhost:5432/{TEST_DATABASE_NAME}"
    # The tests run migrations on this database: never let them touch a real one by mistake.
    if not test_database_url.rstrip("/").endswith("_test"):
        raise RuntimeError(f"The test database name must end with _test, got: {test_database_url}")
    return test_database_url


# The app reads its settings when it is first imported, so they are set before any app import below.
os.environ["DATABASE_URL"] = find_test_database_url()
os.environ["REDIS_URL"] = "redis://redis-is-not-used-by-the-tests:6379/0"
os.environ["SUPABASE_AUTH_URL"] = "http://supabase-auth-is-faked-in-the-tests"
os.environ["SUPABASE_JWT_SECRET"] = TEST_JWT_SECRET
os.environ["SUPABASE_SERVICE_ROLE_KEY"] = "service-role-key-is-not-used-by-the-tests"
os.environ["SITE_URL"] = TEST_SITE_URL
os.environ["FIRST_ADMIN_SETUP_CODE"] = TEST_FIRST_ADMIN_SETUP_CODE
os.environ["NODE_JOIN_CODE"] = TEST_NODE_JOIN_CODE

import httpx  # noqa: E402
from sqlalchemy import select  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine  # noqa: E402
from sqlalchemy.pool import NullPool  # noqa: E402

from app.core.configuration import get_settings  # noqa: E402
from app.core.database import get_database_session, get_session_factory  # noqa: E402
from app.core.errors import ExternalServiceError  # noqa: E402
from app.main import app  # noqa: E402
from app.modules.audit_logs.dependencies import get_audit_log_repository, get_audit_log_service  # noqa: E402
from app.modules.auth import service as auth_service_module  # noqa: E402
from app.modules.auth.dependencies import get_auth_repository, get_auth_service  # noqa: E402
from app.modules.auth.repository import AuthRepository  # noqa: E402
from app.modules.inference.dependencies import get_inference_repository, get_inference_service  # noqa: E402
from app.modules.inference.service import InferenceService  # noqa: E402
from app.modules.instances.dependencies import get_instance_repository, get_instance_service  # noqa: E402
from app.modules.instances.models import Instance, InstanceImage, InstanceSshKey  # noqa: E402
from app.modules.instances.service import InstanceService  # noqa: E402
from app.modules.language_models.dependencies import (  # noqa: E402
    get_language_model_repository,
    get_language_model_service,
)
from app.modules.language_models.repository import LanguageModelRepository  # noqa: E402
from app.modules.nodes.dependencies import get_node_repository, get_node_service  # noqa: E402
from app.modules.nodes.models import Node  # noqa: E402
from app.modules.nodes.repository import NodeRepository  # noqa: E402
from app.modules.nodes.schemas import InferenceEngineAnswer  # noqa: E402
from app.modules.nodes.service import NodeService  # noqa: E402
from app.modules.roles.dependencies import get_role_repository, get_role_service  # noqa: E402
from app.modules.roles.models import Role  # noqa: E402
from app.modules.ssh_keys.dependencies import get_ssh_key_repository, get_ssh_key_service  # noqa: E402
from app.modules.ssh_keys.models import SshKey  # noqa: E402
from app.modules.system_settings.dependencies import (  # noqa: E402
    get_system_settings_repository,
    get_system_settings_service,
)
from app.modules.users.dependencies import get_user_repository, get_user_service  # noqa: E402
from app.modules.users.models import User, UserStatus  # noqa: E402
from app.worker import celery_app  # noqa: E402

FAKE_VIRTUAL_MACHINE_IP_ADDRESS = "192.168.64.10"


# ── Fakes for outside services ───────────────────────────────────────────────


class FakeAuthRepository(AuthRepository):
    """Stands in for Supabase Auth. The same email always gets the same account id, as in Supabase Auth."""

    def __init__(self) -> None:
        self.user_ids_by_email: dict[str, uuid.UUID] = {}
        self.passwords_by_email: dict[str, str] = {}
        self.updates_by_user_id: dict[uuid.UUID, list[dict[str, Any]]] = {}
        self.deleted_user_ids: list[uuid.UUID] = []
        # People who finished setting up an authenticator app.
        self.user_ids_with_second_factor: set[uuid.UUID] = set()
        self.refuse_bans = False

    async def generate_link(self, link_type: str, email: str, redirect_to: str) -> dict[str, Any]:
        user_id = self.user_ids_by_email.setdefault(email, uuid.uuid4())
        return {"id": str(user_id), "action_link": f"{TEST_SITE_URL}/auth/v1/verify?type={link_type}&email={email}"}

    async def create_user(self, email: str, password: str) -> dict[str, Any]:
        user_id = self.user_ids_by_email.setdefault(email, uuid.uuid4())
        self.passwords_by_email[email] = password
        return {"id": str(user_id), "email": email}

    async def update_user(self, user_id: uuid.UUID, attributes: dict[str, Any]) -> dict[str, Any]:
        if self.refuse_bans and "ban_duration" in attributes:
            raise ExternalServiceError("Supabase Auth refused the request (500): fake failure")
        self.updates_by_user_id.setdefault(user_id, []).append(attributes)
        return {"id": str(user_id)}

    async def get_user(self, user_id: uuid.UUID) -> dict[str, Any]:
        factors = [{"status": "verified"}] if user_id in self.user_ids_with_second_factor else []
        return {"id": str(user_id), "factors": factors}

    async def delete_user(self, user_id: uuid.UUID) -> None:
        self.deleted_user_ids.append(user_id)


# In a fake answer's pieces: wait here for good, as a stuck exo does.
SILENCE = b"<silence>"


class FakeExo:
    """Stands in for exo's API, which every Mac's node-agent passes requests to. One cluster for all Macs.

    Placements: one per Mac (the whole model there) and one per pair of Macs (half each), each with
    weights_in_bytes as exo's figure for the weights.
    """

    def __init__(self) -> None:
        self.weights_in_bytes = 4 * 1024**3
        self.instances: dict[str, dict[str, Any]] = {}
        self.runners: dict[str, dict[str, Any]] = {}
        self.requests: list[tuple[str, str]] = []
        # How a new instance goes: "ready" at once, "loading" until make_ready, or "failing" at the first look.
        self.new_instances_become = "loading"
        # Chat requests as exo received them; the answer's status (exo's errors) and text.
        self.chat_requests: list[dict[str, Any]] = []
        self.chat_status_code = 200
        self.chat_answer = "Hello from exo"
        # Streamed before the answer, as models that think first (Qwen3) do; empty for one that does not.
        self.chat_reasoning = ""
        # How a streamed answer goes wrong: "silent" sends nothing and never ends (exo stuck on a task),
        # "empty" ends at once without a word (exo's runner crashed); None answers normally.
        self.chat_goes_wrong: str | None = None

    def handle(self, method: str, path: str, json: dict[str, Any] | None) -> dict[str, Any] | None:
        route, _, query_text = path.partition("?")
        self.requests.append((method, route))
        query = parse_qs(query_text)
        if method == "GET" and route == "instance/previews":
            return {"previews": self._previews(query["model_id"][0], query.get("node_ids", []))}
        if method == "POST" and route == "instance":
            body = next(iter(json["instance"].values()))
            self.instances[body["instanceId"]] = json["instance"]
            for runner_id in body["shardAssignments"]["nodeToRunner"].values():
                self.runners[runner_id] = {"RunnerLoading": {"layersLoaded": 3, "totalLayers": 36}}
            if self.new_instances_become == "ready":
                self.make_ready(body["instanceId"])
            elif self.new_instances_become == "failing":
                self.make_fail(body["instanceId"])
            return {"message": "Command received."}
        if method == "DELETE" and route.startswith("instance/"):
            return {} if self.drop(route.removeprefix("instance/")) else None
        if method == "GET" and route == "state":
            return {"instances": self.instances, "runners": self.runners}
        return None

    def chat(self, request: dict[str, Any]) -> tuple[int, str, list[bytes]]:
        """exo's /v1/chat/completions: (status, content type, the body in pieces)."""
        self.chat_requests.append(request)
        model = request.get("model")
        if self.chat_status_code != 200:
            return self.chat_status_code, "application/json", [b'{"detail": "Something broke in exo"}']
        loaded_models = {
            next(iter(instance.values()))["shardAssignments"]["modelId"] for instance in self.instances.values()
        }
        if model not in loaded_models:
            return 404, "application/json", [f'{{"detail": "No instance found for model {model}"}}'.encode()]
        usage = {"prompt_tokens": 12, "completion_tokens": 4, "total_tokens": 16}
        if request.get("stream") and self.chat_goes_wrong == "empty":
            return 200, "text/event-stream", []
        if request.get("stream") and self.chat_goes_wrong == "silent":
            return 200, "text/event-stream", [b": ping\n\n", SILENCE]
        if not request.get("stream"):
            answer = {
                "id": "chatcmpl-1",
                "object": "chat.completion",
                "model": model,
                "choices": [{"index": 0, "message": {"role": "assistant", "content": self.chat_answer}}],
                "usage": usage,
            }
            text = json_module.dumps(answer).encode()
            return 200, "application/json", [text[:10], text[10:]]
        events = [
            {"choices": [{"index": 0, "delta": {"content": None, "reasoning_content": word + " "}}]}
            for word in self.chat_reasoning.split()
        ]
        events += [{"choices": [{"index": 0, "delta": {"content": word + " "}}]} for word in self.chat_answer.split()]
        events.append({"choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}], "usage": usage})
        body = b"".join(b"data: " + json_module.dumps(event).encode() + b"\n\n" for event in events)
        body += b"data: [DONE]\n\n"
        # Cut in odd places, as a network would.
        return 200, "text/event-stream", [body[index : index + 37] for index in range(0, len(body), 37)]

    def _previews(self, model_id: str, exo_node_ids: list[str]) -> list[dict[str, Any]]:
        groups = [[node_id] for node_id in exo_node_ids] + [
            [first, second] for index, first in enumerate(exo_node_ids) for second in exo_node_ids[index + 1 :]
        ]
        previews: list[dict[str, Any]] = [{"model_id": model_id, "sharding": "Tensor", "instance_meta": "MlxJaccl",
                                           "instance": None, "memory_delta_by_node": None, "error": "No RDMA"}]
        for group in groups:
            instance_id = "instance-" + "-".join(group)
            previews.append(
                {
                    "model_id": model_id,
                    "sharding": "Pipeline",
                    "instance_meta": "MlxRing",
                    "instance": {
                        "MlxRingInstance": {
                            "instanceId": instance_id,
                            "shardAssignments": {
                                "modelId": model_id,
                                "nodeToRunner": {node_id: f"runner-{instance_id}-{node_id}" for node_id in group},
                            },
                        }
                    },
                    "memory_delta_by_node": {node_id: self.weights_in_bytes // len(group) for node_id in group},
                    "error": None,
                }
            )
        return previews

    def _runner_ids(self, instance_id: str) -> list[str]:
        body = next(iter(self.instances[instance_id].values()))
        return list(body["shardAssignments"]["nodeToRunner"].values())

    def make_ready(self, instance_id: str) -> None:
        for runner_id in self._runner_ids(instance_id):
            self.runners[runner_id] = {"RunnerReady": {}}

    def make_fail(self, instance_id: str) -> None:
        for runner_id in self._runner_ids(instance_id):
            self.runners[runner_id] = {"RunnerFailed": {"errorMessage": "Out of memory"}}

    def drop(self, instance_id: str) -> bool:
        """exo lets go of it, as when exo restarts. False when it was not there."""
        if instance_id not in self.instances:
            return False
        for runner_id in self._runner_ids(instance_id):
            self.runners.pop(runner_id, None)
        del self.instances[instance_id]
        return True


class FakeNodeAgent:
    """Stands in for the node-agents on every Mac: keeps the VMs in memory, keyed by Mac and VM name."""

    def __init__(self) -> None:
        self.virtual_machines: dict[tuple[str, str], dict[str, Any]] = {}
        self.requests: list[tuple[str, str, str]] = []
        self.refuse_creating = False
        # Answers to "how is the VM doing?" given, one per question, before the VM is ready.
        # For example {"state": "creating", "creation_step": "getting_image", "download_percent": 40}.
        self.reports_while_creating: list[dict[str, Any]] = []
        # (Mac name, VM name) → the SSH keys that may log in, as last sent by create or replace.
        self.authorized_keys: dict[tuple[str, str], list[str]] = {}
        # (Mac name, VM name) → the TCP ports open in the VM's firewall, as last sent.
        self.open_ports: dict[tuple[str, str], list[int]] = {}
        self.exo = FakeExo()

    def handle(self, node: Node, method: str, path: str, json: dict[str, Any] | None) -> dict[str, Any] | None:
        """Returns the response body, or None for "404 not found"."""
        self.requests.append((node.name, method, path))
        path_parts = path.strip("/").split("/")

        if method == "POST" and path_parts == ["inference-engine", "restart"]:
            return {}
        if path.startswith("/inference-engine/exo/"):
            return self.exo.handle(method, path.removeprefix("/inference-engine/exo/"), json)

        if method == "POST" and path_parts == ["vms"]:
            if self.refuse_creating:
                raise ExternalServiceError(f"The node-agent on {node.name} refused the request (500): disk full")
            details = {"name": json["name"], "state": "running", "ip_address": FAKE_VIRTUAL_MACHINE_IP_ADDRESS}
            self.virtual_machines[(node.name, json["name"])] = details
            self.authorized_keys[(node.name, json["name"])] = list(json["ssh_public_keys"])
            return {"name": json["name"], "state": "creating"}

        virtual_machine = self.virtual_machines.get((node.name, path_parts[1])) if len(path_parts) > 1 else None
        if virtual_machine is None:
            return None
        if method == "GET":
            if self.reports_while_creating:
                return {"name": virtual_machine["name"], **self.reports_while_creating.pop(0)}
            return virtual_machine
        if method == "DELETE":
            del self.virtual_machines[(node.name, path_parts[1])]
            return {}
        if method == "PUT" and path_parts[-1] == "ssh-keys":
            self.authorized_keys[(node.name, path_parts[1])] = list(json["ssh_public_keys"])
            return {}
        if method == "PUT" and path_parts[-1] == "open-ports":
            self.open_ports[(node.name, path_parts[1])] = list(json["ports"])
            return {}
        if path_parts[-1] == "start":
            virtual_machine.update(state="running", ip_address=FAKE_VIRTUAL_MACHINE_IP_ADDRESS)
        elif path_parts[-1] == "stop":
            virtual_machine.update(state="stopped", ip_address=None)
        return virtual_machine


class FakeNodeAgentRepository(NodeRepository):
    """The real nodes repository for the database; calls to a node-agent go to FakeNodeAgent instead of HTTP."""

    def __init__(self, database_session: AsyncSession, fake_node_agent: FakeNodeAgent) -> None:
        super().__init__(database_session)
        self.fake_node_agent = fake_node_agent

    async def stream_from_inference_engine(
        self, node: Node, path: str, json: dict[str, Any]
    ) -> InferenceEngineAnswer:
        status_code, content_type, pieces = self.fake_node_agent.exo.chat(json)

        async def body() -> AsyncIterator[bytes]:
            for piece in pieces:
                if piece == SILENCE:
                    await asyncio.sleep(3600)
                yield piece

        return InferenceEngineAnswer(status_code=status_code, content_type=content_type, body=body())

    async def _send_to_agent(
        self,
        node: Node,
        method: str,
        path: str,
        json: dict[str, Any] | None = None,
        missing_is_fine: bool = False,
    ) -> dict[str, Any]:
        response = self.fake_node_agent.handle(node, method, path, json)
        if response is None:
            if missing_is_fine:
                return {}
            raise ExternalServiceError(f"The node-agent on {node.name} refused the request (404): not found")
        return response


class FakeHuggingFace:
    """Stands in for the Hugging Face API. Models are added with add_model; others are "not found"."""

    def __init__(self) -> None:
        self.model_information_by_repository: dict[str, dict[str, Any]] = {}
        # (repository, revision, file name) → the file's JSON. A missing file answers as not found.
        self.json_files: dict[tuple[str, str, str], dict[str, Any]] = {}
        # (repository, revision, file name) → a text file, such as chat_template.jinja.
        self.text_files: dict[tuple[str, str, str], str] = {}
        # Repositories whose files are refused, like a gated model whose terms were not accepted.
        self.repositories_without_file_access: set[str] = set()
        # The token each request was sent with (None: without one), in order.
        self.tokens_sent: list[str | None] = []
        # What a search answers, whatever is searched for; the search texts asked for, in order.
        self.search_results: list[dict[str, Any]] = []
        self.searches: list[str] = []

    def add_model(
        self,
        repository: str = "mlx-community/Qwen3-4B-4bit",
        weights_size_in_bytes: int = 2 * 1024**3,
        configuration: dict[str, Any] | None = None,
        **information_changes: Any,
    ) -> dict[str, Any]:
        """A model like mlx-community/Qwen3-4B-4bit, which can be added; pass changes to make it otherwise."""
        revision = information_changes.pop("sha", "4dcb3d101c2a062e5c1d4bb173588c54ea6c4d25")
        information: dict[str, Any] = {
            "id": repository,
            "sha": revision,
            "disabled": False,
            "gated": False,
            "library_name": "mlx",
            "pipeline_tag": "text-generation",
            "tags": ["mlx", "safetensors", "qwen3", "text-generation", "license:apache-2.0", "4-bit"],
            "cardData": {"license": "apache-2.0"},
            "siblings": [
                {"rfilename": "config.json", "size": 937},
                {"rfilename": "model.safetensors", "size": weights_size_in_bytes},
                {"rfilename": "tokenizer.json", "size": 11_422_654},
            ],
        }
        information.update(information_changes)
        self.model_information_by_repository[repository.lower()] = information
        self.json_files[(repository, revision, "config.json")] = (
            configuration
            if configuration is not None
            else {
                "model_type": "qwen3",
                "quantization": {"group_size": 64, "bits": 4},
                "max_position_embeddings": 40960,
            }
        )
        return information


class FakeHuggingFaceRepository(LanguageModelRepository):
    """The real language models repository for the database; Hugging Face calls go to FakeHuggingFace."""

    def __init__(self, database_session: AsyncSession, fake_hugging_face: FakeHuggingFace) -> None:
        super().__init__(database_session)
        self.fake_hugging_face = fake_hugging_face

    async def fetch_hugging_face_model_information(
        self, hugging_face_repository: str, hugging_face_token: str | None
    ) -> dict[str, Any] | None:
        self.fake_hugging_face.tokens_sent.append(hugging_face_token)
        # Hugging Face finds a model whatever capitals are used.
        return self.fake_hugging_face.model_information_by_repository.get(hugging_face_repository.lower())

    async def search_hugging_face_models(
        self, search_text: str, result_limit: int, hugging_face_token: str | None
    ) -> list[dict[str, Any]]:
        self.fake_hugging_face.tokens_sent.append(hugging_face_token)
        self.fake_hugging_face.searches.append(search_text)
        return self.fake_hugging_face.search_results[:result_limit]

    async def fetch_hugging_face_text_file(
        self, hugging_face_repository: str, revision: str, file_name: str, hugging_face_token: str | None
    ) -> str | None:
        self.fake_hugging_face.tokens_sent.append(hugging_face_token)
        return self.fake_hugging_face.text_files.get((hugging_face_repository, revision, file_name))

    async def fetch_hugging_face_json_file(
        self, hugging_face_repository: str, revision: str, file_name: str, hugging_face_token: str | None
    ) -> dict[str, Any] | None:
        self.fake_hugging_face.tokens_sent.append(hugging_face_token)
        if hugging_face_repository in self.fake_hugging_face.repositories_without_file_access:
            return None
        return self.fake_hugging_face.json_files.get((hugging_face_repository, revision, file_name))


# ── Database ─────────────────────────────────────────────────────────────────


@pytest.fixture(scope="session", autouse=True)
def migrated_test_database() -> None:
    """Brings trinity_test up to the newest migration once per test run, with the real migrations."""
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=BACKEND_FOLDER,
        env=os.environ,
        check=True,
        capture_output=True,
    )


def sessions_sharing(database_session: AsyncSession) -> Callable[[], Any]:
    """Stands in for get_session_factory: the "separate" sessions are the test's own session, so what they
    save is rolled back with the rest. Closing them does not close the test's session."""

    @asynccontextmanager
    async def open_session() -> AsyncIterator[AsyncSession]:
        yield database_session

    return open_session


@pytest.fixture
async def database_session() -> AsyncIterator[AsyncSession]:
    """One session per test, inside a transaction that is rolled back afterwards.

    Commits made by the app only end a savepoint inside that transaction, so nothing is kept.
    """
    test_engine = create_async_engine(get_settings().async_database_url, poolclass=NullPool)
    async with test_engine.connect() as connection:
        outer_transaction = await connection.begin()
        session = AsyncSession(bind=connection, join_transaction_mode="create_savepoint", expire_on_commit=False)
        try:
            yield session
        finally:
            await session.close()
            await outer_transaction.rollback()
    await test_engine.dispose()


# ── Fakes as fixtures ────────────────────────────────────────────────────────


@pytest.fixture
def fake_auth_repository() -> FakeAuthRepository:
    return FakeAuthRepository()


@pytest.fixture
def fake_node_agent() -> FakeNodeAgent:
    return FakeNodeAgent()


@pytest.fixture
def fake_hugging_face() -> FakeHuggingFace:
    return FakeHuggingFace()


@pytest.fixture
def queued_jobs(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, str]]:
    """Jobs the app sent to Celery, as (job name, instance id), instead of sending them to Redis."""
    sent_jobs: list[tuple[str, str]] = []

    def record_job(job_name: str, args: list[str], **options: Any) -> None:
        sent_jobs.append((job_name, args[0]))

    monkeypatch.setattr(celery_app, "send_task", record_job)
    return sent_jobs


@pytest.fixture(autouse=True)
def forget_remembered_second_factor_setup() -> None:
    """AuthService remembers for a minute who has 2FA set up; each test starts without that memory."""
    auth_service_module._second_factor_setup_by_user_id.clear()


# ── The app, as the portal sees it ───────────────────────────────────────────


@pytest.fixture
async def client(
    database_session: AsyncSession,
    fake_auth_repository: FakeAuthRepository,
    fake_node_agent: FakeNodeAgent,
    fake_hugging_face: FakeHuggingFace,
    queued_jobs: list[tuple[str, str]],
) -> AsyncIterator[httpx.AsyncClient]:
    async def use_test_database_session() -> AsyncIterator[AsyncSession]:
        try:
            yield database_session
            await database_session.commit()
        except BaseException:
            await database_session.rollback()
            raise

    app.dependency_overrides[get_database_session] = use_test_database_session
    app.dependency_overrides[get_session_factory] = lambda: sessions_sharing(database_session)
    app.dependency_overrides[get_auth_repository] = lambda: fake_auth_repository
    app.dependency_overrides[get_node_repository] = lambda: FakeNodeAgentRepository(database_session, fake_node_agent)
    app.dependency_overrides[get_language_model_repository] = lambda: FakeHuggingFaceRepository(
        database_session, fake_hugging_face
    )
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=TEST_SITE_URL) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()


def authorization_headers(user: User, assurance_level: str = "aal1") -> dict[str, str]:
    """The login token Supabase Auth would give this person: aal1 after a password, aal2 after a 2FA code too."""
    access_token = jwt.encode(
        {
            "sub": str(user.id),
            "email": user.email,
            "aud": "authenticated",
            "exp": datetime.now(UTC) + timedelta(hours=1),
            "session_id": str(uuid.uuid4()),
            "aal": assurance_level,
        },
        TEST_JWT_SECRET,
        algorithm="HS256",
    )
    return {"Authorization": f"Bearer {access_token}"}


# ── Test data ────────────────────────────────────────────────────────────────
# Test data is committed, as if an earlier request had saved it. Inside a test that only ends a savepoint,
# so a failing request rolls back its own changes but not the data the test set up.


@pytest.fixture
def get_role(database_session: AsyncSession) -> Callable[[str], Awaitable[Role]]:
    async def find_role(role_name: str) -> Role:
        return await database_session.scalar(select(Role).where(Role.name == role_name))

    return find_role


@pytest.fixture
def make_user(
    database_session: AsyncSession, get_role: Callable[[str], Awaitable[Role]]
) -> Callable[..., Awaitable[User]]:
    """Saves a person with the given role and status, as if they had accepted their invite."""

    async def create_user(
        role_name: str = "employee", status: UserStatus = UserStatus.ACTIVE, email: str | None = None
    ) -> User:
        role = await get_role(role_name)
        user_id = uuid.uuid4()
        user = User(
            id=user_id,
            email=email or f"{role_name}-{user_id.hex[:8]}@trinity.test",
            full_name=f"Test {role_name.title()}",
            role_id=role.id,
            status=status.value,
            disabled_at=datetime.now(UTC) if status == UserStatus.DISABLED else None,
        )
        database_session.add(user)
        await database_session.commit()
        return user

    return create_user


@pytest.fixture
async def admin(make_user: Callable[..., Awaitable[User]]) -> User:
    return await make_user("admin")


@pytest.fixture
async def employee(make_user: Callable[..., Awaitable[User]]) -> User:
    return await make_user("employee")


def make_ed25519_public_key(comment: str = "someone@laptop") -> str:
    """A well-formed ssh-ed25519 public key line with random key bytes."""

    def length_prefixed(field: bytes) -> bytes:
        return struct.pack(">I", len(field)) + field

    key_bytes = length_prefixed(b"ssh-ed25519") + length_prefixed(os.urandom(32))
    return f"ssh-ed25519 {base64.b64encode(key_bytes).decode()} {comment}"


@pytest.fixture
def add_ssh_key(database_session: AsyncSession) -> Callable[[User], Awaitable[None]]:
    async def save_key(user: User) -> None:
        public_key = make_ed25519_public_key()
        database_session.add(
            SshKey(
                user_id=user.id,
                name="laptop",
                public_key=public_key,
                fingerprint=f"SHA256:{uuid.uuid4().hex}",
                key_type="ssh-ed25519",
            )
        )
        await database_session.commit()

    return save_key


@pytest.fixture
def make_node(database_session: AsyncSession) -> Callable[..., Awaitable[Node]]:
    """Saves a Mac that just sent a heartbeat: 24 cores, 128 GB memory, 1000 GB disk, minus the default reserve."""

    async def create_node(
        name: str = "mac-studio-1",
        total_memory_in_gigabytes: int = 128,
        last_heartbeat_at: datetime | None = None,
        status: str = "online",
        **changes: Any,
    ) -> Node:
        """changes: other columns, for example runs_language_models=True."""
        node = Node(
            name=name,
            agent_url=f"http://{name}.test:7070",
            agent_token=f"agent-token-of-{name}",
            public_address=f"{name}.test",
            status=status,
            total_cpu_cores=24,
            total_memory_in_gigabytes=total_memory_in_gigabytes,
            total_disk_in_gigabytes=1000,
            reserved_cpu_cores=2,
            reserved_memory_in_gigabytes=8,
            reserved_disk_in_gigabytes=50,
            last_heartbeat_at=last_heartbeat_at or datetime.now(UTC),
            **changes,
        )
        database_session.add(node)
        await database_session.commit()
        return node

    return create_node


@pytest.fixture
async def ubuntu_image(database_session: AsyncSession) -> InstanceImage:
    """The base image the migrations add."""
    return await database_session.scalar(select(InstanceImage).where(InstanceImage.name == "Ubuntu 24.04"))


@pytest.fixture
def make_instance(
    database_session: AsyncSession, ubuntu_image: InstanceImage
) -> Callable[..., Awaitable[Instance]]:
    """Saves an instance in any status, without going through the portal. Add the owner's SSH keys first."""

    async def create_instance(
        owner: User,
        node: Node,
        status: str = "running",
        expires_at: datetime | None = None,
        name: str | None = None,
    ) -> Instance:
        instance_id = uuid.uuid7()
        instance = Instance(
            id=instance_id,
            name=name or f"instance-{instance_id.hex[-6:]}",
            owner_user_id=owner.id,
            node_id=node.id,
            image_id=ubuntu_image.id,
            cpu_cores=2,
            memory_in_gigabytes=4,
            disk_in_gigabytes=50,
            status=status,
            tart_vm_name=f"trinity-{instance_id}",
            ip_address=FAKE_VIRTUAL_MACHINE_IP_ADDRESS if status == "running" else None,
            expires_at=expires_at,
        )
        database_session.add(instance)
        # All of the owner's keys may log in, as when created in the portal without choosing.
        for ssh_key_id in await database_session.scalars(select(SshKey.id).where(SshKey.user_id == owner.id)):
            database_session.add(InstanceSshKey(instance_id=instance_id, ssh_key_id=ssh_key_id))
        await database_session.commit()
        return instance

    return create_instance


@pytest.fixture
def background_instance_service(
    database_session: AsyncSession, fake_auth_repository: FakeAuthRepository, fake_node_agent: FakeNodeAgent
) -> InstanceService:
    """The instance service as app/worker.py builds it for background jobs, with the fakes plugged in."""
    settings = get_settings()
    audit_log_service = get_audit_log_service(get_audit_log_repository(database_session))
    role_service = get_role_service(get_role_repository(database_session), audit_log_service)
    auth_service = get_auth_service(fake_auth_repository, settings)
    user_service = get_user_service(
        get_user_repository(database_session), role_service, auth_service, audit_log_service
    )
    return get_instance_service(
        get_instance_repository(database_session),
        get_node_service(FakeNodeAgentRepository(database_session, fake_node_agent), audit_log_service),
        get_ssh_key_service(get_ssh_key_repository(database_session)),
        user_service,
        role_service,
        audit_log_service,
    )


@pytest.fixture
def background_node_service(database_session: AsyncSession, fake_node_agent: FakeNodeAgent) -> NodeService:
    audit_log_service = get_audit_log_service(get_audit_log_repository(database_session))
    return get_node_service(FakeNodeAgentRepository(database_session, fake_node_agent), audit_log_service)


@pytest.fixture
def background_inference_service(
    database_session: AsyncSession, fake_auth_repository: FakeAuthRepository, fake_node_agent: FakeNodeAgent
) -> InferenceService:
    """The inference service as app/worker.py builds it for the scheduled checks, with the fakes plugged in."""
    settings = get_settings()
    audit_log_service = get_audit_log_service(get_audit_log_repository(database_session))
    role_service = get_role_service(get_role_repository(database_session), audit_log_service)
    auth_service = get_auth_service(fake_auth_repository, settings)
    user_service = get_user_service(
        get_user_repository(database_session), role_service, auth_service, audit_log_service
    )
    node_service = get_node_service(FakeNodeAgentRepository(database_session, fake_node_agent), audit_log_service)
    system_settings_service = get_system_settings_service(
        get_system_settings_repository(database_session), audit_log_service
    )
    language_model_service = get_language_model_service(
        get_language_model_repository(database_session),
        node_service,
        user_service,
        system_settings_service,
        audit_log_service,
    )
    return get_inference_service(
        get_inference_repository(database_session, sessions_sharing(database_session)),
        language_model_service,
        node_service,
        system_settings_service,
        user_service,
        audit_log_service,
    )
