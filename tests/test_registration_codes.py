"""Registration codes: a pending registration holds hashed email/SMS codes."""

import urllib.error
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from sqlalchemy import func, select
from werkzeug.security import check_password_hash

from fipconnect.extensions import db
from fipconnect.models import Admin, PendingRegistration
from fipconnect.services import notifications, registration
from fipconnect.services.accounts import new_admin
from tests.base import DatabaseTestCase

T0 = datetime(2026, 11, 29, 9, 0, tzinfo=timezone.utc)


class CodeSender:
    """Patches both code senders and remembers the last codes sent."""

    def __init__(self, email_ok=True, sms_ok=True, sms_error=None, email_error=None):
        self.email_ok, self.sms_ok, self.sms_error = email_ok, sms_ok, sms_error
        self.email_error = email_error
        self.email_code = self.sms_code = None
        self.sends = 0

    def email(self, email, code):
        self.email_code = code
        self.sends += 1
        if self.email_error:
            raise self.email_error
        return self.email_ok

    def sms(self, phone, code):
        self.sms_code = code
        if self.sms_error:
            raise self.sms_error
        return self.sms_ok

    def __enter__(self):
        self._patches = [patch.object(notifications, "send_code_email", side_effect=self.email),
                         patch.object(notifications, "send_code_sms", side_effect=self.sms)]
        for p in self._patches:
            p.start()
        return self

    def __exit__(self, *exc):
        for p in self._patches:
            p.stop()


