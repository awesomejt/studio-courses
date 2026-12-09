"""Course CRUD and progress routes."""

from __future__ import annotations

import re

from flask import request
from flask_restx import Namespace, Resource
from studio_core.orgs import request_organization

from .contracts import register_models
from .models import (
    Chapter,
    Course,
    Lesson,
    LessonAsset,
    Organization,
    db,
    default_assets_for_lesson,
)
from .progress import course_progress

_COURSE_STATUSES = ("planning", "in_production", "publishing", "published", "archived")


def _slugify(text: str) -> str:
    slug = text.lower().strip()
    slug = re.sub(r"[^\w\s-]", "", slug)
    slug = re.sub(r"[\s_]+", "-", slug)
    slug = re.sub(r"-{2,}", "-", slug)
    return slug.strip("-")


def _unique_slug(title: str, org_id: int, exclude_id: int | None = None) -> str:
    base = _slugify(title)
    candidate = base
    counter = 1
    while True:
        q = Course.query.filter_by(organization_id=org_id, slug=candidate)
        if exclude_id:
            q = q.filter(Course.id != exclude_id)
        if not q.first():
            return candidate
        candidate = f"{base}-{counter}"
        counter += 1


def _get_org_or_abort(ns: Namespace, org_key: str):
    org = Organization.query.filter_by(key=org_key).first()
    if not org:
        ns.abort(404, f"Organization '{org_key}' not found")
    return org


def _course_or_abort(ns: Namespace, course_id: int, org_id: int):
    course = db.session.get(Course, course_id)
    if not course or course.organization_id != org_id:
        ns.abort(404, "Course not found")
    return course


def _snapshot(course: Course) -> dict:
    return {
        "id": course.id,
        "title": course.title,
        "abbreviation": course.abbreviation,
        "slug": course.slug,
        "description": course.description,
        "category": course.category,
        "target_platform": course.target_platform,
        "status": course.status,
        "instructors": course.instructors,
        "relative_path": course.relative_path,
        "extra": course.extra,
    }


def _validate_status(ns: Namespace, status: str | None) -> None:
    if status and status not in _COURSE_STATUSES:
        ns.abort(400, f"Invalid status '{status}'")


def _validate_abbreviation(ns: Namespace, abbreviation: str) -> str:
    abbr = (abbreviation or "").strip()
    if not abbr:
        ns.abort(400, "abbreviation is required")
    if len(abbr) > 20:
        ns.abort(400, "abbreviation must be 20 characters or fewer")
    return abbr


def _default_relative_path(slug: str) -> str:
    return f"courses/{slug}"


