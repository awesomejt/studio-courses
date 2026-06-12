"""Lesson CRUD, reorder, and move routes."""

from __future__ import annotations

import re

from flask import request
from flask_restx import Namespace, Resource
from studio_core.orgs import request_organization

from .contracts import register_models
from .models import Chapter, Lesson, LessonAsset, Organization, db, default_assets_for_lesson

_LESSON_STATUSES = (
    "planning", "scripting", "recording", "editing",
    "publishing", "captioning", "completed",
)
_LESSON_TYPES = ("presentation", "screen", "document", "quiz", "text")


def _slugify(text: str) -> str:
    slug = text.lower().strip()
    slug = re.sub(r"[^\w\s-]", "", slug)
    slug = re.sub(r"[\s_]+", "-", slug)
    slug = re.sub(r"-{2,}", "-", slug)
    return slug.strip("-")


def _unique_slug(title: str, chapter_id: int, exclude_id: int | None = None) -> str:
    base = _slugify(title)
    candidate = base
    counter = 1
    while True:
        q = Lesson.query.filter_by(chapter_id=chapter_id, slug=candidate)
        if exclude_id:
            q = q.filter(Lesson.id != exclude_id)
        if not q.first():
            return candidate
        candidate = f"{base}-{counter}"
        counter += 1


def _get_org_or_abort(ns: Namespace, org_key: str):
    org = Organization.query.filter_by(key=org_key).first()
    if not org:
        ns.abort(404, f"Organization '{org_key}' not found")
    return org


def _chapter_or_abort(ns: Namespace, chapter_id: int, org_id: int) -> Chapter:
    chapter = db.session.get(Chapter, chapter_id)
    if not chapter or chapter.course.organization_id != org_id:
        ns.abort(404, "Chapter not found")
    return chapter


def _lesson_or_abort(ns: Namespace, lesson_id: int, org_id: int) -> Lesson:
    lesson = db.session.get(Lesson, lesson_id)
    if not lesson or lesson.chapter.course.organization_id != org_id:
        ns.abort(404, "Lesson not found")
    return lesson


def _snapshot(lesson: Lesson) -> dict:
    return {
        "id": lesson.id,
        "chapter_id": lesson.chapter_id,
        "title": lesson.title,
        "slug": lesson.slug,
        "lesson_type": lesson.lesson_type,
        "status": lesson.status,
        "position": lesson.position,
        "path": lesson.path,
    }


def _next_position(chapter_id: int) -> int:
    max_pos = db.session.execute(
        db.select(db.func.max(Lesson.position)).filter_by(chapter_id=chapter_id)
    ).scalar()
    return (max_pos or 0) + 1


def _create_default_assets(lesson: Lesson) -> None:
    for row in default_assets_for_lesson(lesson.lesson_type):
        db.session.add(LessonAsset(
            lesson_id=lesson.id,
            asset_type=row["asset_type"],
            state=row["state"],
        ))


def make_chapter_lessons_namespace(record, *, path: str = "/chapters") -> Namespace:
    ns = Namespace("chapter-lessons", description="Chapter lessons", path=path)

    models = register_models(ns)
    lesson_model = models["lesson"]
    lesson_create = models["lesson_create"]
    reorder_model = models["reorder"]

    @ns.route("/<int:chapter_id>/lessons")
    @ns.response(404, "Chapter not found")
    class ChapterLessonList(Resource):
        @ns.marshal_list_with(lesson_model)
        def get(self, chapter_id: int):
            org_key = request_organization()
            org = _get_org_or_abort(ns, org_key)
            _chapter_or_abort(ns, chapter_id, org.id)
            return Lesson.query.filter_by(chapter_id=chapter_id).order_by(Lesson.position).all()

        @ns.expect(lesson_create)
        @ns.marshal_with(lesson_model, code=201)
        def post(self, chapter_id: int):
            org_key = request_organization()
            org = _get_org_or_abort(ns, org_key)
            _chapter_or_abort(ns, chapter_id, org.id)

            data = request.get_json() or {}
            title = (data.get("title") or "").strip()
            if not title:
                ns.abort(400, "title is required")

            lesson_type = data.get("lesson_type", "presentation")
            if lesson_type not in _LESSON_TYPES:
                ns.abort(400, f"Invalid lesson_type '{lesson_type}'")

            status = data.get("status", "planning")
            if status not in _LESSON_STATUSES:
                ns.abort(400, f"Invalid status '{status}'")

            position = data.get("position") or _next_position(chapter_id)
            if position < 1:
                ns.abort(400, "position must be positive")
            if Lesson.query.filter_by(chapter_id=chapter_id, position=position).first():
                ns.abort(409, "Lesson position already exists")

            lesson = Lesson(
                chapter_id=chapter_id,
                title=title,
                short_name=data.get("short_name"),
                slug=_unique_slug(title, chapter_id),
                lesson_type=lesson_type,
                status=status,
                instructors=data.get("instructors", []),
                duration_seconds=data.get("duration_seconds"),
                position=position,
            )
            db.session.add(lesson)
            db.session.flush()
            _create_default_assets(lesson)
            record(
                organization=org_key,
                entity_type="lesson",
                entity_id=str(lesson.id),
                action="created",
                after=_snapshot(lesson),
            )
            db.session.commit()
            return lesson, 201

    @ns.route("/<int:chapter_id>/lessons/order")
    @ns.response(404, "Chapter not found")
    class ChapterLessonOrder(Resource):
        @ns.expect(reorder_model)
        def put(self, chapter_id: int):
            org_key = request_organization()
            org = _get_org_or_abort(ns, org_key)
            _chapter_or_abort(ns, chapter_id, org.id)

            data = request.get_json() or {}
            ids = data.get("ids") or []
            if not isinstance(ids, list) or not ids:
                ns.abort(400, "'ids' must be a non-empty list")

            lessons = {row.id: row for row in Lesson.query.filter_by(chapter_id=chapter_id).all()}
            if set(ids) != set(lessons.keys()):
                ns.abort(400, "ids must contain exactly the chapter's current lesson IDs")

            # Two-phase reorder for SQLite immediate-unique-check compatibility
            offset = len(ids) + 1000
            for pos, lid in enumerate(ids, start=offset):
                lessons[lid].position = pos
            db.session.flush()
            for pos, lid in enumerate(ids, start=1):
                lessons[lid].position = pos

            record(
                organization=org_key,
                entity_type="chapter",
                entity_id=str(chapter_id),
                action="lessons_reordered",
                after={"ids": ids},
            )
            db.session.commit()
            return {"reordered": len(ids)}, 200

    return ns


