"""Migration support tests: migrated_from_id on import, by-source lookup."""

from __future__ import annotations

import json

HEADERS = {"X-Organization": "default", "Content-Type": "application/json"}


def _import(client, payload):
    if isinstance(payload, dict):
        payload = [payload]
    return client.post(
        "/courses/import",
        data=json.dumps(payload),
        headers=HEADERS,
    )


def _by_source(client, migrated_from_id):
    return client.get(
        f"/courses/by-source?migrated_from_id={migrated_from_id}",
        headers=HEADERS,
    )


# ---------------------------------------------------------------------------
# Import with migrated_from_id
# ---------------------------------------------------------------------------


def test_import_stores_migrated_from_id(client, default_org):
    resp = _import(client, {
        "title": "Old Course",
        "abbreviation": "OC",
        "migrated_from_id": "12345",
    })
    assert resp.status_code == 200, resp.get_json()
    result = resp.get_json()[0]
    assert result["action"] == "created"
    assert result["migrated_from_id"] == "12345"

    # Verify it's stored in extra.
    course = client.get(f"/courses/{result['id']}", headers=HEADERS).get_json()
    assert course["extra"]["migrated_from_id"] == "12345"


def test_import_migrated_from_id_not_required(client, default_org):
    resp = _import(client, {"title": "Normal", "abbreviation": "NRM"})
    assert resp.status_code == 200
    result = resp.get_json()[0]
    assert "migrated_from_id" not in result


def test_import_migrated_from_id_survives_update(client, default_org):
    """Re-importing (idempotent) preserves migrated_from_id."""
    _import(client, {"title": "T", "abbreviation": "TT", "migrated_from_id": "999"})
    resp = _import(client, {"title": "T Updated", "abbreviation": "TT", "migrated_from_id": "999"})
    assert resp.status_code == 200
    assert resp.get_json()[0]["action"] == "updated"
    assert resp.get_json()[0]["migrated_from_id"] == "999"


def test_import_extra_dict_still_works(client, default_org):
    """Callers can pass migrated_from_id nested inside extra{} directly."""
    resp = _import(client, {
        "title": "Via Extra",
        "abbreviation": "VE",
        "extra": {"migrated_from_id": "abc", "some_other": "val"},
    })
    assert resp.status_code == 200
    course_id = resp.get_json()[0]["id"]
    course = client.get(f"/courses/{course_id}", headers=HEADERS).get_json()
    assert course["extra"]["migrated_from_id"] == "abc"
    assert course["extra"]["some_other"] == "val"


# ---------------------------------------------------------------------------
# GET /courses/by-source
# ---------------------------------------------------------------------------


def test_by_source_finds_course(client, default_org):
    _import(client, {"title": "Migrated", "abbreviation": "MIG", "migrated_from_id": "old-42"})

    resp = _by_source(client, "old-42")
    assert resp.status_code == 200
    results = resp.get_json()
    assert len(results) == 1
    assert results[0]["abbreviation"] == "MIG"


def test_by_source_returns_empty_for_unknown(client, default_org):
    resp = _by_source(client, "does-not-exist")
    assert resp.status_code == 200
    assert resp.get_json() == []


def test_by_source_missing_param(client, default_org):
    resp = client.get("/courses/by-source", headers=HEADERS)
    assert resp.status_code == 400


def test_by_source_org_scoped(client, default_org):
    """Courses from another org are not returned."""
    _import(client, {"title": "Cross Org", "abbreviation": "CROSS", "migrated_from_id": "xorg-1"})

    # Query with a different org header — should find nothing.
    other_headers = {"X-Organization": "other-org", "Content-Type": "application/json"}
    resp = client.get("/courses/by-source?migrated_from_id=xorg-1", headers=other_headers)
    assert resp.status_code in (200, 404)
    if resp.status_code == 200:
        assert resp.get_json() == []
