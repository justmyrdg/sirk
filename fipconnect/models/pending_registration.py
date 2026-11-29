from datetime import datetime, timezone

from fipconnect.extensions import db


class PendingRegistration(db.Model):
    """A registration waiting for its email and SMS codes (services/registration.py).
    Only hashes of the codes are kept; the session holds just the random id."""

    __tablename__ = "pending_registrations"

    id = db.Column(db.String(64), primary_key=True)
    email = db.Column(db.String(254), nullable=False)
    phone = db.Column(db.String(20), nullable=False)
    password_hash = db.Column(db.Text, nullable=False)
    email_code_hash = db.Column(db.String(64), nullable=False)
    sms_code_hash = db.Column(db.String(64), nullable=False)
    attempts = db.Column(db.Integer, nullable=False, default=0, server_default="0")
    sent_at = db.Column(db.DateTime(timezone=True), nullable=False)
    expires_at = db.Column(db.DateTime(timezone=True), nullable=False)
    verified_at = db.Column(db.DateTime(timezone=True))
    created_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
