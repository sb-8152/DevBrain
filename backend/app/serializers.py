"""JSON serializers shared by the API layer."""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from . import knowledge, permissions, product_context
from .enums import (
    STAGES,
    STAGE_DESCRIPTIONS,
    STAGE_ORDER,
    STAGE_OWNER_SPACE,
    STAGE_TITLES,
    FeatureStatus,
    InstanceStatus,
    RunStatus,
    SpaceKind,
    Stage,
)
from .models import (
    AgentInstance,
    Artifact,
    Branch,
    Deployment,
    HubWriteback,
    KnowledgeEntry,
    RequirementFeature,
    StageRun,
    TraceEvent,
    User,
)
from .writeback import serialize_writeback


def _dt(value: datetime | None) -> str | None:
    if value is None:
        return None
    return value.replace(tzinfo=None).isoformat() + "Z"


def _user_brief(user: User | None) -> dict | None:
    if user is None:
        return None
    return {"name": user.name, "display_name": user.display_name}


def serialize_user(user: User) -> dict:
    return {
        "id": user.id,
        "name": user.name,
        "display_name": user.display_name,
        "role": user.role,
        "space_id": user.space_id,
        "space_kind": user.space.kind if user.space else None,
        "space_name": user.space.name if user.space else None,
        "region_id": user.region_id,
        "region_name": user.region.name if user.region else None,
    }


def _approval_brief(run: StageRun) -> dict | None:
    approval = run.approval
    if approval is None:
        return None
    return {
        "id": approval.id,
        "status": approval.status,
        "selected_option": approval.selected_option,
        "comment": approval.comment,
    }


def _approval_full(run: StageRun) -> dict | None:
    approval = run.approval
    if approval is None:
        return None
    return {
        "id": approval.id,
        "status": approval.status,
        "options": approval.options or [],
        "selected_option": approval.selected_option,
        "comment": approval.comment,
        "approver": _user_brief(approval.approver),
        "decided_at": _dt(approval.decided_at),
        "created_at": _dt(approval.created_at),
    }


def serialize_run_summary(run: StageRun) -> dict:
    try:
        stage_title = STAGE_TITLES.get(Stage(run.stage), run.stage)
    except ValueError:
        stage_title = run.stage
    return {
        "id": run.id,
        "instance_id": run.instance_id,
        "stage": run.stage,
        "stage_title": stage_title,
        "run_no": run.run_no,
        "status": run.status,
        "triggered_by": _user_brief(run.triggered_by),
        "runtime_key": run.runtime_key,
        "model_key": run.model_key,
        "started_at": _dt(run.started_at),
        "finished_at": _dt(run.finished_at),
        "duration_ms": run.duration_ms,
        "prompt_tokens": run.prompt_tokens or 0,
        "completion_tokens": run.completion_tokens or 0,
        "reasoning_tokens": run.reasoning_tokens or 0,
        "total_tokens": run.total_tokens or 0,
        "token_source": run.token_source,
        "stale_reason": run.stale_reason,
        "error": run.error,
        "preferred_option_id": run.preferred_option_id,
        "approval": _approval_brief(run),
    }


def serialize_run_detail(db: Session, run: StageRun, user: User) -> dict:
    data = serialize_run_summary(run)
    try:
        stage = Stage(run.stage)
    except ValueError:
        stage = None
    data.update(
        {
            "feedback": run.feedback,
            "external_run_id": run.external_run_id,
            "stage_title": STAGE_TITLES.get(stage, run.stage) if stage else run.stage,
            "stage_owner_space": STAGE_OWNER_SPACE[stage].value if stage else None,
            "can_confirm": bool(
                stage
                and run.status == RunStatus.AWAITING_CONFIRMATION.value
                and permissions.can_run_stage(user, stage)
            ),
            "approval": _approval_full(run),
        }
    )
    artifacts = (
        db.query(Artifact).filter(Artifact.stage_run_id == run.id).order_by(Artifact.id).all()
    )
    data["artifacts"] = [
        {
            "id": artifact.id,
            "kind": artifact.kind,
            "title": artifact.title,
            "project_id": artifact.project_id,
            "content_md": artifact.content_md,
            "data": artifact.data or {},
            "created_at": _dt(artifact.created_at),
        }
        for artifact in artifacts
    ]
    events = (
        db.query(TraceEvent)
        .filter(TraceEvent.stage_run_id == run.id)
        .order_by(TraceEvent.seq)
        .all()
    )
    if permissions.is_rd(user):
        data["trace_events"] = [
            {
                "id": event.id,
                "seq": event.seq,
                "type": event.type,
                "payload": event.payload or {},
                "duration_ms": event.duration_ms,
                "created_at": _dt(event.created_at),
            }
            for event in events
        ]
        data["trace_redacted"] = False
    else:
        # Delivery owns stages 1-2 but does not browse the product tree,
        # knowledge index or model prompts. Keep the audit-visible product
        # result and confirmation events only.
        allowed = {"ARTIFACT", "CONFIRMATION", "ERROR"}
        data["trace_events"] = [
            {
                "id": event.id,
                "seq": event.seq,
                "type": event.type,
                "payload": event.payload or {},
                "duration_ms": event.duration_ms,
                "created_at": _dt(event.created_at),
            }
            for event in events
            if event.type in allowed
        ]
        data["trace_redacted"] = True
        data["trace_notice"] = "交付空间只展示阶段产物、确认与错误记录；完整 trace 由研发空间查看。"
    return data


