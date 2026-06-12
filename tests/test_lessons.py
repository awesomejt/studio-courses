"""Route tests for chapter lessons + lesson detail + reorder + move."""

from __future__ import annotations

import json

HEADERS = {"X-Organization": "default", "Content-Type": "application/json"}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def post_course(client, payload: dict | None = None) -> dict:
    body = {"title": "Test Course", "abbreviation": "TC"}
    body.update(payload or {})
    resp = client.post("/courses/", data=json.dumps(body), headers=HEADERS)
    assert resp.status_code == 201, resp.get_json()
    return resp.get_json()


def post_chapter(client, course_id: int, title: str = "Chapter One") -> dict:
    resp = client.post(
        f"/courses/{course_id}/chapters",
        data=json.dumps({"title": title}),
        headers=HEADERS,
    )
    assert resp.status_code == 201, resp.get_json()
    return resp.get_json()


def post_lesson(client, chapter_id: int, payload: dict | None = None) -> dict:
    body = {"title": "Test Lesson"}
    body.update(payload or {})
    resp = client.post(
        f"/chapters/{chapter_id}/lessons",
        data=json.dumps(body),
        headers=HEADERS,
    )
    assert resp.status_code == 201, resp.get_json()
    return resp.get_json()


# ---------------------------------------------------------------------------
# List
# ---------------------------------------------------------------------------


def test_list_lessons_empty(client, default_org):
    course = post_course(client)
    chapter = post_chapter(client, course["id"])
    resp = client.get(f"/chapters/{chapter['id']}/lessons", headers=HEADERS)
    assert resp.status_code == 200
    assert resp.get_json() == []


def test_list_lessons_ordered_by_position(client, default_org):
    course = post_course(client)
    chapter = post_chapter(client, course["id"])
    post_lesson(client, chapter["id"], {"title": "Lesson A"})
    post_lesson(client, chapter["id"], {"title": "Lesson B"})
    post_lesson(client, chapter["id"], {"title": "Lesson C"})

    lessons = client.get(f"/chapters/{chapter['id']}/lessons", headers=HEADERS).get_json()
    assert [lesson["position"] for lesson in lessons] == [1, 2, 3]
    assert lessons[0]["title"] == "Lesson A"


# ---------------------------------------------------------------------------
# Create
# ---------------------------------------------------------------------------


def test_create_lesson_basic(client, default_org):
    course = post_course(client)
    chapter = post_chapter(client, course["id"])
    lesson = post_lesson(client, chapter["id"])
    assert lesson["title"] == "Test Lesson"
    assert lesson["slug"] == "test-lesson"
    assert lesson["position"] == 1
    assert lesson["lesson_type"] == "presentation"
    assert lesson["status"] == "planning"
    assert lesson["id"] > 0


def test_create_lesson_slug_collision(client, default_org):
    course = post_course(client)
    chapter = post_chapter(client, course["id"])
    l1 = post_lesson(client, chapter["id"], {"title": "Intro"})
    l2 = post_lesson(client, chapter["id"], {"title": "Intro"})
    assert l1["slug"] == "intro"
    assert l2["slug"] == "intro-1"


def test_create_lesson_missing_title(client, default_org):
    course = post_course(client)
    chapter = post_chapter(client, course["id"])
    resp = client.post(
        f"/chapters/{chapter['id']}/lessons",
        data=json.dumps({}),
        headers=HEADERS,
    )
    assert resp.status_code == 400


def test_create_lesson_invalid_type(client, default_org):
    course = post_course(client)
    chapter = post_chapter(client, course["id"])
    resp = client.post(
        f"/chapters/{chapter['id']}/lessons",
        data=json.dumps({"title": "X", "lesson_type": "bogus"}),
        headers=HEADERS,
    )
    assert resp.status_code == 400


def test_create_lesson_invalid_status(client, default_org):
    course = post_course(client)
    chapter = post_chapter(client, course["id"])
    resp = client.post(
        f"/chapters/{chapter['id']}/lessons",
        data=json.dumps({"title": "X", "status": "not-a-status"}),
        headers=HEADERS,
    )
    assert resp.status_code == 400


