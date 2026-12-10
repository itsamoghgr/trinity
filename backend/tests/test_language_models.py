"""Models › Add model: checking a Hugging Face model before it joins the library, and who may do what."""

from tests.conftest import authorization_headers

LANGUAGE_MODELS_URL = "/api/language-models"
CHECK_URL = f"{LANGUAGE_MODELS_URL}/check"
REPOSITORY = "mlx-community/Qwen3-4B-4bit"
GIGABYTE = 1024**3


async def make_user_with_permissions(client, admin, make_user, role_name: str, permission_keys: list[str]):
    await client.post(
        "/api/roles",
        json={"name": role_name, "permission_keys": permission_keys},
        headers=authorization_headers(admin),
    )
    return await make_user(role_name=role_name, email=f"{role_name.replace(' ', '-')}@trinity.test")


async def check(client, user, repository: str = REPOSITORY) -> dict:
    response = await client.post(
        CHECK_URL, json={"hugging_face_repository": repository}, headers=authorization_headers(user)
    )
    assert response.status_code == 200, response.text
    return response.json()


# ── Checking ─────────────────────────────────────────────────────────────────


async def test_a_good_mlx_model_can_be_added_and_is_described(client, admin, fake_hugging_face):
    fake_hugging_face.add_model(weights_size_in_bytes=2 * GIGABYTE)

    result = await check(client, admin)

    assert result["can_be_added"] is True
    assert result["problems"] == []
    assert result["revision"] == "4dcb3d101c2a062e5c1d4bb173588c54ea6c4d25"
    assert result["architecture"] == "qwen3"
    assert result["quantization_bits"] == 4
    assert result["context_length"] == 40960
    assert result["license"] == "apache-2.0"
    assert result["is_gated"] is False
    # 2 GB of weights, plus 10%, plus 2 GB for conversations: 4.2, rounded up.
    assert result["estimated_memory_in_gigabytes"] == 5


async def test_a_pasted_address_or_other_capitals_find_the_same_model(client, admin, fake_hugging_face):
    fake_hugging_face.add_model()

    for pasted in [f"https://huggingface.co/{REPOSITORY}/tree/main", "MLX-Community/qwen3-4b-4bit"]:
        result = await check(client, admin, pasted)

        assert result["hugging_face_repository"] == REPOSITORY, pasted
        assert result["can_be_added"] is True, pasted


async def test_something_that_is_not_a_model_name_is_refused(client, admin):
    result = await check(client, admin, "just some words")

    assert result["can_be_added"] is False
    assert "not a Hugging Face model name" in result["problems"][0]


async def test_a_model_that_does_not_exist_is_refused(client, admin):
    result = await check(client, admin, "someone/does-not-exist")

    assert result["can_be_added"] is False
    assert "was not found on Hugging Face" in result["problems"][0]


async def test_a_disabled_model_is_refused(client, admin, fake_hugging_face):
    fake_hugging_face.add_model(disabled=True)

    result = await check(client, admin)

    assert "disabled" in result["problems"][0]


async def test_a_model_that_is_not_mlx_is_refused(client, admin, fake_hugging_face):
    fake_hugging_face.add_model(library_name="transformers", tags=["safetensors", "text-generation"])

    result = await check(client, admin)

    assert result["can_be_added"] is False
    assert "not in MLX format" in result["problems"][0]


async def test_a_gguf_model_is_told_apart(client, admin, fake_hugging_face):
    fake_hugging_face.add_model(library_name="gguf", tags=["gguf", "text-generation"])

    result = await check(client, admin)

    assert "GGUF" in result["problems"][0]


async def test_a_model_with_pickle_files_is_refused(client, admin, fake_hugging_face):
    information = fake_hugging_face.add_model()
    information["siblings"].append({"rfilename": "pytorch_model.bin", "size": 1000})

    result = await check(client, admin)

    assert result["can_be_added"] is False
    assert any("pickle" in problem for problem in result["problems"])


async def test_a_model_without_safetensors_weights_is_refused(client, admin, fake_hugging_face):
    information = fake_hugging_face.add_model()
    information["siblings"] = [{"rfilename": "config.json", "size": 937}]

    result = await check(client, admin)

    assert any("no .safetensors weights" in problem for problem in result["problems"])


