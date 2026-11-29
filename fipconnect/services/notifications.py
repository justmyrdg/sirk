"""Notifications by email (SMTP) and SMS (SMS Gate): client inquiry updates
and admin registration codes.

Both are optional: each is skipped unless its settings are present, and a
failure never undoes the saved inquiry or status change."""

import base64
import json
import os
import re
import smtplib
import ssl
import urllib.request
from datetime import date, datetime, timezone
from email.message import EmailMessage
from email.utils import make_msgid
from pathlib import Path

from flask import current_app, render_template

LOGO = Path("images") / "logo_flare.png"
HEADLINES = {
    "Submitted": "We received your inquiry",
    "Under Review": "Your inquiry is being reviewed",
    "Awaiting Client Response": "We need your response",
    "Approved": "Your inquiry is approved",
    "Declined": "Your inquiry was not approved",
    "Cancelled": "Your inquiry was cancelled",
}
# Badge background / text colour per status.
STATUS_COLOURS = {
    "Submitted": {"background": "#e8eefb", "text": "#173f7a"},
    "Under Review": {"background": "#fff4e5", "text": "#9a4d00"},
    "Awaiting Client Response": {"background": "#fff4e5", "text": "#9a4d00"},
    "Approved": {"background": "#e3f4ea", "text": "#1f7a4d"},
    "Declined": {"background": "#fde8e7", "text": "#b42318"},
    "Cancelled": {"background": "#eef0f3", "text": "#4b5565"},
}
DEFAULT_COLOUR = STATUS_COLOURS["Submitted"]
SMS_REMARK_LIMIT = 300  # keeps the text message short
# A remark added without a status change is sent as a note, not as the status news again.
NOTE_HEADLINE = "A note about your inquiry"
NOTE_TEXT = "The FIP team added a note about your event inquiry. Your inquiry status has not changed."
NOTE_SMS = "FIP added a note about your FIPConnect inquiry."


def now():
    return datetime.now(timezone.utc)


def written_date(value):
    """'2026-12-16' -> 'December 16, 2026' (anything else is shown as given)."""
    try:
        day = date.fromisoformat(str(value)[:10])
    except ValueError:
        return value
    return f"{day:%B} {day.day}, {day.year}"


def add_designed_version(message, context):
    """Add the branded HTML version, with the logo embedded in the email
    (so it shows without the mail app loading outside images)."""
    logo_cid = make_msgid(domain="fipconnect")
    html = render_template("email/status_update.html", logo_cid=logo_cid[1:-1], **context)
    message.add_alternative(html, subtype="html")
    logo = Path(current_app.static_folder) / LOGO
    if logo.is_file():
        message.get_payload()[1].add_related(
            logo.read_bytes(), "image", "png", cid=logo_cid, filename="logo.png"
        )


def smtp_sender():
    return os.environ.get("FIP_SMTP_FROM") or os.environ.get("FIP_SMTP_USERNAME")


def smtp_configured():
    return bool(os.environ.get("FIP_SMTP_HOST") and smtp_sender())


def send_email(message):
    """Send through SMTP (sets From). False when SMTP isn't configured."""
    if not smtp_configured():
        current_app.logger.info("Email skipped: SMTP is not fully configured.")
        return False
    username = os.environ.get("FIP_SMTP_USERNAME")
    password = os.environ.get("FIP_SMTP_PASSWORD")
    message["From"] = smtp_sender()
    port = int(os.environ.get("FIP_SMTP_PORT", "587"))
    timeout = int(os.environ.get("FIP_SMTP_TIMEOUT", "15"))
    use_ssl = os.environ.get("FIP_SMTP_USE_SSL", "false").lower() == "true"
    smtp_class = smtplib.SMTP_SSL if use_ssl else smtplib.SMTP
    smtp_kwargs = {"host": os.environ["FIP_SMTP_HOST"], "port": port, "timeout": timeout}
    if use_ssl:
        smtp_kwargs["context"] = ssl.create_default_context()
    with smtp_class(**smtp_kwargs) as smtp:
        smtp.ehlo()
        if not use_ssl:
            smtp.starttls(context=ssl.create_default_context())
            smtp.ehlo()
        if username and password:
            smtp.login(username, password)
        smtp.send_message(message)
    return True


