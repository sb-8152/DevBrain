"""Maintenance operations for the product tree (applications/projects/edges)."""
from __future__ import annotations

import json
import os
import re
import shutil
import stat
import tempfile
from pathlib import Path

from sqlalchemy.orm import Session

from . import code_index, config, gitops
from .models import (
    Application,
    ApplicationDependency,
    Branch,
    CodeCall,
    CodeIndexFile,
    CodeSymbol,
    Deployment,
    EmbeddingVector,
    ExtensionPoint,
    FeatureProductReference,
    KnowledgeEntry,
    Project,
)


class CatalogError(ValueError):
    pass


_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$")
_KEY_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,199}$")
_BRANCH_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,79}$")
_APP_TYPES = {"PLATFORM", "BUSINESS", "CUSTOM"}
_LANGUAGES = {"python": "pytest -q", "javascript": "node --test"}


def _app(db: Session, region_id: int, application_id: int) -> Application:
    application = (
        db.query(Application)
        .filter_by(id=application_id, region_id=region_id)
        .one_or_none()
    )
    if application is None:
        raise CatalogError("应用不存在或不属于当前大区")
    return application


def _project(db: Session, region_id: int, project_id: int) -> Project:
    project = (
        db.query(Project)
        .join(Application)
        .filter(Project.id == project_id, Application.region_id == region_id)
        .one_or_none()
    )
    if project is None:
        raise CatalogError("工程不存在或不属于当前大区")
    return project


def _extension(db: Session, region_id: int, extension_id: int) -> ExtensionPoint:
    extension = (
        db.query(ExtensionPoint)
        .join(Application)
        .filter(ExtensionPoint.id == extension_id, Application.region_id == region_id)
        .one_or_none()
    )
    if extension is None:
        raise CatalogError("扩展点不存在或不属于当前大区")
    return extension


def _clean_name(value: str, label: str) -> str:
    name = (value or "").strip()
    if not _NAME_RE.fullmatch(name):
        raise CatalogError(
            f"{label}只能包含字母、数字、点、下划线和连字符，且不能包含路径分隔符"
        )
    return name


def _clean_application_name(value: str) -> str:
    name = (value or "").strip()
    if not name:
        raise CatalogError("应用名称不能为空")
    if len(name) > 200:
        raise CatalogError("应用名称过长")
    if any(ord(char) < 32 for char in name):
        raise CatalogError("应用名称包含非法字符")
    return name


def _clean_branch(value: str) -> str:
    branch = (value or "").strip()
    if not branch:
        branch = "main"
    if not _BRANCH_RE.fullmatch(branch) or ".." in branch or branch.endswith("/"):
        raise CatalogError("默认分支名称不合法")
    return branch


def _clean_language(value: str) -> str:
    language = (value or "").strip().lower()
    if language not in _LANGUAGES:
        raise CatalogError("仅支持 python 或 javascript 工程")
    return language


def _clean_test_command(value: str | None, language: str) -> str:
    command = (value or "").strip()
    if not command:
        command = _LANGUAGES[language]
    if len(command) > 500:
        raise CatalogError("测试命令过长")
    return command


def _reference_ids(db: Session, ref_type: str, ids: list[int]) -> int:
    if not ids:
        return 0
    return (
        db.query(FeatureProductReference)
        .filter(
            FeatureProductReference.ref_type == ref_type,
            FeatureProductReference.ref_id.in_(ids),
        )
        .count()
    )


def _app_reference_count(db: Session, application: Application) -> int:
    project_ids = [
        row[0]
        for row in db.query(Project.id).filter_by(application_id=application.id).all()
    ]
    extension_ids = [
        row[0]
        for row in db.query(ExtensionPoint.id)
        .filter_by(application_id=application.id)
        .all()
    ]
    return (
        _reference_ids(db, "APPLICATION", [application.id])
        + _reference_ids(db, "PROJECT", project_ids)
        + _reference_ids(db, "EXTENSION_POINT", extension_ids)
    )


def _remove_tree(path: Path) -> None:
    def onexc(func, target, _exc):  # type: ignore[no-untyped-def]
        os.chmod(target, stat.S_IWRITE)
        func(target)

    if path.exists():
        shutil.rmtree(path, onexc=onexc)


