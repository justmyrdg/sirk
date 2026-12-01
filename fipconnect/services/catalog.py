"""Services offered and the public landing page text."""

import re
import secrets
from urllib.parse import urlsplit

from sqlalchemy import delete, func, select

from fipconnect.extensions import db
from fipconnect.models import Service, SiteSettings
from fipconnect.models.site_settings import CONTACT_LIMITS, SOCIAL_NETWORKS, SOCIAL_URL_LIMIT
from fipconnect.services.errors import reject

SERVICE_LIMITS = "Provide a service name and description within the allowed lengths."
LANDING_LIMITS = {"organizer": 120, "headline": 160, "intro": 500}


def _service_text(name, description):
    name = str(name or "").strip()
    description = str(description or "").strip()
    if not name or not description or len(name) > 100 or len(description) > 240:
        reject(SERVICE_LIMITS)
    return name, description


def _get(service_id):
    service = db.session.get(Service, service_id)
    if service is None:
        reject("Service not found.", 404)
    return service


def add_service(name, description):
    name, description = _service_text(name, description)
    last_position = db.session.scalar(select(func.max(Service.position)))
    service = Service(
        id="svc-" + secrets.token_urlsafe(10),
        name=name,
        description=description,
        active=True,
        position=0 if last_position is None else last_position + 1,
    )
    db.session.add(service)
    db.session.commit()
    return service


def edit_service(service_id, name, description):
    service = _get(service_id)
    service.name, service.description = _service_text(name, description)
    db.session.commit()
    return service


def set_service_active(service_id, active):
    if not isinstance(active, bool):
        reject("Service visibility must be true or false.")
    service = _get(service_id)
    service.active = active
    db.session.commit()
    return service


def delete_service(service_id):
    deleted = db.session.execute(delete(Service).where(Service.id == service_id)).rowcount
    db.session.commit()
    if not deleted:
        reject("Service not found.", 404)


def _social_url(value, label):
    """A link to a social page: http(s) only, so nothing else can end up in an href.
    "facebook.com/flare" is accepted and saved as "https://facebook.com/flare"."""
    if not value:
        return ""
    if "://" not in value:
        value = "https://" + value
    parts = urlsplit(value)
    if (parts.scheme.lower() not in ("http", "https") or "." not in parts.netloc
            or len(value) > SOCIAL_URL_LIMIT or re.search(r"[\s<>\"']", value)):
        reject(f"Enter the full {label} page address, for example https://www.{label.lower()}.com/yourpage.")
    return value


def clean_contact(data):
    """Validate the landing page contact fields; every one may be left empty."""
    values = {field: str(data.get(field) or "").strip() for field in (*CONTACT_LIMITS, *SOCIAL_NETWORKS)}
    if any(len(values[field]) > limit for field, limit in CONTACT_LIMITS.items()):
        reject("Keep each contact detail within its allowed length.")
    email = values["contact_email"]
    if email and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        reject("Enter a valid contact email address.")
    phone = values["contact_phone"]
    if phone and (not re.fullmatch(r"[\d\s()+.-]+", phone) or len(re.sub(r"\D", "", phone)) < 7):
        reject("Enter a valid contact number, for example 0917 123 4567.")
    for field, label in SOCIAL_NETWORKS.items():
        values[field] = _social_url(values[field], label)
    return values


def update_landing(organizer, headline, intro, contact=None):
    values = {
        "organizer": str(organizer or "").strip(),
        "headline": str(headline or "").strip(),
        "intro": str(intro or "").strip(),
    }
    if any(not values[field] or len(values[field]) > limit for field, limit in LANDING_LIMITS.items()):
        reject("Complete each landing page field within its allowed length.")
    if contact is not None:
        values.update(clean_contact(contact))
    settings = db.session.get(SiteSettings, 1)
    for field, value in values.items():
        setattr(settings, field, value)
    db.session.commit()
    return settings
