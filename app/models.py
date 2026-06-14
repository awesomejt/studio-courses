"""Domain models for studio-courses."""

from __future__ import annotations

from datetime import UTC, datetime

import sqlalchemy as sa
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()

# ------------------------------------------------------------------
# Organization
# ------------------------------------------------------------------


class Organization(db.Model):
    __tablename__ = "organizations"

    id = db.Column(db.Integer, primary_key=True)
    key = db.Column(db.String(100), nullable=False, unique=True)
    display_name = db.Column(db.String(255), nullable=False)
    settings = db.Column(db.JSON, nullable=False, default=dict)
    created_at = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(UTC))
    updated_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )

    courses = db.relationship("Course", back_populates="organization", lazy="dynamic")


# ------------------------------------------------------------------
# Course
# ------------------------------------------------------------------

_course_status = sa.Enum(
    "planning", "in_production", "publishing", "published", "archived",
    name="course_status",
    create_type=False,
)


class Course(db.Model):
    __tablename__ = "courses"

    id = db.Column(db.Integer, primary_key=True)
    organization_id = db.Column(
        db.Integer, db.ForeignKey("organizations.id"), nullable=False, index=True
    )
    title = db.Column(db.String(255), nullable=False)
    abbreviation = db.Column(db.String(20), nullable=False)
    slug = db.Column(db.String(255), nullable=False)
    description = db.Column(db.Text)
    category = db.Column(db.String(100))
    target_platform = db.Column(db.String(50), nullable=False, default="udemy")
    status = db.Column(_course_status, nullable=False, default="planning")
    instructors = db.Column(db.JSON, nullable=False, default=list)
    relative_path = db.Column(db.Text)
    extra = db.Column(db.JSON, nullable=False, default=dict)
    created_at = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(UTC))
    updated_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )

    organization = db.relationship("Organization", back_populates="courses")
    chapters = db.relationship(
        "Chapter",
        back_populates="course",
        cascade="all, delete-orphan",
        order_by="Chapter.position",
    )

    __table_args__ = (
        sa.UniqueConstraint("organization_id", "abbreviation", name="uq_courses_org_abbr"),
        sa.UniqueConstraint("organization_id", "slug", name="uq_courses_org_slug"),
    )


# ------------------------------------------------------------------
# Chapter
# ------------------------------------------------------------------


class Chapter(db.Model):
    __tablename__ = "chapters"

    id = db.Column(db.Integer, primary_key=True)
    course_id = db.Column(
        db.Integer, db.ForeignKey("courses.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title = db.Column(db.String(255), nullable=False)
    slug = db.Column(db.String(255), nullable=False)
    position = db.Column(db.Integer, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(UTC))
    updated_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )

    course = db.relationship("Course", back_populates="chapters")
    lessons = db.relationship(
        "Lesson",
        back_populates="chapter",
        cascade="all, delete-orphan",
        order_by="Lesson.position",
    )

    __table_args__ = (
        sa.UniqueConstraint("course_id", "position", name="uq_chapters_position"),
        sa.UniqueConstraint("course_id", "slug", name="uq_chapters_slug"),
    )

    @property
    def path(self) -> str:
        root = self.course.relative_path or self.course.slug
        return f"{root}/{self.slug}"


# ------------------------------------------------------------------
# Lesson
# ------------------------------------------------------------------

_lesson_status = sa.Enum(
    "planning", "scripting", "recording", "editing",
    "publishing", "captioning", "completed",
    name="lesson_status",
    create_type=False,
)

_lesson_type = sa.Enum(
    "presentation", "screen", "document", "quiz", "text",
    name="lesson_type",
    create_type=False,
)


class Lesson(db.Model):
    __tablename__ = "lessons"

    id = db.Column(db.Integer, primary_key=True)
    chapter_id = db.Column(
        db.Integer, db.ForeignKey("chapters.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title = db.Column(db.String(255), nullable=False)
    short_name = db.Column(db.String(100))
    slug = db.Column(db.String(255), nullable=False)
    lesson_type = db.Column(_lesson_type, nullable=False, default="presentation")
    status = db.Column(_lesson_status, nullable=False, default="planning")
    instructors = db.Column(db.JSON, nullable=False, default=list)
    duration_seconds = db.Column(db.Integer)
    position = db.Column(db.Integer, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(UTC))
    updated_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )

    chapter = db.relationship("Chapter", back_populates="lessons")
    assets = db.relationship(
        "LessonAsset",
        back_populates="lesson",
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        sa.UniqueConstraint("chapter_id", "position", name="uq_lessons_position"),
        sa.UniqueConstraint("chapter_id", "slug", name="uq_lessons_slug"),
    )

    @property
    def path(self) -> str:
        return f"{self.chapter.path}/{self.slug}"


# ------------------------------------------------------------------
# LessonAsset
# ------------------------------------------------------------------

_asset_type = sa.Enum(
    "outline", "script", "audio_recording", "audio_editing",
    "video_recording", "video_editing", "illustrations", "titles", "captions",
    name="asset_type",
    create_type=False,
)

_asset_state = sa.Enum(
    "not_applicable", "not_started", "in_progress", "blocked", "done",
    name="asset_state",
    create_type=False,
)

# Asset types that don't apply to text/quiz lessons
_NON_APPLICABLE_ASSET_TYPES = frozenset({
    "audio_recording", "audio_editing", "video_recording", "video_editing",
    "illustrations", "titles", "captions",
})
_TEXT_QUIZ_LESSON_TYPES = frozenset({"text", "quiz"})


class LessonAsset(db.Model):
    __tablename__ = "lesson_assets"

    id = db.Column(db.Integer, primary_key=True)
    lesson_id = db.Column(
        db.Integer, db.ForeignKey("lessons.id", ondelete="CASCADE"), nullable=False, index=True
    )
    asset_type = db.Column(_asset_type, nullable=False)
    state = db.Column(_asset_state, nullable=False, default="not_started")
    notes = db.Column(db.Text)
    updated_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )

    lesson = db.relationship("Lesson", back_populates="assets")

    __table_args__ = (
        sa.UniqueConstraint("lesson_id", "asset_type", name="uq_lesson_assets_type"),
    )


def default_assets_for_lesson(lesson_type: str) -> list[dict]:
    """Return the default asset rows for a new lesson."""
    all_types = [
        "outline", "script", "audio_recording", "audio_editing",
        "video_recording", "video_editing", "illustrations", "titles", "captions",
    ]
    is_text_quiz = lesson_type in _TEXT_QUIZ_LESSON_TYPES
    return [
        {
            "asset_type": t,
            "state": (
                "not_applicable"
                if is_text_quiz and t in _NON_APPLICABLE_ASSET_TYPES
                else "not_started"
            ),
        }
        for t in all_types
    ]
