"""encrypted ID photo per admin (open registration)

Revision ID: 0004
Revises: 0003
Create Date: 2026-11-29

"""
from alembic import op
import sqlalchemy as sa


revision = '0004'
down_revision = '0003'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('admins', sa.Column('id_document', sa.Text(), nullable=True))
    op.add_column('admins', sa.Column('id_uploaded_at', sa.DateTime(timezone=True), nullable=True))


def downgrade():
    op.drop_column('admins', 'id_uploaded_at')
    op.drop_column('admins', 'id_document')
