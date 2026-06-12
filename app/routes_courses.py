"""Course CRUD and progress routes."""

from __future__ import annotations

import re

from flask import request
from flask_restx import Namespace, Resource
from studio_core.orgs import request_organization

from .contracts import register_models
from .models import Course, Organization, db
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

    return ns
