"""Every step shows its date, time (Philippine time) and how long ago."""

import os
import re
from datetime import datetime, timedelta, timezone
from unittest import TestCase
from unittest.mock import MagicMock, patch

from fipconnect.services import notifications
from fipconnect.views import date_ph, datetime_ph, time_ago, time_ph
from tests.base import DatabaseTestCase

UTC = timezone.utc
# 11:30 PM UTC on Nov 28 is 7:30 AM on Nov 29 in Manila.
LATE_UTC = datetime(2026, 11, 28, 23, 30, tzinfo=UTC)


class TimestampFilterTests(TestCase):
    def test_dates_and_times_are_philippine_time(self):
        self.assertEqual(date_ph(LATE_UTC), "Nov 29, 2026")
        self.assertEqual(time_ph(LATE_UTC), "7:30 AM")
        self.assertEqual(datetime_ph(LATE_UTC), "Nov 29, 2026 · 7:30 AM")
        self.assertEqual(time_ph(datetime(2026, 11, 29, 4, 5, tzinfo=UTC)), "12:05 PM")
        self.assertEqual(time_ph(datetime(2026, 11, 29, 16, 0, tzinfo=UTC)), "12:00 AM")

    def test_naive_datetimes_are_treated_as_utc_and_plain_dates_still_work(self):
        self.assertEqual(datetime_ph(datetime(2026, 11, 28, 23, 30)), "Nov 29, 2026 · 7:30 AM")
        self.assertEqual(date_ph("2027-11-16"), "Nov 16, 2027")
        self.assertEqual(time_ph("2027-11-16"), "")
        self.assertEqual(datetime_ph(None), "")

    def test_time_ago(self):
        now = LATE_UTC
        cases = [(timedelta(seconds=20), "just now"), (timedelta(minutes=1), "1 minute ago"),
                 (timedelta(minutes=45), "45 minutes ago"), (timedelta(hours=1), "1 hour ago"),
                 (timedelta(hours=2, minutes=50), "2 hours ago"), (timedelta(hours=30), "yesterday"),
                 (timedelta(days=3), "3 days ago"), (timedelta(days=45), "1 month ago"),
                 (timedelta(days=100), "3 months ago"), (timedelta(days=800), "2 years ago"),
                 (timedelta(minutes=-5), "just now")]
        for delta, expected in cases:
            with self.subTest(delta=delta):
                self.assertEqual(time_ago(now - delta, now=now), expected)
        self.assertEqual(time_ago(None, now=now), "")




class StatusEmailTimeTests(DatabaseTestCase):
    def test_email_says_when_it_was_updated(self):
        smtp = MagicMock()
        env = {"FIP_SMTP_HOST": "smtp.example.com", "FIP_SMTP_FROM": "sender@example.com"}
        inquiry = {"email": "c@example.com", "name": "Ana", "reference": "FIP-1", "eventName": "E",
                   "eventDate": "2026-12-16"}
        with patch.dict(os.environ, env), patch.object(notifications.smtplib, "SMTP", smtp), \
                patch.object(notifications, "now", return_value=LATE_UTC):
            app = self.make_app()
            with app.app_context():
                notifications.send_client_email(inquiry, "Cancelled")
        message = smtp.return_value.__enter__.return_value.send_message.call_args.args[0]
        html = message.get_body(preferencelist=("html",)).get_content()
        plain = message.get_body(preferencelist=("plain",)).get_content()
        self.assertIn("Updated: Nov 29, 2026 · 7:30 AM (Philippine time)", plain)
        self.assertIn("Nov 29, 2026 · 7:30 AM", html)
        self.assertIn("Updated", html)
