"""Available equipment and quantities needed for each booking."""
from alembic import op
import sqlalchemy as sa

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("equipment",
                    sa.Column("id", sa.Integer(), primary_key=True),
                    sa.Column("name", sa.String(100), nullable=False),
                    sa.Column("name_key", sa.String(100), nullable=False, unique=True),
                    sa.Column("available", sa.Integer(), nullable=False),
                    sa.CheckConstraint("available >= 0", name="ck_equipment_available"))
    op.create_table("equipment_needs",
                    sa.Column("booking_id", sa.String(40), sa.ForeignKey("bookings.id", ondelete="CASCADE"), primary_key=True),
                    sa.Column("equipment_id", sa.Integer(), sa.ForeignKey("equipment.id", ondelete="CASCADE"), primary_key=True),
                    sa.Column("quantity", sa.Integer(), nullable=False),
                    sa.CheckConstraint("quantity > 0", name="ck_equipment_need_quantity"))


def downgrade():
    op.drop_table("equipment_needs")
    op.drop_table("equipment")
