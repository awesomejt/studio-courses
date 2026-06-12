"""Tests for the feature-flagged nested Todoist structure mapping.

Covers:
  - Route not registered when TODOIST_NESTED_MAPPING is false (default, uses conftest app)
  - Route registered and functional when TODOIST_NESTED_MAPPING=true
  - map-structure requires course_id
  - map-structure returns 400 when course has no project mapping
  - map-structure (dry_run=true) returns correct section/task structure
  - map-structure with include_assets maps asset subtasks
"""

from __future__ import annotations

from unittest.mock import MagicMock

from app.models import (
    Chapter,
    Course,
    Lesson,
    LessonAsset,
    Organization,
)
from app.models import (
    db as courses_db,
)
from app.routes_todoist_nested import make_nested_todoist_ns
from flask import Flask
from flask_restx import Api

# ------------------------------------------------------------------
# Minimal Flask app builder (bypasses create_app to avoid double-init)
# ------------------------------------------------------------------


def _make_nested_app(engine=None):
    """Build a minimal Flask app with only the nested todoist namespace."""
    if engine is None:
        engine = MagicMock()
        engine.get_project_id.return_value = "proj-001"
        engine.map_sections.return_value = {
            "created": 0, "skipped": 0, "details": [],
            "dry_run": True, "project_id": "proj-001",
            "organization": "o", "environment": "test",
        }
        engine.map_tasks.return_value = {
            "created": 0, "skipped": 0, "details": [],
            "dry_run": True, "project_id": "proj-001",
            "organization": "o", "environment": "test",
        }
        engine.get_section_id.return_value = None
        engine.get_task_id.return_value = None

    flask_app = Flask(f"test_nested_{id(engine)}")
    flask_app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///:memory:"
    flask_app.config["TESTING"] = True
    courses_db.init_app(flask_app)

    api = Api(flask_app)
    api.add_namespace(make_nested_todoist_ns(engine))

    with flask_app.app_context():
        courses_db.create_all()

    return flask_app


def _seed(app):
    """Seed org + course + 1 chapter + 1 lesson + assets. Returns (org, course, chapter, lesson)."""
    with app.app_context():
        org = Organization(key="my-org", display_name="My Org")
        courses_db.session.add(org)
        courses_db.session.flush()

        course = Course(
            organization_id=org.id, title="My Course",
            abbreviation="MC", slug="my-course",
        )
        courses_db.session.add(course)
        courses_db.session.flush()

        ch = Chapter(course_id=course.id, title="Ch1", slug="ch1", position=1)
        courses_db.session.add(ch)
        courses_db.session.flush()

        lesson = Lesson(
            chapter_id=ch.id, title="L1", slug="l1",
            lesson_type="presentation", status="planning", position=1,
        )
        courses_db.session.add(lesson)
        courses_db.session.flush()

        # 2 applicable assets + 1 not_applicable
        for at in ["outline", "script"]:
            courses_db.session.add(
                LessonAsset(lesson_id=lesson.id, asset_type=at, state="not_started")
            )
        courses_db.session.add(
            LessonAsset(lesson_id=lesson.id, asset_type="captions", state="not_applicable")
        )
        courses_db.session.commit()
        return org.id, course.id, ch.id, lesson.id


# ------------------------------------------------------------------
# Feature flag: routes not registered by default (uses conftest session app)
# ------------------------------------------------------------------


def test_map_structure_not_registered_when_flag_off(client):
    """Default app has TODOIST_NESTED_MAPPING off — route must not exist."""
    resp = client.post(
        "/integrations/todoist/map-structure",
        json={"course_id": 1, "organization": "default"},
    )
    assert resp.status_code == 404


# ------------------------------------------------------------------
# Validation (minimal standalone app)
# ------------------------------------------------------------------


def test_map_structure_requires_course_id():
    app = _make_nested_app()
    with app.app_context():
        pass  # tables already created
    resp = app.test_client().post("/integrations/todoist/map-structure", json={})
    assert resp.status_code == 400


