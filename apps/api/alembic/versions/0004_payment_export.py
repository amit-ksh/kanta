"""Persist extracted bill dates and payment CSV snapshots."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("bill", sa.Column("bill_date", sa.Date()))
    op.execute("""
        UPDATE bill
        SET bill_date = CAST(LEFT((
            SELECT step.output ->> 'bill_date'
            FROM run_step AS step
            WHERE step.run_id = bill.run_id AND step.step = 'extract'
                AND step.status = 'ok' AND step.output ->> 'bill_date' IS NOT NULL
            ORDER BY step.created_at DESC, step.id DESC
            LIMIT 1
        ), 10) AS DATE)
    """)
    op.create_table(
        "export_batch",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("by", sa.String(100), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("bill_ids", sa.JSON().with_variant(JSONB(), "postgresql"), nullable=False),
        sa.Column("csv", sa.Text(), nullable=False),
    )


def downgrade():
    op.drop_table("export_batch")
    op.drop_column("bill", "bill_date")