def _starter_files(name: str, language: str) -> dict[str, str]:
    if language == "python":
        return {
            "README.md": f"# {name}\n\nCreated from the DevBrain product-tree maintenance UI.\n",
            ".gitignore": "__pycache__/\n*.pyc\n.pytest_cache/\n",
            "tests/test_smoke.py": "def test_project_smoke():\n    assert True\n",
        }
    package = {
        "name": name,
        "private": True,
        "type": "module",
        "scripts": {"test": "node --test"},
    }
    return {
        "README.md": f"# {name}\n\nCreated from the DevBrain product-tree maintenance UI.\n",
        ".gitignore": "node_modules/\n",
        "package.json": json.dumps(package, ensure_ascii=False, indent=2) + "\n",
        "test/smoke.test.js": (
            "import test from 'node:test'\n"
            "import assert from 'node:assert/strict'\n"
            "\n"
            "test('project smoke', () => {\n"
            "  assert.equal(1 + 1, 2)\n"
            "})\n"
        ),
    }


def _create_starter_repo(name: str, language: str, branch: str) -> tuple[Path, Path]:
    repo_dir = config.REPOS_DIR / name
    remote_dir = config.REMOTES_DIR / f"{name}.git"
    if repo_dir.exists() or remote_dir.exists():
        raise CatalogError("同名工程目录或远端目录已存在，请先确认或清理旧数据")
    config.REPOS_DIR.mkdir(parents=True, exist_ok=True)
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    try:
        with tempfile.TemporaryDirectory(
            prefix="devbrain-starter-", dir=str(config.DATA_DIR)
        ) as temporary:
            source = Path(temporary)
            for relative, content in _starter_files(name, language).items():
                path = source / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(content, encoding="utf-8")
            gitops.init_repo_with_remote(source, repo_dir, remote_dir, branch)
    except Exception as exc:
        _remove_tree(repo_dir)
        _remove_tree(remote_dir)
        raise CatalogError(f"无法初始化工程仓库：{exc}") from exc
    return repo_dir, remote_dir


def create_application(db: Session, region_id: int, payload) -> Application:
    name = _clean_application_name(payload.name)
    if payload.type not in _APP_TYPES:
        raise CatalogError("应用类型必须是 PLATFORM、BUSINESS 或 CUSTOM")
    if (
        db.query(Application)
        .filter_by(region_id=region_id, name=name)
        .one_or_none()
        is not None
    ):
        raise CatalogError(f"当前大区已存在同名应用：{name}")
    application = Application(
        region_id=region_id,
        name=name,
        type=payload.type,
        description=payload.description or "",
        sort_order=int(payload.sort_order or 0),
    )
    db.add(application)
    db.flush()
    return application


def update_application(db: Session, region_id: int, application_id: int, payload) -> Application:
    application = _app(db, region_id, application_id)
    old_name = application.name
    if payload.name is not None:
        name = _clean_application_name(payload.name)
        duplicate = (
            db.query(Application)
            .filter(
                Application.region_id == region_id,
                Application.name == name,
                Application.id != application.id,
            )
            .one_or_none()
        )
        if duplicate is not None:
            raise CatalogError(f"当前大区已存在同名应用：{name}")
        application.name = name
    if payload.type is not None:
        if payload.type not in _APP_TYPES:
            raise CatalogError("应用类型必须是 PLATFORM、BUSINESS 或 CUSTOM")
        application.type = payload.type
    if payload.description is not None:
        application.description = payload.description
    if payload.sort_order is not None:
        application.sort_order = int(payload.sort_order)
    if application.name != old_name:
        project_ids = [
            row[0]
            for row in db.query(Project.id).filter_by(application_id=application.id).all()
        ]
        extension_ids = [
            row[0]
            for row in db.query(ExtensionPoint.id)
            .filter_by(application_id=application.id)
            .all()
        ]
        db.query(FeatureProductReference).filter(
            FeatureProductReference.ref_type == "APPLICATION",
            FeatureProductReference.ref_id == application.id,
        ).update({FeatureProductReference.label: application.name}, synchronize_session=False)
        if project_ids:
            db.query(FeatureProductReference).filter(
                FeatureProductReference.ref_type == "PROJECT",
                FeatureProductReference.ref_id.in_(project_ids),
            ).update(
                {FeatureProductReference.parent_label: application.name},
                synchronize_session=False,
            )
        if extension_ids:
            db.query(FeatureProductReference).filter(
                FeatureProductReference.ref_type == "EXTENSION_POINT",
                FeatureProductReference.ref_id.in_(extension_ids),
            ).update(
                {FeatureProductReference.parent_label: application.name},
                synchronize_session=False,
            )
    db.flush()
    return application


