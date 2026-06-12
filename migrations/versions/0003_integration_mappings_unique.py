"""Add unique constraint on integration_mappings per local entity + remote type.

Revision ID: 0003
Revises: 0002
Create Date: 2026-06-12
"""

from __future__ import annotations

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade():
    import alembic.op as op

    op.create_unique_constraint(
        "uq_integration_mappings_entity",
        "integration_mappings",
        [
            "organization",
            "provider",
            "connection_id",
            "local_entity_type",
            "local_entity_id",
            "remote_entity_type",
        ],
    )


def downgrade():
    import alembic.op as op

    op.drop_constraint(
        "uq_integration_mappings_entity",
        "integration_mappings",
        type_="unique",
    )
