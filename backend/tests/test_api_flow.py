"""API tests for the dual-space, human-approved demo workflow."""
from __future__ import annotations

DEV = {"X-User": "dev"}
DELIVERY = {"X-User": "delivery"}


def _features(client):
    response = client.get("/api/requirement-hub/features", headers=DEV)
    assert response.status_code == 200, response.text
    return response.json()


def _feature(client, code):
    for item in _features(client):
        if item["code"] == code:
            return item
    raise AssertionError(f"feature {code} not found")


def _create_brain(client, feature_id):
    response = client.post(
        f"/api/requirement-hub/features/{feature_id}/brain", headers=DEV
    )
    assert response.status_code == 200, response.text
    return response.json()


def _run(client, instance_id, stage, headers, body=None):
    response = client.post(
        f"/api/instances/{instance_id}/stages/{stage}/runs",
        headers=headers,
        json=body or {},
    )
    assert response.status_code == 200, response.text
    return response.json()


def _confirm(client, run_id, headers, body=None):
    response = client.post(
        f"/api/stage-runs/{run_id}/confirm", headers=headers, json=body or {}
    )
    assert response.status_code == 200, response.text
    return response.json()


def _artifact(run, kind):
    for artifact in run.get("artifacts") or []:
        if artifact["kind"] == kind:
            return artifact
    raise AssertionError(f"artifact {kind} not found in run {run.get('id')}")


def test_health_users_and_auth(client):
    health = client.get("/api/health").json()
    assert health["status"] == "ok"
    assert health["seeded"] is True
    assert health["default_runtime"] == "stub"

    users = client.get("/api/users").json()
    assert {user["name"] for user in users} == {"delivery", "dev"}
    assert client.get("/api/instances").status_code == 401


def test_runtime_profiles_and_similar_requirements(client):
    runtimes = client.get("/api/runtimes", headers=DEV).json()
    by_key = {item["key"]: item for item in runtimes}
    assert by_key["stub"]["available"] is True
    assert by_key["native"]["available"] is False
    assert by_key["deepseek-harness"]["available"] is False
    assert by_key["claude-agent"]["available"] is False

    models = client.get("/api/models", headers=DEV).json()
    assert all(item["available"] is False for item in models)

    feature = _feature(client, "RH-1001")
    similar_codes = {item["feature_code"] for item in feature["similar_requirements"]}
    assert "RH-0902" in similar_codes


def test_unknown_requirement_is_rejected_honestly_by_stub_runtime(client):
    created = client.post(
        "/api/requirement-hub/features",
        headers=DELIVERY,
        json={
            "title": "预约挂号支持复诊提醒",
            "description": "在预约成功后提醒患者复诊时间，并展示复诊入口。",
        },
    )
    assert created.status_code == 200, created.text
    feature = created.json()
    assert feature["code"] == "RH-1002"
    assert feature["instance"] is None

    assert (
        client.post(
            "/api/requirement-hub/features",
            headers=DEV,
            json={"title": "研发不能创建需求"},
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/requirement-hub/features/{feature['id']}/brain",
            headers=DELIVERY,
        ).status_code
        == 403
    )

    brain = _create_brain(client, feature["id"])
    instance_id = brain["id"]
    run1 = _run(client, instance_id, "REQUIREMENT_DESCRIPTION", DELIVERY)
    _confirm(client, run1["id"], DELIVERY)
    run2 = _run(client, instance_id, "REQUIREMENT_EXTRACTION", DELIVERY)
    assert run2["status"] == "FAILED"
    assert "offline stub" in (run2["error"] or "")