def test_create_lesson_creates_default_assets(client, default_org):
    course = post_course(client)
    chapter = post_chapter(client, course["id"])
    lesson = post_lesson(client, chapter["id"], {"title": "With Assets"})

    assets = client.get(f"/lessons/{lesson['id']}/assets", headers=HEADERS).get_json()
    asset_types = {a["asset_type"] for a in assets}
    expected = {
        "outline", "script", "audio_recording", "audio_editing",
        "video_recording", "video_editing", "illustrations", "titles", "captions",
    }
    assert asset_types == expected
    # All should be not_started for presentation type
    assert all(a["state"] == "not_started" for a in assets)


def test_create_lesson_text_type_non_applicable_assets(client, default_org):
    course = post_course(client)
    chapter = post_chapter(client, course["id"])
    lesson = post_lesson(client, chapter["id"], {"title": "Text Lesson", "lesson_type": "text"})

    assets = client.get(f"/lessons/{lesson['id']}/assets", headers=HEADERS).get_json()
    na_types = {a["asset_type"] for a in assets if a["state"] == "not_applicable"}
    assert "video_recording" in na_types
    assert "audio_recording" in na_types
    assert "video_editing" in na_types
    # outline and script should still be not_started
    by_type = {a["asset_type"]: a["state"] for a in assets}
    assert by_type["outline"] == "not_started"
    assert by_type["script"] == "not_started"


def test_create_lesson_quiz_type_non_applicable_assets(client, default_org):
    course = post_course(client)
    chapter = post_chapter(client, course["id"])
    lesson = post_lesson(client, chapter["id"], {"title": "Quiz", "lesson_type": "quiz"})

    assets = client.get(f"/lessons/{lesson['id']}/assets", headers=HEADERS).get_json()
    by_type = {a["asset_type"]: a["state"] for a in assets}
    assert by_type["video_recording"] == "not_applicable"
    assert by_type["outline"] == "not_started"


def test_create_lesson_chapter_not_found(client, default_org):
    resp = client.post(
        "/chapters/9999/lessons",
        data=json.dumps({"title": "X"}),
        headers=HEADERS,
    )
    assert resp.status_code == 404


# ---------------------------------------------------------------------------
# Detail GET / PUT / DELETE
# ---------------------------------------------------------------------------


def test_get_lesson(client, default_org):
    course = post_course(client)
    chapter = post_chapter(client, course["id"])
    lesson = post_lesson(client, chapter["id"])
    resp = client.get(f"/lessons/{lesson['id']}", headers=HEADERS)
    assert resp.status_code == 200
    assert resp.get_json()["id"] == lesson["id"]


def test_get_lesson_not_found(client, default_org):
    resp = client.get("/lessons/9999", headers=HEADERS)
    assert resp.status_code == 404


def test_update_lesson(client, default_org):
    course = post_course(client)
    chapter = post_chapter(client, course["id"])
    lesson = post_lesson(client, chapter["id"], {"title": "Old Title"})

    resp = client.put(
        f"/lessons/{lesson['id']}",
        data=json.dumps({"title": "New Title", "status": "scripting", "duration_seconds": 300}),
        headers=HEADERS,
    )
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["title"] == "New Title"
    assert data["slug"] == "new-title"
    assert data["status"] == "scripting"
    assert data["duration_seconds"] == 300


def test_update_lesson_invalid_status(client, default_org):
    course = post_course(client)
    chapter = post_chapter(client, course["id"])
    lesson = post_lesson(client, chapter["id"])
    resp = client.put(
        f"/lessons/{lesson['id']}",
        data=json.dumps({"status": "nope"}),
        headers=HEADERS,
    )
    assert resp.status_code == 400


def test_delete_lesson(client, default_org):
    course = post_course(client)
    chapter = post_chapter(client, course["id"])
    lesson = post_lesson(client, chapter["id"])
    resp = client.delete(f"/lessons/{lesson['id']}", headers=HEADERS)
    assert resp.status_code == 204
    assert client.get(f"/lessons/{lesson['id']}", headers=HEADERS).status_code == 404


