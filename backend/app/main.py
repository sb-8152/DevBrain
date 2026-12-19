"""FastAPI application for DevBrain."""
from __future__ import annotations

import re
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy.orm import Session

from . import (
    code_index,
    config,
    knowledge,
    llm,
    permissions,
    retrieval,
    runtimes,
    sandbox,
    serializers,
)
from . import tree as tree_module
from .db import SessionLocal, get_db, init_db
from .engine import (
    StageError,
    confirm_run,
    create_stage_run,
    global_default_runtime_model,
    reject_run,
    set_global_runtime_model,
    update_instance_runtime_model,
    update_requirement_description,
)
from .enums import FeatureStatus, InstanceStatus, Stage
from .models import (
    AgentInstance,
    Branch,
    Deployment,
    KnowledgeEntry,
    Region,
    RequirementFeature,
    StageRun,
    User,
)
from .schemas import (
    ConfirmRequest,
    FeatureCreate,
    FeaturePatch,
    InstanceSettingsUpdate,
    RejectRequest,
    RequirementDescriptionUpdate,
    RuntimeModelSetting,
    StageRunRequest,
)
from .seed import seed_demo
from .writeback import refresh_writeback, serialize_writeback

# ---------------------------------------------------------------------------
# App lifecycle
# ---------------------------------------------------------------------------


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    with SessionLocal() as db:
        if config.AUTO_SEED and db.query(Region).count() == 0:
            seed_demo(db)
        if config.CODE_INDEX_ENABLED:
            from . import code_index

            for region in db.query(Region).all():
                code_index.ensure_region_index(db, region.id)
            db.commit()
    yield


app = FastAPI(title="DevBrain", version="1.2.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(StageError)
async def _stage_error_handler(_request: Request, exc: StageError):
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.message})


# ---------------------------------------------------------------------------
# Authentication & lookups (demo identity switch)
# ---------------------------------------------------------------------------
def get_current_user(
    x_user: str | None = Header(default=None, alias="X-User"),
    db: Session = Depends(get_db),
) -> User:
    if not x_user:
        raise HTTPException(
            status_code=401,
            detail="缺少 X-User 请求头。演示用户：delivery / dev",
        )
    user = db.query(User).filter_by(name=x_user).one_or_none()
    if user is None:
        raise HTTPException(status_code=401, detail=f"未知演示用户：{x_user}")
    return user


def _require_region(user: User, region_id: int) -> None:
    if user.region_id != region_id:
        raise HTTPException(status_code=403, detail="无权访问其他大区的数据")


def _get_feature(db: Session, feature_id: int, user: User) -> RequirementFeature:
    feature = db.get(RequirementFeature, feature_id)
    if feature is None:
        raise HTTPException(status_code=404, detail="需求功能不存在")
    _require_region(user, feature.region_id)
    return feature


def _get_instance(db: Session, instance_id: int, user: User) -> AgentInstance:
    instance = db.get(AgentInstance, instance_id)
    if instance is None:
        raise HTTPException(status_code=404, detail="Brain 实例不存在")
    _require_region(user, instance.region_id)
    return instance


def _get_run(db: Session, run_id: int, user: User) -> StageRun:
    run = db.get(StageRun, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="阶段对话不存在")
    instance = run.instance
    _require_region(user, instance.region_id)
    try:
        stage = Stage(run.stage)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="未知阶段") from exc
    if not permissions.can_view_stage(user, stage):
        raise HTTPException(status_code=403, detail="当前空间不可查看该阶段")
    return run


def _next_feature_code(db: Session, region_id: int) -> str:
    features = db.query(RequirementFeature).filter_by(region_id=region_id).all()
    numbers: list[int] = []
    for feature in features:
        match = re.search(r"(\d+)$", feature.code or "")
        if match:
            numbers.append(int(match.group(1)))
    next_number = (max(numbers) if numbers else 1000) + 1
    return f"RH-{next_number:04d}"


