"""Seed the deterministic demo: region, spaces, product tree, features, repos."""
from __future__ import annotations

from pathlib import Path

from sqlalchemy.orm import Session

from . import code_index, config, gitops, knowledge, runtimes
from .enums import ApplicationType, FeatureStatus, Role, SpaceKind
from .fixtures import (
    DEMO_FEATURE_CODE,
    DEMO_FEATURE_DESCRIPTION,
    DEMO_FEATURE_TITLE,
    HISTORICAL_REQUIREMENTS,
)
from .models import (
    AppSetting,
    Application,
    ApplicationDependency,
    ExtensionPoint,
    Project,
    Region,
    RequirementFeature,
    Space,
    User,
)


def _get_or_create_region(db: Session) -> Region:
    region = db.query(Region).filter_by(code="DEMO").one_or_none()
    if region is None:
        region = Region(code="DEMO", name="示范大区")
        db.add(region)
        db.flush()
    return region


def _get_or_create_space(db: Session, region: Region, kind: SpaceKind, name: str) -> Space:
    space = (
        db.query(Space).filter_by(region_id=region.id, kind=kind.value).one_or_none()
    )
    if space is None:
        space = Space(region_id=region.id, kind=kind.value, name=name)
        db.add(space)
        db.flush()
    return space


def _get_or_create_user(
    db: Session, region: Region, space: Space, name: str, display_name: str, role: Role
) -> User:
    user = db.query(User).filter_by(name=name).one_or_none()
    if user is None:
        user = User(
            name=name,
            display_name=display_name,
            role=role.value,
            space_id=space.id,
            region_id=region.id,
        )
        db.add(user)
        db.flush()
    return user


def _get_or_create_application(
    db: Session, region: Region, name: str, app_type: ApplicationType, description: str, sort_order: int
) -> Application:
    app = (
        db.query(Application)
        .filter_by(region_id=region.id, name=name)
        .one_or_none()
    )
    if app is None:
        app = Application(
            region_id=region.id,
            name=name,
            type=app_type.value,
            description=description,
            sort_order=sort_order,
        )
        db.add(app)
        db.flush()
    return app


def _get_or_create_dependency(
    db: Session, source: Application, target: Application
) -> ApplicationDependency:
    dep = (
        db.query(ApplicationDependency)
        .filter_by(source_application_id=source.id, target_application_id=target.id)
        .one_or_none()
    )
    if dep is None:
        dep = ApplicationDependency(
            source_application_id=source.id,
            target_application_id=target.id,
            kind="DEPENDS_ON",
        )
        db.add(dep)
        db.flush()
    return dep


def _get_or_create_extension_point(
    db: Session, app: Application, key: str, description: str
) -> ExtensionPoint:
    point = db.query(ExtensionPoint).filter_by(application_id=app.id, key=key).one_or_none()
    if point is None:
        point = ExtensionPoint(application_id=app.id, key=key, description=description)
        db.add(point)
        db.flush()
    return point


def _ensure_project(
    db: Session,
    app: Application,
    name: str,
    description: str,
    language: str,
    test_command: str,
) -> Project:
    repo_dir = config.REPOS_DIR / name
    remote_dir = config.REMOTES_DIR / f"{name}.git"
    source_dir = config.SAMPLE_REPOS_DIR / name
    if not source_dir.exists():
        raise RuntimeError(f"Sample repo missing: {source_dir}")
    gitops.init_repo_with_remote(source_dir, repo_dir, remote_dir)
    repo_path = repo_dir.resolve().as_posix()
    remote_path = remote_dir.resolve().as_posix()
    project = db.query(Project).filter_by(name=name).one_or_none()
    if project is None:
        project = Project(
            application_id=app.id,
            name=name,
            description=description,
            repo_path=repo_path,
            remote_path=remote_path,
            default_branch="main",
            language=language,
            test_command=test_command,
        )
        db.add(project)
        db.flush()
    else:
        project.application_id = app.id
        project.description = description
        project.repo_path = repo_path
        project.remote_path = remote_path
        project.default_branch = "main"
        project.language = language
        project.test_command = test_command
    return project


