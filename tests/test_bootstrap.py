"""Smoke tests for the Phase 0 course scaffold."""

from __future__ import annotations

from app.models import Chapter, Course, Lesson, LessonAsset, Organization, db


def test_healthz_ok(client):
    resp = client.get("/healthz")
    assert resp.status_code == 200
    assert resp.get_json()["status"] == "ok"


def test_metrics(client):
    resp = client.get("/metrics")
    assert resp.status_code in (200, 404)


def test_org_model_creatable(app):
    with app.app_context():
        org = Organization(key="test-org", display_name="Test Org")
        db.session.add(org)
        db.session.commit()

        fetched = Organization.query.filter_by(key="test-org").first()
        assert fetched is not None
        assert fetched.display_name == "Test Org"


def test_course_tree_models_creatable(app):
    with app.app_context():
        org = Organization(key="org-c", display_name="Org C")
        db.session.add(org)
        db.session.flush()

        course = Course(
            organization_id=org.id,
            title="Git Going Fast",
            abbreviation="GGF",
            slug="git-going-fast",
        )
        db.session.add(course)
        db.session.flush()

        chapter = Chapter(course_id=course.id, title="Intro", slug="intro", position=1)
        db.session.add(chapter)
        db.session.flush()

        lesson = Lesson(
            chapter_id=chapter.id,
            title="Welcome",
            slug="welcome",
            position=1,
        )
        db.session.add(lesson)
        db.session.flush()

        asset = LessonAsset(lesson_id=lesson.id, asset_type="script", state="in_progress")
        db.session.add(asset)
        db.session.commit()

        fetched = Course.query.filter_by(abbreviation="GGF").first()
        assert fetched is not None
        assert fetched.status == "planning"
        assert fetched.chapters[0].lessons[0].assets[0].state == "in_progress"


def test_todos_namespace_mounted(client, default_org):
    with client.application.app_context():
        course = Course(
            organization_id=default_org,
            title="Todos Course",
            abbreviation="TODO",
            slug="todos-course",
        )
        db.session.add(course)
        db.session.commit()
        course_id = course.id

    resp = client.get(
        f"/todos/?entity_id={course_id}",
        headers={"X-Organization": "default"},
    )
    assert resp.status_code == 200
    assert resp.get_json() == []