def delete_application(db: Session, region_id: int, application_id: int) -> None:
    application = _app(db, region_id, application_id)
    if db.query(Project).filter_by(application_id=application.id).count():
        raise CatalogError("应用下仍有工程，请先删除或迁移工程")
    if db.query(ExtensionPoint).filter_by(application_id=application.id).count():
        raise CatalogError("应用下仍有扩展点，请先删除扩展点")
    if (
        db.query(ApplicationDependency)
        .filter(
            (ApplicationDependency.source_application_id == application.id)
            | (ApplicationDependency.target_application_id == application.id)
        )
        .count()
    ):
        raise CatalogError("应用仍参与依赖关系，请先删除相关依赖")
    if _app_reference_count(db, application):
        raise CatalogError("应用被需求功能引用，不能删除；请先移除需求中的产品树引用")
    db.delete(application)
    db.flush()


def create_project(db: Session, region_id: int, payload) -> Project:
    application = _app(db, region_id, payload.application_id)
    name = _clean_name(payload.name, "工程名称")
    if db.query(Project).filter_by(name=name).one_or_none() is not None:
        raise CatalogError(f"工程名称已存在：{name}")
    language = _clean_language(payload.language or "python")
    branch = _clean_branch(payload.default_branch)
    test_command = _clean_test_command(payload.test_command, language)
    repo_dir, remote_dir = _create_starter_repo(name, language, branch)
    try:  # repo/remote exist now; roll them back if the DB insert fails
        project = Project(
            application_id=application.id,
            name=name,
            description=payload.description or "",
            repo_path=repo_dir.resolve().as_posix(),
            remote_path=remote_dir.resolve().as_posix(),
            default_branch=branch,
            language=language,
            test_command=test_command,
        )
        db.add(project)
        db.flush()
        try:
            code_index.index_project(db, project)
        except Exception:
            pass
        return project
    except Exception:
        _remove_tree(repo_dir)
        _remove_tree(remote_dir)
        raise


def update_project(db: Session, region_id: int, project_id: int, payload) -> Project:
    project = _project(db, region_id, project_id)
    if payload.description is not None:
        project.description = payload.description
    if payload.language is not None:
        project.language = _clean_language(payload.language)
    if payload.test_command is not None:
        project.test_command = _clean_test_command(
            payload.test_command, project.language
        )
    if payload.default_branch is not None:
        branch = _clean_branch(payload.default_branch)
        repo = Path(project.repo_path)
        if repo.exists():
            try:
                exists = gitops.branch_exists(repo, branch)
            except gitops.GitError as exc:
                raise CatalogError(f"无法检查工程分支：{exc}") from exc
            if not exists:
                raise CatalogError(f"仓库中不存在分支：{branch}")
        project.default_branch = branch
    db.flush()
    return project


def _delete_code_assets(db: Session, project: Project) -> None:
    code_entries = (
        db.query(KnowledgeEntry)
        .filter_by(project_id=project.id, kind="CODE")
        .all()
    )
    entry_ids = [entry.id for entry in code_entries]
    if entry_ids:
        db.query(EmbeddingVector).filter(
            EmbeddingVector.target_type == "KNOWLEDGE",
            EmbeddingVector.target_id.in_(entry_ids),
        ).delete(synchronize_session=False)
    db.query(EmbeddingVector).filter(EmbeddingVector.project_id == project.id).delete(
        synchronize_session=False
    )
    if entry_ids:
        db.query(KnowledgeEntry).filter(
            KnowledgeEntry.id.in_(entry_ids),
            KnowledgeEntry.source_type == "CODE_FILE",
        ).delete(synchronize_session=False)
    db.query(CodeCall).filter_by(project_id=project.id).delete(synchronize_session=False)
    db.query(CodeSymbol).filter_by(project_id=project.id).delete(synchronize_session=False)
    db.query(CodeIndexFile).filter_by(project_id=project.id).delete(synchronize_session=False)


