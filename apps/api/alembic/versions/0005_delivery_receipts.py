"""Delivery receipt fields on message (Meta statuses webhooks)."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("message", sa.Column("delivery_error", JSONB()))
    op.add_column("message", sa.Column("delivered_at", sa.DateTime(timezone=True)))
    op.add_column("message", sa.Column("read_at", sa.DateTime(timezone=True)))


def downgrade():
    op.drop_column("message", "read_at")
    op.drop_column("message", "delivered_at")
    op.drop_column("message", "delivery_error")
