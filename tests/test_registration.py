import re
import unittest
from unittest.mock import patch

from cryptography.fernet import InvalidToken

from fipconnect.services import face

ADMIN = "http://admin.localhost"


class IdFaceHelperTests(unittest.TestCase):
    def test_faces_match_threshold(self):
        self.assertTrue(face.faces_match([0.0] * 128, [0.0] * 128))
        self.assertTrue(face.faces_match([0.0] * 128, [0.05] * 128))
        self.assertFalse(face.faces_match([0.0] * 128, [0.06] * 128))

    def test_id_document_round_trip(self):
        token = face.encrypt_id_document("k", "ZmFrZQ==")
        self.assertEqual(face.decrypt_id_document("k", token), "ZmFrZQ==")
        with self.assertRaises(InvalidToken):
            face.face_cipher("k").decrypt(token.encode("ascii"))

    def test_extract_id_uses_id_operation(self):
        with patch.object(face, "validate_face_image"), \
                patch.object(face, "call_face_service", return_value={"embedding": [0.1] * 128}) as call:
            self.assertEqual(face.extract_id_face_embedding("img", "http://x", "t"), [0.1] * 128)
        self.assertEqual(call.call_args[0][0], "extract-id")
        with patch.object(face, "validate_face_image"), \
                patch.object(face, "call_face_service", return_value={"embedding": [1] * 5}):
            with self.assertRaises(RuntimeError):
                face.extract_id_face_embedding("img", "http://x", "t")


from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from fipconnect.extensions import db
from fipconnect.models import Admin
from tests.base import DatabaseTestCase

ID_IMAGE = "aWQtcGhvdG8="
FACE_IMAGE = "ZmFjZS1waG90bw=="


class RegisterApiTests(DatabaseTestCase):
    def setUp(self):
        super().setUp()
        self.app = self.make_app()
        self.client = self.app.test_client()

    def csrf(self):
        return self.client.get("/api/admin/bootstrap", base_url=ADMIN).get_json()["csrfToken"]

    def register(self, email="new@example.com", id_vec=None, live_vec=None, body=None,
                 id_error=None, base_url=ADMIN, csrf=None):
        payload = body if body is not None else {
            "email": email, "password": "test-password-123",
            "idImage": ID_IMAGE, "faceImage": FACE_IMAGE}
        id_mock = {"side_effect": id_error} if id_error else {"return_value": id_vec or [0.1] * 128}
        with patch.object(face, "extract_id_face_embedding", **id_mock) as id_extract, \
                patch.object(face, "extract_face_embedding", return_value=live_vec or [0.1] * 128) as live:
            token = csrf if csrf is not None else (self.csrf() if base_url == ADMIN else "")
            response = self.client.post("/api/register", base_url=base_url,
                                        headers={"X-CSRF-Token": token}, json=payload)
        self.id_extract, self.live_extract = id_extract, live
        return response

    def count(self):
        with self.app.app_context():
            return db.session.scalar(select(func.count()).select_from(Admin))

    def test_register_creates_signed_in_admin_with_encrypted_id(self):
        response = self.register()
        self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
        self.assertTrue(response.get_json()["ok"])
        self.assertEqual(self.client.get("/", base_url=ADMIN).status_code, 200)
        with self.app.app_context():
            row = db.session.scalar(select(Admin).where(Admin.email == "new@example.com"))
            self.assertEqual(face.decrypt_face_embedding(self.app.secret_key, row.face_embedding), [0.1] * 128)
            self.assertEqual(face.decrypt_id_document(self.app.secret_key, row.id_document), ID_IMAGE)
            self.assertIsNotNone(row.id_uploaded_at)

    def test_register_works_when_admins_already_exist(self):
        self.assertEqual(self.register("one@example.com").status_code, 200)
        self.client.post("/logout", base_url=ADMIN)
        self.assertEqual(self.register("two@example.com").status_code, 200)
        self.assertEqual(self.count(), 2)

    def test_face_not_matching_id_is_refused(self):
        response = self.register(id_vec=[0.0] * 128, live_vec=[0.1] * 128)
        self.assertEqual(response.status_code, 400)
        self.assertIn("doesn't match", response.get_json()["error"])
        self.assertEqual(self.count(), 0)

    def test_missing_id_is_refused_before_face_service(self):
        response = self.register(body={"email": "new@example.com", "password": "test-password-123",
                                       "faceImage": FACE_IMAGE})
        self.assertEqual(response.status_code, 400)
        self.assertIn("valid ID", response.get_json()["error"])
        self.id_extract.assert_not_called()
        self.live_extract.assert_not_called()

    def test_no_face_on_id_is_refused(self):
        response = self.register(id_error=ValueError("No face found on the ID. Upload a clearer photo."))
        self.assertEqual(response.status_code, 400)
        self.assertIn("No face found on the ID", response.get_json()["error"])
        self.assertEqual(self.count(), 0)

    def test_duplicate_email_409(self):
        self.assertEqual(self.register().status_code, 200)
        self.client.post("/logout", base_url=ADMIN)
        self.assertEqual(self.register().status_code, 409)

    def test_duplicate_during_scan_409(self):
        with patch.object(db.session, "commit", side_effect=IntegrityError("x", {}, Exception())):
            response = self.register()
        self.assertEqual(response.status_code, 409)
        self.assertNotEqual(self.client.get("/", base_url=ADMIN).status_code, 200)

    def test_bad_csrf_refused(self):
        response = self.register(csrf="wrong")
        self.assertEqual(response.status_code, 400)  # the project's require_csrf status
        self.assertEqual(self.count(), 0)

    def test_large_body_not_413(self):
        body = {"email": "new@example.com", "password": "test-password-123",
                "idImage": "A" * 1_200_000, "faceImage": FACE_IMAGE}
        self.assertNotEqual(self.register(body=body).status_code, 413)

    def test_register_client_host_404(self):
        self.assertEqual(self.register(base_url="http://localhost").status_code, 404)


