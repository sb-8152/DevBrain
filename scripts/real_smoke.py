"""Manual end-to-end smoke test using a real provider or external runtime.

This script intentionally uses real API tokens / external runtime commands when
they are configured.  It writes to an isolated directory under ``data/``.

Run:
    python scripts/real_smoke.py
    python scripts/real_smoke.py --runtime deepseek-harness
    python scripts/real_smoke.py --runtime claude-agent

Requires at least one model provider configured in the local ``.env`` (or the
selected external runtime command plus its CLI/provider configuration).
"""
from __future__ import annotations

import argparse
import os
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

DATA_ROOT = ROOT / "data" / f"smoke-{uuid.uuid4().hex[:8]}"
os.environ["DEVBRAIN_DATA_DIR"] = str(DATA_ROOT)
os.environ["DEVBRAIN_DB_PATH"] = str(DATA_ROOT / "smoke.db")
os.environ["DEVBRAIN_AUTO_SEED"] = "1"
# Do not set DEVBRAIN_FORCE_STUB: this script is meant to exercise real providers.

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

DEV = {"X-User": "dev"}
DELIVERY = {"X-User": "delivery"}


def _check(response, label: str):
    if response.status_code != 200:
        print(f"[FAIL] {label}: HTTP {response.status_code}: {response.text[:1000]}")
        sys.exit(1)
    return response.json()


def _run(
    client: TestClient,
    instance_id: int,
    stage: str,
    headers: dict,
    *,
    runtime_key: str | None = None,
    model_key: str | None = None,
):
    print(f"-> {stage} ...", flush=True)
    body: dict[str, str] = {}
    if runtime_key:
        body["runtime_key"] = runtime_key
    if model_key:
        body["model_key"] = model_key
    run = _check(
        client.post(
            f"/api/instances/{instance_id}/stages/{stage}/runs",
            headers=headers,
            json=body,
        ),
        stage,
    )
    print(
        f"   status={run['status']} runtime={run['runtime_key']} model={run['model_key']} "
        f"tokens={run['total_tokens']} ({run['token_source']}) duration={run['duration_ms']}ms",
        flush=True,
    )
    if run["status"] != "AWAITING_CONFIRMATION":
        print(f"   error={run.get('error')}")
        for event in run.get("trace_events", [])[-8:]:
            if event["type"] in {"ERROR", "LLM_RESPONSE"}:
                print(f"   trace {event['type']}: {str(event['payload'])[:800]}")
        sys.exit(1)
    return run


def _confirm(client: TestClient, run_id: int, headers: dict, body: dict | None = None):
    result = _check(
        client.post(
            f"/api/stage-runs/{run_id}/confirm",
            headers=headers,
            json=body or {},
        ),
        f"confirm run {run_id}",
    )
    print(
        f"   confirmed run {run_id}; new_run={result['new_run']['id'] if result['new_run'] else None}",
        flush=True,
    )
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="Run a live seven-stage DevBrain smoke.")
    parser.add_argument(
        "--runtime",
        help="Stage runtime key: stub, native, deepseek-harness, or claude-agent",
    )
    parser.add_argument("--model", help="Model key for the native runtime")
    args = parser.parse_args()
    run_options = {"runtime_key": args.runtime, "model_key": args.model}
    print(f"data directory: {DATA_ROOT}")
    if args.runtime:
        print(f"stage runtime override: {args.runtime}")
    with TestClient(app) as client:
        health = client.get("/api/health").json()
        print(f"health: {health}")
        features = _check(
            client.get("/api/requirement-hub/features", headers=DEV), "features"
        )
        feature = next(item for item in features if item["code"] == "RH-1001")
        brain = _check(
            client.post(
                f"/api/requirement-hub/features/{feature['id']}/brain", headers=DEV
            ),
            "create brain",
        )
        instance_id = brain["id"]
        print(
            f"instance {instance_id}: runtime={brain['runtime_key']} model={brain['model_key']}"
        )

        run1 = _run(
            client, instance_id, "REQUIREMENT_DESCRIPTION", DELIVERY, **run_options
        )
        _confirm(client, run1["id"], DELIVERY)

        run2 = _run(
            client, instance_id, "REQUIREMENT_EXTRACTION", DELIVERY, **run_options
        )
        _confirm(client, run2["id"], DELIVERY)

        run3 = _run(client, instance_id, "SOLUTION_DESIGN", DEV, **run_options)
        options = run3["approval"]["options"]
        recommended = next((item["id"] for item in options if item["recommended"]), None)
        print(f"   design options={[item['id'] for item in options]}, recommended={recommended}")
        _confirm(client, run3["id"], DEV, {"selected_option": recommended})

        run4 = _run(client, instance_id, "CODE_DEVELOPMENT", DEV, **run_options)
        _confirm(client, run4["id"], DEV)

        run5 = _run(client, instance_id, "CODE_REVIEW", DEV, **run_options)
        review = next(
            artifact
            for artifact in run5["artifacts"]
            if artifact["kind"] == "CODE_REVIEW"
        )
        print(f"   review overall={review['data'].get('overall')}")
        _confirm(client, run5["id"], DEV)

        run6 = _run(client, instance_id, "TEST_PLAN", DEV, **run_options)
        _confirm(client, run6["id"], DEV)

        run7 = _run(
            client, instance_id, "DEPLOYMENT_VERIFICATION", DEV, **run_options
        )
        _confirm(client, run7["id"], DEV)

        final = _check(
            client.get(f"/api/instances/{instance_id}", headers=DEV), "instance detail"
        )
        print(f"final instance status={final['status']}")
        for stage in final["stages"]:
            latest = stage["latest_run"]
            if latest:
                print(
                    f"  {stage['stage']}: {latest['status']} tokens={latest['total_tokens']} "
                    f"duration={latest['duration_ms']}ms"
                )
        writeback = _check(
            client.get(
                f"/api/requirement-hub/features/{feature['id']}/writeback", headers=DELIVERY
            ),
            "writeback",
        )
        print(
            f"writeback tokens={writeback['token_total']} duration={writeback['duration_ms']}ms "
            f"required_config={writeback['required_config']}"
        )
        print(f"artifact directory kept for inspection: {DATA_ROOT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
