"""Registration step 1-2: a pending registration whose email and phone are
proved with a 6-digit code each, before the ID + face step creates the admin."""

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

from flask import current_app
from sqlalchemy import or_, select
from werkzeug.security import generate_password_hash

from fipconnect.extensions import db
from fipconnect.models import PendingRegistration
from fipconnect.services import notifications
from fipconnect.services.accounts import email_taken, valid_account

CODE_TTL_SECONDS = 600
VERIFIED_TTL_SECONDS = 1800  # time for the ID + face step once the codes are right
RESEND_SECONDS = 60
MAX_ATTEMPTS = 5

INVALID_ACCOUNT = "Enter a valid email and a password with at least 8 characters."
INVALID_PHONE = "Enter a valid mobile number, like 09171234567."
ACCOUNT_EXISTS = "An account with this email already exists."
SEND_FAILED = "Couldn't send the code. Try again."
RESEND_TOO_SOON = "Wait a minute before asking for new codes."
EXPIRED = "Your codes expired. Start again."
TOO_MANY = "Too many wrong codes. Start again."


class RegistrationError(Exception):
    """Its message is shown to the person registering."""


def now():
    return datetime.now(timezone.utc)


def _as_utc(value):
    # Some databases hand back naive datetimes; the stored values are UTC.
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _new_code():
    return f"{secrets.randbelow(1_000_000):06d}"


def _hash(code):
    key = current_app.secret_key
    key = key.encode("utf-8") if isinstance(key, str) else key
    return hmac.new(key, f"registration code:{code}".encode("utf-8"), hashlib.sha256).hexdigest()


def _matches(code, stored_hash):
    code = "".join(str(code or "").split())
    return hmac.compare_digest(_hash(code), stored_hash)


def _try_send_code(channel, send, recipient, code):
    try:
        return send(recipient, code)
    except Exception:
        current_app.logger.exception("Unable to send the %s registration code.", channel)
        return False


def _send_codes(pending):
    """Attempt both deliveries before activating a fresh pair of codes."""
    email_code, sms_code = _new_code(), _new_code()
    email_sent = _try_send_code("email", notifications.send_code_email, pending.email, email_code)
    sms_sent = _try_send_code("SMS", notifications.send_code_sms, pending.phone, sms_code)
    if not (email_sent and sms_sent):
        raise RegistrationError(SEND_FAILED)
    pending.email_code_hash = _hash(email_code)
    pending.sms_code_hash = _hash(sms_code)
    pending.sent_at = now()
    pending.expires_at = pending.sent_at + timedelta(seconds=CODE_TTL_SECONDS)
    pending.attempts = 0


def _delete(pending_id):
    row = db.session.get(PendingRegistration, pending_id) if pending_id else None
    if row is not None:
        db.session.delete(row)


def start(email, phone, password, replacing_id=None):
    account = valid_account(email, password)
    if account is None:
        raise RegistrationError(INVALID_ACCOUNT)
    email, password = account
    phone = notifications.normalise_phone(phone)
    if phone is None:
        raise RegistrationError(INVALID_PHONE)
    if email_taken(email):
        raise RegistrationError(ACCOUNT_EXISTS)
    # Step 1 sends a text from the owner's SIM: at most once a minute per phone
    # or email, however the request is made (resubmitting, a new session).
    recent = db.session.scalar(select(PendingRegistration.id).where(
        or_(PendingRegistration.phone == phone, PendingRegistration.email == email),
        PendingRegistration.sent_at > now() - timedelta(seconds=RESEND_SECONDS),
    ).limit(1))
    if recent is not None:
        raise RegistrationError(RESEND_TOO_SOON)
    pending = PendingRegistration(
        id=secrets.token_urlsafe(32),
        email=email,
        phone=phone,
        password_hash=generate_password_hash(password),
    )
    try:
        _send_codes(pending)
    except RegistrationError:
        db.session.rollback()
        raise
    _delete(replacing_id)
    db.session.add(pending)
    db.session.commit()
    return pending


def resend(pending):
    if (now() - _as_utc(pending.sent_at)).total_seconds() < RESEND_SECONDS:
        raise RegistrationError(RESEND_TOO_SOON)
    old = (pending.email_code_hash, pending.sms_code_hash, pending.sent_at, pending.expires_at,
           pending.attempts)
    try:
        _send_codes(pending)
    except RegistrationError:
        (pending.email_code_hash, pending.sms_code_hash, pending.sent_at, pending.expires_at,
         pending.attempts) = old
        raise
    db.session.commit()


def _expired(pending):
    return now() >= _as_utc(pending.expires_at)


def verify(pending, email_code, sms_code):
    if _expired(pending):
        db.session.delete(pending)
        db.session.commit()
        raise RegistrationError(EXPIRED)
    email_ok = _matches(email_code, pending.email_code_hash)
    sms_ok = _matches(sms_code, pending.sms_code_hash)
    if email_ok and sms_ok:
        pending.verified_at = now()
        pending.expires_at = pending.verified_at + timedelta(seconds=VERIFIED_TTL_SECONDS)
        db.session.commit()
        return True
    pending.attempts += 1
    if pending.attempts >= MAX_ATTEMPTS:
        db.session.delete(pending)
        db.session.commit()
        raise RegistrationError(TOO_MANY)
    db.session.commit()
    return False


def exists(pending_id):
    return bool(pending_id) and db.session.get(PendingRegistration, pending_id) is not None


def discard_in_session(pending_id):
    """Delete as part of the caller's transaction (no commit)."""
    _delete(pending_id)


def discard(pending_id):
    _delete(pending_id)
    db.session.commit()


def get(pending_id):
    pending = db.session.get(PendingRegistration, pending_id) if pending_id else None
    if pending is None or _expired(pending):
        return None
    return pending


def verified(pending_id):
    pending = get(pending_id)
    return pending if pending is not None and pending.verified_at is not None else None