class RegisterPageTests(RegisterApiTests):
    def page(self, path):
        return self.client.get(path, base_url=ADMIN)

    def test_register_page_has_form_and_id_field(self):
        html = self.page("/register").get_data(as_text=True)
        self.assertIn('data-flow="signup"', html)
        self.assertIn('name="id_image"', html)
        self.assertIn("face-capture", html)

    def test_register_redirects_when_signed_in(self):
        self.assertEqual(self.register().status_code, 200)
        response = self.page("/register")
        self.assertEqual(response.status_code, 303)
        self.assertTrue(response.headers["Location"].endswith("/"))

    def test_setup_redirects_to_register(self):
        response = self.page("/setup")
        self.assertEqual(response.status_code, 303)
        self.assertTrue(response.headers["Location"].endswith("/register"))

    def test_login_with_no_admins_redirects_to_register(self):
        response = self.page("/login")
        self.assertEqual(response.status_code, 303)
        self.assertTrue(response.headers["Location"].endswith("/register"))

    def test_login_page_links_to_register(self):
        self.assertEqual(self.register().status_code, 200)
        self.client.post("/logout", base_url=ADMIN)
        self.assertIn('href="/register"', self.page("/login").get_data(as_text=True))

    def test_setup_admin_api_works_without_switch(self):
        with patch.object(face, "extract_face_embedding", return_value=[0.1] * 128):
            response = self.client.post(
                "/api/setup-admin", base_url=ADMIN, headers={"X-CSRF-Token": self.csrf()},
                json={"email": "admin@example.com", "password": "test-password-123",
                      "faceImage": FACE_IMAGE})
        self.assertEqual(response.status_code, 200)


class IdDocumentLoadingTests(RegisterApiTests):
    def test_loading_an_admin_does_not_load_the_id_photo(self):
        from sqlalchemy import inspect
        self.assertEqual(self.register().status_code, 200)
        with self.app.app_context():
            admin_id = db.session.scalar(select(Admin.id))
            db.session.expunge_all()
            admin = db.session.get(Admin, admin_id)
            self.assertIn("id_document", inspect(admin).unloaded)
