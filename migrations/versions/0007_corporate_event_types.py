"""corporate event types as services

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-01

"""
from alembic import op
import sqlalchemy as sa


revision = '0007'
down_revision = '0006'
branch_labels = None
depends_on = None

# The single "Corporate Events" service, as 0001 or 0006 left it. It is
# replaced by the specific event types below unless an admin edited it.
CORPORATE_NAME = "Corporate Events"
CORPORATE_DESCRIPTIONS = (
    "Professional event coordination for teams, launches, and company milestones.",
    "Conferences, product launches, year-end parties, and company milestones.",
)

# Literal copy on purpose: migrations must not change if application code changes later.
EVENT_TYPES = [
    ('svc-conference', "Conferences & Seminars",
     "Registration, stage, sound, and program flow for conferences, summits, and seminars."),
    ('svc-launch', "Product Launches",
     "Reveal moments, press setups, and branded staging that put your product in the spotlight."),
    ('svc-yearend', "Year-End Parties",
     "Themed nights with hosting, entertainment, and raffles that thank your whole team."),
    ('svc-teambuilding', "Team Building",
     "Indoor and outdoor programs, facilitated games, and logistics for teams of any size."),
    ('svc-awards', "Awards Nights",
     "Recognition programs with stage design, scripted flow, and polished award presentations."),
    ('svc-anniversary', "Company Anniversaries",
     "Milestone celebrations that tell your company's story to employees, partners, and guests."),
]


def upgrade():
    connection = op.get_bind()
    for description in CORPORATE_DESCRIPTIONS:
        connection.execute(
            sa.text("DELETE FROM services WHERE id = 'svc-corporate' AND name = :name AND description = :description"),
            {"name": CORPORATE_NAME, "description": description},
        )
    # Each parameter is used once, as a plain value: PostgreSQL refuses a
    # parameter that is both selected and compared ("inconsistent types").
    existing = set(connection.execute(sa.text("SELECT id FROM services")).scalars())
    position = connection.execute(sa.text("SELECT COALESCE(MAX(position), -1) + 1 FROM services")).scalar()
    for service_id, name, description in EVENT_TYPES:
        if service_id in existing:
            continue
        connection.execute(
            sa.text("INSERT INTO services (id, name, description, active, position) "
                    "VALUES (:id, :name, :description, true, :position)"),
            {"id": service_id, "name": name, "description": description, "position": position},
        )
        position += 1


def downgrade():
    connection = op.get_bind()
    for service_id, name, description in EVENT_TYPES:
        connection.execute(
            sa.text("DELETE FROM services WHERE id = :id AND name = :name AND description = :description"),
            {"id": service_id, "name": name, "description": description},
        )
