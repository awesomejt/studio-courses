"""Progress roll-up and lesson asset defaults."""

from __future__ import annotations

from types import SimpleNamespace

from app.models import default_assets_for_lesson
from app.progress import chapter_progress, course_progress, lesson_progress


def _asset(state: str):
    return SimpleNamespace(state=state)


def _lesson(
    lesson_id: int,
    title: str,
    status: str,
    assets: list,
    position: int = 1,
):
    return SimpleNamespace(
        id=lesson_id,
        title=title,
        status=status,
        assets=assets,
        position=position,
    )


def test_default_assets_for_text_lessons_marks_media_not_applicable():
    rows = default_assets_for_lesson("text")
    states = {row["asset_type"]: row["state"] for row in rows}

    assert states["outline"] == "not_started"
    assert states["script"] == "not_started"
    assert states["video_recording"] == "not_applicable"
    assert states["captions"] == "not_applicable"


def test_default_assets_for_presentation_lessons_are_not_started():
    rows = default_assets_for_lesson("presentation")
    assert {row["state"] for row in rows} == {"not_started"}


def test_lesson_progress_excludes_not_applicable_assets():
    lesson = _lesson(
        1,
        "Welcome",
        "completed",
        [_asset("done"), _asset("not_started"), _asset("not_applicable")],
    )

    row = lesson_progress(lesson)

    assert row["assets_done"] == 1
    assert row["assets_total"] == 2
    assert row["complete"] is True


def test_chapter_and_course_progress_roll_up_lessons():
    complete = _lesson(1, "Done", "completed", [_asset("done")])
    incomplete = _lesson(2, "Draft", "planning", [_asset("not_started")], position=2)
    chapter = SimpleNamespace(id=10, title="Intro", position=1, lessons=[complete, incomplete])
    course = SimpleNamespace(
        id=20,
        title="Git Going Fast",
        status="planning",
        chapters=[chapter],
    )

    chapter_row = chapter_progress(chapter)
    course_row = course_progress(course)

    assert chapter_row["lessons_complete"] == 1
    assert chapter_row["lessons_total"] == 2
    assert course_row["lessons_complete"] == 1
    assert course_row["lessons_total"] == 2
