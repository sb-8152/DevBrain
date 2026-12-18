"""Requirement Hub writeback: process, changes, time, tokens and pending config."""
from __future__ import annotations

from sqlalchemy.orm import Session

from .enums import STAGE_ORDER, STAGE_TITLES, RunStatus, Stage
from .models import (
    AgentInstance,
    Artifact,
    Branch,
    HubWriteback,
    RequirementFeature,
    StageRun,
    utcnow,
)

STATUS_LABELS = {
    RunStatus.RUNNING: "运行中",
    RunStatus.AWAITING_CONFIRMATION: "待确认",
    RunStatus.CONFIRMED: "已确认",
    RunStatus.REJECTED: "已驳回",
    RunStatus.FAILED: "失败",
    RunStatus.STALE: "已过期",
}


def _duration(ms: int | None) -> str:
    if ms is None:
        return "—"
    if ms < 1000:
        return f"{ms} ms"
    seconds = ms / 1000
    if seconds < 60:
        return f"{seconds:.1f}s"
    minutes, seconds = divmod(int(seconds), 60)
    return f"{minutes}m{seconds:02d}s"


def _time(value) -> str:
    if value is None:
        return "—"
    return value.strftime("%Y-%m-%d %H:%M:%S")


def _latest_artifact(db: Session, instance_id: int, stage: str) -> Artifact | None:
    return (
        db.query(Artifact)
        .join(StageRun, Artifact.stage_run_id == StageRun.id)
        .filter(Artifact.instance_id == instance_id, StageRun.stage == stage)
        .order_by(Artifact.id.desc())
        .first()
    )


def refresh_writeback(
    db: Session, instance: AgentInstance, feature: RequirementFeature
) -> HubWriteback:
    runs = list(
        db.query(StageRun).filter(StageRun.instance_id == instance.id).all()
    )
    runs.sort(key=lambda r: (STAGE_ORDER.get(Stage(r.stage), 99), r.run_no))
    total_duration = sum(r.duration_ms or 0 for r in runs)
    total_tokens = sum(r.total_tokens or 0 for r in runs)

    process_lines = [
        "# 研发过程",
        "",
        f"- 当前阶段：{STAGE_TITLES.get(Stage(instance.current_stage), instance.current_stage)}",
        f"- 累计耗时：{_duration(total_duration)}",
        f"- 累计 Tokens：{total_tokens}",
        f"- 生成时间：{_time(utcnow())} UTC",
        "",
        "| 阶段 | 对话 | 状态 | 执行人 | Runtime / Model | 耗时 | Tokens |",
        "|---|---|---|---|---|---|---|",
    ]
    for run in runs:
        stage_label = STAGE_TITLES.get(Stage(run.stage), run.stage)
        actor = run.triggered_by.display_name if run.triggered_by else "—"
        rt = run.runtime_key or "—"
        model = run.model_key or "—"
        process_lines.append(
            f"| {stage_label} | 第 {run.run_no} 次 | {STATUS_LABELS.get(RunStatus(run.status), run.status)} "
            f"| {actor} | {rt} / {model} | {_duration(run.duration_ms)} | "
            f"{run.total_tokens} ({run.token_source}) |"
        )
    if not runs:
        process_lines.append("| — | — | 尚未开始 | — | — | — | — |")
    process_lines.append("")

    # Code changes
    branches = (
        db.query(Branch)
        .filter(Branch.instance_id == instance.id)
        .order_by(Branch.id)
        .all()
    )
    code_artifact = _latest_artifact(db, instance.id, Stage.CODE_DEVELOPMENT.value)
    code_projects: dict[str, dict] = {}
    if code_artifact and isinstance(code_artifact.data, dict):
        for project in code_artifact.data.get("projects") or []:
            code_projects[project.get("project_name")] = project

    changes_lines = ["# 代码改动", ""]
    if not branches:
        changes_lines.append("暂无代码改动。")
    else:
        for branch in branches:
            project = branch.project
            project_name = project.name if project else f"project-{branch.project_id}"
            detail = code_projects.get(project_name) or {}
            changed_paths = [
                f.get("path", "") for f in (detail.get("changed_files") or [])
            ]
            changes_lines.extend(
                [
                    f"## {project_name}",
                    "",
                    f"- 分支：`{branch.name}`",
                    f"- 基线：`{branch.base_branch}` @ `{(branch.base_commit or '')[:12]}`",
                    f"- 当前提交：`{(branch.head_commit or '')[:12]}`",
                    f"- 改动文件：{'、'.join(changed_paths) if changed_paths else '（无）'}",
                    f"- 自动推送：{'是' if branch.pushed_at else '否'}"
                    f"{'（' + _time(branch.pushed_at) + ' UTC）' if branch.pushed_at else ''}",
                    "",
                ]
            )
    changes_lines.append("")

    # Pending delivery configuration comes from the latest design artifact.
    design_artifact = _latest_artifact(db, instance.id, Stage.SOLUTION_DESIGN.value)
    required_config: list = []
    if design_artifact and isinstance(design_artifact.data, dict):
        required_config = design_artifact.data.get("required_config") or []

    writeback = (
        db.query(HubWriteback).filter_by(feature_id=feature.id).one_or_none()
    )
    if writeback is None:
        writeback = HubWriteback(feature_id=feature.id)
        db.add(writeback)
    writeback.process_md = "\n".join(process_lines).strip() + "\n"
    writeback.changes_md = "\n".join(changes_lines).strip() + "\n"
    writeback.duration_ms = int(total_duration)
    writeback.token_total = int(total_tokens)
    writeback.required_config = required_config
    writeback.updated_at = utcnow()
    db.flush()
    return writeback


def serialize_writeback(wb: HubWriteback) -> dict:
    return {
        "feature_id": wb.feature_id,
        "process_md": wb.process_md,
        "changes_md": wb.changes_md,
        "duration_ms": wb.duration_ms,
        "token_total": wb.token_total,
        "required_config": wb.required_config or [],
        "updated_at": wb.updated_at.isoformat() if wb.updated_at else None,
    }