def test_map_structure_unknown_org_returns_400_or_404():
    """Posting with a valid course_id but unknown org should be 404 (org not found)."""
    engine = MagicMock()
    engine.get_project_id.return_value = "proj-001"

    app = _make_nested_app(engine=engine)
    _seed(app)

    with app.app_context():
        c_id = Course.query.first().id

    resp = app.test_client().post(
        "/integrations/todoist/map-structure",
        json={"course_id": c_id, "organization": "no-such-org"},
    )
    assert resp.status_code == 404


def test_map_structure_400_without_project_mapping():
    """Course exists but has no Todoist project → must return 400 with hint."""
    engine = MagicMock()
    engine.get_project_id.return_value = None  # not mapped yet

    app = _make_nested_app(engine=engine)
    _seed(app)

    with app.app_context():
        c_id = Course.query.first().id

    resp = app.test_client().post(
        "/integrations/todoist/map-structure",
        json={"course_id": c_id, "organization": "my-org", "dry_run": True},
    )
    assert resp.status_code == 400
    assert b"map-courses" in resp.data


# ------------------------------------------------------------------
# Dry-run structure mapping
# ------------------------------------------------------------------


def test_map_structure_dry_run_returns_section_and_task_reports():
    def _map_sections(org, env, *, project_id, entities, dry_run):
        return {
            "organization": org, "environment": env, "dry_run": dry_run,
            "project_id": project_id,
            "created": len(entities), "skipped": 0,
            "details": [
                {
                    "entity_type": e["entity_type"],
                    "entity_id": e["entity_id"],
                    "action": "would_create",
                }
                for e in entities
            ],
        }

    def _map_tasks(org, env, *, project_id, entities, dry_run):
        return {
            "organization": org, "environment": env, "dry_run": dry_run,
            "project_id": project_id,
            "created": len(entities), "skipped": 0,
            "details": [
                {
                    "entity_type": e["entity_type"],
                    "entity_id": e["entity_id"],
                    "action": "would_create",
                }
                for e in entities
            ],
        }

    engine = MagicMock()
    engine.get_project_id.return_value = "proj-001"
    engine.map_sections.side_effect = _map_sections
    engine.map_tasks.side_effect = _map_tasks
    engine.get_section_id.return_value = None
    engine.get_task_id.return_value = None

    app = _make_nested_app(engine=engine)
    _seed(app)

    with app.app_context():
        c_id = Course.query.first().id
        ch_id = Chapter.query.first().id

    resp = app.test_client().post(
        "/integrations/todoist/map-structure",
        json={"course_id": c_id, "organization": "my-org", "dry_run": True},
    )
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["dry_run"] is True
    assert body["project_id"] == "proj-001"
    assert body["sections"]["created"] == 1
    ch_entry = body["chapters"][str(ch_id)]
    assert ch_entry["lessons"]["created"] == 1
    assert "asset_subtasks" not in ch_entry


def test_map_structure_include_assets_excludes_not_applicable():
    def _map_tasks(org, env, *, project_id, entities, dry_run):
        return {
            "organization": org, "environment": env, "dry_run": dry_run,
            "project_id": project_id,
            "created": len(entities), "skipped": 0,
            "details": [],
        }

    engine = MagicMock()
    engine.get_project_id.return_value = "proj-xyz"
    engine.map_sections.return_value = {
        "created": 1, "skipped": 0, "details": [], "dry_run": True,
        "project_id": "proj-xyz", "organization": "my-org", "environment": "test",
    }
    engine.map_tasks.side_effect = _map_tasks
    engine.get_section_id.return_value = None
    engine.get_task_id.return_value = "task-abc"

    app = _make_nested_app(engine=engine)
    _seed(app)

    with app.app_context():
        c_id = Course.query.first().id
        ch_id = Chapter.query.first().id

    resp = app.test_client().post(
        "/integrations/todoist/map-structure",
        json={
            "course_id": c_id,
            "organization": "my-org",
            "dry_run": True,
            "include_assets": True,
        },
    )
    assert resp.status_code == 200
    body = resp.get_json()
    ch_entry = body["chapters"][str(ch_id)]
    assert "asset_subtasks" in ch_entry
    # 2 applicable assets (outline, script); captions is not_applicable → excluded
    assert ch_entry["asset_subtasks"][0]["result"]["created"] == 2