async def test_a_model_with_its_own_code_is_refused(client, admin, fake_hugging_face):
    information = fake_hugging_face.add_model(
        configuration={"model_type": "custom", "auto_map": {"AutoModelForCausalLM": "modeling_custom.Model"}}
    )
    information["siblings"].append({"rfilename": "modeling_custom.py", "size": 5000})

    result = await check(client, admin)

    assert result["can_be_added"] is False
    assert sum("own Python code" in problem for problem in result["problems"]) == 2


async def test_a_model_that_does_not_answer_in_text_is_refused(client, admin, fake_hugging_face):
    fake_hugging_face.add_model(pipeline_tag="text-to-image")

    result = await check(client, admin)

    assert "text-to-image" in result["problems"][0]


async def test_a_gated_model_without_access_says_what_to_do(client, admin, fake_hugging_face):
    fake_hugging_face.add_model(gated="manual")
    fake_hugging_face.repositories_without_file_access.add(REPOSITORY)

    result = await check(client, admin)

    assert result["can_be_added"] is False
    assert result["is_gated"] is True
    assert "HUGGING_FACE_TOKEN" in result["problems"][0]


async def test_a_gated_model_with_access_can_be_added(client, admin, fake_hugging_face):
    fake_hugging_face.add_model(gated="auto")

    result = await check(client, admin)

    assert result["can_be_added"] is True
    assert result["is_gated"] is True


async def test_a_model_bigger_than_all_macs_together_is_refused(client, admin, fake_hugging_face, make_node):
    # 128 GB minus the 8 GB kept for macOS: 120 GB for instances and models.
    await make_node(name="mac-studio-1", total_memory_in_gigabytes=128)
    fake_hugging_face.add_model(weights_size_in_bytes=200 * GIGABYTE)

    result = await check(client, admin)

    assert result["can_be_added"] is False
    assert "all the Macs together have 120 GB" in result["problems"][0]


async def test_a_model_that_needs_two_macs_can_be_added(client, admin, fake_hugging_face, make_node):
    await make_node(name="mac-studio-1", total_memory_in_gigabytes=128)
    await make_node(name="mac-studio-2", total_memory_in_gigabytes=128)
    fake_hugging_face.add_model(weights_size_in_bytes=150 * GIGABYTE)

    result = await check(client, admin)

    assert result["can_be_added"] is True
    assert result["fits_on_one_mac"] is False


async def test_whether_it_fits_is_unknown_before_any_mac_is_registered(client, admin, fake_hugging_face):
    fake_hugging_face.add_model()

    result = await check(client, admin)

    assert result["fits_on_one_mac"] is None


# ── Adding and listing ───────────────────────────────────────────────────────


async def test_adding_a_model_puts_it_in_the_library_pinned_to_its_revision(client, admin, fake_hugging_face):
    fake_hugging_face.add_model()

    response = await client.post(
        LANGUAGE_MODELS_URL,
        json={"hugging_face_repository": "MLX-Community/qwen3-4b-4bit"},
        headers=authorization_headers(admin),
    )

    assert response.status_code == 201
    added_model = response.json()
    assert added_model["hugging_face_repository"] == REPOSITORY
    assert added_model["revision"] == "4dcb3d101c2a062e5c1d4bb173588c54ea6c4d25"
    assert added_model["added_by_full_name"] == admin.full_name
    library = (await client.get(LANGUAGE_MODELS_URL, headers=authorization_headers(admin))).json()
    assert [language_model["hugging_face_repository"] for language_model in library] == [REPOSITORY]


async def test_a_model_is_in_the_library_only_once(client, admin, fake_hugging_face):
    fake_hugging_face.add_model()
    admin_headers = authorization_headers(admin)
    await client.post(LANGUAGE_MODELS_URL, json={"hugging_face_repository": REPOSITORY}, headers=admin_headers)

    second_check = await check(client, admin)
    second_add = await client.post(
        LANGUAGE_MODELS_URL, json={"hugging_face_repository": REPOSITORY}, headers=admin_headers
    )

    assert "already in the library" in second_check["problems"][0]
    assert second_add.status_code == 400


async def test_a_model_with_problems_is_not_added(client, admin, fake_hugging_face):
    fake_hugging_face.add_model(library_name="transformers", tags=[])

    response = await client.post(
        LANGUAGE_MODELS_URL, json={"hugging_face_repository": REPOSITORY}, headers=authorization_headers(admin)
    )

    assert response.status_code == 400
    assert "not in MLX format" in response.json()["detail"]