def serialize_branch(branch: Branch) -> dict:
    project = branch.project
    return {
        "id": branch.id,
        "instance_id": branch.instance_id,
        "project_id": branch.project_id,
        "project_name": project.name if project else f"project-{branch.project_id}",
        "application_type": project.application.type if project and project.application else None,
        "name": branch.name,
        "base_branch": branch.base_branch,
        "base_commit": branch.base_commit,
        "head_commit": branch.head_commit,
        "remote": branch.remote,
        "pushed_at": _dt(branch.pushed_at),
        "created_at": _dt(branch.created_at),
        "updated_at": _dt(branch.updated_at),
    }


def serialize_deployment(deployment: Deployment) -> dict:
    project = deployment.project
    return {
        "id": deployment.id,
        "instance_id": deployment.instance_id,
        "stage_run_id": deployment.stage_run_id,
        "project_id": deployment.project_id,
        "project_name": project.name if project else None,
        "environment": deployment.environment,
        "status": deployment.status,
        "url": deployment.url,
        "logs": deployment.logs,
        "duration_ms": deployment.duration_ms,
        "simulated": True,
        "created_at": _dt(deployment.created_at),
    }


def serialize_knowledge_entry(entry: KnowledgeEntry, score: float | None = None) -> dict:
    content = entry.content or ""
    data = {
        "id": entry.id,
        "kind": entry.kind,
        "title": entry.title,
        "content": content[:12000],
        "snippet": " ".join(content.split())[:260],
        "source_type": entry.source_type,
        "source_id": entry.source_id,
        "project_id": entry.project_id,
        "region_id": entry.region_id,
        "extra": entry.extra or {},
        "created_at": _dt(entry.created_at),
    }
    if score is not None:
        data["score"] = round(score, 4)
    return data


def _visible_current_stage(instance: AgentInstance, user: User) -> tuple[str | None, bool]:
    try:
        current = Stage(instance.current_stage)
    except ValueError:
        return None, False
    if permissions.can_view_stage(user, current):
        return current.value, False
    return None, True


def _visible_instance_status(instance: AgentInstance, handed_to_rd: bool) -> str:
    # Once work has moved to the R&D space, delivery only sees a neutral
    # "in progress" status instead of R&D's internal confirmation state.
    if handed_to_rd and instance.status != InstanceStatus.COMPLETED.value:
        return InstanceStatus.ACTIVE.value
    return instance.status


def serialize_instance_brief(instance: AgentInstance, user: User) -> dict:
    current_stage, handed_to_rd = _visible_current_stage(instance, user)
    return {
        "id": instance.id,
        "status": _visible_instance_status(instance, handed_to_rd),
        "current_stage": current_stage,
        "current_stage_title": STAGE_TITLES.get(Stage(current_stage)) if current_stage else None,
        "handed_to_rd": handed_to_rd,
        "runtime_key": instance.runtime_key,
        "model_key": instance.model_key,
        "created_at": _dt(instance.created_at),
        "updated_at": _dt(instance.updated_at),
    }


def _writeback_for(db: Session, feature_id: int) -> HubWriteback | None:
    return db.query(HubWriteback).filter_by(feature_id=feature_id).one_or_none()


def serialize_feature(
    db: Session, feature: RequirementFeature, user: User, *, detail: bool = False
) -> dict:
    query = (feature.title or "") + "\n" + (feature.description or "")
    similar = knowledge.search_similar_requirements(
        db,
        query,
        exclude_feature_code=feature.code,
        limit=5,
        region_id=feature.region_id,
    )
    writeback = _writeback_for(db, feature.id)
    data: dict[str, Any] = {
        "id": feature.id,
        "code": feature.code,
        "title": feature.title,
        "description": feature.description or "",
        "status": feature.status,
        "region_id": feature.region_id,
        "created_by": _user_brief(feature.created_by),
        "created_at": _dt(feature.created_at),
        "updated_at": _dt(feature.updated_at),
        "product_refs": product_context.serialize_references(db, feature.id),
        "similar_requirements": similar,
        "instance": (
            serialize_instance_brief(feature.instance, user) if feature.instance else None
        ),
    }
    if writeback is not None:
        if detail:
            data["writeback"] = serialize_writeback(writeback)
        else:
            data["writeback"] = {
                "duration_ms": writeback.duration_ms,
                "token_total": writeback.token_total,
                "required_config_count": len(writeback.required_config or []),
                "updated_at": _dt(writeback.updated_at),
            }
    else:
        data["writeback"] = None
    return data