# ---------------------------------------------------------------------------
# Health, demo users, regions
# ---------------------------------------------------------------------------
@app.get("/api/health")
def health(db: Session = Depends(get_db)) -> dict:
    region_count = db.query(Region).count()
    runtime_key, model_key = global_default_runtime_model(db)
    return {
        "status": "ok",
        "service": "DevBrain",
        "version": "1.2.0",
        "seeded": region_count > 0,
        "default_runtime": runtime_key,
        "default_model": model_key,
    }


@app.get("/api/users")
def list_users(db: Session = Depends(get_db)) -> list[dict]:
    users = db.query(User).order_by(User.id).all()
    return [serializers.serialize_user(user) for user in users]


@app.get("/api/me")
def me(user: User = Depends(get_current_user)) -> dict:
    return serializers.serialize_user(user)


@app.get("/api/regions")
def list_regions(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[dict]:
    regions = db.query(Region).filter_by(id=user.region_id).all()
    return [{"id": r.id, "code": r.code, "name": r.name} for r in regions]


@app.get("/api/regions/{region_id}/product-tree")
def product_tree(
    region_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    _require_region(user, region_id)
    if not permissions.can_view_product_tree(user):
        raise HTTPException(status_code=403, detail="产品树仅研发空间可见")
    return tree_module.get_tree(db, region_id)


# ---------------------------------------------------------------------------
# Requirement Hub
# ---------------------------------------------------------------------------
@app.get("/api/requirement-hub/features")
def list_features(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> list[dict]:
    features = (
        db.query(RequirementFeature)
        .filter_by(region_id=user.region_id)
        .order_by(RequirementFeature.id.desc())
        .all()
    )
    return [serializers.serialize_feature(db, feature, user, detail=False) for feature in features]


@app.post("/api/requirement-hub/features")
def create_feature(
    payload: FeatureCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    if not permissions.can_create_feature(user):
        raise HTTPException(status_code=403, detail="只有交付空间可以创建需求功能")
    title = (payload.title or "").strip()
    if not title:
        raise HTTPException(status_code=400, detail="需求标题不能为空")
    code = (payload.code or "").strip() or _next_feature_code(db, user.region_id)
    if db.query(RequirementFeature).filter_by(code=code).first() is not None:
        raise HTTPException(status_code=409, detail=f"需求编号已存在：{code}")
    feature = RequirementFeature(
        code=code,
        title=title,
        description=payload.description or "",
        region_id=user.region_id,
        status=FeatureStatus.OPEN.value,
        created_by_id=user.id,
    )
    db.add(feature)
    db.flush()
    knowledge.index_requirement_feature(db, feature)
    db.commit()
    db.refresh(feature)
    return serializers.serialize_feature(db, feature, user, detail=True)


@app.get("/api/requirement-hub/features/{feature_id}")
def feature_detail(
    feature_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    feature = _get_feature(db, feature_id, user)
    if feature.instance is not None:
        refresh_writeback(db, feature.instance, feature)
        db.commit()
    return serializers.serialize_feature(db, feature, user, detail=True)


@app.patch("/api/requirement-hub/features/{feature_id}")
def patch_feature(
    feature_id: int,
    payload: FeaturePatch,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    if not permissions.can_create_feature(user):
        raise HTTPException(status_code=403, detail="只有交付空间可以修改需求功能")
    feature = _get_feature(db, feature_id, user)
    if feature.instance is not None:
        raise HTTPException(
            status_code=409,
            detail="已创建 Brain 实例；请在 Brain 工作区的需求描述阶段修改。",
        )
    if payload.title is not None:
        title = payload.title.strip()
        if not title:
            raise HTTPException(status_code=400, detail="需求标题不能为空")
        feature.title = title
    if payload.description is not None:
        feature.description = payload.description
    knowledge.index_requirement_feature(db, feature)
    db.commit()
    db.refresh(feature)
    return serializers.serialize_feature(db, feature, user, detail=True)


@app.post("/api/requirement-hub/features/{feature_id}/brain")
def create_brain(
    feature_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    if not permissions.can_create_brain(user):
        raise HTTPException(status_code=403, detail="只有研发空间可以创建 Brain 实例")
    feature = _get_feature(db, feature_id, user)
    if feature.instance is not None:
        return serializers.serialize_instance_detail(db, feature.instance, user)
    runtime_key, model_key = global_default_runtime_model(db)
    instance = AgentInstance(
        feature_id=feature.id,
        region_id=feature.region_id,
        status=InstanceStatus.ACTIVE.value,
        current_stage=Stage.REQUIREMENT_DESCRIPTION.value,
        runtime_key=runtime_key,
        model_key=model_key,
    )
    db.add(instance)
    if feature.status in {FeatureStatus.OPEN.value, FeatureStatus.ARCHIVED.value}:
        feature.status = FeatureStatus.IN_PROGRESS.value
    db.commit()
    db.refresh(instance)
    return serializers.serialize_instance_detail(db, instance, user)


@app.get("/api/requirement-hub/features/{feature_id}/writeback")
def feature_writeback(
    feature_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    feature = _get_feature(db, feature_id, user)
    if feature.instance is None:
        raise HTTPException(status_code=404, detail="该需求尚未创建 Brain 实例")
    writeback = refresh_writeback(db, feature.instance, feature)
    db.commit()
    return serialize_writeback(writeback)


# ---------------------------------------------------------------------------
# Brain instances
# ---------------------------------------------------------------------------
@app.get("/api/instances")
def list_instances(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> list[dict]:
    instances = (
        db.query(AgentInstance)
        .filter_by(region_id=user.region_id)
        .order_by(AgentInstance.updated_at.desc())
        .all()
    )
    return [serializers.serialize_instance_summary(db, instance, user) for instance in instances]


@app.get("/api/instances/{instance_id}")
def instance_detail(
    instance_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    instance = _get_instance(db, instance_id, user)
    return serializers.serialize_instance_detail(db, instance, user)


@app.put("/api/instances/{instance_id}/requirement-description")
def put_requirement_description(
    instance_id: int,
    payload: RequirementDescriptionUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    instance = _get_instance(db, instance_id, user)
    update_requirement_description(db, instance, user, payload.content)
    return serializers.serialize_instance_detail(db, instance, user)


@app.put("/api/instances/{instance_id}/settings")
def put_instance_settings(
    instance_id: int,
    payload: InstanceSettingsUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    if not permissions.can_manage_settings(user):
        raise HTTPException(status_code=403, detail="只有研发空间可以修改 Runtime/Model 设置")
    instance = _get_instance(db, instance_id, user)
    update_instance_runtime_model(db, instance, payload.runtime_key, payload.model_key)
    return serializers.serialize_instance_summary(db, instance, user)


@app.post("/api/instances/{instance_id}/stages/{stage_value}/runs")
def run_stage(
    instance_id: int,
    stage_value: str,
    payload: StageRunRequest | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    instance = _get_instance(db, instance_id, user)
    request = payload or StageRunRequest()
    run = create_stage_run(
        db,
        instance,
        stage_value,
        user,
        runtime_key=request.runtime_key,
        model_key=request.model_key,
        content=request.content,
        feedback=request.feedback,
        preferred_option_id=request.preferred_option_id,
    )
    return serializers.serialize_run_detail(db, run, user)


@app.get("/api/instances/{instance_id}/branches")
def list_branches(
    instance_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    instance = _get_instance(db, instance_id, user)
    if not permissions.is_rd(user):
        raise HTTPException(status_code=403, detail="分支信息仅研发空间可见")
    branches = (
        db.query(Branch)
        .filter(Branch.instance_id == instance.id)
        .order_by(Branch.id)
        .all()
    )
    return [serializers.serialize_branch(branch) for branch in branches]


@app.get("/api/instances/{instance_id}/deployments")
def list_deployments(
    instance_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    instance = _get_instance(db, instance_id, user)
    if not permissions.is_rd(user):
        raise HTTPException(status_code=403, detail="部署记录仅研发空间可见")
    deployments = (
        db.query(Deployment)
        .filter(Deployment.instance_id == instance.id)
        .order_by(Deployment.id)
        .all()
    )
    return [serializers.serialize_deployment(item) for item in deployments]


# ---------------------------------------------------------------------------
# Stage runs and approvals
# ---------------------------------------------------------------------------
@app.get("/api/stage-runs/{run_id}")
def stage_run_detail(
    run_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    run = _get_run(db, run_id, user)
    return serializers.serialize_run_detail(db, run, user)


@app.post("/api/stage-runs/{run_id}/confirm")
def confirm_stage_run(
    run_id: int,
    payload: ConfirmRequest | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    run = _get_run(db, run_id, user)
    request = payload or ConfirmRequest()
    confirmed, new_run, rerun_error = confirm_run(
        db,
        run,
        user,
        selected_option=request.selected_option,
        comment=request.comment,
    )
    return {
        "run": serializers.serialize_run_detail(db, confirmed, user),
        "new_run": serializers.serialize_run_detail(db, new_run, user) if new_run else None,
        "rerun_error": rerun_error,
    }


@app.post("/api/stage-runs/{run_id}/reject")
def reject_stage_run(
    run_id: int,
    payload: RejectRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    run = _get_run(db, run_id, user)
    rejected = reject_run(db, run, user, payload.comment)
    return serializers.serialize_run_detail(db, rejected, user)


# ---------------------------------------------------------------------------
# Knowledge
# ---------------------------------------------------------------------------
@app.get("/api/knowledge/search")
def search_knowledge(
    q: str = "",
    kind: str | None = None,
    limit: int = 12,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    if not permissions.can_view_knowledge(user):
        raise HTTPException(status_code=403, detail="知识库仅研发空间可见")
    limit = max(1, min(limit, 50))
    if q.strip():
        scored = knowledge.search_knowledge(
            db, q, kinds=[kind] if kind else None, limit=limit * 2
        )
        scored = [(score, entry) for score, entry in scored if entry.region_id == user.region_id]
        return [
            serializers.serialize_knowledge_entry(entry, score)
            for score, entry in scored[:limit]
        ]
    query = db.query(KnowledgeEntry).filter(KnowledgeEntry.region_id == user.region_id)
    if kind:
        query = query.filter(KnowledgeEntry.kind == kind)
    entries = query.order_by(KnowledgeEntry.id.desc()).limit(limit).all()
    return [serializers.serialize_knowledge_entry(entry) for entry in entries]


@app.get("/api/knowledge/hybrid-search")
def search_knowledge_hybrid(
    q: str = "",
    kind: str | None = None,
    limit: int = 8,
    include_code: bool | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    if not permissions.can_view_knowledge(user):
        raise HTTPException(status_code=403, detail="混合检索仅研发空间可见")
    response = retrieval.search_hybrid(
        db,
        q,
        region_id=user.region_id,
        kinds=[kind] if kind else None,
        include_code=include_code,
        limit=max(1, min(limit, 50)),
    )
    return response.public()


@app.get("/api/retrieval/status")
def retrieval_status(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    if not permissions.can_view_knowledge(user):
        raise HTTPException(status_code=403, detail="检索状态仅研发空间可见")
    payload = retrieval.retrieval_status()
    payload["code_index"] = code_index.status(db, user.region_id)
    return payload


@app.get("/api/sandbox/status")
def sandbox_status(
    user: User = Depends(get_current_user),
) -> dict:
    if not permissions.can_view_knowledge(user):
        raise HTTPException(status_code=403, detail="沙箱状态仅研发空间可见")
    return sandbox.sandbox_status()


# ---------------------------------------------------------------------------
# Code intelligence / AST index
# ---------------------------------------------------------------------------
@app.get("/api/code-index/status")
def code_index_status(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    if not permissions.can_view_knowledge(user):
        raise HTTPException(status_code=403, detail="代码索引仅研发空间可见")
    return code_index.status(db, user.region_id)


@app.post("/api/code-index/rebuild")
def code_index_rebuild(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    if not permissions.can_view_knowledge(user):
        raise HTTPException(status_code=403, detail="代码索引仅研发空间可见")
    result = code_index.index_region(db, user.region_id, force=True)
    db.commit()
    return result


@app.get("/api/code-index/symbols")
def code_index_symbols(
    q: str = "",
    project: str | None = None,
    limit: int = 8,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    if not permissions.can_view_knowledge(user):
        raise HTTPException(status_code=403, detail="代码索引仅研发空间可见")
    if not q.strip():
        return []
    return code_index.search_symbols_payload(
        db,
        q,
        region_id=user.region_id,
        project_name=project,
        limit=max(1, min(limit, 50)),
    )


@app.get("/api/code-index/call-graph")
def code_index_call_graph(
    symbol_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    if not permissions.can_view_knowledge(user):
        raise HTTPException(status_code=403, detail="代码索引仅研发空间可见")
    graph = code_index.call_graph(db, symbol_id, user.region_id)
    if graph is None:
        raise HTTPException(status_code=404, detail="符号不存在")
    return graph


# ---------------------------------------------------------------------------
# Runtime / model settings
# ---------------------------------------------------------------------------
@app.get("/api/runtimes")
def list_runtimes(user: User = Depends(get_current_user)) -> list[dict]:
    return [profile.public() for profile in runtimes.runtime_profiles()]


@app.get("/api/models")
def list_models(user: User = Depends(get_current_user)) -> list[dict]:
    return [profile.public() for profile in llm.model_profiles()]


@app.get("/api/runtimes/{runtime_key}/health")
def runtime_health(
    runtime_key: str, user: User = Depends(get_current_user)
) -> dict:
    profile = runtimes.get_runtime_profile(runtime_key)
    if profile is None:
        raise HTTPException(status_code=404, detail="未知 Runtime")
    return {
        "runtime_key": profile.key,
        "available": profile.available,
        "unavailable_reason": profile.unavailable_reason,
        "profile": profile.public(),
    }


@app.get("/api/settings/runtime-model")
def get_runtime_model_setting(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> dict:
    runtime_key, model_key = global_default_runtime_model(db)
    return {
        "runtime_key": runtime_key,
        "model_key": model_key,
        "runtimes": [profile.public() for profile in runtimes.runtime_profiles()],
        "models": [profile.public() for profile in llm.model_profiles()],
    }


@app.put("/api/settings/runtime-model")
def put_runtime_model_setting(
    payload: RuntimeModelSetting,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    if not permissions.can_manage_settings(user):
        raise HTTPException(status_code=403, detail="只有研发空间可以修改 Runtime/Model 设置")
    runtime_key, model_key = set_global_runtime_model(db, payload.runtime_key, payload.model_key)
    return {"runtime_key": runtime_key, "model_key": model_key}


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------
@app.get("/api/dashboard")
def dashboard(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> dict:
    return serializers.serialize_dashboard(db, user)


# ---------------------------------------------------------------------------
# Frontend static serving (SPA fallback)
# ---------------------------------------------------------------------------
@app.get("/{full_path:path}", include_in_schema=False)
def serve_spa(full_path: str):
    if full_path == "api" or full_path.startswith("api/"):
        raise HTTPException(status_code=404, detail="Not found")
    dist = config.FRONTEND_DIST
    if dist.exists():
        candidate = (dist / full_path).resolve()
        try:
            candidate.relative_to(dist.resolve())
        except ValueError:
            candidate = None
        if full_path and candidate is not None and candidate.is_file():
            return FileResponse(candidate)
        index = dist / "index.html"
        if index.exists():
            return FileResponse(index)
        return JSONResponse(
            {"name": "DevBrain API", "message": "Frontend build not found", "docs": "/docs"}
        )
    return JSONResponse(
        {
            "name": "DevBrain API",
            "message": "Frontend is not built yet. API docs: /docs",
        }
    )
