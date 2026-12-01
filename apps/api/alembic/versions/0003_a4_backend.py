"""Message order and status, release audit, transcript words, override author."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

JSON_TYPE = sa.JSON().with_variant(JSONB(), "postgresql")


def upgrade():
    op.execute("CREATE SEQUENCE IF NOT EXISTS message_seq")
    op.add_column("message", sa.Column("seq", sa.BigInteger()))
    op.execute(
        "UPDATE message SET seq = ordered.n FROM ("
        "SELECT id, row_number() OVER (ORDER BY created_at, id) AS n FROM message"
        ") AS ordered WHERE message.id = ordered.id"
    )
    op.execute(
        "SELECT setval('message_seq', COALESCE((SELECT MAX(seq) FROM message), 0) + 1, false)"
    )
    op.alter_column("message", "seq", nullable=False,
                    server_default=sa.text("nextval('message_seq')"))
    op.create_index("ix_message_seq", "message", ["seq"])
    op.add_column("message", sa.Column("status", sa.String(20)))
    op.add_column("message", sa.Column("kind", sa.String(20)))
    op.add_column("message", sa.Column("released_by", sa.String(100)))
    op.add_column("message", sa.Column("released_at", sa.DateTime(timezone=True)))
    op.execute(
        "UPDATE message SET status = CASE "
        "WHEN direction = 'IN' THEN 'processed' "
        "WHEN wa_message_id IS NOT NULL THEN 'sent' "
        "WHEN guard_result::text LIKE '%\"delivery_failed\": true%' THEN 'delivery_failed' "
        "ELSE 'draft' END, "
        "kind = guard_result ->> 'kind'"
    )
    op.add_column("evidence", sa.Column("transcript_words", JSON_TYPE))
    op.add_column("evidence", sa.Column("created_at", sa.DateTime(timezone=True)))
    op.add_column("line_override", sa.Column("by", sa.String(100)))


def downgrade():
    op.drop_column("line_override", "by")
    op.drop_column("evidence", "created_at")
    op.drop_column("evidence", "transcript_words")
    for column in ("released_at", "released_by", "kind", "status"):
        op.drop_column("message", column)
    op.drop_index("ix_message_seq", table_name="message")
    op.drop_column("message", "seq")
    op.execute("DROP SEQUENCE IF EXISTS message_seq")
