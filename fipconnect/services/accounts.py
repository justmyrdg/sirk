"""Admin accounts: counting, password sign-in, and creating accounts."""

from datetime import datetime, timezone

from flask import current_app
from sqlalchemy import func, select
from werkzeug.security import check_password_hash, generate_password_hash

from fipconnect.extensions import db
from fipconnect.models import Admin
from fipconnect.services import face
from fipconnect.services.security import valid_admin_email


def valid_account(email, password):
    """(normalised email, password), or None unless the email is valid and the
    password has at least 8 characters."""
    if not valid_admin_email(email) or not isinstance(password, str) or len(password) < 8:
        return None
    return email.strip().lower(), password


def admin_count():
    return db.session.scalar(select(func.count()).select_from(Admin))


def authenticate(email, password):
    if not isinstance(email, str) or not isinstance(password, str):
        return None
    admin = db.session.scalar(select(Admin).where(Admin.email == email.strip().lower()))
    if admin and check_password_hash(admin.password_hash, password):
        return admin
    return None


def email_taken(email):
    return db.session.scalar(select(Admin.id).where(Admin.email == email)) is not None


def new_admin(email, password, embedding, id_image=None, phone=None, password_hash=None):
    """password_hash, when given, is used as is (a registration already hashed it)."""
    admin = Admin(
        email=email,
        phone=phone,
        password_hash=password_hash or generate_password_hash(password),
        face_embedding=face.encrypt_face_embedding(current_app.secret_key, embedding),
        face_model=face.FACE_MODEL,
    )
    if id_image is not None:
        admin.id_document = face.encrypt_id_document(current_app.secret_key, id_image)
        admin.id_uploaded_at = datetime.now(timezone.utc)
    return admin