def test_reject_requires_reason_and_rerun_carries_feedback(client):
    feature = _feature(client, "RH-1001")
    instance = _create_brain(client, feature["id"])
    instance_id = instance["id"]
    run1 = _run(
        client,
        instance_id,
        "REQUIREMENT_DESCRIPTION",
        DELIVERY,
        {"content": "预约挂号展示优先标识。"},
    )
    empty_comment = client.post(
        f"/api/stage-runs/{run1['id']}/reject",
        headers=DELIVERY,
        json={"comment": "   "},
    )
    assert empty_comment.status_code == 400
    rejected_response = client.post(
        f"/api/stage-runs/{run1['id']}/reject",
        headers=DELIVERY,
        json={"comment": "请补充复诊提醒范围。"},
    )
    assert rejected_response.status_code == 200, rejected_response.text
    rejected = rejected_response.json()
    assert rejected["status"] == "REJECTED"
    assert rejected["approval"]["status"] == "REJECTED"
    assert rejected["approval"]["comment"] == "请补充复诊提醒范围。"
    assert rejected["approval"]["approver"]["name"] == "delivery"

    run2 = _run(
        client,
        instance_id,
        "REQUIREMENT_DESCRIPTION",
        DELIVERY,
        {"content": "预约挂号展示优先标识，并补充复诊提醒范围。"},
    )
    assert run2["run_no"] == 2
    assert run2["status"] == "AWAITING_CONFIRMATION"
    assert run2["feedback"] == "请补充复诊提醒范围。"
    confirmed = _confirm(client, run2["id"], DELIVERY)
    assert confirmed["run"]["status"] == "CONFIRMED"