def test_delete_lesson_compacts_positions(client, default_org):
    course = post_course(client)
    chapter = post_chapter(client, course["id"])
    a = post_lesson(client, chapter["id"], {"title": "A"})
    post_lesson(client, chapter["id"], {"title": "B"})
    post_lesson(client, chapter["id"], {"title": "C"})

    client.delete(f"/lessons/{a['id']}", headers=HEADERS)

    lessons = client.get(f"/chapters/{chapter['id']}/lessons", headers=HEADERS).get_json()
    assert [lesson["position"] for lesson in lessons] == [1, 2]


# ---------------------------------------------------------------------------
# Reorder
# ---------------------------------------------------------------------------


def test_reorder_lessons(client, default_org):
    course = post_course(client)
    chapter = post_chapter(client, course["id"])
    a = post_lesson(client, chapter["id"], {"title": "A"})
    b = post_lesson(client, chapter["id"], {"title": "B"})
    c = post_lesson(client, chapter["id"], {"title": "C"})

    resp = client.put(
        f"/chapters/{chapter['id']}/lessons/order",
        data=json.dumps({"ids": [c["id"], a["id"], b["id"]]}),
        headers=HEADERS,
    )
    assert resp.status_code == 200

    lessons = client.get(f"/chapters/{chapter['id']}/lessons", headers=HEADERS).get_json()
    assert [lesson["title"] for lesson in lessons] == ["C", "A", "B"]


def test_reorder_lessons_wrong_ids(client, default_org):
    course = post_course(client)
    chapter = post_chapter(client, course["id"])
    post_lesson(client, chapter["id"], {"title": "Only"})

    resp = client.put(
        f"/chapters/{chapter['id']}/lessons/order",
        data=json.dumps({"ids": [9999]}),
        headers=HEADERS,
    )
    assert resp.status_code == 400


# ---------------------------------------------------------------------------
# Move
# ---------------------------------------------------------------------------


def test_move_lesson_to_other_chapter(client, default_org):
    course = post_course(client)
    ch1 = post_chapter(client, course["id"], "Chapter One")
    ch2 = post_chapter(client, course["id"], "Chapter Two")
    lesson = post_lesson(client, ch1["id"], {"title": "Movable"})

    resp = client.post(
        f"/lessons/{lesson['id']}/move",
        data=json.dumps({"chapter_id": ch2["id"]}),
        headers=HEADERS,
    )
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["chapter_id"] == ch2["id"]
    assert data["position"] == 1

    # Source chapter should now be empty
    src = client.get(f"/chapters/{ch1['id']}/lessons", headers=HEADERS).get_json()
    assert src == []


def test_move_lesson_compacts_source(client, default_org):
    course = post_course(client)
    ch1 = post_chapter(client, course["id"], "Source")
    ch2 = post_chapter(client, course["id"], "Dest")
    a = post_lesson(client, ch1["id"], {"title": "A"})
    post_lesson(client, ch1["id"], {"title": "B"})
    post_lesson(client, ch1["id"], {"title": "C"})

    client.post(
        f"/lessons/{a['id']}/move",
        data=json.dumps({"chapter_id": ch2["id"]}),
        headers=HEADERS,
    )
    src_lessons = client.get(f"/chapters/{ch1['id']}/lessons", headers=HEADERS).get_json()
    assert [lesson["position"] for lesson in src_lessons] == [1, 2]


def test_move_lesson_missing_chapter_id(client, default_org):
    course = post_course(client)
    chapter = post_chapter(client, course["id"])
    lesson = post_lesson(client, chapter["id"])
    resp = client.post(
        f"/lessons/{lesson['id']}/move",
        data=json.dumps({}),
        headers=HEADERS,
    )
    assert resp.status_code == 400


def test_lesson_path_reflects_hierarchy(client, default_org):
    course = post_course(client, {"title": "Go Course", "abbreviation": "GO",
                                   "relative_path": "courses/go-course"})
    chapter = post_chapter(client, course["id"], "Getting Started")
    lesson = post_lesson(client, chapter["id"], {"title": "Installation"})

    resp = client.get(f"/lessons/{lesson['id']}", headers=HEADERS)
    data = resp.get_json()
    assert data["path"] == "courses/go-course/getting-started/installation"
