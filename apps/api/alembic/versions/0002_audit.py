"""Persist audit results and synthetic master data."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("transporter", sa.Column("code", sa.String(100)))
    op.create_unique_constraint("uq_transporter_code", "transporter", ["code"])
    op.add_column("rate_line", sa.Column("code", sa.String(100)))
    op.create_unique_constraint("uq_rate_line_code", "rate_line", ["code"])
    op.add_column("rate_line", sa.Column(
        "aliases", sa.JSON().with_variant(JSONB(), "postgresql"),
        nullable=False, server_default="[]",
    ))
    op.add_column("shipment", sa.Column("rate_line_id", sa.String(32)))
    op.create_foreign_key("fk_shipment_rate_line", "shipment", "rate_line", ["rate_line_id"], ["id"])
    op.add_column("bill", sa.Column("received_via", sa.String(20)))
    op.add_column("bill", sa.Column("audit_result", sa.JSON().with_variant(JSONB(), "postgresql")))
    op.create_index("ix_bill_source_phone", "bill", ["source_phone"])
    op.add_column("bill_line", sa.Column("line_no", sa.Integer()))
    op.create_unique_constraint("uq_bill_line_number", "bill_line", ["bill_id", "line_no"])
    op.alter_column("run_step", "engine", existing_type=sa.String(32), type_=sa.Text())
    op.create_table(
        "billed_history",
        sa.Column("bill_no", sa.String(50), primary_key=True),
        sa.Column("lr_no", sa.String(50), primary_key=True),
        sa.Column("charge_type", sa.String(50), primary_key=True),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
    )
    op.create_index("ix_billed_history_lr_no", "billed_history", ["lr_no"])
    op.create_table(
        "line_override",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("bill_line_id", sa.String(32), sa.ForeignKey("bill_line.id"), nullable=False),
        sa.Column("before", sa.JSON().with_variant(JSONB(), "postgresql"), nullable=False),
        sa.Column("after", sa.JSON().with_variant(JSONB(), "postgresql"), nullable=False),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_line_override_bill_line_id", "line_override", ["bill_line_id"])


def downgrade():
    op.drop_table("line_override")
    op.drop_table("billed_history")
    op.execute("UPDATE run_step SET engine = left(engine, 32) WHERE length(engine) > 32")
    op.alter_column("run_step", "engine", existing_type=sa.Text(), type_=sa.String(32))
    op.drop_constraint("uq_bill_line_number", "bill_line")
    op.drop_column("bill_line", "line_no")
    op.drop_index("ix_bill_source_phone", table_name="bill")
    op.drop_column("bill", "audit_result")
    op.drop_column("bill", "received_via")
    op.drop_constraint("fk_shipment_rate_line", "shipment")
    op.drop_column("shipment", "rate_line_id")
    op.drop_column("rate_line", "aliases")
    op.drop_constraint("uq_rate_line_code", "rate_line")
    op.drop_column("rate_line", "code")
    op.drop_constraint("uq_transporter_code", "transporter")
    op.drop_column("transporter", "code")
