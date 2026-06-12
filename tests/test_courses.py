"""Route tests for course CRUD and progress."""

from __future__ import annotations

import json

from app.models import Chapter, Course, Lesson, LessonAsset, Organization, db

HEADERS = {"X-Organization": "default", "Content-Type": "application/json"}


def post_course(client, payload: dict) -> dict:
    resp = client.post("/courses/", data=json.dumps(payload), headers=HEADERS)
    assert resp.status_code == 201, resp.get_json()
    return resp.get_json()


def test_list_empty(client, default_org):
    resp = client.get("/courses/", headers=HEADERS)
    assert resp.status_code == 200
    assert resp.get_json() == []


def test_list_org_scoped(client, app, default_org):
    with app.app_context():
        other = Organization(key="other", display_name="Other")
        db.session.add(other)
        db.session.flush()
        db.session.add(
            Course(
                organization_id=other.id,
                title="Other Course",
                abbreviation="OTHER",
                slug="other-course",
            )
        )
        db.session.commit()

    resp = client.get("/courses/", headers=HEADERS)
    assert resp.status_code == 200
    assert resp.get_json() == []


def test_create_basic(client, default_org):
    course = post_course(client, {"title": "Git Going Fast", "abbreviation": "GGF"})

    assert course["title"] == "Git Going Fast"
    assert course["abbreviation"] == "GGF"
    assert course["slug"] == "git-going-fast"
    assert course["status"] == "planning"
    assert course["target_platform"] == "udemy"
    assert course["relative_path"] == "courses/git-going-fast"


def test_create_missing_title(client, default_org):
    resp = client.post(
        "/courses/",
        data=json.dumps({"abbreviation": "MISS"}),
        headers=HEADERS,
    )
    assert resp.status_code == 400


def test_create_missing_abbreviation(client, default_org):
    resp = client.post(
        "/courses/",
        data=json.dumps({"title": "Missing Abbreviation"}),
        headers=HEADERS,
    )
    assert resp.status_code == 400


def test_create_duplicate_abbreviation(client, default_org):
    post_course(client, {"title": "One", "abbreviation": "DUP"})
    resp = client.post(
        "/courses/",
        data=json.dumps({"title": "Two", "abbreviation": "DUP"}),
        headers=HEADERS,
    )
    assert resp.status_code == 409


def test_create_slug_collision(client, default_org):
    c1 = post_course(client, {"title": "Collision", "abbreviation": "C1"})
    c2 = post_course(client, {"title": "Collision", "abbreviation": "C2"})
    assert c1["slug"] == "collision"
    assert c2["slug"] == "collision-1"


def test_list_filters_and_search(client, default_org):
    post_course(
        client,
        {
            "title": "Python Pro",
            "abbreviation": "PY",
            "status": "in_production",
            "category": "programming",
            "target_platform": "udemy",
        },
    )
    post_course(
        client,
        {
            "title": "Watercolor Basics",
            "abbreviation": "ART",
            "category": "art",
            "target_platform": "skillshare",
        },
    )

    resp = client.get(
        "/courses/?status=in_production&category=programming&platform=udemy&q=py",
        headers=HEADERS,
    )
    data = resp.get_json()
    assert resp.status_code == 200
    assert len(data) == 1
    assert data[0]["abbreviation"] == "PY"


def test_list_invalid_status(client, default_org):
    resp = client.get("/courses/?status=bogus", headers=HEADERS)
    assert resp.status_code == 400


def test_get_course(client, default_org):
    course = post_course(client, {"title": "Detail", "abbreviation": "DET"})
    resp = client.get(f"/courses/{course['id']}", headers=HEADERS)
    assert resp.status_code == 200
    assert resp.get_json()["id"] == course["id"]


def test_get_not_found(client, default_org):
    resp = client.get("/courses/9999", headers=HEADERS)
    assert resp.status_code == 404


