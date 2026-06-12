"""Chapter CRUD and reorder routes."""

from __future__ import annotations

import re

from flask import request
from flask_restx import Namespace, Resource
from studio_core.orgs import request_organization

from .contracts import register_models
from .models import Chapter, Course, Organization, db


def _slugify(text: str) -> str:
    slug = text.lower().strip()
    slug = re.sub(r"[^\w\s-]", "", slug)
    slug = re.sub(r"[\s_]+", "-", slug)
    slug = re.sub(r"-{2,}", "-", slug)
    return slug.strip("-")


def _unique_slug(title: str, course_id: int, exclude_id: int | None = None) -> str:
    base = _slugify(title)
    candidate = base
    counter = 1
    while True:
        q = Chapter.query.filter_by(course_id=course_id, slug=candidate)
        if exclude_id:
            q = q.filter(Chapter.id != exclude_id)
        if not q.first():
            return candidate
        candidate = f"{base}-{counter}"
        counter += 1


def _get_org_or_abort(ns: Namespace, org_key: str):
    org = Organization.query.filter_by(key=org_key).first()
    if not org:
        ns.abort(404, f"Organization '{org_key}' not found")
    return org


def _course_or_abort(ns: Namespace, course_id: int, org_id: int) -> Course:
    course = db.session.get(Course, course_id)
    if not course or course.organization_id != org_id:
        ns.abort(404, "Course not found")
    return course


def _chapter_or_abort(ns: Namespace, chapter_id: int, org_id: int) -> Chapter:
    chapter = db.session.get(Chapter, chapter_id)
    if not chapter or chapter.course.organization_id != org_id:
        ns.abort(404, "Chapter not found")
    return chapter


def _snapshot(chapter: Chapter) -> dict:
    return {
        "id": chapter.id,
        "course_id": chapter.course_id,
        "title": chapter.title,
        "slug": chapter.slug,
        "position": chapter.position,
        "path": chapter.path,
    }


def _next_position(course_id: int) -> int:
    max_pos = db.session.execute(
        db.select(db.func.max(Chapter.position)).filter_by(course_id=course_id)
    ).scalar()
    return (max_pos or 0) + 1


def _validate_title(ns: Namespace, title: str | None) -> str:
    clean = (title or "").strip()
    if not clean:
        ns.abort(400, "title is required")
    return clean


def make_course_chapters_namespace(record, *, path: str = "/courses") -> Namespace:
    ns = Namespace("course-chapters", description="Course chapters", path=path)

    models = register_models(ns)
    chapter_model = models["chapter"]
    chapter_create = models["chapter_create"]
    reorder_model = models["reorder"]

    @ns.route("/<int:course_id>/chapters")
    @ns.response(404, "Course not found")
    class CourseChapterList(Resource):
        @ns.marshal_list_with(chapter_model)
        def get(self, course_id: int):
            org_key = request_organization()
            org = _get_org_or_abort(ns, org_key)
            _course_or_abort(ns, course_id, org.id)
            return Chapter.query.filter_by(course_id=course_id).order_by(Chapter.position).all()

        @ns.expect(chapter_create)
        @ns.marshal_with(chapter_model, code=201)
        def post(self, course_id: int):
            org_key = request_organization()
            org = _get_org_or_abort(ns, org_key)
            _course_or_abort(ns, course_id, org.id)

            data = request.get_json() or {}
            title = _validate_title(ns, data.get("title"))
            position = data.get("position") or _next_position(course_id)
            if position < 1:
                ns.abort(400, "position must be positive")
            if Chapter.query.filter_by(course_id=course_id, position=position).first():
                ns.abort(409, "Chapter position already exists")

            chapter = Chapter(
                course_id=course_id,
                title=title,
                slug=_unique_slug(title, course_id),
                position=position,
            )
            db.session.add(chapter)
            db.session.flush()
            record(
                organization=org_key,
                entity_type="chapter",
                entity_id=str(chapter.id),
                action="created",
                after=_snapshot(chapter),
            )
            db.session.commit()
            return chapter, 201

    @ns.route("/<int:course_id>/chapters/order")
    @ns.response(404, "Course not found")
    class CourseChapterOrder(Resource):
        @ns.expect(reorder_model)
        def put(self, course_id: int):
            org_key = request_organization()
            org = _get_org_or_abort(ns, org_key)
            _course_or_abort(ns, course_id, org.id)

            data = request.get_json() or {}
            ids = data.get("ids") or []
            if not isinstance(ids, list) or not ids:
                ns.abort(400, "'ids' must be a non-empty list")

            chapters = {c.id: c for c in Chapter.query.filter_by(course_id=course_id).all()}
            if set(ids) != set(chapters.keys()):
                ns.abort(400, "ids must contain exactly the course's current chapter IDs")

            before = [_snapshot(chapters[chapter_id]) for chapter_id in ids]

            offset = len(ids) + 1000
            for pos, chapter_id in enumerate(ids, start=offset):
                chapters[chapter_id].position = pos
            db.session.flush()

            for pos, chapter_id in enumerate(ids, start=1):
                chapters[chapter_id].position = pos

            record(
                organization=org_key,
                entity_type="course",
                entity_id=str(course_id),
                action="chapters_reordered",
                before={"chapters": before},
                after={"ids": ids},
            )
            db.session.commit()
            return {"reordered": len(ids)}, 200

    return ns