def _instance_runs(db: Session, instance_id: int) -> list[StageRun]:
    return (
        db.query(StageRun)
        .filter(StageRun.instance_id == instance_id)
        .order_by(StageRun.id)
        .all()
    )


def _visible_runs(runs: list[StageRun], user: User) -> list[StageRun]:
    result: list[StageRun] = []
    for run in runs:
        try:
            stage = Stage(run.stage)
        except ValueError:
            continue
        if permissions.can_view_stage(user, stage):
            result.append(run)
    return result


def _sum_runs(runs: list[StageRun]) -> dict:
    return {
        "duration_ms": sum(run.duration_ms or 0 for run in runs),
        "prompt_tokens": sum(run.prompt_tokens or 0 for run in runs),
        "completion_tokens": sum(run.completion_tokens or 0 for run in runs),
        "reasoning_tokens": sum(run.reasoning_tokens or 0 for run in runs),
        "total_tokens": sum(run.total_tokens or 0 for run in runs),
        "runs": len(runs),
    }


def serialize_instance_summary(
    db: Session, instance: AgentInstance, user: User
) -> dict:
    runs = _instance_runs(db, instance.id)
    visible = _visible_runs(runs, user)
    current_stage, handed_to_rd = _visible_current_stage(instance, user)
    feature = instance.feature
    data = {
        "id": instance.id,
        "region_id": instance.region_id,
        "status": _visible_instance_status(instance, handed_to_rd),
        "current_stage": current_stage,
        "current_stage_title": STAGE_TITLES.get(Stage(current_stage)) if current_stage else None,
        "handed_to_rd": handed_to_rd,
        "runtime_key": instance.runtime_key,
        "model_key": instance.model_key,
        "created_at": _dt(instance.created_at),
        "updated_at": _dt(instance.updated_at),
        "feature": {
            "id": feature.id,
            "code": feature.code,
            "title": feature.title,
            "status": feature.status,
        },
        "totals": _sum_runs(visible),
        "visible_stages": [s.value for s in STAGES if permissions.can_view_stage(user, s)],
    }
    if permissions.is_rd(user):
        data["branch_count"] = (
            db.query(Branch).filter(Branch.instance_id == instance.id).count()
        )
        data["deployment_count"] = (
            db.query(Deployment).filter(Deployment.instance_id == instance.id).count()
        )
    return data


def _stage_block_reason(
    db: Session,
    instance: AgentInstance,
    stage: Stage,
    feature: RequirementFeature,
    user: User,
    *,
    latest: StageRun | None,
    latest_by_stage: dict[Stage, StageRun | None],
) -> str | None:
    if not permissions.can_run_stage(user, stage):
        owner = (
            "交付空间"
            if STAGE_OWNER_SPACE[stage] == SpaceKind.DELIVERY
            else "研发空间"
        )
        return f"该阶段由{owner}负责"
    if latest is not None:
        if latest.status == RunStatus.RUNNING.value:
            return "当前阶段正在运行"
        if latest.status == RunStatus.AWAITING_CONFIRMATION.value:
            return "当前阶段有待确认的对话，请先确认或驳回"
    order = STAGE_ORDER[stage]
    if order > 1:
        previous = STAGES[order - 2]
        previous_latest = latest_by_stage.get(previous)
        if previous_latest is None or previous_latest.status != RunStatus.CONFIRMED.value:
            return f"请先确认上一阶段「{STAGE_TITLES[previous]}」"
    if stage == Stage.REQUIREMENT_DESCRIPTION and not (feature.description or "").strip():
        return "需求描述为空，请先填写"
    return None


