"""Tree export and idempotent import tests, including legacy course.yaml shape."""

from __future__ import annotations

import json

HEADERS = {"X-Organization": "default", "Content-Type": "application/json"}


def post_course(client, payload: dict | None = None) -> dict:
    body = {"title": "Tree Course", "abbreviation": "TC"}
    body.update(payload or {})
    resp = client.post("/courses/", data=json.dumps(body), headers=HEADERS)
    assert resp.status_code == 201, resp.get_json()
    return resp.get_json()


def post_chapter(client, course_id: int, title: str) -> dict:
    resp = client.post(
        f"/courses/{course_id}/chapters",
        data=json.dumps({"title": title}),
        headers=HEADERS,
    )
    assert resp.status_code == 201, resp.get_json()
    return resp.get_json()


def post_lesson(client, chapter_id: int, payload: dict) -> dict:
    resp = client.post(
        f"/chapters/{chapter_id}/lessons",
        data=json.dumps(payload),
        headers=HEADERS,
    )
    assert resp.status_code == 201, resp.get_json()
    return resp.get_json()


# ---------------------------------------------------------------------------
# Export
# ---------------------------------------------------------------------------


def test_export_empty_course(client, default_org):
    course = post_course(client, {"title": "Empty", "abbreviation": "EM"})
    resp = client.get(f"/courses/{course['id']}/export", headers=HEADERS)
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["abbreviation"] == "EM"
    assert data["chapters"] == []


def test_export_full_tree(client, default_org):
    course = post_course(client, {"title": "Full Course", "abbreviation": "FC"})
    ch = post_chapter(client, course["id"], "Intro")
    post_lesson(client, ch["id"], {"title": "Welcome", "lesson_type": "presentation"})
    post_lesson(client, ch["id"], {"title": "Quiz 1", "lesson_type": "quiz"})

    resp = client.get(f"/courses/{course['id']}/export", headers=HEADERS)
    assert resp.status_code == 200
    data = resp.get_json()
    assert len(data["chapters"]) == 1
    assert data["chapters"][0]["title"] == "Intro"
    lessons = data["chapters"][0]["lessons"]
    assert len(lessons) == 2
    assert lessons[0]["title"] == "Welcome"
    assert lessons[1]["lesson_type"] == "quiz"
    # Each lesson should include its assets
    assert len(lessons[0]["assets"]) == 9


def test_export_not_found(client, default_org):
    resp = client.get("/courses/9999/export", headers=HEADERS)
    assert resp.status_code == 404


# ---------------------------------------------------------------------------
# Import — API shape
# ---------------------------------------------------------------------------


def test_import_creates_course(client, default_org):
    payload = [{
        "title": "Imported",
        "abbreviation": "IMP",
        "chapters": [
            {
                "title": "Chapter One",
                "lessons": [
                    {"title": "Lesson A", "lesson_type": "presentation"},
                    {"title": "Lesson B", "lesson_type": "screen"},
                ],
            }
        ],
    }]
    resp = client.post("/courses/import", data=json.dumps(payload), headers=HEADERS)
    assert resp.status_code == 200
    results = resp.get_json()
    assert results[0]["action"] == "created"
    assert results[0]["abbreviation"] == "IMP"
    course_id = results[0]["id"]

    chapters = client.get(f"/courses/{course_id}/chapters", headers=HEADERS).get_json()
    assert len(chapters) == 1
    lessons = client.get(f"/chapters/{chapters[0]['id']}/lessons", headers=HEADERS).get_json()
    assert len(lessons) == 2
    assert lessons[0]["title"] == "Lesson A"


def test_import_idempotent(client, default_org):
    payload = [{"title": "Idempotent", "abbreviation": "IDEM"}]
    client.post("/courses/import", data=json.dumps(payload), headers=HEADERS)
    resp = client.post("/courses/import", data=json.dumps(payload), headers=HEADERS)
    assert resp.status_code == 200
    assert resp.get_json()[0]["action"] == "updated"


def test_import_missing_title(client, default_org):
    resp = client.post(
        "/courses/import",
        data=json.dumps([{"abbreviation": "NOTITLE"}]),
        headers=HEADERS,
    )
    assert resp.status_code == 400