def send_client_email(inquiry, status, remark="", note_only=False):
    """Send a client update when SMTP settings are configured."""
    if not (smtp_configured() and inquiry.get("email")):
        current_app.logger.info("Email notification skipped: SMTP is not fully configured.")
        return False

    reference = inquiry.get("reference", "")
    event_name = inquiry.get("eventName", "your event")
    event_date = written_date(inquiry.get("eventDate", ""))
    status_messages = {
        "Submitted": "We have received your event inquiry and our team will review it.",
        "Under Review": "Your event inquiry is currently being reviewed by our team.",
        "Awaiting Client Response": "Our team needs your response before we can proceed with your inquiry.",
        "Approved": "Good news! Your event inquiry has been approved by Flare Infinity Productions. Our team will contact you about the next steps.",
        "Declined": "We are sorry, but your event inquiry was not approved. Please contact our team if you need assistance.",
        "Cancelled": "Your event inquiry has been marked as cancelled. Please contact our team if you believe this is a mistake.",
    }
    message = EmailMessage()
    if note_only:
        subject = f"FIPConnect: a note about your inquiry ({reference})"
        headline, text = NOTE_HEADLINE, NOTE_TEXT
    else:
        subject = f"FIPConnect inquiry update: {status} ({reference})"
        headline = HEADLINES.get(status, "Your inquiry was updated")
        text = status_messages.get(status, "Your inquiry status has been updated.")
    message["Subject"] = subject
    message["To"] = inquiry["email"]
    name = inquiry.get("name", "Client")
    status_url = current_app.config["CLIENT_URL"].rstrip("/") + "/status"
    from fipconnect.views import datetime_ph
    updated_at = datetime_ph(now())
    # Plain-text copy, for mail apps that don't show HTML.
    message.set_content(
        f"Hello {name},\n\n"
        f"{text}\n\n"
        f"Event: {event_name}\nRequested date: {event_date}\n"
        f"Inquiry status: {status}\n"
        f"Updated: {updated_at} (Philippine time)\n"
        f"Tracking/reference code: {reference}\n\n"
        + (f"Note from the FIP team: {remark}\n\n" if remark else "")
        + f"You can track your inquiry at {status_url} by entering this code. "
        "Keep this code private. An approved inquiry is subject to the next booking and event-detail steps communicated by FIP.\n\n"
        "Thank you,\nFlare Infinity Productions"
    )
    add_designed_version(message, {
        "subject": subject, "status": status, "headline": headline,
        "colour": STATUS_COLOURS.get(status, DEFAULT_COLOUR), "name": name, "message": text,
        "event_name": event_name, "event_date": event_date, "reference": reference, "status_url": status_url,
        "updated_at": updated_at,
        "remark": remark,
    })
    return send_email(message)


SMSGATE_URL = "https://api.sms-gate.app/3rdparty/v1"
USER_AGENT = "FIPConnect/1.0"  # SMS Gate's Cloudflare refuses Python's default


def normalise_phone(raw):
    """Philippine mobile (09..., 9..., +63...) or any E.164 number -> E.164, else None."""
    number = str(raw or "").strip().replace(" ", "").replace("-", "")
    if number.startswith("09") and len(number) == 11:
        number = "+63" + number[1:]
    elif number.startswith("9") and len(number) == 10:
        number = "+63" + number
    return number if re.fullmatch(r"\+[1-9]\d{7,14}", number) else None