def make_namespace(record, *, path: str = "/courses") -> Namespace:
    ns = Namespace(path.strip("/"), description="Course management")

    models = register_models(ns)
    course_model = models["course"]
    course_create = models["course_create"]
    course_update = models["course_update"]

    @ns.route("/")
    class CourseList(Resource):
        @ns.marshal_list_with(course_model)
        @ns.doc(
            params={
                "status": "Filter by course status",
                "category": "Filter by category",
                "platform": "Filter by target_platform",
                "q": "Search title or abbreviation",
            }
        )
        def get(self):
            org_key = request_organization()
            org = _get_org_or_abort(ns, org_key)
            q = Course.query.filter_by(organization_id=org.id)

            status = request.args.get("status")
            if status:
                _validate_status(ns, status)
                q = q.filter(Course.status == status)

            category = request.args.get("category")
            if category:
                q = q.filter(Course.category == category)

            platform = request.args.get("platform")
            if platform:
                q = q.filter(Course.target_platform == platform)

            search = request.args.get("q", "").strip()
            if search:
                like = f"%{search}%"
                q = q.filter(Course.title.ilike(like) | Course.abbreviation.ilike(like))

            return q.order_by(Course.created_at.desc()).all()

        @ns.expect(course_create)
        @ns.marshal_with(course_model, code=201)
        def post(self):
            org_key = request_organization()
            org = _get_org_or_abort(ns, org_key)

            data = request.get_json() or {}
            title = (data.get("title") or "").strip()
            if not title:
                ns.abort(400, "title is required")

            abbreviation = _validate_abbreviation(ns, data.get("abbreviation"))
            status = data.get("status", "planning")
            _validate_status(ns, status)

            if Course.query.filter_by(
                organization_id=org.id, abbreviation=abbreviation
            ).first():
                ns.abort(409, "Course abbreviation already exists in organization")

            slug = _unique_slug(title, org.id)
            course = Course(
                organization_id=org.id,
                title=title,
                abbreviation=abbreviation,
                slug=slug,
                description=data.get("description"),
                category=data.get("category"),
                target_platform=data.get("target_platform", "udemy"),
                status=status,
                instructors=data.get("instructors", []),
                relative_path=data.get("relative_path") or _default_relative_path(slug),
                extra=data.get("extra", {}),
            )
            db.session.add(course)
            db.session.flush()
            record(
                organization=org_key,
                entity_type="course",
                entity_id=str(course.id),
                action="created",
                after=_snapshot(course),
            )
            db.session.commit()
            return course, 201

    @ns.route("/<int:course_id>")
    @ns.response(404, "Course not found")
    class CourseDetail(Resource):
        @ns.marshal_with(course_model)
        def get(self, course_id: int):
            org_key = request_organization()
            org = _get_org_or_abort(ns, org_key)
            return _course_or_abort(ns, course_id, org.id)

        @ns.expect(course_update)
        @ns.marshal_with(course_model)
        def put(self, course_id: int):
            org_key = request_organization()
            org = _get_org_or_abort(ns, org_key)
            course = _course_or_abort(ns, course_id, org.id)

            data = request.get_json() or {}
            before = _snapshot(course)

            if "title" in data:
                title = (data["title"] or "").strip()
                if not title:
                    ns.abort(400, "title cannot be empty")
                if title != course.title:
                    course.title = title
                    course.slug = _unique_slug(title, org.id, exclude_id=course_id)
                    if "relative_path" not in data:
                        course.relative_path = _default_relative_path(course.slug)

            if "abbreviation" in data:
                abbreviation = _validate_abbreviation(ns, data["abbreviation"])
                duplicate = Course.query.filter_by(
                    organization_id=org.id,
                    abbreviation=abbreviation,
                ).filter(Course.id != course_id).first()
                if duplicate:
                    ns.abort(409, "Course abbreviation already exists in organization")
                course.abbreviation = abbreviation

            if "status" in data:
                _validate_status(ns, data["status"])
                course.status = data["status"]

            for key in (
                "description",
                "category",
                "target_platform",
                "instructors",
                "relative_path",
                "extra",
            ):
                if key in data:
                    setattr(course, key, data[key])

            record(
                organization=org_key,
                entity_type="course",
                entity_id=str(course_id),
                action="updated",
                before=before,
                after=_snapshot(course),
            )
            db.session.commit()
            return course

        @ns.response(204, "Deleted")
        def delete(self, course_id: int):
            org_key = request_organization()
            org = _get_org_or_abort(ns, org_key)
            course = _course_or_abort(ns, course_id, org.id)
            if course.status == "published":
                ns.abort(409, "Cannot delete a published course; archive it first")

            before = _snapshot(course)
            db.session.delete(course)
            record(
                organization=org_key,
                entity_type="course",
                entity_id=str(course_id),
                action="deleted",
                before=before,
            )
            db.session.commit()
            return "", 204

    @ns.route("/<int:course_id>/archive")
    @ns.response(404, "Course not found")
    class CourseArchive(Resource):
        @ns.marshal_with(course_model)
        def post(self, course_id: int):
            org_key = request_organization()
            org = _get_org_or_abort(ns, org_key)
            course = _course_or_abort(ns, course_id, org.id)

            before = _snapshot(course)
            course.status = "archived"
            record(
                organization=org_key,
                entity_type="course",
                entity_id=str(course_id),
                action="archived",
                before=before,
                after=_snapshot(course),
            )
            db.session.commit()
            return course

    @ns.route("/<int:course_id>/progress")
    @ns.response(404, "Course not found")
    class CourseProgress(Resource):
        def get(self, course_id: int):
            org_key = request_organization()
            org = _get_org_or_abort(ns, org_key)
            course = _course_or_abort(ns, course_id, org.id)
            return course_progress(course)

    # ------------------------------------------------------------------
    # Export / Import — full-tree, course.yaml-compatible
    # ------------------------------------------------------------------

    @ns.route("/<int:course_id>/export")
    @ns.response(404, "Course not found")
    class CourseExport(Resource):
        def get(self, course_id: int):
            org_key = request_organization()
            org = _get_org_or_abort(ns, org_key)
            course = _course_or_abort(ns, course_id, org.id)
            return _export_tree(course)

    @ns.route("/by-source")
    class CourseBySource(Resource):
        @ns.doc(params={"migrated_from_id": "Source system course ID stored in extra"})
        def get(self):
            """Find a course by its migrated_from_id (stored in extra)."""
            org_key = request_organization()
            org = _get_org_or_abort(ns, org_key)
            source_id = request.args.get("migrated_from_id", "").strip()
            if not source_id:
                ns.abort(400, "migrated_from_id query parameter is required")

            # SQLite / Postgres both support JSON path; use a Python-side filter
            # so we stay compatible with both.
            courses = Course.query.filter_by(organization_id=org.id).all()
            matches = [
                c for c in courses
                if str((c.extra or {}).get("migrated_from_id", "")) == source_id
            ]
            return [_snapshot(c) for c in matches]

    @ns.route("/import")
    class CourseImport(Resource):
        def post(self):
            """Idempotent import — upserts on org+abbreviation.

            Accepts either:
            - API shape: list of objects with ``abbreviation``, ``chapters``
            - Legacy course.yaml shape: single object or list with ``Abbreviation``, ``Sections``

            WARNING: When updating an existing course with ``chapters`` present,
            existing chapters, lessons, and lesson assets are fully replaced
            (deleted and recreated with new IDs), resetting local production
            state and orphaning any Todoist chapter/lesson mappings. Omit
            ``chapters`` to preserve the existing course tree.
            """
            org_key = request_organization()
            org = _get_org_or_abort(ns, org_key)

            data = request.get_json()
            if isinstance(data, dict):
                data = [data]
            if not isinstance(data, list):
                ns.abort(400, "Expected a JSON object or array")

            results = []
            for entry in data:
                normalized = _normalize_import_entry(entry)
                title = (normalized.get("title") or "").strip()
                abbreviation = (normalized.get("abbreviation") or "").strip()
                if not title:
                    ns.abort(400, "Each entry requires 'title' (or 'Name')")
                if not abbreviation:
                    ns.abort(400, "Each entry requires 'abbreviation' (or 'Abbreviation')")

                existing = Course.query.filter_by(
                    organization_id=org.id, abbreviation=abbreviation
                ).first()

                # Merge top-level migrated_from_id into extra so it's
                # stored regardless of whether the caller used extra{} or the
                # shorthand field.
                migrated_from_id = normalized.pop("migrated_from_id", None)

                if existing:
                    for key in ("title", "description", "category", "target_platform",
                                "status", "instructors", "relative_path", "extra"):
                        if key in normalized:
                            setattr(existing, key, normalized[key])
                    if migrated_from_id is not None:
                        extra = dict(existing.extra or {})
                        extra["migrated_from_id"] = migrated_from_id
                        existing.extra = extra
                    db.session.flush()
                    if "chapters" in normalized:
                        # Full chapter-tree replacement: delete existing then re-insert.
                        # ORM cascade handles lessons → assets.
                        for ch in Chapter.query.filter_by(course_id=existing.id).all():
                            db.session.delete(ch)
                        db.session.flush()
                        for pos, ch_data in enumerate(normalized.get("chapters") or [], start=1):
                            ch_title = ch_data.get("title", "")
                            chapter = Chapter(
                                course_id=existing.id,
                                title=ch_title,
                                slug=_chapter_slug(ch_title, existing.id),
                                position=pos,
                            )
                            db.session.add(chapter)
                            db.session.flush()
                            for lpos, l_data in enumerate(ch_data.get("lessons", []), start=1):
                                l_title = l_data.get("title", "")
                                l_type = l_data.get("lesson_type", "presentation")
                                lesson = Lesson(
                                    chapter_id=chapter.id,
                                    title=l_title,
                                    short_name=l_data.get("short_name"),
                                    slug=_lesson_slug(l_title, chapter.id),
                                    lesson_type=l_type,
                                    status=l_data.get("status", "planning"),
                                    instructors=l_data.get("instructors", []),
                                    duration_seconds=l_data.get("duration_seconds"),
                                    position=lpos,
                                )
                                db.session.add(lesson)
                                db.session.flush()
                                for asset_row in default_assets_for_lesson(l_type):
                                    db.session.add(LessonAsset(
                                        lesson_id=lesson.id,
                                        asset_type=asset_row["asset_type"],
                                        state=asset_row["state"],
                                    ))
                    result = {"id": existing.id, "abbreviation": abbreviation,
                              "action": "updated"}
                    if migrated_from_id is not None:
                        result["migrated_from_id"] = migrated_from_id
                    results.append(result)
                else:
                    slug = _unique_slug(title, org.id)
                    base_extra = dict(normalized.get("extra") or {})
                    if migrated_from_id is not None:
                        base_extra["migrated_from_id"] = migrated_from_id
                    course = Course(
                        organization_id=org.id,
                        title=title,
                        abbreviation=abbreviation,
                        slug=slug,
                        description=normalized.get("description"),
                        category=normalized.get("category"),
                        target_platform=normalized.get("target_platform", "udemy"),
                        status=normalized.get("status", "planning"),
                        instructors=normalized.get("instructors", []),
                        relative_path=normalized.get("relative_path"),
                        extra=base_extra,
                    )
                    db.session.add(course)
                    db.session.flush()

                    for pos, ch_data in enumerate(normalized.get("chapters", []), start=1):
                        ch_title = ch_data.get("title", "")
                        chapter = Chapter(
                            course_id=course.id,
                            title=ch_title,
                            slug=_chapter_slug(ch_title, course.id),
                            position=pos,
                        )
                        db.session.add(chapter)
                        db.session.flush()

                        for lpos, l_data in enumerate(ch_data.get("lessons", []), start=1):
                            l_title = l_data.get("title", "")
                            l_type = l_data.get("lesson_type", "presentation")
                            lesson = Lesson(
                                chapter_id=chapter.id,
                                title=l_title,
                                short_name=l_data.get("short_name"),
                                slug=_lesson_slug(l_title, chapter.id),
                                lesson_type=l_type,
                                status=l_data.get("status", "planning"),
                                instructors=l_data.get("instructors", []),
                                duration_seconds=l_data.get("duration_seconds"),
                                position=lpos,
                            )
                            db.session.add(lesson)
                            db.session.flush()
                            for asset_row in default_assets_for_lesson(l_type):
                                db.session.add(LessonAsset(
                                    lesson_id=lesson.id,
                                    asset_type=asset_row["asset_type"],
                                    state=asset_row["state"],
                                ))

                    result = {"id": course.id, "abbreviation": abbreviation,
                              "action": "created"}
                    if migrated_from_id is not None:
                        result["migrated_from_id"] = migrated_from_id
                    results.append(result)

            db.session.commit()
            return results

    return ns