def test_import_missing_abbreviation(client, default_org):
    resp = client.post(
        "/courses/import",
        data=json.dumps([{"title": "No Abbr"}]),
        headers=HEADERS,
    )
    assert resp.status_code == 400


def test_import_lesson_default_assets_created(client, default_org):
    payload = [{
        "title": "With Lessons",
        "abbreviation": "WL",
        "chapters": [
            {"title": "Ch", "lessons": [{"title": "L1", "lesson_type": "text"}]}
        ],
    }]
    resp = client.post("/courses/import", data=json.dumps(payload), headers=HEADERS)
    assert resp.status_code == 200
    course_id = resp.get_json()[0]["id"]

    chapters = client.get(f"/courses/{course_id}/chapters", headers=HEADERS).get_json()
    lessons = client.get(f"/chapters/{chapters[0]['id']}/lessons", headers=HEADERS).get_json()
    assets = client.get(f"/lessons/{lessons[0]['id']}/assets", headers=HEADERS).get_json()
    by_type = {a["asset_type"]: a["state"] for a in assets}
    assert by_type["video_recording"] == "not_applicable"
    assert by_type["outline"] == "not_started"


# ---------------------------------------------------------------------------
# Import — legacy course.yaml shape
# ---------------------------------------------------------------------------


def test_import_legacy_shape(client, default_org):
    """course.yaml-compatible shape: Sections/Lessons with Name/Type keys."""
    payload = {
        "Name": "Git Going Fast",
        "Abbreviation": "GGF",
        "Instructors": [{"Name": "Jason Taylor", "Email": "jason@example.com"}],
        "Publish": {"Platform": "Udemy"},
        "Sections": [
            {
                "Name": "Introduction",
                "Lessons": [
                    {"Name": "Welcome", "Type": "Presentation"},
                    {"Name": "Concepts Quiz", "Type": "Quiz"},
                ],
            },
            {
                "Name": "Installation",
                "Lessons": [
                    {"Name": "Install on Windows", "ShortName": "Windows", "Type": "Screen"},
                ],
            },
        ],
    }
    resp = client.post(
        "/courses/import",
        data=json.dumps(payload),
        headers=HEADERS,
    )
    assert resp.status_code == 200
    result = resp.get_json()[0]
    assert result["action"] == "created"
    assert result["abbreviation"] == "GGF"

    course_id = result["id"]
    chapters = client.get(f"/courses/{course_id}/chapters", headers=HEADERS).get_json()
    assert len(chapters) == 2
    assert chapters[0]["title"] == "Introduction"
    assert chapters[1]["title"] == "Installation"

    ch1_lessons = client.get(
        f"/chapters/{chapters[0]['id']}/lessons", headers=HEADERS
    ).get_json()
    assert len(ch1_lessons) == 2
    assert ch1_lessons[0]["title"] == "Welcome"
    assert ch1_lessons[0]["lesson_type"] == "presentation"
    assert ch1_lessons[1]["lesson_type"] == "quiz"

    ch2_lessons = client.get(
        f"/chapters/{chapters[1]['id']}/lessons", headers=HEADERS
    ).get_json()
    assert ch2_lessons[0]["short_name"] == "Windows"
    assert ch2_lessons[0]["lesson_type"] == "screen"


def test_import_legacy_idempotent(client, default_org):
    payload = {"Name": "Re-import", "Abbreviation": "RIM", "Sections": []}
    client.post("/courses/import", data=json.dumps(payload), headers=HEADERS)
    resp = client.post("/courses/import", data=json.dumps(payload), headers=HEADERS)
    assert resp.status_code == 200
    assert resp.get_json()[0]["action"] == "updated"


def test_export_import_roundtrip(client, default_org):
    """Export a course, import it under a new abbreviation, check tree matches."""
    course = post_course(client, {"title": "Round Trip", "abbreviation": "RT"})
    ch = post_chapter(client, course["id"], "Chapter A")
    post_lesson(client, ch["id"], {"title": "Lesson 1", "lesson_type": "screen"})

    exported = client.get(f"/courses/{course['id']}/export", headers=HEADERS).get_json()
    exported["abbreviation"] = "RT2"
    exported["title"] = "Round Trip Copy"

    resp = client.post("/courses/import", data=json.dumps([exported]), headers=HEADERS)
    assert resp.status_code == 200
    copy_id = resp.get_json()[0]["id"]
    assert copy_id != course["id"]

    copy_export = client.get(f"/courses/{copy_id}/export", headers=HEADERS).get_json()
    assert len(copy_export["chapters"]) == 1
    assert copy_export["chapters"][0]["lessons"][0]["title"] == "Lesson 1"