class RegistrationCodeTests(DatabaseTestCase):
    def setUp(self):
        super().setUp()
        self.app = self.make_app()
        self.ctx = self.app.app_context()
        self.ctx.push()
        self.clock = T0
        self.now_patch = patch.object(registration, "now", side_effect=lambda: self.clock)
        self.now_patch.start()

    def tearDown(self):
        self.now_patch.stop()
        db.session.rollback()
        self.ctx.pop()
        super().tearDown()

    def later(self, seconds):
        self.clock = T0 + timedelta(seconds=seconds)

    def start(self, sender=None, **kwargs):
        args = {"email": "new@example.com", "phone": "0917 123 4567", "password": "test-password-123"}
        args.update(kwargs)
        with (sender or CodeSender()) as s:
            self.sender = s
            return registration.start(args.pop("email"), args.pop("phone"), args.pop("password"), **args)

    def rows(self):
        return db.session.scalar(select(func.count()).select_from(PendingRegistration))

    def test_start_sends_both_codes_and_stores_only_hashes(self):
        pending = self.start()
        self.assertRegex(self.sender.email_code, r"^\d{6}$")
        self.assertRegex(self.sender.sms_code, r"^\d{6}$")
        self.assertEqual(pending.phone, "+639171234567")
        self.assertEqual(pending.email, "new@example.com")
        values = [str(getattr(pending, c.name)) for c in PendingRegistration.__table__.columns]
        for code in (self.sender.email_code, self.sender.sms_code):
            self.assertFalse(any(v == code for v in values))
        self.assertTrue(check_password_hash(pending.password_hash, "test-password-123"))
        self.assertEqual(self.rows(), 1)

    def test_start_rejects_bad_phone_taken_email_short_password(self):
        db.session.add(new_admin("taken@example.com", "test-password-123", [0.1] * 128))
        db.session.commit()
        cases = [({"phone": "123"}, "valid mobile number"),
                 ({"email": "taken@example.com"}, "already exists"),
                 ({"password": "short"}, "8 characters")]
        for kwargs, message in cases:
            with self.subTest(kwargs=kwargs):
                with self.assertRaises(registration.RegistrationError) as caught:
                    self.start(**kwargs)
                self.assertIn(message, str(caught.exception))
                self.assertEqual(self.sender.sends, 0)
        self.assertEqual(self.rows(), 0)

    def test_start_send_failure_leaves_nothing(self):
        failures = (
            {"email_ok": False}, {"email_error": ConnectionRefusedError()},
            {"sms_ok": False}, {"sms_error": urllib.error.URLError("down")},
            {"email_ok": False, "sms_ok": False},
        )
        for failure in failures:
            with self.subTest(failure=failure):
                sender = CodeSender(**failure)
                with self.assertRaises(registration.RegistrationError) as caught:
                    self.start(sender)
                self.assertIsNotNone(sender.email_code)
                self.assertIsNotNone(sender.sms_code)
                self.assertEqual(str(caught.exception), "Couldn't send the code. Try again.")
                self.assertEqual(self.rows(), 0)

    def test_start_replacing_deletes_old_row(self):
        first = self.start().id
        self.later(61)  # step 1 can send codes once a minute
        second = self.start(replacing_id=first).id
        self.assertNotEqual(first, second)
        self.assertEqual(self.rows(), 1)
        self.assertIsNone(registration.get(first))

    def test_verify_both_codes_right(self):
        pending = self.start()
        self.assertTrue(registration.verify(pending, f" {self.sender.email_code} ", self.sender.sms_code))
        self.assertIsNotNone(pending.verified_at)
        self.assertEqual(registration.verified(pending.id).id, pending.id)

    def test_verify_one_code_wrong_counts_attempt(self):
        pending = self.start()
        self.assertFalse(registration.verify(pending, self.sender.email_code, "000000"))
        self.assertEqual(pending.attempts, 1)
        self.assertIsNone(registration.verified(pending.id))

    def test_fifth_wrong_try_deletes(self):
        pending = self.start()
        pending_id = pending.id
        for _ in range(registration.MAX_ATTEMPTS - 1):
            self.assertFalse(registration.verify(pending, "000000", "000000"))
        with self.assertRaises(registration.RegistrationError) as caught:
            registration.verify(pending, "000000", "000000")
        self.assertIn("Too many wrong codes", str(caught.exception))
        self.assertIsNone(registration.get(pending_id))

    def test_verify_expired_raises_and_deletes(self):
        pending = self.start()
        pending_id = pending.id
        self.later(601)
        self.assertIsNone(registration.get(pending_id))
        with self.assertRaises(registration.RegistrationError) as caught:
            registration.verify(pending, self.sender.email_code, self.sender.sms_code)
        self.assertEqual(str(caught.exception), "Your codes expired. Start again.")
        self.assertEqual(self.rows(), 0)

    def test_resend_cooldown_and_new_codes(self):
        pending = self.start()
        old = (self.sender.email_code, self.sender.sms_code)
        self.later(30)
        with CodeSender(), self.assertRaises(registration.RegistrationError) as caught:
            registration.resend(pending)
        self.assertIn("Wait a minute", str(caught.exception))
        self.later(61)
        with CodeSender() as sender:
            registration.resend(pending)
        self.assertIsNotNone(sender.email_code)
        if (sender.email_code, sender.sms_code) != old:
            self.assertFalse(registration.verify(pending, *old))
        self.assertTrue(registration.verify(pending, sender.email_code, sender.sms_code))

    def test_resend_failure_keeps_old_codes(self):
        pending = self.start()
        old = (self.sender.email_code, self.sender.sms_code)
        self.later(61)
        with CodeSender(sms_ok=False), self.assertRaises(registration.RegistrationError):
            registration.resend(pending)
        self.assertTrue(registration.verify(pending, *old))

    def test_admin_has_phone_column(self):
        admin = new_admin("p@example.com", "test-password-123", [0.1] * 128)
        admin.phone = "+639171234567"
        db.session.add(admin)
        db.session.commit()
        self.assertEqual(db.session.scalar(select(Admin.phone)), "+639171234567")


class ReviewFixTests(RegistrationCodeTests):
    def test_verified_registration_lasts_30_minutes_for_the_id_step(self):
        pending = self.start()
        self.later(500)  # codes typed in near the end of their 10 minutes
        self.assertTrue(registration.verify(pending, self.sender.email_code, self.sender.sms_code))
        self.later(500 + 25 * 60)
        self.assertIsNotNone(registration.verified(pending.id))
        self.later(500 + 31 * 60)
        self.assertIsNone(registration.verified(pending.id))

    def test_step1_again_within_a_minute_is_refused_for_same_phone_or_email(self):
        first = self.start()
        self.later(20)
        for kwargs in ({"replacing_id": first.id}, {"email": "other@example.com"},
                       {"phone": "09998887777"}):
            with self.subTest(kwargs=kwargs):
                with self.assertRaises(registration.RegistrationError) as caught:
                    self.start(**kwargs)
                self.assertIn("Wait a minute", str(caught.exception))
                self.assertEqual(self.sender.sends, 0)
        self.later(61)
        self.start(replacing_id=first.id)
        self.assertEqual(self.rows(), 1)
