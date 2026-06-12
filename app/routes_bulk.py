"""Bulk operations: copy course, copy chapter, bulk lesson update/move."""

from __future__ import annotations

import re

from flask import request
from flask_restx import Namespace, Resource
from studio_core.orgs import request_organization

from .models import (
    Chapter,
    Course,
    Lesson,
    LessonAsset,
    Organization,
    db,
)

_LESSON_STATUSES = (
    "planning", "scripting", "recording", "editing", "review", "done",
)
_LESSON_TYPES = ("presentation", "screen", "document", "quiz", "text")


def _slugify(text: str) -> str:
    slug = text.lower().strip()
    slug = re.sub(r"[^\w\s-]", "", slug)
    slug = re.sub(r"[\s_]+", "-", slug)
    slug = re.sub(r"-{2,}", "-", slug)
    return slug.strip("-")


def _unique_course_slug(title: str, org_id: int) -> str:
    base = _slugify(title)
    candidate = base
    counter = 1
    while True:
        if not Course.query.filter_by(organization_id=org_id, slug=candidate).first():
            return candidate
        candidate = f"{base}-{counter}"
        counter += 1


def _unique_chapter_slug(title: str, course_id: int) -> str:
    base = _slugify(title)
    candidate = base
    counter = 1
    while True:
        if not Chapter.query.filter_by(course_id=course_id, slug=candidate).first():
            return candidate
        candidate = f"{base}-{counter}"
        counter += 1


def _unique_lesson_slug(title: str, chapter_id: int) -> str:
    base = _slugify(title)
    candidate = base
    counter = 1
    while True:
        if not Lesson.query.filter_by(chapter_id=chapter_id, slug=candidate).first():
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


def _chapter_or_abort(ns: Namespace, chapter_id: int) -> Chapter:
    chapter = db.session.get(Chapter, chapter_id)
    if not chapter:
        ns.abort(404, "Chapter not found")
    return chapter


def _next_chapter_position(course_id: int) -> int:
    last = Chapter.query.filter_by(course_id=course_id).order_by(
        Chapter.position.desc()
    ).first()
    return (last.position + 1) if last else 1


def _clone_chapter(src: Chapter, target_course_id: int, position: int) -> Chapter:
    """Deep-clone src chapter (with lessons + assets) into target course."""
    new_ch = Chapter(
        course_id=target_course_id,
        title=src.title,
        slug=_unique_chapter_slug(src.title, target_course_id),
        position=position,
    )
    db.session.add(new_ch)
    db.session.flush()

    for lesson in sorted(src.lessons, key=lambda row: row.position):
        new_lesson = Lesson(
            chapter_id=new_ch.id,
            title=lesson.title,
            short_name=lesson.short_name,
            slug=_unique_lesson_slug(lesson.title, new_ch.id),
            lesson_type=lesson.lesson_type,
            status="planning",
            instructors=list(lesson.instructors or []),
            duration_seconds=lesson.duration_seconds,
            position=lesson.position,
        )
        db.session.add(new_lesson)
        db.session.flush()

        for asset in lesson.assets:
            db.session.add(LessonAsset(
                lesson_id=new_lesson.id,
                asset_type=asset.asset_type,
                state=asset.state,
                notes=asset.notes or "",
            ))

    return new_ch