def serialize_instance_detail(
    db: Session, instance: AgentInstance, user: User
) -> dict:
    runs = _instance_runs(db, instance.id)
    by_stage: dict[Stage, list[StageRun]] = defaultdict(list)
    for run in runs:
        try:
            by_stage[Stage(run.stage)].append(run)
        except ValueError:
            continue
    for stage_runs in by_stage.values():
        stage_runs.sort(key=lambda item: item.run_no)
    latest_by_stage = {stage: items[-1] for stage, items in by_stage.items()}
    feature = instance.feature

    data = serialize_instance_summary(db, instance, user)
    data["feature"] = serialize_feature(db, feature, user, detail=True)

    stages: list[dict] = []
    for stage in STAGES:
        if not permissions.can_view_stage(user, stage):
            continue
        stage_runs = by_stage.get(stage, [])
        latest = stage_runs[-1] if stage_runs else None
        reason = _stage_block_reason(
            db,
            instance,
            stage,
            feature,
            user,
            latest=latest,
            latest_by_stage=latest_by_stage,
        )
        stages.append(
            {
                "stage": stage.value,
                "title": STAGE_TITLES[stage],
                "description": STAGE_DESCRIPTIONS[stage],
                "order": STAGE_ORDER[stage],
                "owner_space": STAGE_OWNER_SPACE[stage].value,
                "owner_space_name": (
                    "交付空间"
                    if STAGE_OWNER_SPACE[stage] == SpaceKind.DELIVERY
                    else "研发空间"
                ),
                "state": latest.status if latest is not None else "NOT_STARTED",
                "is_current": instance.current_stage == stage.value,
                "latest_run": serialize_run_summary(latest) if latest is not None else None,
                "runs": [serialize_run_summary(run) for run in stage_runs],
                "can_run": permissions.can_run_stage(user, stage)
                and reason is None,
                "can_confirm": bool(
                    latest is not None
                    and latest.status == RunStatus.AWAITING_CONFIRMATION.value
                    and permissions.can_run_stage(user, stage)
                ),
                "run_block_reason": reason,
            }
        )
    data["stages"] = stages
    writeback = _writeback_for(db, feature.id)
    data["writeback"] = serialize_writeback(writeback) if writeback else None
    if permissions.is_rd(user):
        data["branches"] = [
            serialize_branch(branch)
            for branch in db.query(Branch)
            .filter(Branch.instance_id == instance.id)
            .order_by(Branch.id)
            .all()
        ]
        data["deployments"] = [
            serialize_deployment(deployment)
            for deployment in db.query(Deployment)
            .filter(Deployment.instance_id == instance.id)
            .order_by(Deployment.id)
            .all()
        ]
    return data


def serialize_dashboard(db: Session, user: User) -> dict:
    region_id = user.region_id
    instances = (
        db.query(AgentInstance).filter(AgentInstance.region_id == region_id).all()
    )
    features = (
        db.query(RequirementFeature).filter(RequirementFeature.region_id == region_id).all()
    )
    visible_stage_values = [
        stage.value for stage in STAGES if permissions.can_view_stage(user, stage)
    ]
    await_stage_values = [
        stage.value for stage in STAGES if permissions.can_run_stage(user, stage)
    ]
    runs = (
        db.query(StageRun)
        .join(AgentInstance, StageRun.instance_id == AgentInstance.id)
        .filter(
            AgentInstance.region_id == region_id,
            StageRun.stage.in_(visible_stage_values),
        )
        .order_by(StageRun.id)
        .all()
    )
    awaiting = (
        db.query(StageRun)
        .join(AgentInstance, StageRun.instance_id == AgentInstance.id)
        .filter(
            AgentInstance.region_id == region_id,
            StageRun.status == RunStatus.AWAITING_CONFIRMATION.value,
            StageRun.stage.in_(await_stage_values),
        )
        .order_by(StageRun.started_at)
        .all()
    )
    pending = []
    for run in awaiting:
        inst = run.instance
        feat = inst.feature if inst else None
        pending.append(
            {
                "run_id": run.id,
                "instance_id": run.instance_id,
                "feature_code": feat.code if feat else "",
                "feature_title": feat.title if feat else "",
                "stage": run.stage,
                "stage_title": STAGE_TITLES.get(Stage(run.stage), run.stage),
                "run_no": run.run_no,
                "started_at": _dt(run.started_at),
            }
        )
    recent_instances = sorted(
        instances, key=lambda item: item.updated_at or item.created_at, reverse=True
    )[:5]
    data = {
        "region_id": region_id,
        "instances_total": len(instances),
        "instances_completed": sum(
            1 for item in instances if item.status == InstanceStatus.COMPLETED.value
        ),
        "features_total": len(features),
        "features_archived": sum(
            1 for item in features if item.status == FeatureStatus.ARCHIVED.value
        ),
        "awaiting_confirmation": len(awaiting),
        "pending_confirmations": pending,
        "visible_stage_totals": _sum_runs(runs),
        "recent_instances": [serialize_instance_summary(db, item, user) for item in recent_instances],
        "knowledge_total": (
            db.query(KnowledgeEntry).count() if permissions.can_view_knowledge(user) else None
        ),
    }
    return data
