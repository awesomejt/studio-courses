"""Route tests for lesson asset progress."""

from __future__ import annotations

import json

from app.models import Chapter, Course, Lesson, LessonAsset, Organization, db

HEADERS = {"X-Organization": "default", "Content-Type": "application/json"}


def create_lesson(app, org_id: int, *, title: str = "Lesson") -> int:
    with app.app_context():
        course = Course(
            organization_id=org_id,
            title=f"{title} Course",
            abbreviation=title[:10].upper(),
            slug=f"{title.lower()}-course",
        )
        db.session.add(course)
        db.session.flush()
        chapter = Chapter(course_id=course.id, title="Chapter", slug="chapter", position=1)
        db.session.add(chapter)
        db.session.flush()
        lesson = Lesson(chapter_id=chapter.id, title=title, slug=title.lower(), position=1)
        db.session.add(lesson)
        db.session.commit()
        return lesson.id


def test_asset_list_empty(client, app, default_org):
    lesson_id = create_lesson(app, default_org)

    resp = client.get(f"/lessons/{lesson_id}/assets", headers=HEADERS)

    assert resp.status_code == 200
    assert resp.get_json() == []


def test_asset_upsert_create(client, app, default_org):
    lesson_id = create_lesson(app, default_org)

    resp = client.put(
        f"/lessons/{lesson_id}/assets/script",
        data=json.dumps({"state": "in_progress", "notes": "drafting"}),
        headers=HEADERS,
    )
    data = resp.get_json()

    assert resp.status_code == 200
    assert data["lesson_id"] == lesson_id
    assert data["asset_type"] == "script"
    assert data["state"] == "in_progress"
    assert data["notes"] == "drafting"


def test_asset_upsert_update(client, app, default_org):
    lesson_id = create_lesson(app, default_org)
    client.put(
        f"/lessons/{lesson_id}/assets/titles",
        data=json.dumps({"state": "not_started"}),
        headers=HEADERS,
    )

    resp = client.put(
        f"/lessons/{lesson_id}/assets/titles",
        data=json.dumps({"state": "done", "notes": "ready"}),
        headers=HEADERS,
    )

    assert resp.status_code == 200
    assert resp.get_json()["state"] == "done"
    assert resp.get_json()["notes"] == "ready"


def test_asset_list_populated(client, app, default_org):
    lesson_id = create_lesson(app, default_org)
    with app.app_context():
        db.session.add(LessonAsset(lesson_id=lesson_id, asset_type="script", state="done"))
        db.session.add(
            LessonAsset(lesson_id=lesson_id, asset_type="titles", state="not_started")
        )
        db.session.commit()

    resp = client.get(f"/lessons/{lesson_id}/assets", headers=HEADERS)

    assert resp.status_code == 200
    assert {row["asset_type"] for row in resp.get_json()} == {"script", "titles"}


def test_asset_invalid_type(client, app, default_org):
    lesson_id = create_lesson(app, default_org)

    resp = client.put(
        f"/lessons/{lesson_id}/assets/bogus",
        data=json.dumps({"state": "done"}),
        headers=HEADERS,
    )

    assert resp.status_code == 400


def test_asset_invalid_state(client, app, default_org):
    lesson_id = create_lesson(app, default_org)

    resp = client.put(
        f"/lessons/{lesson_id}/assets/script",
        data=json.dumps({"state": "bogus"}),
        headers=HEADERS,
    )

    assert resp.status_code == 400


def test_asset_lesson_not_found(client, default_org):
    resp = client.get("/lessons/9999/assets", headers=HEADERS)
    assert resp.status_code == 404


def test_asset_org_scoped(client, app, default_org):
    with app.app_context():
        other = Organization(key="other", display_name="Other")
        db.session.add(other)
        db.session.flush()
        other_id = other.id
    lesson_id = create_lesson(app, other_id, title="Other")

    resp = client.get(f"/lessons/{lesson_id}/assets", headers=HEADERS)

    assert resp.status_code == 404


def test_asset_update_records_audit(client, app, default_org):
    lesson_id = create_lesson(app, default_org)

    client.put(
        f"/lessons/{lesson_id}/assets/script",
        data=json.dumps({"state": "done"}),
        headers=HEADERS,
    )
    resp = client.get(
        f"/audit/?entity_type=lesson_asset&entity_id={lesson_id}/script",
        headers=HEADERS,
    )
    events = resp.get_json()

    assert resp.status_code == 200
    assert len(events) == 1
    assert events[0]["action"] == "updated"
