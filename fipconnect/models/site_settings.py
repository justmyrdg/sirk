import re
from urllib.parse import quote, urlsplit

from fipconnect.extensions import db

# Contact details and social pages shown in the home page's contact section.
# Every one is optional: an empty value is simply not shown.
CONTACT_LIMITS = {"contact_email": 160, "contact_phone": 40, "contact_address": 240, "office_hours": 120}
SOCIAL_NETWORKS = {
    "facebook_url": "Facebook",
    "instagram_url": "Instagram",
    "tiktok_url": "TikTok",
    "youtube_url": "YouTube",
    "linkedin_url": "LinkedIn",
}
SOCIAL_URL_LIMIT = 300
CONTACT_FIELDS = (*CONTACT_LIMITS, *SOCIAL_NETWORKS)


def _optional_text(length):
    return db.Column(db.String(length), nullable=False, default="", server_default="")


class SiteSettings(db.Model):
    """The public landing page text. There is always exactly one row (id 1)."""

    __tablename__ = "site_settings"

    id = db.Column(db.Integer, primary_key=True)
    organizer = db.Column(db.String(120), nullable=False)
    headline = db.Column(db.String(160), nullable=False)
    intro = db.Column(db.String(500), nullable=False)
    contact_email = _optional_text(160)
    contact_phone = _optional_text(40)
    contact_address = _optional_text(240)
    office_hours = _optional_text(120)
    facebook_url = _optional_text(SOCIAL_URL_LIMIT)
    instagram_url = _optional_text(SOCIAL_URL_LIMIT)
    tiktok_url = _optional_text(SOCIAL_URL_LIMIT)
    youtube_url = _optional_text(SOCIAL_URL_LIMIT)
    linkedin_url = _optional_text(SOCIAL_URL_LIMIT)

    def to_dict(self):
        return {"organizer": self.organizer, "headline": self.headline, "intro": self.intro}

    def contact_dict(self):
        return {field: getattr(self, field) or "" for field in CONTACT_FIELDS}

    @property
    def phone_href(self):
        digits = re.sub(r"[^\d+]", "", self.contact_phone or "")
        return f"tel:{digits}" if digits else ""

    @property
    def map_href(self):
        address = (self.contact_address or "").strip()
        return f"https://www.google.com/maps/search/?api=1&query={quote(address)}" if address else ""

    def social_links(self):
        """Configured social pages, in display order, with a short handle."""
        links = []
        for field, label in SOCIAL_NETWORKS.items():
            url = getattr(self, field) or ""
            if url:
                parts = urlsplit(url)
                handle = parts.path.strip("/").split("/")[-1] or parts.netloc
                links.append({"key": field.removesuffix("_url"), "label": label, "url": url, "handle": handle})
        return links

    @property
    def has_contact(self):
        return any(getattr(self, field) for field in CONTACT_FIELDS)