def _ensure_feature(
    db: Session,
    region: Region,
    delivery: User,
    code: str,
    title: str,
    description: str,
    status: str,
) -> RequirementFeature:
    feature = db.query(RequirementFeature).filter_by(code=code).one_or_none()
    if feature is None:
        feature = RequirementFeature(
            code=code,
            title=title,
            description=description,
            region_id=region.id,
            status=status,
            created_by_id=delivery.id,
        )
        db.add(feature)
        db.flush()
    return feature


def seed_demo(db: Session) -> Region:
    """Idempotently seed the demo. Returns the demo region."""
    region = _get_or_create_region(db)
    delivery_space = _get_or_create_space(db, region, SpaceKind.DELIVERY, "交付空间")
    rd_space = _get_or_create_space(db, region, SpaceKind.RD, "研发空间")
    delivery = _get_or_create_user(
        db, region, delivery_space, "delivery", "交付工程师", Role.DELIVERY
    )
    _get_or_create_user(db, region, rd_space, "dev", "研发工程师", Role.ENGINEER)

    platform = _get_or_create_application(
        db,
        region,
        "基础能力包",
        ApplicationType.PLATFORM,
        "平台应用：提供通用扩展注册等基础能力，不感知具体医院业务。",
        10,
    )
    business = _get_or_create_application(
        db,
        region,
        "预约挂号",
        ApplicationType.BUSINESS,
        "业务应用：实现挂号默认功能与扩展点，不硬编码医院专属规则。",
        20,
    )
    custom = _get_or_create_application(
        db,
        region,
        "示范医院定制",
        ApplicationType.CUSTOM,
        "定制应用：通过预约挂号的扩展点实现示范医院差异化规则。",
        30,
    )
    _get_or_create_dependency(db, business, platform)
    _get_or_create_dependency(db, custom, business)
    _get_or_create_extension_point(
        db,
        business,
        "registration.priority_rule",
        "判断患者是否优先挂号。规则函数接收患者字典，返回 (is_priority, reason)。",
    )

    projects = [
        _ensure_project(
            db, platform, "platform-core", "基础能力包工程", "python", "pytest -q"
        ),
        _ensure_project(
            db,
            business,
            "registration-service",
            "预约挂号业务服务",
            "python",
            "pytest -q",
        ),
        _ensure_project(
            db,
            business,
            "registration-web",
            "预约挂号页面展示",
            "javascript",
            "node --test",
        ),
        _ensure_project(
            db,
            custom,
            "hospital-custom",
            "示范医院定制工程",
            "python",
            "pytest -q",
        ),
    ]

    for item in HISTORICAL_REQUIREMENTS:
        _ensure_feature(
            db,
            region,
            delivery,
            item["code"],
            item["title"],
            item["description"],
            item["status"],
        )
    current = _ensure_feature(
        db,
        region,
        delivery,
        DEMO_FEATURE_CODE,
        DEMO_FEATURE_TITLE,
        DEMO_FEATURE_DESCRIPTION,
        FeatureStatus.OPEN.value,
    )

    # Knowledge: requirement features, business docs, and initial code.
    for feature in db.query(RequirementFeature).filter_by(region_id=region.id).all():
        knowledge.index_requirement_feature(db, feature)
    knowledge.index_business_docs(db, region.id)
    knowledge.index_code_files(db, region.id, projects)
    code_index.index_region(db, region.id)

    # Default runtime/model selection. Keep an existing user choice.
    setting = db.query(AppSetting).filter_by(key="default_runtime_model").one_or_none()
    if setting is None:
        runtime_key, model_key = runtimes.preferred_runtime_model()
        setting = AppSetting(
            key="default_runtime_model",
            value={"runtime_key": runtime_key, "model_key": model_key},
        )
        db.add(setting)
    db.commit()
    db.refresh(region)
    return region
