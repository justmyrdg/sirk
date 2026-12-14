"""Manual records of the down payment and final payment received for an event."""
from decimal import Decimal, InvalidOperation

from sqlalchemy import update

from fipconnect.extensions import db
from fipconnect.models import Inquiry
from fipconnect.services.errors import reject
from fipconnect.services.inquiries import parse_date
from fipconnect.services.metrics import local_today


def received(form, kind, required):
    raw_amount = form.get(f"{kind}_amount", "").strip()
    raw_date = form.get(f"{kind}_date", "")
    if not required and not raw_amount and not raw_date:
        return None, None
    label = "down payment" if kind == "deposit" else "final payment"
    try:
        amount = Decimal(raw_amount)
    except InvalidOperation:
        reject(f"Enter the {label} amount.")
    if (not amount.is_finite() or not 0 < amount <= 1_000_000_000
            or amount != amount.quantize(Decimal("0.01"))):
        reject(f"Enter a positive {label} amount up to ₱1 billion with at most two decimal places.")
    day = parse_date(raw_date)
    if not day or day > local_today():
        reject(f"Enter the date the {label} was received, today or earlier.")
    return amount, day


def save(inquiry_id, form):
    status = form.get("payment_status")
    if status not in ("Not paid", "Down payment received", "Fully paid"):
        reject("Choose a payment status.")
    due = parse_date(form.get("payment_due"))
    if form.get("payment_due") and not due:
        reject("Enter a valid full-payment due date.")
    deposit, deposit_day = received(form, "deposit", status == "Down payment received")
    final, final_day = received(form, "final", status == "Fully paid")
    if (status == "Not paid" and deposit) or (status != "Fully paid" and final):
        reject("The recorded amounts must match the payment status. Clear a receipt only to correct a record.")
    if deposit_day and final_day and final_day < deposit_day:
        reject("The final payment date must be on or after the down payment date.")
    try:
        revision = int(form.get("payment_revision", ""))
    except ValueError:
        reject("Reload the payment record and try again.", 409)
    result = db.session.execute(update(Inquiry).where(
        Inquiry.id == inquiry_id, Inquiry.payment_revision == revision
    ).values(payment_due=due, deposit_amount=deposit, deposit_date=deposit_day,
             final_amount=final, final_date=final_day, payment_revision=Inquiry.payment_revision + 1))
    if not result.rowcount:
        reject("The payment record changed. Reload this page before editing it again.", 409)
    db.session.commit()