def send_sms(to_number, body):
    """Send one SMS through SMS Gate. False when it isn't configured; raises
    urllib errors when sending fails, so callers decide what that means."""
    username = os.environ.get("SMSGATE_USERNAME")
    password = os.environ.get("SMSGATE_PASSWORD")
    if not (username and password):
        current_app.logger.info("SMS skipped: SMS Gate is not configured.")
        return False
    payload = {"textMessage": {"text": body}, "phoneNumbers": [to_number]}
    device_id = os.environ.get("SMSGATE_DEVICE_ID")
    if device_id:
        payload["deviceId"] = device_id
    url = (os.environ.get("SMSGATE_URL") or SMSGATE_URL).rstrip("/") + "/messages"
    credentials = base64.b64encode(f"{username}:{password}".encode("utf-8")).decode("ascii")
    sms_request = urllib.request.Request(
        url, data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": f"Basic {credentials}", "Content-Type": "application/json",
                 "User-Agent": USER_AGENT},
        method="POST",
    )
    with urllib.request.urlopen(sms_request, timeout=15) as response:
        return 200 <= response.status < 300


def send_client_sms(inquiry, status, remark="", note_only=False):
    """Send a client update by SMS when SMS Gate is configured."""
    to_number = normalise_phone(inquiry.get("phone"))
    if to_number is None:
        current_app.logger.warning("SMS notification skipped: client phone is not a valid mobile number.")
        return False

    reference = inquiry.get("reference", "")
    event_name = inquiry.get("eventName", "your event")
    sms_messages = {
        "Submitted": "We received your FIPConnect inquiry.",
        "Under Review": "Your FIPConnect inquiry is now under review.",
        "Awaiting Client Response": "FIP needs your response to proceed with your inquiry.",
        "Approved": "Good news! Your FIPConnect event inquiry has been APPROVED. FIP will contact you about next steps.",
        "Declined": "Your FIPConnect event inquiry was not approved. Please contact Flare Infinity Productions for assistance.",
        "Cancelled": "Your FIPConnect event inquiry has been marked as cancelled. Contact FIP if you have questions.",
    }
    lead = NOTE_SMS if note_only else sms_messages.get(status, "Your inquiry status has been updated.")
    body = f"{lead} Event: {event_name}. Status: {status}. Tracking code: {reference}. Use this code on the FIPConnect website to track your inquiry."
    if remark:
        # Plain "..." (not the single-character ellipsis) keeps the SMS in the cheaper GSM-7 encoding.
        short = remark if len(remark) <= SMS_REMARK_LIMIT else remark[:SMS_REMARK_LIMIT - 3] + "..."
        body += f" Note: {short}"
    return send_sms(to_number, body)


# ---- Admin registration codes ----------------------------------------------

def send_code_email(email, code):
    """The registration code by email. False when SMTP isn't configured."""
    if not smtp_configured():
        return False
    message = EmailMessage()
    subject = f"FIPConnect registration code: {code}"
    message["Subject"] = subject
    message["To"] = email
    message.set_content(
        f"Your FIPConnect registration code is {code}.\n\n"
        "This code expires in 10 minutes. If you didn't try to register, ignore this email.\n\n"
        "Flare Infinity Productions"
    )
    logo_cid = make_msgid(domain="fipconnect")
    html = render_template("email/verification_code.html", logo_cid=logo_cid[1:-1],
                           subject=subject, code=code)
    message.add_alternative(html, subtype="html")
    logo = Path(current_app.static_folder) / LOGO
    if logo.is_file():
        message.get_payload()[1].add_related(
            logo.read_bytes(), "image", "png", cid=logo_cid, filename="logo.png"
        )
    return send_email(message)


def send_code_sms(phone, code):
    """The registration code by SMS. False when SMS Gate isn't configured."""
    return send_sms(phone, f"Your FIPConnect registration code is {code}. It expires in 10 minutes. Don't share it.")


def notify_client(inquiry, status, remark="", note_only=False):
    # Notification failures must not undo a saved inquiry/status update.
    try:
        send_client_email(inquiry, status, remark, note_only=note_only)
    except Exception:
        current_app.logger.exception("Unable to send FIPConnect email notification.")
    try:
        send_client_sms(inquiry, status, remark, note_only=note_only)
    except Exception:
        current_app.logger.exception("Unable to send FIPConnect SMS notification.")