def test_end_to_end_dual_space_human_approval(client):
    feature = _feature(client, "RH-1001")
    region_id = find_region_id(client)
    instance = _create_brain(client, feature["id"])
    instance_id = instance["id"]

    # Product tree and knowledge are R&D-only.
    assert (
        client.get(f"/api/regions/{region_id}/product-tree", headers=DELIVERY).status_code
        == 403
    )
    assert client.get("/api/knowledge/search", headers=DELIVERY).status_code == 403

    # Delivery cannot start a design stage; R&D cannot write the requirement.
    assert (
        client.post(
            f"/api/instances/{instance_id}/stages/SOLUTION_DESIGN/runs",
            headers=DELIVERY,
            json={},
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/instances/{instance_id}/stages/REQUIREMENT_DESCRIPTION/runs",
            headers=DEV,
            json={},
        ).status_code
        == 403
    )

    # Stage 1: requirement description, Delivery run + confirm.
    run1 = _run(
        client,
        instance_id,
        "REQUIREMENT_DESCRIPTION",
        DELIVERY,
        {"content": "预约挂号返回优先标识与优先原因；页面展示优先标识；通过扩展点 registration.priority_rule 由示范医院定制应用实现老年优先，平台工程不改动。"},
    )
    assert run1["status"] == "AWAITING_CONFIRMATION"
    assert run1["runtime_key"] == "stub"
    assert run1["triggered_by"]["name"] == "delivery"
    confirmed1 = _confirm(client, run1["id"], DELIVERY)
    assert confirmed1["run"]["status"] == "CONFIRMED"
    assert confirmed1["run"]["approval"]["status"] == "APPROVED"
    assert confirmed1["run"]["approval"]["approver"]["name"] == "delivery"

    # Stage 2: extraction by Delivery. The trace has different visibility.
    run2 = _run(client, instance_id, "REQUIREMENT_EXTRACTION", DELIVERY)
    assert run2["status"] == "AWAITING_CONFIRMATION"
    extraction = _artifact(run2, "REQUIREMENT_EXTRACTION")["data"]
    assert {
        item["project_name"] for item in extraction["affected_projects"]
    } == {"registration-service", "registration-web", "hospital-custom"}
    assert extraction["similar_requirements"]

    delivery_trace = client.get(
        f"/api/stage-runs/{run2['id']}", headers=DELIVERY
    ).json()
    assert delivery_trace["trace_redacted"] is True
    assert all(
        event["type"] not in {"SYSTEM_PROMPT", "USER_PROMPT", "REASONING"}
        for event in delivery_trace["trace_events"]
    )
    rd_trace = client.get(f"/api/stage-runs/{run2['id']}", headers=DEV).json()
    assert rd_trace["trace_redacted"] is False
    assert any(event["type"] == "SYSTEM_PROMPT" for event in rd_trace["trace_events"])
    assert any(event["type"] == "REASONING" for event in rd_trace["trace_events"])
    assert rd_trace["prompt_tokens"] > 0
    assert rd_trace["token_source"] == "estimated"

    _confirm(client, run2["id"], DELIVERY)

    # R&D now sees all stages; Delivery still only sees stages 1-2.
    delivery_view = client.get(f"/api/instances/{instance_id}", headers=DELIVERY).json()
    assert len(delivery_view["stages"]) == 2
    assert delivery_view["handed_to_rd"] is True
    dev_view = client.get(f"/api/instances/{instance_id}", headers=DEV).json()
    assert len(dev_view["stages"]) == 7

    # Stage 3: design, R&D only.
    run3 = _run(client, instance_id, "SOLUTION_DESIGN", DEV)
    assert run3["status"] == "AWAITING_CONFIRMATION"
    options = run3["approval"]["options"]
    assert len(options) >= 2
    recommended = next(item for item in options if item["recommended"])
    assert (
        client.get(f"/api/stage-runs/{run3['id']}", headers=DELIVERY).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/stage-runs/{run3['id']}/confirm",
            headers=DELIVERY,
            json={"selected_option": recommended["id"]},
        ).status_code
        == 403
    )
    design_confirm = _confirm(
        client, run3["id"], DEV, {"selected_option": recommended["id"]}
    )
    assert design_confirm["new_run"] is None

    # Stage 4: code development. Three repositories get branches and pushes.
    run4 = _run(client, instance_id, "CODE_DEVELOPMENT", DEV)
    assert run4["status"] == "AWAITING_CONFIRMATION", run4.get("error")
    code_data = _artifact(run4, "CODE_DEVELOPMENT")["data"]
    assert len(code_data["projects"]) == 3
    assert all(item["pushed"] is True for item in code_data["projects"])
    assert {
        item["project_name"] for item in code_data["projects"]
    } == {"registration-service", "registration-web", "hospital-custom"}
    assert all(
        item["tests"]["status"] == "PASSED" for item in code_data["projects"]
    )
    assert all(item["tests"]["mode"] == "local" for item in code_data["projects"])
    assert all(
        item["autofix"]["enabled"] is True
        and item["autofix"]["effective"] is False
        and "offline stub" in item["autofix"]["skipped_reason"]
        for item in code_data["projects"]
    )
    branches = client.get(
        f"/api/instances/{instance_id}/branches", headers=DEV
    ).json()
    assert {item["project_name"] for item in branches} == {
        "registration-service",
        "registration-web",
        "hospital-custom",
    }
    assert all(item["name"].endswith("feature1001") for item in branches)
    assert all(item["pushed_at"] for item in branches)
    code_symbols = client.get(
        "/api/code-index/symbols",
        params={"q": "elderly_priority_rule"},
        headers=DEV,
    )
    assert code_symbols.status_code == 200, code_symbols.text
    assert any(
        item["name"] == "elderly_priority_rule" for item in code_symbols.json()
    )
    _confirm(client, run4["id"], DEV)

    # Stage 5: review.
    run5 = _run(client, instance_id, "CODE_REVIEW", DEV)
    assert run5["status"] == "AWAITING_CONFIRMATION", run5.get("error")
    review_data = _artifact(run5, "CODE_REVIEW")["data"]
    assert review_data["overall"] == "PASS", review_data.get("findings")
    assert review_data["blocking_count"] == 0
    parallel = review_data["parallel_review"]
    assert parallel["engine"] == "langgraph"
    assert parallel["parallel"] is True
    assert [agent["id"] for agent in parallel["agents"]] == [
        "logic",
        "security",
        "style",
        "supervisor",
    ]
    assert all(agent["status"] == "PASS" for agent in parallel["agents"])
    assert "并行 Review 子图" in _artifact(run5, "CODE_REVIEW")["content_md"]
    review_trace = client.get(f"/api/stage-runs/{run5['id']}", headers=DEV).json()
    assert {
        event["payload"].get("agent")
        for event in review_trace["trace_events"]
        if event["payload"].get("agent")
    } >= {"logic", "security", "style", "supervisor"}
    _confirm(client, run5["id"], DEV)

    # Stage 6: test plan.
    run6 = _run(client, instance_id, "TEST_PLAN", DEV)
    assert run6["status"] == "AWAITING_CONFIRMATION", run6.get("error")
    assert "测试" in _artifact(run6, "TEST_PLAN")["content_md"]
    _confirm(client, run6["id"], DEV)

    # Stage 7: simulated deployment with real tests.
    run7 = _run(client, instance_id, "DEPLOYMENT_VERIFICATION", DEV)
    assert run7["status"] == "AWAITING_CONFIRMATION", run7.get("error")
    deploy_data = _artifact(run7, "DEPLOYMENT_VERIFICATION")["data"]
    assert deploy_data["simulated"] is True
    assert len(deploy_data["projects"]) == 3
    assert all(item["status"] == "SUCCEEDED" for item in deploy_data["projects"])
    deployments = client.get(
        f"/api/instances/{instance_id}/deployments", headers=DEV
    ).json()
    assert len(deployments) == 3
    _confirm(client, run7["id"], DEV)

    completed = client.get(f"/api/instances/{instance_id}", headers=DEV).json()
    assert completed["status"] == "COMPLETED"
    assert all(stage["state"] == "CONFIRMED" for stage in completed["stages"])

    # Delivery still sees only two stages.
    delivery_after = client.get(
        f"/api/instances/{instance_id}", headers=DELIVERY
    ).json()
    assert [stage["stage"] for stage in delivery_after["stages"]] == [
        "REQUIREMENT_DESCRIPTION",
        "REQUIREMENT_EXTRACTION",
    ]

    # Hub writeback: process, changes, runtime/tokens and required config.
    writeback = client.get(
        f"/api/requirement-hub/features/{feature['id']}/writeback", headers=DELIVERY
    )
    assert writeback.status_code == 200, writeback.text
    writeback = writeback.json()
    assert writeback["duration_ms"] > 0
    assert writeback["token_total"] > 0
    assert len(writeback["required_config"]) == 2
    assert "registration-service_feature1001" in writeback["changes_md"]
    assert "部署验证" in writeback["process_md"]

    # Rerun design -> downstream runs become stale.
    rerun_design = _run(client, instance_id, "SOLUTION_DESIGN", DEV)
    assert rerun_design["status"] == "AWAITING_CONFIRMATION"
    after_rerun = client.get(f"/api/instances/{instance_id}", headers=DEV).json()
    stage_states = {stage["stage"]: stage["state"] for stage in after_rerun["stages"]}
    assert stage_states["SOLUTION_DESIGN"] == "AWAITING_CONFIRMATION"
    assert stage_states["CODE_DEVELOPMENT"] == "STALE"
    assert stage_states["CODE_REVIEW"] == "STALE"
    assert stage_states["TEST_PLAN"] == "STALE"
    assert stage_states["DEPLOYMENT_VERIFICATION"] == "STALE"

    # Choosing a non-recommended option starts a redesign run.
    rerun_options = rerun_design["approval"]["options"]
    non_recommended = next(item for item in rerun_options if not item["recommended"])
    selected = _confirm(
        client,
        rerun_design["id"],
        DEV,
        {"selected_option": non_recommended["id"], "comment": "希望分阶段交付"},
    )
    assert selected["new_run"] is not None
    new_run = selected["new_run"]
    assert new_run["status"] == "AWAITING_CONFIRMATION"
    new_options = new_run["approval"]["options"]
    chosen = next(item for item in new_options if item["id"] == non_recommended["id"])
    assert chosen["recommended"] is True
    assert new_run["preferred_option_id"] == non_recommended["id"]

    # Delivery keeps a neutral instance status after handoff, while R&D still
    # sees that a stage is waiting for confirmation.
    rd_final = client.get(f"/api/instances/{instance_id}", headers=DEV).json()
    delivery_final = client.get(f"/api/instances/{instance_id}", headers=DELIVERY).json()
    assert rd_final["status"] == "WAITING_CONFIRMATION"
    assert delivery_final["status"] == "ACTIVE"
    assert delivery_final["handed_to_rd"] is True


def find_region_id(client):
    response = client.get("/api/regions", headers=DEV)
    assert response.status_code == 200, response.text
    return response.json()[0]["id"]