def make_bulk_courses_namespace(*, path: str = "/courses") -> Namespace:
    """Bulk and copy routes mounted under /courses."""
    ns = Namespace(
        path.strip("/") + "-bulk",
        description="Bulk course operations",
        path=path,
    )

    @ns.route("/<int:course_id>/copy")
    @ns.response(404, "Course not found")
    class CourseCopy(Resource):
        def post(self, course_id: int):
            """Deep-copy a course into a new course with a different abbreviation."""
            org_key = request_organization()
            org = _get_org_or_abort(ns, org_key)
            src = _course_or_abort(ns, course_id, org.id)

            data = request.get_json() or {}
            title = (data.get("title") or "").strip()
            abbreviation = (data.get("abbreviation") or "").strip()
            if not title:
                ns.abort(400, "title is required")
            if not abbreviation:
                ns.abort(400, "abbreviation is required")
            if len(abbreviation) > 20:
                ns.abort(400, "abbreviation must be 20 characters or fewer")
            if Course.query.filter_by(
                organization_id=org.id, abbreviation=abbreviation
            ).first():
                ns.abort(409, "Course abbreviation already exists in organization")

            slug = _unique_course_slug(title, org.id)
            new_course = Course(
                organization_id=org.id,
                title=title,
                abbreviation=abbreviation,
                slug=slug,
                description=src.description,
                category=src.category,
                target_platform=src.target_platform,
                status="planning",
                instructors=list(src.instructors or []),
                relative_path=f"courses/{slug}",
                extra=dict(src.extra or {}),
            )
            db.session.add(new_course)
            db.session.flush()

            for ch in sorted(src.chapters, key=lambda c: c.position):
                _clone_chapter(ch, new_course.id, ch.position)

            db.session.commit()
            return _course_snapshot(new_course), 201

    @ns.route("/<int:course_id>/lessons/bulk")
    @ns.response(404, "Course not found")
    class BulkLessonUpdate(Resource):
        def put(self, course_id: int):
            """Batch-update fields on multiple lessons.

            Body: ``{"updates": [{"id": 1, "title": "...", "status": "..."}, ...]}``
            """
            org_key = request_organization()
            org = _get_org_or_abort(ns, org_key)
            course = _course_or_abort(ns, course_id, org.id)

            data = request.get_json() or {}
            updates = data.get("updates")
            if not isinstance(updates, list) or not updates:
                ns.abort(400, "updates must be a non-empty list")

            lesson_map: dict[int, Lesson] = {}
            for ch in course.chapters:
                for lesson in ch.lessons:
                    lesson_map[lesson.id] = lesson

            bad = [u["id"] for u in updates if u.get("id") not in lesson_map]
            if bad:
                ns.abort(400, f"Lesson IDs not found in this course: {bad}")

            results = []
            for patch in updates:
                lesson = lesson_map[patch["id"]]

                if "title" in patch:
                    new_title = (patch["title"] or "").strip()
                    if not new_title:
                        ns.abort(400, f"title cannot be empty for lesson {lesson.id}")
                    if new_title != lesson.title:
                        lesson.title = new_title
                        lesson.slug = _unique_lesson_slug(new_title, lesson.chapter_id)

                if "status" in patch:
                    if patch["status"] not in _LESSON_STATUSES:
                        ns.abort(400, f"Invalid status '{patch['status']}' for lesson {lesson.id}")
                    lesson.status = patch["status"]

                if "lesson_type" in patch:
                    if patch["lesson_type"] not in _LESSON_TYPES:
                        ns.abort(400, f"Invalid lesson_type for lesson {lesson.id}")
                    lesson.lesson_type = patch["lesson_type"]

                if "duration_seconds" in patch:
                    lesson.duration_seconds = patch["duration_seconds"]

                results.append(_lesson_snapshot(lesson))

            db.session.commit()
            return results

    @ns.route("/<int:course_id>/lessons/bulk-move")
    @ns.response(404, "Course not found")
    class BulkLessonMove(Resource):
        def post(self, course_id: int):
            """Move a set of lessons to a different chapter in the same course.

            Body: ``{"lesson_ids": [1, 2, 3], "chapter_id": 4}``
            """
            org_key = request_organization()
            org = _get_org_or_abort(ns, org_key)
            course = _course_or_abort(ns, course_id, org.id)

            data = request.get_json() or {}
            lesson_ids = data.get("lesson_ids")
            target_chapter_id = data.get("chapter_id")

            if not isinstance(lesson_ids, list) or not lesson_ids:
                ns.abort(400, "lesson_ids must be a non-empty list")
            if target_chapter_id is None:
                ns.abort(400, "chapter_id is required")

            target_ch = db.session.get(Chapter, target_chapter_id)
            if not target_ch or target_ch.course_id != course_id:
                ns.abort(400, "target chapter does not belong to this course")

            lesson_map: dict[int, Lesson] = {}
            for ch in course.chapters:
                for lesson in ch.lessons:
                    lesson_map[lesson.id] = lesson

            bad = [lid for lid in lesson_ids if lid not in lesson_map]
            if bad:
                ns.abort(400, f"Lesson IDs not found in this course: {bad}")

            moving = [lesson_map[lid] for lid in lesson_ids]
            moved_id_set = set(lesson_ids)
            source_chapter_ids = {lesson.chapter_id for lesson in moving}

            # Phase 1: move to target with temp positions to avoid UNIQUE conflicts.
            offset = 10_000
            for i, lesson in enumerate(moving):
                lesson.chapter_id = target_chapter_id
                lesson.position = offset + i
                lesson.slug = _unique_lesson_slug(lesson.title, target_chapter_id)
            db.session.flush()

            # Phase 2: compact each source chapter.
            for src_ch_id in source_chapter_ids:
                remaining = Lesson.query.filter(
                    Lesson.chapter_id == src_ch_id,
                    Lesson.id.notin_(moved_id_set),
                ).order_by(Lesson.position).all()
                for i, lesson in enumerate(remaining, start=1):
                    lesson.position = i
            db.session.flush()

            # Phase 3: renumber target — original lessons first, moved appended.
            original_target = Lesson.query.filter(
                Lesson.chapter_id == target_chapter_id,
                Lesson.id.notin_(moved_id_set),
            ).order_by(Lesson.position).all()
            for i, lesson in enumerate(original_target, start=1):
                lesson.position = i
            base_pos = len(original_target) + 1
            for i, lesson in enumerate(moving, start=base_pos):
                lesson.position = i
            db.session.flush()

            db.session.commit()
            return [_lesson_snapshot(lesson_map[lid]) for lid in lesson_ids]

    return ns


