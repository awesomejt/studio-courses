"""Route tests for course chapters."""

from __future__ import annotations

import json

from app.models import Course, Organization, db

HEADERS = {"X-Organization": "default", "Content-Type": "application/json"}


def post_course(client, payload: dict | None = None) -> dict:
    body = {"title": "Chapter Host", "abbreviation": "CH"}
    body.update(payload or {})
    resp = client.post("/courses/", data=json.dumps(body), headers=HEADERS)
    assert resp.status_code == 201, resp.get_json()
    return resp.get_json()


def post_chapter(client, course_id: int, payload: dict) -> dict:
    resp = client.post(
        f"/courses/{course_id}/chapters",
        data=json.dumps(payload),
        headers=HEADERS,
    )
    assert resp.status_code == 201, resp.get_json()
    return resp.get_json()


def test_list_empty(client, default_org):
    course = post_course(client)
    resp = client.get(f"/courses/{course['id']}/chapters", headers=HEADERS)
    assert resp.status_code == 200
    assert resp.get_json() == []


def test_create_chapter_appends_position_and_path(client, default_org):
    course = post_course(client, {"title": "Git Going Fast", "abbreviation": "GGF"})

    chapter = post_chapter(client, course["id"], {"title": "Introduction"})

    assert chapter["title"] == "Introduction"
    assert chapter["slug"] == "introduction"
    assert chapter["position"] == 1
    assert chapter["path"] == "courses/git-going-fast/introduction"


def test_create_chapter_explicit_position(client, default_org):
    course = post_course(client)

    chapter = post_chapter(client, course["id"], {"title": "Second", "position": 2})

    assert chapter["position"] == 2


def test_create_chapter_duplicate_position(client, default_org):
    course = post_course(client)
    post_chapter(client, course["id"], {"title": "One", "position": 1})

    resp = client.post(
        f"/courses/{course['id']}/chapters",
        data=json.dumps({"title": "Duplicate", "position": 1}),
        headers=HEADERS,
    )
    assert resp.status_code == 409


def test_create_chapter_slug_collision(client, default_org):
    course = post_course(client)

    first = post_chapter(client, course["id"], {"title": "Setup"})
    second = post_chapter(client, course["id"], {"title": "Setup"})

    assert first["slug"] == "setup"
    assert second["slug"] == "setup-1"


def test_create_chapter_unknown_course(client, default_org):
    resp = client.post(
        "/courses/9999/chapters",
        data=json.dumps({"title": "Ghost"}),
        headers=HEADERS,
    )
    assert resp.status_code == 404


def test_create_chapter_requires_title(client, default_org):
    course = post_course(client)
    resp = client.post(
        f"/courses/{course['id']}/chapters",
        data=json.dumps({}),
        headers=HEADERS,
    )
    assert resp.status_code == 400


def test_get_chapter(client, default_org):
    course = post_course(client)
    chapter = post_chapter(client, course["id"], {"title": "Detail"})

    resp = client.get(f"/chapters/{chapter['id']}", headers=HEADERS)

    assert resp.status_code == 200
    assert resp.get_json()["id"] == chapter["id"]


def test_get_chapter_org_scoped(client, app, default_org):
    with app.app_context():
        other = Organization(key="other", display_name="Other")
        db.session.add(other)
        db.session.flush()
        course = Course(
            organization_id=other.id,
            title="Other Course",
            abbreviation="OTHER",
            slug="other-course",
        )
        db.session.add(course)
        db.session.flush()
        from app.models import Chapter

        chapter = Chapter(course_id=course.id, title="Other", slug="other", position=1)
        db.session.add(chapter)
        db.session.commit()
        chapter_id = chapter.id

    resp = client.get(f"/chapters/{chapter_id}", headers=HEADERS)
    assert resp.status_code == 404


def test_update_chapter_title_regenerates_slug(client, default_org):
    course = post_course(client)
    chapter = post_chapter(client, course["id"], {"title": "Old"})

    resp = client.put(
        f"/chapters/{chapter['id']}",
        data=json.dumps({"title": "New Title"}),
        headers=HEADERS,
    )
    data = resp.get_json()

    assert resp.status_code == 200
    assert data["title"] == "New Title"
    assert data["slug"] == "new-title"


def test_update_chapter_slug_collision(client, default_org):
    course = post_course(client)
    post_chapter(client, course["id"], {"title": "Existing"})
    chapter = post_chapter(client, course["id"], {"title": "Other"})

    resp = client.put(
        f"/chapters/{chapter['id']}",
        data=json.dumps({"title": "Existing"}),
        headers=HEADERS,
    )

    assert resp.status_code == 200
    assert resp.get_json()["slug"] == "existing-1"


def test_update_chapter_duplicate_position(client, default_org):
    course = post_course(client)
    post_chapter(client, course["id"], {"title": "One"})
    chapter = post_chapter(client, course["id"], {"title": "Two"})

    resp = client.put(
        f"/chapters/{chapter['id']}",
        data=json.dumps({"position": 1}),
        headers=HEADERS,
    )

    assert resp.status_code == 409


def test_delete_chapter_compacts_positions(client, default_org):
    course = post_course(client)
    first = post_chapter(client, course["id"], {"title": "One"})
    post_chapter(client, course["id"], {"title": "Two"})
    post_chapter(client, course["id"], {"title": "Three"})

    resp = client.delete(f"/chapters/{first['id']}", headers=HEADERS)

    assert resp.status_code == 204
    chapters = client.get(f"/courses/{course['id']}/chapters", headers=HEADERS).get_json()
    assert [chapter["position"] for chapter in chapters] == [1, 2]
    assert [chapter["title"] for chapter in chapters] == ["Two", "Three"]


def test_reorder_chapters(client, default_org):
    course = post_course(client)
    one = post_chapter(client, course["id"], {"title": "One"})
    two = post_chapter(client, course["id"], {"title": "Two"})
    three = post_chapter(client, course["id"], {"title": "Three"})

    resp = client.put(
        f"/courses/{course['id']}/chapters/order",
        data=json.dumps({"ids": [three["id"], one["id"], two["id"]]}),
        headers=HEADERS,
    )

    assert resp.status_code == 200
    chapters = client.get(f"/courses/{course['id']}/chapters", headers=HEADERS).get_json()
    assert [chapter["title"] for chapter in chapters] == ["Three", "One", "Two"]
    assert [chapter["position"] for chapter in chapters] == [1, 2, 3]


def test_reorder_requires_exact_ids(client, default_org):
    course = post_course(client)
    post_chapter(client, course["id"], {"title": "One"})

    resp = client.put(
        f"/courses/{course['id']}/chapters/order",
        data=json.dumps({"ids": [999]}),
        headers=HEADERS,
    )
    assert resp.status_code == 400


def test_chapter_mutations_record_audit(client, default_org):
    course = post_course(client)
    chapter = post_chapter(client, course["id"], {"title": "Audited"})

    resp = client.get(
        f"/audit/?entity_type=chapter&entity_id={chapter['id']}",
        headers=HEADERS,
    )
    events = resp.get_json()

    assert resp.status_code == 200
    assert len(events) == 1
    assert events[0]["action"] == "created"
