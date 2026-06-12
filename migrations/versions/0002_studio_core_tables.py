"""Add studio_core tables: todos, audit_events, settings, integration tables.

Revision ID: 0002
Revises: 0001
Create Date: 2026-06-11
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "audit_events",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("organization", sa.String(100), nullable=False, index=True),
        sa.Column("entity_type", sa.String(50), nullable=False, index=True),
        sa.Column("entity_id", sa.String(100), nullable=False, index=True),
        sa.Column("action", sa.String(50), nullable=False),
        sa.Column("actor", sa.String(100), nullable=False, server_default="system"),
        sa.Column("changes", sa.JSON, server_default="{}"),
        sa.Column(
            "created_at", sa.DateTime, nullable=False,
            server_default=sa.func.now(), index=True,
        ),
    )

    op.create_table(
        "settings",
        sa.Column("key", sa.String(50), primary_key=True),
        sa.Column("value", sa.JSON, nullable=False),
        sa.Column("description", sa.Text),
        sa.Column("updated_at", sa.DateTime, server_default=sa.func.now()),
    )

    op.create_table(
        "todos",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column(
            "course_id", sa.Integer, sa.ForeignKey("courses.id"), nullable=False, index=True,
        ),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("is_completed", sa.Boolean, nullable=False, server_default="false"),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime, server_default=sa.func.now()),
    )

    op.create_table(
        "integration_connections",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("organization", sa.String(100), nullable=False, index=True),
        sa.Column(
            "provider", sa.String(50), nullable=False, server_default="todoist", index=True,
        ),
        sa.Column(
            "environment", sa.String(20), nullable=False, server_default="test", index=True,
        ),
        sa.Column("account_label", sa.String(255)),
        sa.Column("api_token", sa.Text),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default="true"),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime, server_default=sa.func.now()),
    )

    op.create_table(
        "integration_mappings",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("organization", sa.String(100), nullable=False, index=True),
        sa.Column(
            "provider", sa.String(50), nullable=False, server_default="todoist", index=True,
        ),
        sa.Column(
            "connection_id",
            sa.Integer, sa.ForeignKey("integration_connections.id"), nullable=False, index=True,
        ),
        sa.Column("local_entity_type", sa.String(50), nullable=False, index=True),
        sa.Column("local_entity_id", sa.Integer, nullable=False, index=True),
        sa.Column("remote_entity_type", sa.String(50), nullable=False),
        sa.Column("remote_entity_id", sa.String(100), nullable=False, index=True),
        sa.Column("last_synced_at", sa.DateTime),
        sa.Column("last_local_version", sa.DateTime),
        sa.Column("last_remote_version", sa.DateTime),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime, server_default=sa.func.now()),
    )

    op.create_table(
        "integration_sync_state",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("organization", sa.String(100), nullable=False, index=True),
        sa.Column(
            "provider", sa.String(50), nullable=False, server_default="todoist", index=True,
        ),
        sa.Column(
            "connection_id",
            sa.Integer, sa.ForeignKey("integration_connections.id"), nullable=False, index=True,
        ),
        sa.Column("cursor", sa.Text),
        sa.Column("last_pull_at", sa.DateTime),
        sa.Column("last_push_at", sa.DateTime),
        sa.Column("last_error", sa.Text),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime, server_default=sa.func.now()),
    )


def downgrade() -> None:
    op.drop_table("integration_sync_state")
    op.drop_table("integration_mappings")
    op.drop_table("integration_connections")
    op.drop_table("todos")
    op.drop_table("settings")
    op.drop_table("audit_events")