async def test_adding_is_in_the_audit_log(client, admin, fake_hugging_face):
    fake_hugging_face.add_model()
    admin_headers = authorization_headers(admin)
    await client.post(LANGUAGE_MODELS_URL, json={"hugging_face_repository": REPOSITORY}, headers=admin_headers)

    response = await client.get("/api/audit-logs?target_type=language_model", headers=admin_headers)

    entries = response.json()["entries"]
    assert [entry["action"] for entry in entries] == ["language_model.added"]
    assert entries[0]["target_name"] == REPOSITORY
    assert entries[0]["details"]["revision"] == "4dcb3d101c2a062e5c1d4bb173588c54ea6c4d25"


async def test_employees_see_the_library_but_cannot_check_or_add(client, employee, fake_hugging_face):
    fake_hugging_face.add_model()
    employee_headers = authorization_headers(employee)

    library = await client.get(LANGUAGE_MODELS_URL, headers=employee_headers)
    check_response = await client.post(
        CHECK_URL, json={"hugging_face_repository": REPOSITORY}, headers=employee_headers
    )
    add_response = await client.post(
        LANGUAGE_MODELS_URL, json={"hugging_face_repository": REPOSITORY}, headers=employee_headers
    )

    assert library.status_code == 200
    assert check_response.status_code == 403
    assert add_response.status_code == 403


async def test_a_role_without_language_model_permissions_cannot_see_the_library(client, admin, make_user):
    outsider = await make_user_with_permissions(client, admin, make_user, "contractor", ["instances.create"])

    response = await client.get(LANGUAGE_MODELS_URL, headers=authorization_headers(outsider))

    assert response.status_code == 403


# ── Removing ─────────────────────────────────────────────────────────────────


async def add_model_as(client, user) -> str:
    response = await client.post(
        LANGUAGE_MODELS_URL, json={"hugging_face_repository": REPOSITORY}, headers=authorization_headers(user)
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def test_whoever_added_a_model_can_remove_it(client, admin, make_user, fake_hugging_face):
    fake_hugging_face.add_model()
    model_adder = await make_user_with_permissions(
        client, admin, make_user, "model adder", ["language_models.use", "language_models.add"]
    )
    model_id = await add_model_as(client, model_adder)
    model_adder_headers = authorization_headers(model_adder)

    library = (await client.get(LANGUAGE_MODELS_URL, headers=model_adder_headers)).json()
    response = await client.delete(f"{LANGUAGE_MODELS_URL}/{model_id}", headers=model_adder_headers)

    assert library[0]["can_be_removed_by_me"] is True
    assert response.status_code == 204
    assert (await client.get(LANGUAGE_MODELS_URL, headers=model_adder_headers)).json() == []


async def test_someone_else_who_can_add_models_cannot_remove_it(client, admin, make_user, fake_hugging_face):
    fake_hugging_face.add_model()
    model_id = await add_model_as(client, admin)
    other_adder = await make_user_with_permissions(
        client, admin, make_user, "model adder", ["language_models.use", "language_models.add"]
    )
    other_adder_headers = authorization_headers(other_adder)

    library = (await client.get(LANGUAGE_MODELS_URL, headers=other_adder_headers)).json()
    response = await client.delete(f"{LANGUAGE_MODELS_URL}/{model_id}", headers=other_adder_headers)

    assert library[0]["can_be_removed_by_me"] is False
    assert response.status_code == 403


async def test_someone_with_manage_can_remove_any_model_and_it_is_audited(client, admin, make_user, fake_hugging_face):
    fake_hugging_face.add_model()
    model_adder = await make_user_with_permissions(
        client, admin, make_user, "model adder", ["language_models.use", "language_models.add"]
    )
    model_id = await add_model_as(client, model_adder)
    admin_headers = authorization_headers(admin)

    response = await client.delete(f"{LANGUAGE_MODELS_URL}/{model_id}", headers=admin_headers)

    assert response.status_code == 204
    audit_entries = (await client.get("/api/audit-logs?target_type=language_model", headers=admin_headers)).json()
    assert [entry["action"] for entry in audit_entries["entries"]] == ["language_model.removed", "language_model.added"]


async def test_removing_a_model_that_does_not_exist_is_not_found(client, admin):
    response = await client.delete(
        f"{LANGUAGE_MODELS_URL}/0193a5b8-0000-7000-8000-000000000000", headers=authorization_headers(admin)
    )

    assert response.status_code == 404