# ---------------------------------------------------------------------------
# Tree helpers (module-level so export and import share the slugify logic)
# ---------------------------------------------------------------------------


def _chapter_slug(title: str, course_id: int) -> str:
    base = _slugify(title)
    candidate = base
    counter = 1
    while True:
        if not Chapter.query.filter_by(course_id=course_id, slug=candidate).first():
            return candidate
        candidate = f"{base}-{counter}"
        counter += 1


def _lesson_slug(title: str, chapter_id: int) -> str:
    base = _slugify(title)
    candidate = base
    counter = 1
    while True:
        if not Lesson.query.filter_by(chapter_id=chapter_id, slug=candidate).first():
            return candidate
        candidate = f"{base}-{counter}"
        counter += 1


def _export_tree(course: Course) -> dict:
    chapters = []
    for ch in course.chapters:
        lessons = []
        for lesson in ch.lessons:
            assets = [
                {"asset_type": a.asset_type, "state": a.state, "notes": a.notes}
                for a in sorted(lesson.assets, key=lambda x: x.asset_type)
            ]
            lessons.append({
                "position": lesson.position,
                "title": lesson.title,
                "short_name": lesson.short_name,
                "slug": lesson.slug,
                "lesson_type": lesson.lesson_type,
                "status": lesson.status,
                "instructors": lesson.instructors,
                "duration_seconds": lesson.duration_seconds,
                "assets": assets,
            })
        chapters.append({
            "position": ch.position,
            "title": ch.title,
            "slug": ch.slug,
            "lessons": lessons,
        })
    return {
        "title": course.title,
        "abbreviation": course.abbreviation,
        "slug": course.slug,
        "description": course.description,
        "category": course.category,
        "target_platform": course.target_platform,
        "status": course.status,
        "instructors": course.instructors,
        "relative_path": course.relative_path,
        "extra": course.extra,
        "chapters": chapters,
    }


