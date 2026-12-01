"""corporate events only: inquiry company, corporate default service

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-01

"""
from alembic import op
import sqlalchemy as sa


revision = '0006'
down_revision = '0005'
branch_labels = None
depends_on = None

# The starting content of 0001. Rows still holding exactly this text were never
# edited by an admin, so they are replaced; edited rows are left alone.
OLD_SERVICES = {
    'svc-wedding': ("Wedding Production",
                    "Thoughtful planning and polished production for your celebration."),
    'svc-social': ("Social Celebrations",
                   "Memorable styling and coordination for birthdays and special occasions."),
}
OLD_CORPORATE = ("Corporate Events",
                 "Professional event coordination for teams, launches, and company milestones.")
OLD_LANDING = ("Your moments, beautifully brought to life.",
               "From the first idea to the final detail, our team helps make your event feel effortless and unforgettable.")

NEW_CORPORATE_DESCRIPTION = "Conferences, product launches, year-end parties, and company milestones."
NEW_LANDING = ("Corporate events, delivered end to end.",
               "Conferences, product launches, year-end parties, and company milestones: we plan, build, and run events for businesses.")


def upgrade():
    with op.batch_alter_table('inquiries', schema=None) as batch_op:
        batch_op.add_column(sa.Column('company', sa.String(length=160), server_default='', nullable=False))

    connection = op.get_bind()
    for service_id, (name, description) in OLD_SERVICES.items():
        connection.execute(
            sa.text("DELETE FROM services WHERE id = :id AND name = :name AND description = :description"),
            {"id": service_id, "name": name, "description": description},
        )
    # Edited copies are kept for the admin to review, but hidden from the site.
    connection.execute(sa.text("UPDATE services SET active = false WHERE id IN ('svc-wedding', 'svc-social')"))
    connection.execute(
        sa.text("UPDATE services SET description = :new, position = 0 "
                "WHERE id = 'svc-corporate' AND name = :name AND description = :old"),
        {"new": NEW_CORPORATE_DESCRIPTION, "name": OLD_CORPORATE[0], "old": OLD_CORPORATE[1]},
    )
    connection.execute(
        sa.text("UPDATE site_settings SET headline = :headline, intro = :intro "
                "WHERE id = 1 AND headline = :old_headline AND intro = :old_intro"),
        {"headline": NEW_LANDING[0], "intro": NEW_LANDING[1],
         "old_headline": OLD_LANDING[0], "old_intro": OLD_LANDING[1]},
    )


def downgrade():
    # The service and landing text changes are kept; only the columns go.
    with op.batch_alter_table('inquiries', schema=None) as batch_op:
        batch_op.drop_column('company')
