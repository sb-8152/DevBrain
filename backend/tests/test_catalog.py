"""Product-tree maintenance, guards, and label maintenance."""
from __future__ import annotations

from app import config
from app.db import SessionLocal
from app.models import Project

DEV = {"X-User": "dev"}
DELIVERY = {"X-User": "delivery"}


def _tree(client):
    response = client.get("/api/regions", headers=DEV)
    region_id = response.json()[0]["id"]
    tree = client.get(f"/api/regions/{region_id}/product-tree", headers=DEV)
    assert tree.status_code == 200, tree.text
    return tree.json()


def test_product_tree_admin_crud_and_guards(client):
    tree = _tree(client)
    platform = next(app for app in tree["applications"] if app["type"] == "PLATFORM")
    assert client.post(
        "/api/product-tree/applications",
        headers=DEV,
        json={"name": "catalog-admin-app", "type": "BUSINESS", "description": "test"},
    ).status_code == 200
    assert client.post(
        "/api/product-tree/applications",
        headers=DELIVERY,
        json={"name": "forbidden-app", "type": "BUSINESS"},
    ).status_code == 403

    tree = _tree(client)
    new_app = next(app for app in tree["applications"] if app["name"] == "catalog-admin-app")
    project_name = "catalog-admin-project"
    created_project = client.post(
        "/api/product-tree/projects",
        headers=DEV,
        json={
            "application_id": new_app["id"],
            "name": project_name,
            "description": "starter repository",
            "language": "python",
        },
    )
    assert created_project.status_code == 200, created_project.text
    tree = created_project.json()
    new_app = next(app for app in tree["applications"] if app["name"] == "catalog-admin-app")
    project = next(item for item in new_app["projects"] if item["name"] == project_name)
    repo = config.REPOS_DIR / project_name
    assert (repo / "tests" / "test_smoke.py").is_file()

    tree = _tree(client)
    new_app = next(app for app in tree["applications"] if app["name"] == "catalog-admin-app")
    created_extension = client.post(
        "/api/product-tree/extension-points",
        headers=DEV,
        json={
            "application_id": new_app["id"],
            "key": "catalog.test_rule",
            "description": "test extension",
        },
    )
    assert created_extension.status_code == 200, created_extension.text
    tree = created_extension.json()
    new_app = next(app for app in tree["applications"] if app["name"] == "catalog-admin-app")
    extension = new_app["extension_points"][0]

    tree = client.post(
        "/api/product-tree/dependencies",
        headers=DEV,
        json={
            "source_application_id": new_app["id"],
            "target_application_id": platform["id"],
            "kind": "DEPENDS_ON",
        },
    ).json()
    new_app = next(app for app in tree["applications"] if app["name"] == "catalog-admin-app")
    dependency = new_app["depends_on"][0]

    feature = client.post(
        "/api/requirement-hub/features",
        headers=DELIVERY,
        json={
            "title": "维护测试需求",
            "product_refs": [
                {"ref_type": "PROJECT", "ref_id": project["id"]},
                {"ref_type": "EXTENSION_POINT", "ref_id": extension["id"]},
            ],
        },
    )
    assert feature.status_code == 200, feature.text
    feature_id = feature.json()["id"]

    renamed = client.patch(
        f"/api/product-tree/applications/{new_app['id']}",
        headers=DEV,
        json={"name": "catalog-admin-app-renamed", "description": "renamed"},
    )
    assert renamed.status_code == 200, renamed.text
    detail = client.get(f"/api/requirement-hub/features/{feature_id}", headers=DELIVERY).json()
    refs = {item["ref_type"]: item for item in detail["product_refs"]}
    assert refs["PROJECT"]["parent_label"] == "catalog-admin-app-renamed"
    assert refs["EXTENSION_POINT"]["parent_label"] == "catalog-admin-app-renamed"

    renamed_app = next(
        app
        for app in _tree(client)["applications"]
        if app["name"] == "catalog-admin-app-renamed"
    )
    blocked_app = client.delete(
        f"/api/product-tree/applications/{renamed_app['id']}", headers=DEV
    )
    assert blocked_app.status_code == 400
    assert "工程" in blocked_app.json()["detail"]

    client.patch(
        f"/api/requirement-hub/features/{feature_id}",
        headers=DELIVERY,
        json={"product_refs": []},
    )
    deleted_dependency = client.delete(
        f"/api/product-tree/dependencies/{dependency['id']}", headers=DEV
    )
    assert deleted_dependency.status_code == 200
    deleted_extension = client.delete(
        f"/api/product-tree/extension-points/{extension['id']}", headers=DEV
    )
    assert deleted_extension.status_code == 200
    deleted_project = client.delete(
        f"/api/product-tree/projects/{project['id']}", headers=DEV
    )
    assert deleted_project.status_code == 200
    assert not repo.exists()
    with SessionLocal() as db:
        assert db.query(Project).filter_by(name=project_name).one_or_none() is None
    deleted_app = client.delete(
        f"/api/product-tree/applications/{renamed_app['id']}", headers=DEV
    )
    assert deleted_app.status_code == 200
    assert all(
        app["id"] != renamed_app["id"]
        for app in deleted_app.json()["applications"]
    )


def test_project_delete_is_blocked_by_feature_reference(client):
    tree = _tree(client)
    app = tree["applications"][0]
    project_name = "catalog-ref-project"
    created = client.post(
        "/api/product-tree/projects",
        headers=DEV,
        json={"application_id": app["id"], "name": project_name, "language": "javascript"},
    )
    assert created.status_code == 200, created.text
    created_tree = created.json()
    project = next(
        item
        for application in created_tree["applications"]
        for item in application["projects"]
        if item["name"] == project_name
    )
    feature = client.post(
        "/api/requirement-hub/features",
        headers=DELIVERY,
        json={
            "title": "工程引用阻止删除",
            "product_refs": [{"ref_type": "PROJECT", "ref_id": project["id"]}],
        },
    )
    assert feature.status_code == 200
    blocked = client.delete(f"/api/product-tree/projects/{project['id']}", headers=DEV)
    assert blocked.status_code == 400
    assert "需求功能引用" in blocked.json()["detail"]