def make_lessons_namespace(record, *, path: str = "/lessons") -> Namespace:
    ns = Namespace("lessons", description="Lesson management", path=path)

    models = register_models(ns)
    lesson_model = models["lesson"]
    lesson_update = models["lesson_update"]
    lesson_move = models["lesson_move"]

    @ns.route("/<int:lesson_id>")
    @ns.response(404, "Lesson not found")
    class LessonDetail(Resource):
        @ns.marshal_with(lesson_model)
        def get(self, lesson_id: int):
            org_key = request_organization()
            org = _get_org_or_abort(ns, org_key)
            return _lesson_or_abort(ns, lesson_id, org.id)

        @ns.expect(lesson_update)
        @ns.marshal_with(lesson_model)
        def put(self, lesson_id: int):
            org_key = request_organization()
            org = _get_org_or_abort(ns, org_key)
            lesson = _lesson_or_abort(ns, lesson_id, org.id)
            data = request.get_json() or {}
            before = _snapshot(lesson)

            if "title" in data:
                title = (data["title"] or "").strip()
                if not title:
                    ns.abort(400, "title cannot be empty")
                if title != lesson.title:
                    lesson.title = title
                    lesson.slug = _unique_slug(title, lesson.chapter_id, exclude_id=lesson_id)

            if "lesson_type" in data:
                if data["lesson_type"] not in _LESSON_TYPES:
                    ns.abort(400, f"Invalid lesson_type '{data['lesson_type']}'")
                lesson.lesson_type = data["lesson_type"]

            if "status" in data:
                if data["status"] not in _LESSON_STATUSES:
                    ns.abort(400, f"Invalid status '{data['status']}'")
                lesson.status = data["status"]

            for field in ("short_name", "instructors", "duration_seconds"):
                if field in data:
                    setattr(lesson, field, data[field])

            record(
                organization=org_key,
                entity_type="lesson",
                entity_id=str(lesson_id),
                action="updated",
                before=before,
                after=_snapshot(lesson),
            )
            db.session.commit()
            return lesson

        @ns.response(204, "Deleted")
        def delete(self, lesson_id: int):
            org_key = request_organization()
            org = _get_org_or_abort(ns, org_key)
            lesson = _lesson_or_abort(ns, lesson_id, org.id)
            chapter_id = lesson.chapter_id
            before = _snapshot(lesson)
            deleted_position = lesson.position

            db.session.delete(lesson)
            db.session.flush()
            Lesson.query.filter(
                Lesson.chapter_id == chapter_id,
                Lesson.position > deleted_position,
            ).update({Lesson.position: Lesson.position - 1})
            record(
                organization=org_key,
                entity_type="lesson",
                entity_id=str(lesson_id),
                action="deleted",
                before=before,
            )
            db.session.commit()
            return "", 204

    @ns.route("/<int:lesson_id>/move")
    @ns.response(404, "Lesson not found")
    class LessonMove(Resource):
        @ns.expect(lesson_move)
        @ns.marshal_with(lesson_model)
        def post(self, lesson_id: int):
            """Move a lesson to another chapter (appended at the end)."""
            org_key = request_organization()
            org = _get_org_or_abort(ns, org_key)
            lesson = _lesson_or_abort(ns, lesson_id, org.id)

            data = request.get_json() or {}
            target_chapter_id = data.get("chapter_id")
            if not target_chapter_id:
                ns.abort(400, "chapter_id is required")

            target_chapter = _chapter_or_abort(ns, target_chapter_id, org.id)
            if target_chapter.course_id != lesson.chapter.course_id:
                ns.abort(400, "Cannot move lesson to a chapter in a different course")

            old_chapter_id = lesson.chapter_id
            old_position = lesson.position
            before = _snapshot(lesson)

            # Move the lesson out of the source chapter first, then compact.
            # Flushing before the compaction UPDATE avoids a SQLite immediate
            # unique-constraint violation on (chapter_id, position).
            new_position = _next_position(target_chapter_id)
            lesson.chapter_id = target_chapter_id
            lesson.position = new_position
            lesson.slug = _unique_slug(lesson.title, target_chapter_id, exclude_id=lesson_id)
            db.session.flush()

            # Compact positions of remaining lessons in the source chapter
            Lesson.query.filter(
                Lesson.chapter_id == old_chapter_id,
                Lesson.position > old_position,
            ).update({Lesson.position: Lesson.position - 1})

            record(
                organization=org_key,
                entity_type="lesson",
                entity_id=str(lesson_id),
                action="moved",
                before=before,
                after=_snapshot(lesson),
            )
            db.session.commit()
            return lesson

    return ns