# ---------------------------------------------------------------------------
# R7: chapter/lesson reconciliation on import-update
# ---------------------------------------------------------------------------


def test_import_update_reconciles_chapters(client, default_org):
    """Re-importing an existing course with 'chapters' replaces its tree."""
    v1 = [{
        "title": "Reconcile Course", "abbreviation": "RC",
        "chapters": [
            {"title": "Old Chapter", "lessons": [{"title": "Old Lesson"}]},
        ],
    }]
    r1 = client.post("/courses/import", data=json.dumps(v1), headers=HEADERS).get_json()
    assert r1[0]["action"] == "created"
    course_id = r1[0]["id"]

    v2 = [{
        "title": "Reconcile Course", "abbreviation": "RC",
        "chapters": [
            {"title": "New Chapter A", "lessons": [
                {"title": "Lesson 1"}, {"title": "Lesson 2"},
            ]},
            {"title": "New Chapter B", "lessons": [
                {"title": "Lesson 3"},
            ]},
        ],
    }]
    r2 = client.post("/courses/import", data=json.dumps(v2), headers=HEADERS)
    assert r2.status_code == 200
    assert r2.get_json()[0]["action"] == "updated"

    chapters = client.get(f"/courses/{course_id}/chapters", headers=HEADERS).get_json()
    assert len(chapters) == 2
    assert chapters[0]["title"] == "New Chapter A"
    assert chapters[1]["title"] == "New Chapter B"

    lessons_a = client.get(f"/chapters/{chapters[0]['id']}/lessons", headers=HEADERS).get_json()
    assert len(lessons_a) == 2
    assert lessons_a[0]["title"] == "Lesson 1"

    lessons_b = client.get(f"/chapters/{chapters[1]['id']}/lessons", headers=HEADERS).get_json()
    assert len(lessons_b) == 1


def test_import_update_without_chapters_key_leaves_tree_intact(client, default_org):
    """Re-importing without 'chapters' key must not clear the existing tree."""
    v1 = [{
        "title": "Keep Tree", "abbreviation": "KT",
        "chapters": [{"title": "Keeper Chapter", "lessons": [{"title": "Keeper Lesson"}]}],
    }]
    r1 = client.post("/courses/import", data=json.dumps(v1), headers=HEADERS).get_json()
    course_id = r1[0]["id"]

    # Update only the status — no 'chapters' key
    r2 = client.post(
        "/courses/import",
        data=json.dumps([{"title": "Keep Tree", "abbreviation": "KT", "status": "in_production"}]),
        headers=HEADERS,
    )
    assert r2.status_code == 200

    chapters = client.get(f"/courses/{course_id}/chapters", headers=HEADERS).get_json()
    assert len(chapters) == 1
    assert chapters[0]["title"] == "Keeper Chapter"


def test_import_update_chapter_tree_creates_default_assets(client, default_org):
    """Lessons inserted during an update reconciliation get default assets."""
    v1 = [{"title": "Assets Course", "abbreviation": "AC"}]
    r1 = client.post("/courses/import", data=json.dumps(v1), headers=HEADERS).get_json()
    course_id = r1[0]["id"]

    v2 = [{
        "title": "Assets Course", "abbreviation": "AC",
        "chapters": [{"title": "Ch", "lessons": [
            {"title": "New Lesson", "lesson_type": "presentation"},
        ]}],
    }]
    client.post("/courses/import", data=json.dumps(v2), headers=HEADERS)

    chapters = client.get(f"/courses/{course_id}/chapters", headers=HEADERS).get_json()
    lessons = client.get(f"/chapters/{chapters[0]['id']}/lessons", headers=HEADERS).get_json()
    lesson_id = lessons[0]["id"]
    assets = client.get(f"/lessons/{lesson_id}/assets", headers=HEADERS).get_json()
    assert len(assets) > 0