def delete_project(db: Session, region_id: int, project_id: int) -> None:
    project = _project(db, region_id, project_id)
    if _reference_ids(db, "PROJECT", [project.id]):
        raise CatalogError("工程被需求功能引用，不能删除；请先移除需求中的产品树引用")
    if db.query(Branch).filter_by(project_id=project.id).count():
        raise CatalogError("工程仍有研发分支记录，不能删除")
    if db.query(Deployment).filter_by(project_id=project.id).count():
        raise CatalogError("工程仍有部署记录，不能删除")
    repo = Path(project.repo_path)
    remote = Path(project.remote_path)
    _delete_code_assets(db, project)
    db.delete(project)
    db.flush()
    for path in (repo, remote):
        try:
            resolved = path.resolve()
            if resolved.is_relative_to(config.REPOS_DIR.resolve()) or resolved.is_relative_to(
                config.REMOTES_DIR.resolve()
            ):
                _remove_tree(resolved)
        except OSError:
            pass


def create_extension_point(db: Session, region_id: int, payload) -> ExtensionPoint:
    application = _app(db, region_id, payload.application_id)
    key = (payload.key or "").strip()
    if not _KEY_RE.fullmatch(key):
        raise CatalogError("扩展点 key 只能包含字母、数字、点、下划线和连字符")
    if (
        db.query(ExtensionPoint)
        .filter_by(application_id=application.id, key=key)
        .one_or_none()
        is not None
    ):
        raise CatalogError(f"应用下已存在同名扩展点：{key}")
    extension = ExtensionPoint(
        application_id=application.id,
        key=key,
        description=payload.description or "",
    )
    db.add(extension)
    db.flush()
    return extension


def update_extension_point(db: Session, region_id: int, extension_id: int, payload) -> ExtensionPoint:
    extension = _extension(db, region_id, extension_id)
    old_key = extension.key
    if payload.key is not None:
        key = (payload.key or "").strip()
        if not _KEY_RE.fullmatch(key):
            raise CatalogError("扩展点 key 只能包含字母、数字、点、下划线和连字符")
        duplicate = (
            db.query(ExtensionPoint)
            .filter(
                ExtensionPoint.application_id == extension.application_id,
                ExtensionPoint.key == key,
                ExtensionPoint.id != extension.id,
            )
            .one_or_none()
        )
        if duplicate is not None:
            raise CatalogError(f"应用下已存在同名扩展点：{key}")
        extension.key = key
    if payload.description is not None:
        extension.description = payload.description
    if extension.key != old_key:
        db.query(FeatureProductReference).filter(
            FeatureProductReference.ref_type == "EXTENSION_POINT",
            FeatureProductReference.ref_id == extension.id,
        ).update({FeatureProductReference.label: extension.key}, synchronize_session=False)
    db.flush()
    return extension


def delete_extension_point(db: Session, region_id: int, extension_id: int) -> None:
    extension = _extension(db, region_id, extension_id)
    if _reference_ids(db, "EXTENSION_POINT", [extension.id]):
        raise CatalogError("扩展点被需求功能引用，不能删除；请先移除需求中的产品树引用")
    db.delete(extension)
    db.flush()


def create_dependency(db: Session, region_id: int, payload) -> ApplicationDependency:
    source = _app(db, region_id, payload.source_application_id)
    target = _app(db, region_id, payload.target_application_id)
    if source.id == target.id:
        raise CatalogError("应用不能依赖自身")
    if (
        db.query(ApplicationDependency)
        .filter_by(source_application_id=source.id, target_application_id=target.id)
        .one_or_none()
        is not None
    ):
        raise CatalogError("依赖关系已存在")
    kind = (payload.kind or "DEPENDS_ON").strip()
    if not kind or len(kind) > 64:
        raise CatalogError("依赖类型不合法")
    dependency = ApplicationDependency(
        source_application_id=source.id,
        target_application_id=target.id,
        kind=kind,
    )
    db.add(dependency)
    db.flush()
    return dependency


def delete_dependency(db: Session, region_id: int, dependency_id: int) -> None:
    dependency = db.get(ApplicationDependency, dependency_id)
    if dependency is None:
        raise CatalogError("依赖关系不存在")
    source = db.get(Application, dependency.source_application_id)
    if source is None or source.region_id != region_id:
        raise CatalogError("依赖关系不属于当前大区")
    db.delete(dependency)
    db.flush()
