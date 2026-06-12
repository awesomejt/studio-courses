"""Tests for bulk operations: copy course, copy chapter, bulk update, bulk move."""

from __future__ import annotations

import json

HEADERS = {"X-Organization": "default", "Content-Type": "application/json"}


def _post(client, url, body=None):
    return client.post(url, data=json.dumps(body or {}), headers=HEADERS)


def _put(client, url, body=None):
    return client.put(url, data=json.dumps(body or {}), headers=HEADERS)


def _get(client, url):
    return client.get(url, headers=HEADERS)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def make_course(client, title="Course A", abbr="CA") -> dict:
    resp = _post(client, "/courses/", {"title": title, "abbreviation": abbr})
    assert resp.status_code == 201, resp.get_json()
    return resp.get_json()


def make_chapter(client, course_id: int, title: str = "Chapter One") -> dict:
    resp = _post(client, f"/courses/{course_id}/chapters", {"title": title})
    assert resp.status_code == 201, resp.get_json()
    return resp.get_json()


def make_lesson(
    client,
    chapter_id: int,
    title: str = "Lesson",
    ltype: str = "presentation",
) -> dict:
    resp = _post(
        client,
        f"/chapters/{chapter_id}/lessons",
        {"title": title, "lesson_type": ltype},
    )
    assert resp.status_code == 201, resp.get_json()
    return resp.get_json()


# ---------------------------------------------------------------------------
# Course copy
# ---------------------------------------------------------------------------


def test_copy_course_creates_new_course(client, default_org):
    src = make_course(client, "Source", "SRC")
    ch = make_chapter(client, src["id"], "Intro")
    make_lesson(client, ch["id"], "Welcome")
    make_lesson(client, ch["id"], "Overview")

    resp = _post(client, f"/courses/{src['id']}/copy",
                 {"title": "Source Copy", "abbreviation": "SRCC"})
    assert resp.status_code == 201, resp.get_json()
    copy = resp.get_json()
    assert copy["abbreviation"] == "SRCC"
    assert copy["id"] != src["id"]

    # Copy must have the same chapters/lessons.
    chapters = _get(client, f"/courses/{copy['id']}/chapters").get_json()
    assert len(chapters) == 1
    assert chapters[0]["title"] == "Intro"

    lessons = _get(client, f"/chapters/{chapters[0]['id']}/lessons").get_json()
    assert len(lessons) == 2
    assert lessons[0]["title"] == "Welcome"


def test_copy_course_assets_cloned(client, default_org):
    src = make_course(client, "With Assets", "WA")
    ch = make_chapter(client, src["id"])
    make_lesson(client, ch["id"], "L1")

    resp = _post(client, f"/courses/{src['id']}/copy",
                 {"title": "Copy", "abbreviation": "WCOPY"})
    assert resp.status_code == 201
    copy = resp.get_json()

    chapters = _get(client, f"/courses/{copy['id']}/chapters").get_json()
    lessons = _get(client, f"/chapters/{chapters[0]['id']}/lessons").get_json()
    assets = _get(client, f"/lessons/{lessons[0]['id']}/assets").get_json()
    assert len(assets) == 9


def test_copy_course_original_unchanged(client, default_org):
    src = make_course(client, "Original", "ORIG")
    ch = make_chapter(client, src["id"])
    make_lesson(client, ch["id"], "Only Lesson")

    _post(client, f"/courses/{src['id']}/copy",
          {"title": "Copy", "abbreviation": "ORIGC"})

    # Source still has exactly 1 chapter with 1 lesson.
    chapters = _get(client, f"/courses/{src['id']}/chapters").get_json()
    assert len(chapters) == 1
    lessons = _get(client, f"/chapters/{chapters[0]['id']}/lessons").get_json()
    assert len(lessons) == 1


def test_copy_course_missing_title(client, default_org):
    src = make_course(client)
    resp = _post(client, f"/courses/{src['id']}/copy", {"abbreviation": "X"})
    assert resp.status_code == 400


def test_copy_course_duplicate_abbreviation(client, default_org):
    src = make_course(client, "A", "AA")
    make_course(client, "B", "BB")
    resp = _post(client, f"/courses/{src['id']}/copy",
                 {"title": "Copy", "abbreviation": "BB"})
    assert resp.status_code == 409


def test_copy_course_not_found(client, default_org):
    resp = _post(client, "/courses/9999/copy",
                 {"title": "X", "abbreviation": "X"})
    assert resp.status_code == 404


# ---------------------------------------------------------------------------
# Chapter copy
# ---------------------------------------------------------------------------


def test_copy_chapter_to_same_course(client, default_org):
    course = make_course(client, "C", "CC")
    ch = make_chapter(client, course["id"], "Intro")
    make_lesson(client, ch["id"], "L1")
    make_lesson(client, ch["id"], "L2")

    resp = _post(client, f"/chapters/{ch['id']}/copy", {"course_id": course["id"]})
    assert resp.status_code == 201, resp.get_json()
    copy = resp.get_json()
    assert copy["title"] == "Intro"
    assert copy["id"] != ch["id"]
    assert copy["lesson_count"] == 2

    # Course now has 2 chapters.
    chapters = _get(client, f"/courses/{course['id']}/chapters").get_json()
    assert len(chapters) == 2


def test_copy_chapter_to_different_course(client, default_org):
    c1 = make_course(client, "C1", "C1")
    c2 = make_course(client, "C2", "C2")
    ch = make_chapter(client, c1["id"], "Shared Chapter")
    make_lesson(client, ch["id"], "Lesson")

    resp = _post(client, f"/chapters/{ch['id']}/copy", {"course_id": c2["id"]})
    assert resp.status_code == 201
    copy = resp.get_json()
    assert copy["course_id"] == c2["id"]


