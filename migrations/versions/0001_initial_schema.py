"""Initial schema: organizations, courses, chapters, lessons, lesson_assets.

Revision ID: 0001
Revises:
Create Date: 2026-06-11
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "CREATE TYPE course_status AS ENUM "
        "('planning','in_production','publishing','published','archived')"
    )
    op.execute(
        "CREATE TYPE lesson_status AS ENUM "
        "('planning','scripting','recording','editing','publishing','captioning','completed')"
    )
    op.execute(
        "CREATE TYPE lesson_type AS ENUM "
        "('presentation','screen','document','quiz','text')"
    )
    op.execute(
        "CREATE TYPE asset_type AS ENUM "
        "('outline','script','audio_recording','audio_editing','video_recording',"
        "'video_editing','illustrations','titles','captions')"
    )
    op.execute(
        "CREATE TYPE asset_state AS ENUM "
        "('not_applicable','not_started','in_progress','blocked','done')"
    )

    op.create_table(
        "organizations",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("key", sa.String(100), nullable=False, unique=True),
        sa.Column("display_name", sa.String(255), nullable=False),
        sa.Column("settings", sa.JSON, nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    op.create_table(
        "courses",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("organization_id", sa.Integer, sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("abbreviation", sa.String(20), nullable=False),
        sa.Column("slug", sa.String(255), nullable=False),
        sa.Column("description", sa.Text),
        sa.Column("category", sa.String(100)),
        sa.Column("target_platform", sa.String(50), nullable=False, server_default="udemy"),
        sa.Column(
            "status",
            postgresql.ENUM(
                "planning", "in_production", "publishing", "published", "archived",
                name="course_status", create_type=False,
            ),
            nullable=False, server_default="planning",
        ),
        sa.Column("instructors", sa.JSON, nullable=False, server_default="[]"),
        sa.Column("relative_path", sa.Text),
        sa.Column("extra", sa.JSON, nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("organization_id", "abbreviation", name="uq_courses_org_abbr"),
        sa.UniqueConstraint("organization_id", "slug", name="uq_courses_org_slug"),
    )
    op.create_index("idx_courses_org", "courses", ["organization_id"])

    op.create_table(
        "chapters",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column(
            "course_id",
            sa.Integer, sa.ForeignKey("courses.id", ondelete="CASCADE"), nullable=False,
        ),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("slug", sa.String(255), nullable=False),
        sa.Column("position", sa.Integer, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint(
            "course_id", "position", name="uq_chapters_position",
            deferrable=True, initially="DEFERRED",
        ),
        sa.UniqueConstraint("course_id", "slug", name="uq_chapters_slug"),
    )
    op.create_index("idx_chapters_course", "chapters", ["course_id"])

    op.create_table(
        "lessons",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column(
            "chapter_id",
            sa.Integer, sa.ForeignKey("chapters.id", ondelete="CASCADE"), nullable=False,
        ),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("short_name", sa.String(100)),
        sa.Column("slug", sa.String(255), nullable=False),
        sa.Column(
            "lesson_type",
            postgresql.ENUM(
                "presentation", "screen", "document", "quiz", "text",
                name="lesson_type", create_type=False,
            ),
            nullable=False, server_default="presentation",
        ),
        sa.Column(
            "status",
            postgresql.ENUM(
                "planning", "scripting", "recording", "editing",
                "publishing", "captioning", "completed",
                name="lesson_status", create_type=False,
            ),
            nullable=False, server_default="planning",
        ),
        sa.Column("instructors", sa.JSON, nullable=False, server_default="[]"),
        sa.Column("duration_seconds", sa.Integer),
        sa.Column("position", sa.Integer, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint(
            "chapter_id", "position", name="uq_lessons_position",
            deferrable=True, initially="DEFERRED",
        ),
        sa.UniqueConstraint("chapter_id", "slug", name="uq_lessons_slug"),
    )
    op.create_index("idx_lessons_chapter", "lessons", ["chapter_id"])

    op.create_table(
        "lesson_assets",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column(
            "lesson_id",
            sa.Integer, sa.ForeignKey("lessons.id", ondelete="CASCADE"), nullable=False,
        ),
        sa.Column(
            "asset_type",
            postgresql.ENUM(
                "outline", "script", "audio_recording", "audio_editing", "video_recording",
                "video_editing", "illustrations", "titles", "captions",
                name="asset_type", create_type=False,
            ),
            nullable=False,
        ),
        sa.Column(
            "state",
            postgresql.ENUM(
                "not_applicable", "not_started", "in_progress", "blocked", "done",
                name="asset_state", create_type=False,
            ),
            nullable=False, server_default="not_started",
        ),
        sa.Column("notes", sa.Text),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("lesson_id", "asset_type", name="uq_lesson_assets_type"),
    )
    op.create_index("idx_lesson_assets_lesson", "lesson_assets", ["lesson_id"])

    op.execute(
        "INSERT INTO organizations (key, display_name) VALUES ('default', 'Default') "
        "ON CONFLICT (key) DO NOTHING"
    )


def downgrade() -> None:
    op.drop_table("lesson_assets")
    op.drop_table("lessons")
    op.drop_table("chapters")
    op.drop_table("courses")
    op.drop_table("organizations")
    op.execute("DROP TYPE IF EXISTS asset_state")
    op.execute("DROP TYPE IF EXISTS asset_type")
    op.execute("DROP TYPE IF EXISTS lesson_type")
    op.execute("DROP TYPE IF EXISTS lesson_status")
    op.execute("DROP TYPE IF EXISTS course_status")