def test_update_course(client, default_org):
    course = post_course(client, {"title": "Original", "abbreviation": "ORIG"})
    resp = client.put(
        f"/courses/{course['id']}",
        data=json.dumps(
            {
                "title": "Updated",
                "abbreviation": "UPD",
                "status": "in_production",
                "category": "dev",
            }
        ),
        headers=HEADERS,
    )
    data = resp.get_json()

    assert resp.status_code == 200
    assert data["title"] == "Updated"
    assert data["abbreviation"] == "UPD"
    assert data["slug"] == "updated"
    assert data["relative_path"] == "courses/updated"
    assert data["status"] == "in_production"


def test_update_duplicate_abbreviation(client, default_org):
    post_course(client, {"title": "One", "abbreviation": "ONE"})
    two = post_course(client, {"title": "Two", "abbreviation": "TWO"})

    resp = client.put(
        f"/courses/{two['id']}",
        data=json.dumps({"abbreviation": "ONE"}),
        headers=HEADERS,
    )
    assert resp.status_code == 409


def test_update_invalid_status(client, default_org):
    course = post_course(client, {"title": "Invalid Status", "abbreviation": "BAD"})
    resp = client.put(
        f"/courses/{course['id']}",
        data=json.dumps({"status": "bogus"}),
        headers=HEADERS,
    )
    assert resp.status_code == 400


def test_delete_course(client, default_org):
    course = post_course(client, {"title": "Delete Me", "abbreviation": "DEL"})
    resp = client.delete(f"/courses/{course['id']}", headers=HEADERS)
    assert resp.status_code == 204
    assert client.get(f"/courses/{course['id']}", headers=HEADERS).status_code == 404


def test_delete_published_guard(client, default_org):
    course = post_course(client, {"title": "Published", "abbreviation": "PUB"})
    client.put(
        f"/courses/{course['id']}",
        data=json.dumps({"status": "published"}),
        headers=HEADERS,
    )
    resp = client.delete(f"/courses/{course['id']}", headers=HEADERS)
    assert resp.status_code == 409


def test_archive_course(client, default_org):
    course = post_course(client, {"title": "Archive Me", "abbreviation": "ARC"})
    resp = client.post(f"/courses/{course['id']}/archive", headers=HEADERS)
    assert resp.status_code == 200
    assert resp.get_json()["status"] == "archived"


def test_progress_route(client, app, default_org):
    with app.app_context():
        course = Course(
            organization_id=default_org,
            title="Progress Course",
            abbreviation="PROG",
            slug="progress-course",
        )
        db.session.add(course)
        db.session.flush()

        chapter = Chapter(course_id=course.id, title="Intro", slug="intro", position=1)
        db.session.add(chapter)
        db.session.flush()

        done = Lesson(
            chapter_id=chapter.id,
            title="Done",
            slug="done",
            position=1,
            status="completed",
        )
        draft = Lesson(
            chapter_id=chapter.id,
            title="Draft",
            slug="draft",
            position=2,
            status="planning",
        )
        db.session.add_all([done, draft])
        db.session.flush()
        db.session.add(LessonAsset(lesson_id=done.id, asset_type="script", state="done"))
        db.session.add(
            LessonAsset(lesson_id=draft.id, asset_type="script", state="not_started")
        )
        db.session.commit()
        course_id = course.id

    resp = client.get(f"/courses/{course_id}/progress", headers=HEADERS)
    data = resp.get_json()

    assert resp.status_code == 200
    assert data["course_id"] == course_id
    assert data["lessons_complete"] == 1
    assert data["lessons_total"] == 2
    assert data["chapters"][0]["lessons_complete"] == 1


def test_course_mutations_record_audit(client, default_org):
    course = post_course(client, {"title": "Audited", "abbreviation": "AUD"})

    resp = client.get(
        f"/audit/?entity_type=course&entity_id={course['id']}",
        headers=HEADERS,
    )
    events = resp.get_json()

    assert resp.status_code == 200
    assert len(events) == 1
    assert events[0]["action"] == "created"
