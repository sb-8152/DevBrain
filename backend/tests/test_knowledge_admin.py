"""Knowledge-asset maintenance API tests."""
from __future__ import annotations

DEV = {"X-User": "dev"}
DELIVERY = {"X-User": "delivery"}


def test_knowledge_manual_entry_crud_and_search(client):
    created = client.post(
        "/api/knowledge/entries",
        headers=DEV,
        json={
            "title": "手工维护知识",
            "content": "这是一条由研发空间手工维护的业务知识。",
            "kind": "MANUAL",
        },
    )
    assert created.status_code == 200, created.text
    entry = created.json()
    assert entry["kind"] == "MANUAL"
    assert entry["source_type"] == "MANUAL"

    search = client.get(
        "/api/knowledge/search",
        params={"q": "手工维护知识"},
        headers=DEV,
    )
    assert search.status_code == 200
    assert any(item["id"] == entry["id"] for item in search.json())

    updated = client.patch(
        f"/api/knowledge/entries/{entry['id']}",
        headers=DEV,
        json={"title": "更新后的手工知识", "content": "更新后的内容可以检索。"},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["title"] == "更新后的手工知识"

    deleted = client.delete(f"/api/knowledge/entries/{entry['id']}", headers=DEV)
    assert deleted.status_code == 200
    search_after = client.get(
        "/api/knowledge/search",
        params={"q": "更新后的内容"},
        headers=DEV,
    )
    assert all(item["id"] != entry["id"] for item in search_after.json())


def test_generated_knowledge_is_readonly_and_delivery_cannot_maintain(client):
    feature_entries = client.get(
        "/api/knowledge/search",
        params={"kind": "REQUIREMENT_FEATURE", "limit": 5},
        headers=DEV,
    )
    assert feature_entries.status_code == 200
    target = feature_entries.json()[0]
    blocked = client.patch(
        f"/api/knowledge/entries/{target['id']}",
        headers=DEV,
        json={"title": "不应修改"},
    )
    assert blocked.status_code == 400
    assert "不能在此维护" in blocked.json()["detail"]

    assert (
        client.post(
            "/api/knowledge/entries",
            headers=DELIVERY,
            json={"title": "交付不可维护", "content": "x", "kind": "MANUAL"},
        ).status_code
        == 403
    )
