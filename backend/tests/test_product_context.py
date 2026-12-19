"""Structured product-tree references and live requirement suggestions."""
from __future__ import annotations

from app import product_context
from app.db import SessionLocal
from app.models import FeatureProductReference, RequirementFeature

DEV = {"X-User": "dev"}
DELIVERY = {"X-User": "delivery"}


def _feature_payload(client):
    options = client.get("/api/requirement-hub/product-ref-options", headers=DELIVERY)
    assert options.status_code == 200, options.text
    return options.json()


def test_product_ref_catalog_is_minimal_and_available_to_delivery(client):
    options = _feature_payload(client)
    assert options["applications"]
    assert options["projects"]
    assert options["extension_points"]
    assert "depends_on" not in options["applications"][0]
    assert "test_command" not in options["projects"][0]
    region = client.get("/api/regions", headers=DELIVERY).json()[0]
    assert (
        client.get(
            f"/api/regions/{region['id']}/product-tree", headers=DELIVERY
        ).status_code
        == 403
    )


def test_create_and_patch_requirement_with_product_references(client):
    options = _feature_payload(client)
    application = options["applications"][0]
    project = options["projects"][0]
    extension = options["extension_points"][0]
    refs = [
        {"ref_type": "APPLICATION", "ref_id": application["id"]},
        {"ref_type": "PROJECT", "ref_id": project["id"]},
        {"ref_type": "EXTENSION_POINT", "ref_id": extension["id"]},
    ]
    response = client.post(
        "/api/requirement-hub/features",
        headers=DELIVERY,
        json={
            "title": "结构化产品引用示例",
            "description": "引用产品树。",
            "product_refs": refs,
        },
    )
    assert response.status_code == 200, response.text
    feature = response.json()
    assert len(feature["product_refs"]) == 3
    by_type = {item["ref_type"]: item for item in feature["product_refs"]}
    assert by_type["APPLICATION"]["label"] == application["name"]
    assert by_type["PROJECT"]["label"] == project["name"]
    assert by_type["PROJECT"]["parent_label"] == project["application_name"]
    assert by_type["EXTENSION_POINT"]["label"] == extension["key"]

    detail = client.get(
        f"/api/requirement-hub/features/{feature['id']}", headers=DELIVERY
    )
    assert detail.status_code == 200
    assert len(detail.json()["product_refs"]) == 3
    listed = client.get("/api/requirement-hub/features", headers=DELIVERY).json()
    listed_feature = next(item for item in listed if item["id"] == feature["id"])
    assert len(listed_feature["product_refs"]) == 3

    patched = client.patch(
        f"/api/requirement-hub/features/{feature['id']}",
        headers=DELIVERY,
        json={"product_refs": []},
    )
    assert patched.status_code == 200
    assert patched.json()["product_refs"] == []

    invalid = client.post(
        "/api/requirement-hub/features",
        headers=DELIVERY,
        json={
            "title": "非法产品引用",
            "product_refs": [{"ref_type": "PROJECT", "ref_id": 999999}],
        },
    )
    assert invalid.status_code == 400


def test_product_references_are_persisted_and_promptable(client):
    options = _feature_payload(client)
    app = options["applications"][0]
    response = client.post(
        "/api/requirement-hub/features",
        headers=DELIVERY,
        json={
            "title": "引用提示上下文",
            "description": "检查提示词。",
            "product_refs": [{"ref_type": "APPLICATION", "ref_id": app["id"]}],
        },
    )
    feature_id = response.json()["id"]
    with SessionLocal() as db:
        feature = db.get(RequirementFeature, feature_id)
        assert feature is not None
        refs = db.query(FeatureProductReference).filter_by(feature_id=feature.id).all()
        assert len(refs) == 1
        text = product_context.reference_prompt_text(db, feature)
        assert app["name"] in text
        assert "应用" in text


def test_live_similar_suggestions_are_region_scoped_and_have_feature_ids(client):
    response = client.get(
        "/api/requirement-hub/similar-suggestions",
        params={"q": "预约挂号优先级", "limit": 4},
        headers=DELIVERY,
    )
    assert response.status_code == 200, response.text
    items = response.json()
    assert items
    assert all(item["feature_code"].startswith("RH-") for item in items)
    assert all(isinstance(item["feature_id"], int) for item in items)
    assert all("code" not in item for item in items)
    assert (
        client.get(
            "/api/requirement-hub/similar-suggestions",
            params={"q": "a"},
            headers=DELIVERY,
        ).json()
        == []
    )

    excluded = client.get(
        "/api/requirement-hub/similar-suggestions",
        params={"q": "预约挂号优先级", "exclude_feature_code": "RH-1001"},
        headers=DELIVERY,
    )
    assert all(item["feature_code"] != "RH-1001" for item in excluded.json())