def test_copy_chapter_missing_course_id(client, default_org):
    course = make_course(client)
    ch = make_chapter(client, course["id"])
    resp = _post(client, f"/chapters/{ch['id']}/copy", {})
    assert resp.status_code == 400


def test_copy_chapter_not_found(client, default_org):
    resp = _post(client, "/chapters/9999/copy", {"course_id": 1})
    assert resp.status_code == 404


# ---------------------------------------------------------------------------
# Bulk lesson update
# ---------------------------------------------------------------------------


def test_bulk_update_titles(client, default_org):
    course = make_course(client)
    ch = make_chapter(client, course["id"])
    l1 = make_lesson(client, ch["id"], "Old A")
    l2 = make_lesson(client, ch["id"], "Old B")

    resp = _put(client, f"/courses/{course['id']}/lessons/bulk", {
        "updates": [
            {"id": l1["id"], "title": "New A"},
            {"id": l2["id"], "title": "New B", "status": "scripting"},
        ]
    })
    assert resp.status_code == 200, resp.get_json()
    results = resp.get_json()
    titles = {r["id"]: r["title"] for r in results}
    assert titles[l1["id"]] == "New A"
    assert titles[l2["id"]] == "New B"
    statuses = {r["id"]: r["status"] for r in results}
    assert statuses[l2["id"]] == "scripting"


def test_bulk_update_invalid_id(client, default_org):
    course = make_course(client)
    resp = _put(client, f"/courses/{course['id']}/lessons/bulk", {
        "updates": [{"id": 9999, "title": "X"}]
    })
    assert resp.status_code == 400


def test_bulk_update_invalid_status(client, default_org):
    course = make_course(client)
    ch = make_chapter(client, course["id"])
    lesson = make_lesson(client, ch["id"])
    resp = _put(client, f"/courses/{course['id']}/lessons/bulk", {
        "updates": [{"id": lesson["id"], "status": "bogus"}]
    })
    assert resp.status_code == 400


def test_bulk_update_empty_list(client, default_org):
    course = make_course(client)
    resp = _put(client, f"/courses/{course['id']}/lessons/bulk", {"updates": []})
    assert resp.status_code == 400


# ---------------------------------------------------------------------------
# Bulk lesson move
# ---------------------------------------------------------------------------


def test_bulk_move_lessons_to_chapter(client, default_org):
    course = make_course(client)
    ch1 = make_chapter(client, course["id"], "Source")
    ch2 = make_chapter(client, course["id"], "Dest")
    l1 = make_lesson(client, ch1["id"], "L1")
    l2 = make_lesson(client, ch1["id"], "L2")
    l3 = make_lesson(client, ch1["id"], "L3")  # stays

    resp = _post(client, f"/courses/{course['id']}/lessons/bulk-move", {
        "lesson_ids": [l1["id"], l2["id"]],
        "chapter_id": ch2["id"],
    })
    assert resp.status_code == 200, resp.get_json()

    # Source chapter now has only L3.
    src_lessons = _get(client, f"/chapters/{ch1['id']}/lessons").get_json()
    assert len(src_lessons) == 1
    assert src_lessons[0]["id"] == l3["id"]
    assert src_lessons[0]["position"] == 1

    # Dest chapter has L1, L2 in order.
    dest_lessons = _get(client, f"/chapters/{ch2['id']}/lessons").get_json()
    assert len(dest_lessons) == 2


def test_bulk_move_compacts_source_positions(client, default_org):
    course = make_course(client)
    ch1 = make_chapter(client, course["id"], "Src")
    ch2 = make_chapter(client, course["id"], "Dst")
    make_lesson(client, ch1["id"], "A")
    l2 = make_lesson(client, ch1["id"], "B")
    make_lesson(client, ch1["id"], "C")

    _post(client, f"/courses/{course['id']}/lessons/bulk-move", {
        "lesson_ids": [l2["id"]],
        "chapter_id": ch2["id"],
    })
    remaining = _get(client, f"/chapters/{ch1['id']}/lessons").get_json()
    positions = [lesson["position"] for lesson in remaining]
    assert positions == [1, 2]


def test_bulk_move_missing_chapter_id(client, default_org):
    course = make_course(client)
    ch = make_chapter(client, course["id"])
    lesson = make_lesson(client, ch["id"])
    resp = _post(client, f"/courses/{course['id']}/lessons/bulk-move", {
        "lesson_ids": [lesson["id"]],
    })
    assert resp.status_code == 400


def test_bulk_move_invalid_lesson_ids(client, default_org):
    course = make_course(client)
    make_chapter(client, course["id"], "Src")
    ch2 = make_chapter(client, course["id"], "Dst")
    resp = _post(client, f"/courses/{course['id']}/lessons/bulk-move", {
        "lesson_ids": [9999],
        "chapter_id": ch2["id"],
    })
    assert resp.status_code == 400


def test_bulk_move_cross_course_chapter_rejected(client, default_org):
    c1 = make_course(client, "C1", "C1X")
    c2 = make_course(client, "C2", "C2X")
    ch1 = make_chapter(client, c1["id"])
    ch2 = make_chapter(client, c2["id"])
    lesson = make_lesson(client, ch1["id"])

    # Trying to move lesson in c1 to ch2 (belongs to c2) via c1's bulk-move endpoint.
    resp = _post(client, f"/courses/{c1['id']}/lessons/bulk-move", {
        "lesson_ids": [lesson["id"]],
        "chapter_id": ch2["id"],
    })
    assert resp.status_code == 400
