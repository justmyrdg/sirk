"""SMS through SMS Gate, and the registration code email/SMS."""

import base64
import json
import os
from unittest.mock import MagicMock, patch

from fipconnect.services import notifications
from tests.base import DatabaseTestCase

GATE = {"SMSGATE_USERNAME": "U", "SMSGATE_PASSWORD": "P", "SMSGATE_DEVICE_ID": "DEV"}
SMTP_ENV = {"FIP_SMTP_HOST": "smtp.example.com", "FIP_SMTP_FROM": "sender@example.com"}


def ok_response():
    response = MagicMock(status=202)
    response.__enter__.return_value = response
    return response


class SmsGateTests(DatabaseTestCase):
    def setUp(self):
        super().setUp()
        self.app = self.make_app()

    def sms(self, env, to="+639171234567", body="Hello"):
        with patch.dict(os.environ, env), \
                patch.object(notifications.urllib.request, "urlopen", return_value=ok_response()) as urlopen:
            with self.app.app_context():
                result = notifications.send_sms(to, body)
        return result, urlopen

    def test_send_sms_posts_json_with_basic_auth_and_user_agent(self):
        result, urlopen = self.sms(GATE)
        self.assertTrue(result)
        request = urlopen.call_args.args[0]
        self.assertTrue(request.full_url.endswith("/3rdparty/v1/messages"))
        self.assertTrue(request.full_url.startswith("https://api.sms-gate.app/"))
        payload = json.loads(request.data)
        self.assertEqual(payload["textMessage"]["text"], "Hello")
        self.assertEqual(payload["phoneNumbers"], ["+639171234567"])
        self.assertEqual(payload["deviceId"], "DEV")
        headers = {k.lower(): v for k, v in request.header_items()}
        self.assertEqual(headers["authorization"], "Basic " + base64.b64encode(b"U:P").decode())
        self.assertEqual(headers["user-agent"], "FIPConnect/1.0")
        self.assertEqual(headers["content-type"], "application/json")

    def test_send_sms_without_device_id_omits_it(self):
        _, urlopen = self.sms({"SMSGATE_USERNAME": "U", "SMSGATE_PASSWORD": "P"})
        self.assertNotIn("deviceId", json.loads(urlopen.call_args.args[0].data))

    def test_send_sms_unconfigured_returns_false_and_does_not_call(self):
        result, urlopen = self.sms({})
        self.assertFalse(result)
        urlopen.assert_not_called()

    def test_normalise_phone(self):
        self.assertEqual(notifications.normalise_phone("0917 123-4567"), "+639171234567")
        self.assertEqual(notifications.normalise_phone("9171234567"), "+639171234567")
        self.assertEqual(notifications.normalise_phone("+639171234567"), "+639171234567")
        self.assertIsNone(notifications.normalise_phone("123"))

    def test_code_sms_text(self):
        with patch.dict(os.environ, GATE), \
                patch.object(notifications.urllib.request, "urlopen", return_value=ok_response()) as urlopen:
            with self.app.app_context():
                self.assertTrue(notifications.send_code_sms("+639171234567", "482913"))
        text = json.loads(urlopen.call_args.args[0].data)["textMessage"]["text"]
        self.assertIn("482913", text)
        self.assertIn("expires in 10 minutes", text)

    def test_code_email_has_code_in_subject_html_and_plain(self):
        smtp = MagicMock()
        with patch.dict(os.environ, SMTP_ENV), patch.object(notifications.smtplib, "SMTP", smtp):
            with self.app.app_context():
                self.assertTrue(notifications.send_code_email("new@example.com", "482913"))
        message = smtp.return_value.__enter__.return_value.send_message.call_args.args[0]
        self.assertEqual(message["Subject"], "FIPConnect registration code: 482913")
        self.assertEqual(message["To"], "new@example.com")
        self.assertIn("482913", message.get_body(preferencelist=("html",)).get_content())
        self.assertIn("482913", message.get_body(preferencelist=("plain",)).get_content())

    def test_code_email_unconfigured_returns_false(self):
        with patch.dict(os.environ, {}), self.app.app_context():
            self.assertFalse(notifications.send_code_email("new@example.com", "482913"))

    def test_client_sms_uses_sms_gate(self):
        with patch.dict(os.environ, GATE), \
                patch.object(notifications.urllib.request, "urlopen", return_value=ok_response()) as urlopen:
            with self.app.app_context():
                self.assertTrue(notifications.send_client_sms(
                    {"phone": "09171234567", "reference": "FIP-1", "eventName": "E"}, "Approved"))
        payload = json.loads(urlopen.call_args.args[0].data)
        self.assertEqual(payload["phoneNumbers"], ["+639171234567"])
        self.assertIn("APPROVED", payload["textMessage"]["text"])
        self.assertIn("FIP-1", payload["textMessage"]["text"])
