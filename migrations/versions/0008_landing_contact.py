"""landing page contact details and social media links

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-01

"""
from alembic import op
import sqlalchemy as sa


revision = '0008'
down_revision = '0007'
branch_labels = None
depends_on = None

COLUMNS = [
    ('contact_email', 160), ('contact_phone', 40), ('contact_address', 240), ('office_hours', 120),
    ('facebook_url', 300), ('instagram_url', 300), ('tiktok_url', 300), ('youtube_url', 300),
    ('linkedin_url', 300),
]


def upgrade():
    with op.batch_alter_table('site_settings', schema=None) as batch_op:
        for name, length in COLUMNS:
            batch_op.add_column(sa.Column(name, sa.String(length=length), server_default='', nullable=False))


def downgrade():
    with op.batch_alter_table('site_settings', schema=None) as batch_op:
        for name, _ in reversed(COLUMNS):
            batch_op.drop_column(name)
