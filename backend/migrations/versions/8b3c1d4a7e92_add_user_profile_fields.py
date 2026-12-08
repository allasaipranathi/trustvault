"""Add optional personal profile fields to users table.

Revision ID: 8b3c1d4a7e92
Revises: 6feebdc49950
Create Date: 2026-12-06
"""

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "8b3c1d4a7e92"
down_revision = "6feebdc49950"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_cols = {col["name"] for col in inspector.get_columns("users")}

    with op.batch_alter_table("users", schema=None) as batch_op:
        if "phone_number" not in existing_cols:
            batch_op.add_column(sa.Column("phone_number", sa.String(length=30), nullable=True))
        if "date_of_birth" not in existing_cols:
            batch_op.add_column(sa.Column("date_of_birth", sa.Date(), nullable=True))
        if "gender" not in existing_cols:
            batch_op.add_column(sa.Column("gender", sa.String(length=32), nullable=True))
        if "profile_photo_path" not in existing_cols:
            batch_op.add_column(sa.Column("profile_photo_path", sa.String(length=255), nullable=True))


def downgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_cols = {col["name"] for col in inspector.get_columns("users")}

    with op.batch_alter_table("users", schema=None) as batch_op:
        if "profile_photo_path" in existing_cols:
            batch_op.drop_column("profile_photo_path")
        if "gender" in existing_cols:
            batch_op.drop_column("gender")
        if "date_of_birth" in existing_cols:
            batch_op.drop_column("date_of_birth")
        if "phone_number" in existing_cols:
            batch_op.drop_column("phone_number")