def make_chapters_namespace(record, *, path: str = "/chapters") -> Namespace:
    ns = Namespace("chapters", description="Chapter management", path=path)

    models = register_models(ns)
    chapter_model = models["chapter"]
    chapter_update = models["chapter_update"]

    @ns.route("/<int:chapter_id>")
    @ns.response(404, "Chapter not found")
    class ChapterDetail(Resource):
        @ns.marshal_with(chapter_model)
        def get(self, chapter_id: int):
            org_key = request_organization()
            org = _get_org_or_abort(ns, org_key)
            return _chapter_or_abort(ns, chapter_id, org.id)

        @ns.expect(chapter_update)
        @ns.marshal_with(chapter_model)
        def put(self, chapter_id: int):
            org_key = request_organization()
            org = _get_org_or_abort(ns, org_key)
            chapter = _chapter_or_abort(ns, chapter_id, org.id)
            data = request.get_json() or {}
            before = _snapshot(chapter)

            if "title" in data:
                title = _validate_title(ns, data["title"])
                if title != chapter.title:
                    chapter.title = title
                    chapter.slug = _unique_slug(title, chapter.course_id, exclude_id=chapter_id)

            if "position" in data:
                position = data["position"]
                if position < 1:
                    ns.abort(400, "position must be positive")
                duplicate = Chapter.query.filter_by(
                    course_id=chapter.course_id, position=position
                ).filter(Chapter.id != chapter_id).first()
                if duplicate:
                    ns.abort(409, "Chapter position already exists")
                chapter.position = position

            record(
                organization=org_key,
                entity_type="chapter",
                entity_id=str(chapter_id),
                action="updated",
                before=before,
                after=_snapshot(chapter),
            )
            db.session.commit()
            return chapter

        @ns.response(204, "Deleted")
        def delete(self, chapter_id: int):
            org_key = request_organization()
            org = _get_org_or_abort(ns, org_key)
            chapter = _chapter_or_abort(ns, chapter_id, org.id)
            course_id = chapter.course_id
            before = _snapshot(chapter)
            deleted_position = chapter.position

            db.session.delete(chapter)
            db.session.flush()
            Chapter.query.filter(
                Chapter.course_id == course_id,
                Chapter.position > deleted_position,
            ).update({Chapter.position: Chapter.position - 1})
            record(
                organization=org_key,
                entity_type="chapter",
                entity_id=str(chapter_id),
                action="deleted",
                before=before,
            )
            db.session.commit()
            return "", 204

    return ns
