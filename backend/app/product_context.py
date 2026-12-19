"""Structured product-tree references attached to requirement features."""
from __future__ import annotations

from sqlalchemy.orm import Session

from .models import (
    Application,
    ExtensionPoint,
    FeatureProductReference,
    Project,
    RequirementFeature,
)

REF_TYPES = ("APPLICATION", "PROJECT", "EXTENSION_POINT")
MAX_REFERENCES = 40


class ProductReferenceError(ValueError):
    pass


def _get(value, key: str):
    return value.get(key) if isinstance(value, dict) else getattr(value, key)


def _reference_type_label(ref_type: str) -> str:
    return {
        "APPLICATION": "应用",
        "PROJECT": "工程",
        "EXTENSION_POINT": "扩展点",
    }.get(ref_type, ref_type)


def resolve_references(
    db: Session, region_id: int, items: list | None
) -> list[dict]:
    items = list(items or [])
    if len(items) > MAX_REFERENCES:
        raise ProductReferenceError(
            f"产品树引用最多 {MAX_REFERENCES} 项，当前为 {len(items)} 项"
        )
    applications = {
        row.id: row
        for row in db.query(Application).filter_by(region_id=region_id).all()
    }
    projects = {
        row.id: row
        for row in db.query(Project)
        .join(Application)
        .filter(Application.region_id == region_id)
        .all()
    }
    extensions = {
        row.id: row
        for row in db.query(ExtensionPoint)
        .join(Application)
        .filter(Application.region_id == region_id)
        .all()
    }
    resolved: list[dict] = []
    seen: set[tuple[str, int]] = set()
    for item in items:
        try:
            ref_type = str(_get(item, "ref_type") or "").strip().upper()
            ref_id = int(_get(item, "ref_id"))
        except (TypeError, ValueError, AttributeError) as exc:
            raise ProductReferenceError("产品树引用格式不正确") from exc
        if ref_type not in REF_TYPES:
            raise ProductReferenceError(f"不支持的产品树引用类型：{ref_type}")
        key = (ref_type, ref_id)
        if key in seen:
            continue
        if ref_type == "APPLICATION":
            application = applications.get(ref_id)
            if application is None:
                raise ProductReferenceError(f"应用不存在或不属于当前大区：{ref_id}")
            label, parent = application.name, ""
        elif ref_type == "PROJECT":
            project = projects.get(ref_id)
            if project is None:
                raise ProductReferenceError(f"工程不存在或不属于当前大区：{ref_id}")
            label = project.name
            parent = applications[project.application_id].name
        else:
            extension = extensions.get(ref_id)
            if extension is None:
                raise ProductReferenceError(f"扩展点不存在或不属于当前大区：{ref_id}")
            label = extension.key
            parent = applications[extension.application_id].name
        seen.add(key)
        resolved.append(
            {
                "ref_type": ref_type,
                "ref_id": ref_id,
                "label": label,
                "parent_label": parent,
            }
        )
    return resolved


def replace_references(
    db: Session, feature: RequirementFeature, references: list[dict]
) -> None:
    db.query(FeatureProductReference).filter_by(feature_id=feature.id).delete(
        synchronize_session=False
    )
    for reference in references:
        db.add(
            FeatureProductReference(
                feature_id=feature.id,
                ref_type=reference["ref_type"],
                ref_id=reference["ref_id"],
                label=reference["label"],
                parent_label=reference.get("parent_label") or "",
            )
        )


def serialize_references(db: Session, feature_id: int) -> list[dict]:
    rows = (
        db.query(FeatureProductReference)
        .filter_by(feature_id=feature_id)
        .order_by(FeatureProductReference.ref_type, FeatureProductReference.ref_id)
        .all()
    )
    return [
        {
            "id": row.id,
            "ref_type": row.ref_type,
            "ref_id": row.ref_id,
            "label": row.label,
            "parent_label": row.parent_label or "",
        }
        for row in rows
    ]


def reference_prompt_text(db: Session, feature: RequirementFeature) -> str:
    references = serialize_references(db, feature.id)
    if not references:
        return ""
    lines: list[str] = []
    for reference in references:
        label = reference["label"]
        parent = reference.get("parent_label")
        type_label = _reference_type_label(reference["ref_type"])
        if parent:
            lines.append(f"- {type_label}：{label}（所属应用：{parent}）")
        else:
            lines.append(f"- {type_label}：{label}")
    return "\n".join(lines)


def options(db: Session, region_id: int) -> dict:
    applications = (
        db.query(Application)
        .filter_by(region_id=region_id)
        .order_by(Application.sort_order, Application.id)
        .all()
    )
    app_by_id = {app.id: app for app in applications}
    project_rows = (
        db.query(Project)
        .filter(Project.application_id.in_(list(app_by_id)))
        .order_by(Project.id)
        .all()
        if app_by_id
        else []
    )
    extension_rows = (
        db.query(ExtensionPoint)
        .filter(ExtensionPoint.application_id.in_(list(app_by_id)))
        .order_by(ExtensionPoint.application_id, ExtensionPoint.id)
        .all()
        if app_by_id
        else []
    )
    return {
        "applications": [
            {"id": app.id, "name": app.name, "type": app.type}
            for app in applications
        ],
        "projects": [
            {
                "id": project.id,
                "name": project.name,
                "application_id": project.application_id,
                "application_name": app_by_id[project.application_id].name,
                "application_type": app_by_id[project.application_id].type,
            }
            for project in project_rows
        ],
        "extension_points": [
            {
                "id": extension.id,
                "key": extension.key,
                "application_id": extension.application_id,
                "application_name": app_by_id[extension.application_id].name,
                "application_type": app_by_id[extension.application_id].type,
            }
            for extension in extension_rows
        ],
    }