def make_bulk_chapters_namespace(*, path: str = "/chapters") -> Namespace:
    """Bulk and copy routes mounted under /chapters."""
    ns = Namespace(
        path.strip("/") + "-bulk",
        description="Bulk chapter operations",
        path=path,
    )

    @ns.route("/<int:chapter_id>/copy")
    @ns.response(404, "Chapter not found")
    class ChapterCopy(Resource):
        def post(self, chapter_id: int):
            """Deep-copy a chapter (lessons + assets) to a target course."""
            org_key = request_organization()
            org = _get_org_or_abort(ns, org_key)
            src = _chapter_or_abort(ns, chapter_id)
            _course_or_abort(ns, src.course_id, org.id)

            data = request.get_json() or {}
            target_course_id = data.get("course_id")
            if target_course_id is None:
                ns.abort(400, "course_id is required")

            _course_or_abort(ns, target_course_id, org.id)

            position = _next_chapter_position(target_course_id)
            new_ch = _clone_chapter(src, target_course_id, position)
            db.session.commit()
            return _chapter_snapshot(new_ch), 201

    return ns


def _course_snapshot(course: Course) -> dict:
    return {
        "id": course.id,
        "title": course.title,
        "abbreviation": course.abbreviation,
        "slug": course.slug,
        "status": course.status,
        "relative_path": course.relative_path,
    }


def _chapter_snapshot(ch: Chapter) -> dict:
    return {
        "id": ch.id,
        "course_id": ch.course_id,
        "title": ch.title,
        "slug": ch.slug,
        "position": ch.position,
        "lesson_count": len(ch.lessons),
    }


def _lesson_snapshot(lesson: Lesson) -> dict:
    return {
        "id": lesson.id,
        "chapter_id": lesson.chapter_id,
        "title": lesson.title,
        "slug": lesson.slug,
        "lesson_type": lesson.lesson_type,
        "status": lesson.status,
        "position": lesson.position,
        "duration_seconds": lesson.duration_seconds,
    }
