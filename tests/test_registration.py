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
