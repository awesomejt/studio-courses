"""HTTP-level integration smoke tests for course/chapter/lesson routes."""

from __future__ import annotations

import json
from uuid import uuid4


def _json_headers() -> dict[str, str]:
    return {"Content-Type": "application/json"}


def test_course_chapter_lesson_smoke(client):
    suffix = uuid4().hex[:8]
    title = f"Integration Test Course {suffix}"
    abbreviation = f"IT{suffix.upper()}"

    course_resp = client.post(
        "/courses/",
        content=json.dumps({
            "title": title,
            "abbreviation": abbreviation,
            "status": "planning",
        }),
        headers=_json_headers(),
    )
    assert course_resp.status_code == 201
    course = course_resp.json()
    assert course["slug"] == f"integration-test-course-{suffix}"

    chapter_resp = client.post(
        f"/courses/{course['id']}/chapters",
        content=json.dumps({"title": "Getting Started"}),
        headers=_json_headers(),
    )
    assert chapter_resp.status_code == 201
    chapter = chapter_resp.json()
    assert chapter["position"] == 1

    lesson_resp = client.post(
        f"/chapters/{chapter['id']}/lessons",
        content=json.dumps({"title": "Welcome", "lesson_type": "text"}),
        headers=_json_headers(),
    )
    assert lesson_resp.status_code == 201
    lesson = lesson_resp.json()
    assert lesson["position"] == 1
    assert lesson["path"].endswith("/getting-started/welcome")

    assets_resp = client.get(f"/lessons/{lesson['id']}/assets")
    assert assets_resp.status_code == 200
    assets = assets_resp.json()
    assert {asset["asset_type"] for asset in assets} >= {"outline", "script", "captions"}
    assert any(
        asset["asset_type"] == "captions" and asset["state"] == "not_applicable"
        for asset in assets
    )

    progress_resp = client.get(f"/courses/{course['id']}/progress")
    assert progress_resp.status_code == 200
    progress = progress_resp.json()
    assert progress["lessons_total"] == 1
