"""Event start time, program-flow photo, and manual payment tracking."""
from alembic import op
import sqlalchemy as sa

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade():
    # Some databases at revision 0008 already have event or payment details.
    for column in (
        sa.Column("event_time", sa.Time()),
        sa.Column("program_photo", sa.LargeBinary()),
        sa.Column("payment_due", sa.Date()),
        sa.Column("payment_revision", sa.Integer(), nullable=False, server_default="0"),
    ):
        op.add_column("inquiries", column, if_not_exists=True)
    for kind in ("deposit", "final"):
        date_column = f"{kind}_date"
        op.add_column("inquiries", sa.Column(f"{kind}_amount", sa.Numeric(14, 2)), if_not_exists=True)
        op.add_column("inquiries", sa.Column(date_column, sa.Date()), if_not_exists=True)
        op.create_index(f"ix_inquiries_{date_column}", "inquiries", [date_column], if_not_exists=True)


def downgrade():
    with op.batch_alter_table("inquiries") as table:
        for kind in ("deposit", "final"):
            table.drop_index(f"ix_inquiries_{kind}_date")
            table.drop_column(f"{kind}_date")
            table.drop_column(f"{kind}_amount")
        for name in ("payment_revision", "payment_due", "program_photo", "event_time"):
            table.drop_column(name)
