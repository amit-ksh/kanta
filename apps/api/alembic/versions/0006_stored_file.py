"""stored_file: file bytes in Postgres for STORAGE_BACKEND=db."""

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade():
    # Idempotent; 0001 already creates it, repeated here so a DB migrated elsewhere is safe.
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.create_table(
        "stored_file",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("mime", sa.String(100)),
        sa.Column("name", sa.Text()),
        sa.Column("size", sa.BigInteger(), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("data", sa.LargeBinary(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_stored_file_sha256", "stored_file", ["sha256"])


def downgrade():
    op.drop_index("ix_stored_file_sha256", table_name="stored_file")
    op.drop_table("stored_file")
