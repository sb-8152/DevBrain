"""Product tree (region -> application -> project) read helpers."""
from __future__ import annotations

from sqlalchemy.orm import Session

from .models import (
    Application,
    ApplicationDependency,
    ExtensionPoint,
    Project,
    Region,
)


def get_tree(db: Session, region_id: int) -> dict:
    region = db.query(Region).filter_by(id=region_id).one_or_none()
    if region is None:
        return {"region": None, "applications": []}
    apps = (
        db.query(Application)
        .filter_by(region_id=region_id)
        .order_by(Application.sort_order, Application.id)
        .all()
    )
    app_ids = [a.id for a in apps]
    projects = (
        db.query(Project)
        .filter(Project.application_id.in_(app_ids))
        .order_by(Project.id)
        .all()
        if app_ids
        else []
    )
    deps = (
        db.query(ApplicationDependency)
        .filter(ApplicationDependency.source_application_id.in_(app_ids))
        .all()
        if app_ids
        else []
    )
    exts = (
        db.query(ExtensionPoint)
        .filter(ExtensionPoint.application_id.in_(app_ids))
        .all()
        if app_ids
        else []
    )
    app_name = {a.id: a.name for a in apps}
    projects_by_app: dict[int, list[dict]] = {}
    for project in projects:
        projects_by_app.setdefault(project.application_id, []).append(
            {
                "id": project.id,
                "name": project.name,
                "description": project.description,
                "language": project.language,
                "test_command": project.test_command,
                "default_branch": project.default_branch,
            }
        )
    ext_by_app: dict[int, list[dict]] = {}
    for ext in exts:
        ext_by_app.setdefault(ext.application_id, []).append(
            {"id": ext.id, "key": ext.key, "description": ext.description}
        )
    dep_by_app: dict[int, list[dict]] = {}
    for dep in deps:
        dep_by_app.setdefault(dep.source_application_id, []).append(
            {
                "id": dep.id,
                "application_id": dep.target_application_id,
                "application_name": app_name.get(dep.target_application_id, ""),
                "kind": dep.kind,
            }
        )
    applications = []
    for app in apps:
        applications.append(
            {
                "id": app.id,
                "id": app.id,
                "name": app.name,
                "type": app.type,
                "description": app.description,
                "sort_order": app.sort_order,
                "depends_on": dep_by_app.get(app.id, []),
                "extension_points": ext_by_app.get(app.id, []),
                "projects": projects_by_app.get(app.id, []),
            }
        )
    return {
        "region": {"id": region.id, "code": region.code, "name": region.name},
        "applications": applications,
    }


def tree_prompt_text(tree: dict) -> str:
    lines: list[str] = []
    for app in tree.get("applications") or []:
        lines.append(f"- 应用「{app['name']}」（{app['type']}）：{app.get('description', '')}")
        deps = app.get("depends_on") or []
        if deps:
            lines.append(
                "  - 依赖："
                + "、".join(d.get("application_name", "") for d in deps)
            )
        for ext in app.get("extension_points") or []:
            lines.append(f"  - 扩展点：{ext['key']} — {ext.get('description', '')}")
        for project in app.get("projects") or []:
            lines.append(
                f"  - 工程：{project['name']}（{project.get('language', '')}，"
                f"测试命令：{project.get('test_command', '')}）"
            )
    return "\n".join(lines) if lines else "（无产品树数据）"
