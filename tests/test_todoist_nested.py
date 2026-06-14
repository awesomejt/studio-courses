"""Tests for the feature-flagged nested Todoist structure mapping.

Covers:
  - Route not registered when TODOIST_NESTED_MAPPING is false (default, uses conftest app)
  - Route registered and functional when TODOIST_NESTED_MAPPING=true
  - map-structure requires course_id
  - map-structure returns 400 when course has no project mapping
  - map-structure (dry_run=true) returns correct section/task structure
  - map-structure with include_assets maps asset subtasks
  T4: real engine (stubbed HTTP client) exercises engine→DB→client contract
"""

from __future__ import annotations

import json
from io import BytesIO
from unittest.mock import MagicMock, patch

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


# ------------------------------------------------------------------
# T4: Real TodoistEngine integration (stubbed HTTP client)
#
# These tests wire the real engine (not a MagicMock) so that the
# route → engine → DB → client chain is exercised end-to-end.
# The Todoist HTTP client is stubbed via urlopen to avoid network calls.
# ------------------------------------------------------------------


def _model_by_table(db, table_name):
    for mapper in db.Model.registry.mappers:
        if mapper.persist_selectable.name == table_name:
            return mapper.class_
    return None


def _make_real_engine_app():
    """Build a standalone Flask app wired to a *real* TodoistEngine."""
    from studio_core.todoist.engine import TodoistEngine

    Connection = _model_by_table(courses_db, "integration_connections")
    Mapping = _model_by_table(courses_db, "integration_mappings")
    SyncState = _model_by_table(courses_db, "integration_sync_state")

    engine = TodoistEngine(
        courses_db,
        Connection,
        Mapping,
        SyncState,
        todo_source=MagicMock(),
        get_env_token=lambda env: "fake-api-token" if env == "test" else "",
    )

    flask_app = Flask(f"test_real_engine_{id(engine)}")
    flask_app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///:memory:"
    flask_app.config["TESTING"] = True
    courses_db.init_app(flask_app)

    from flask_restx import Api
    api = Api(flask_app)
    api.add_namespace(make_nested_todoist_ns(engine))

    with flask_app.app_context():
        courses_db.create_all()

    return flask_app, engine, Connection, Mapping


def _seed_for_engine(app, Connection, Mapping):
    """Seed org + course + chapter + lesson + active connection + project mapping."""
    with app.app_context():
        org = Organization(key="eng-org", display_name="Eng Org")
        courses_db.session.add(org)
        courses_db.session.flush()

        course = Course(
            organization_id=org.id, title="Engine Course",
            abbreviation="EC", slug="engine-course",
        )
        courses_db.session.add(course)
        courses_db.session.flush()

        ch = Chapter(course_id=course.id, title="Engine Ch", slug="engine-ch", position=1)
        courses_db.session.add(ch)
        courses_db.session.flush()

        lesson = Lesson(
            chapter_id=ch.id, title="Engine Lesson", slug="engine-lesson",
            lesson_type="presentation", status="planning", position=1,
        )
        courses_db.session.add(lesson)
        courses_db.session.flush()

        conn = Connection(organization="eng-org", environment="test", is_active=True)
        courses_db.session.add(conn)
        courses_db.session.flush()

        # Pre-seed project mapping so route doesn't 400 on "run map-courses first"
        proj_mapping = Mapping(
            organization="eng-org",
            provider="todoist",
            connection_id=conn.id,
            local_entity_type="course",
            local_entity_id=course.id,
            remote_entity_type="project",
            remote_entity_id="proj-real-123",
        )
        courses_db.session.add(proj_mapping)
        courses_db.session.commit()

        return course.id, ch.id, lesson.id


class _FakeResp:
    def __init__(self, data): self._raw = json.dumps(data).encode()
    def getcode(self): return 200
    def read(self): return self._raw
    def __enter__(self): return self
    def __exit__(self, *a): pass


def test_real_engine_dry_run_returns_would_create():
    """Real engine returns 'would_create' details for unmapped chapter/lesson."""
    app, _engine, Connection, Mapping = _make_real_engine_app()
    course_id, ch_id, _lesson_id = _seed_for_engine(app, Connection, Mapping)

    resp = app.test_client().post(
        "/integrations/todoist/map-structure",
        json={"course_id": course_id, "organization": "eng-org", "dry_run": True},
    )
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["dry_run"] is True
    assert body["project_id"] == "proj-real-123"
    # Real engine: chapter not yet mapped → would_create
    assert body["sections"]["created"] == 1
    assert body["sections"]["details"][0]["action"] == "would_create"
    # Lesson within the chapter
    ch_entry = body["chapters"][str(ch_id)]
    assert ch_entry["lessons"]["created"] == 1
    assert ch_entry["lessons"]["details"][0]["action"] == "would_create"


def test_real_engine_skips_already_mapped_entities():
    """Real engine skips chapter/lesson that already have Mapping records."""
    app, _engine, Connection, Mapping = _make_real_engine_app()
    course_id, ch_id, lesson_id = _seed_for_engine(app, Connection, Mapping)

    with app.app_context():
        conn = Connection.query.filter_by(organization="eng-org").first()
        # Pre-seed chapter→section and lesson→task mappings
        courses_db.session.add(Mapping(
            organization="eng-org", provider="todoist", connection_id=conn.id,
            local_entity_type="chapter", local_entity_id=ch_id,
            remote_entity_type="section", remote_entity_id="sec-already",
        ))
        courses_db.session.add(Mapping(
            organization="eng-org", provider="todoist", connection_id=conn.id,
            local_entity_type="lesson", local_entity_id=lesson_id,
            remote_entity_type="task", remote_entity_id="task-already",
        ))
        courses_db.session.commit()

    resp = app.test_client().post(
        "/integrations/todoist/map-structure",
        json={"course_id": course_id, "organization": "eng-org", "dry_run": True},
    )
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["sections"]["skipped"] == 1
    assert body["sections"]["created"] == 0
    ch_entry = body["chapters"][str(ch_id)]
    assert ch_entry["lessons"]["skipped"] == 1


def test_real_engine_non_dry_run_creates_mappings():
    """Real engine calls client and persists Mapping records when dry_run=False."""
    app, _engine, Connection, Mapping = _make_real_engine_app()
    course_id, ch_id, lesson_id = _seed_for_engine(app, Connection, Mapping)

    call_log = []

    def _fake_urlopen(req, **kwargs):
        call_log.append(req.full_url)
        # Return a minimal Todoist API response with an id
        return _FakeResp({"id": f"remote-{len(call_log)}", "content": "ok"})

    with patch("studio_core.todoist.client.request.urlopen", side_effect=_fake_urlopen):
        resp = app.test_client().post(
            "/integrations/todoist/map-structure",
            json={"course_id": course_id, "organization": "eng-org", "dry_run": False},
        )

    assert resp.status_code == 200
    body = resp.get_json()
    assert body["sections"]["created"] == 1
    assert body["chapters"][str(ch_id)]["lessons"]["created"] == 1
    # Client was called: at least one section + one task
    assert len(call_log) >= 2

    # Verify Mapping rows were persisted
    with app.app_context():
        conn = Connection.query.filter_by(organization="eng-org").first()
        section_map = Mapping.query.filter_by(
            connection_id=conn.id, local_entity_type="chapter",
            remote_entity_type="section",
        ).first()
        assert section_map is not None
        task_map = Mapping.query.filter_by(
            connection_id=conn.id, local_entity_type="lesson",
            remote_entity_type="task",
        ).first()
        assert task_map is not None