# Legacy course.yaml key mappings
_LESSON_TYPE_MAP = {
    "presentation": "presentation",
    "screen": "screen",
    "document": "document",
    "quiz": "quiz",
    "text": "text",
}


def _normalize_import_entry(entry: dict) -> dict:
    """Translate legacy course.yaml shape to API shape."""
    if "Name" in entry or "Abbreviation" in entry:
        # Legacy shape
        instructors = []
        for inst in entry.get("Instructors", []):
            if isinstance(inst, dict):
                instructors.append({"name": inst.get("Name", ""), "email": inst.get("Email", "")})

        chapters = []
        for section in entry.get("Sections", []):
            lessons = []
            for les in section.get("Lessons", []):
                raw_type = (les.get("Type") or "Presentation").lower()
                lessons.append({
                    "title": les.get("Name", ""),
                    "short_name": les.get("ShortName"),
                    "lesson_type": _LESSON_TYPE_MAP.get(raw_type, "presentation"),
                })
            chapters.append({
                "title": section.get("Name", ""),
                "lessons": lessons,
            })

        platform = "udemy"
        if isinstance(entry.get("Publish"), dict):
            platform = entry["Publish"].get("Platform", "udemy").lower()

        return {
            "title": entry.get("Name", ""),
            "abbreviation": entry.get("Abbreviation", ""),
            "description": entry.get("Description"),
            "target_platform": platform,
            "instructors": instructors,
            "chapters": chapters,
        }

    # Already API shape
    return entry
