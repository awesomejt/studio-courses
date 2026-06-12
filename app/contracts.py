"""Flask-restx model definitions for studio-courses."""

from __future__ import annotations

from flask_restx import fields


def register_models(ns):
    """Register API models on a Namespace and return them keyed by short name."""

    lesson_asset_model = ns.model(
        "LessonAsset",
        {
            "id": fields.Integer(readonly=True),
            "lesson_id": fields.Integer(readonly=True),
            "asset_type": fields.String,
            "state": fields.String,
            "notes": fields.String,
            "updated_at": fields.DateTime(readonly=True),
        },
    )

    lesson_model = ns.model(
        "Lesson",
        {
            "id": fields.Integer(readonly=True),
            "chapter_id": fields.Integer(readonly=True),
            "title": fields.String(required=True),
            "short_name": fields.String,
            "slug": fields.String(readonly=True),
            "lesson_type": fields.String,
            "status": fields.String,
            "instructors": fields.Raw,
            "duration_seconds": fields.Integer,
            "position": fields.Integer,
            "path": fields.String(readonly=True),
            "assets": fields.List(fields.Nested(lesson_asset_model), readonly=True),
            "created_at": fields.DateTime(readonly=True),
            "updated_at": fields.DateTime(readonly=True),
        },
    )

    chapter_model = ns.model(
        "Chapter",
        {
            "id": fields.Integer(readonly=True),
            "course_id": fields.Integer(readonly=True),
            "title": fields.String(required=True),
            "slug": fields.String(readonly=True),
            "position": fields.Integer,
            "path": fields.String(readonly=True),
            "lessons": fields.List(fields.Nested(lesson_model), readonly=True),
            "created_at": fields.DateTime(readonly=True),
            "updated_at": fields.DateTime(readonly=True),
        },
    )

    course_model = ns.model(
        "Course",
        {
            "id": fields.Integer(readonly=True),
            "organization_id": fields.Integer(readonly=True),
            "title": fields.String(required=True),
            "abbreviation": fields.String(required=True),
            "slug": fields.String(readonly=True),
            "description": fields.String,
            "category": fields.String,
            "target_platform": fields.String,
            "status": fields.String,
            "instructors": fields.Raw,
            "relative_path": fields.String,
            "extra": fields.Raw,
            "chapters": fields.List(fields.Nested(chapter_model), readonly=True),
            "created_at": fields.DateTime(readonly=True),
            "updated_at": fields.DateTime(readonly=True),
        },
    )

    course_create_model = ns.model(
        "CourseCreate",
        {
            "title": fields.String(required=True),
            "abbreviation": fields.String(required=True),
            "description": fields.String,
            "category": fields.String,
            "target_platform": fields.String,
            "status": fields.String,
            "instructors": fields.Raw,
            "relative_path": fields.String,
            "extra": fields.Raw,
        },
    )

    course_update_model = ns.model(
        "CourseUpdate",
        {
            "title": fields.String,
            "abbreviation": fields.String,
            "description": fields.String,
            "category": fields.String,
            "target_platform": fields.String,
            "status": fields.String,
            "instructors": fields.Raw,
            "relative_path": fields.String,
            "extra": fields.Raw,
        },
    )

    chapter_create_model = ns.model(
        "ChapterCreate",
        {
            "title": fields.String(required=True),
            "position": fields.Integer,
        },
    )

    chapter_update_model = ns.model(
        "ChapterUpdate",
        {
            "title": fields.String,
            "position": fields.Integer,
        },
    )

    reorder_model = ns.model(
        "Reorder",
        {
            "ids": fields.List(
                fields.Integer,
                required=True,
                description="Ordered item IDs",
            ),
        },
    )

    lesson_create_model = ns.model(
        "LessonCreate",
        {
            "title": fields.String(required=True),
            "short_name": fields.String,
            "lesson_type": fields.String,
            "status": fields.String,
            "instructors": fields.Raw,
            "duration_seconds": fields.Integer,
            "position": fields.Integer,
        },
    )

    lesson_update_model = ns.model(
        "LessonUpdate",
        {
            "title": fields.String,
            "short_name": fields.String,
            "lesson_type": fields.String,
            "status": fields.String,
            "instructors": fields.Raw,
            "duration_seconds": fields.Integer,
        },
    )

    lesson_move_model = ns.model(
        "LessonMove",
        {
            "chapter_id": fields.Integer(required=True, description="Target chapter ID"),
        },
    )

    asset_update_model = ns.model(
        "AssetUpdate",
        {
            "state": fields.String(required=True),
            "notes": fields.String,
        },
    )

    return {
        "course": course_model,
        "course_create": course_create_model,
        "course_update": course_update_model,
        "chapter": chapter_model,
        "chapter_create": chapter_create_model,
        "chapter_update": chapter_update_model,
        "lesson": lesson_model,
        "lesson_create": lesson_create_model,
        "lesson_update": lesson_update_model,
        "lesson_move": lesson_move_model,
        "lesson_asset": lesson_asset_model,
        "asset_update": asset_update_model,
        "reorder": reorder_model,
    }
