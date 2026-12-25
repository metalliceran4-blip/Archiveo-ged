# -*- coding: utf-8 -*-
"""Tests de la capture depuis le telephone (serveur local, sur 127.0.0.1)."""
import io
import sys
import tempfile
import unittest
import urllib.error
import urllib.request
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import phone  # noqa: E402
from PIL import Image  # noqa: E402


def multipart(fields):
    b = uuid.uuid4().hex
    body = b""
    for name, fn, ct, data in fields:
        body += f'--{b}\r\nContent-Disposition: form-data; name="{name}"'.encode() + (f'; filename="{fn}"'.encode() if fn else b"") + (f"\r\nContent-Type: {ct}".encode() if ct else b"") + b"\r\n\r\n" + data + b"\r\n"
    return body + f"--{b}--\r\n".encode(), f"multipart/form-data; boundary={b}"


def jpg(color="white"):
    bio = io.BytesIO()
    Image.new("RGB", (600, 800), color).save(bio, "JPEG")
    return bio.getvalue()


class TestTelephone(unittest.TestCase):
    def setUp(self):
        self.got = []
        self.srv = phone.PhoneServer(tempfile.mkdtemp(), on_file=self.got.append, host="127.0.0.1").start()
        self.base = f"http://127.0.0.1:{self.srv.port}/{self.srv.token}/"

    def tearDown(self):
        self.srv.stop()

    def post(self, body, ct):
        return urllib.request.urlopen(urllib.request.Request(self.base + "upload", data=body, headers={"Content-Type": ct}))

    def test_page_et_jeton(self):
        self.assertEqual(urllib.request.urlopen(self.base).status, 200)
        with self.assertRaises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(f"http://127.0.0.1:{self.srv.port}/mauvais/")
        self.assertEqual(e.exception.code, 404)

    def test_photos_en_un_pdf(self):
        body, ct = multipart([("f", "a.jpg", "image/jpeg", jpg()), ("f", "b.jpg", "image/jpeg", jpg("gray")), ("un", None, None, b"1")])
        self.assertEqual(self.post(body, ct).status, 200)
        self.assertEqual(len(self.got), 1)
        self.assertTrue(Path(self.got[0]).read_bytes().startswith(b"%PDF"))

    def test_une_photo_par_document_et_pdf_direct(self):
        body, ct = multipart([("f", "a.jpg", "image/jpeg", jpg()), ("f", "b.jpg", "image/jpeg", jpg("gray")), ("f", "s.pdf", "application/pdf", b"%PDF-1.4\n")])
        self.post(body, ct)
        self.assertEqual(len(self.got), 3)

    def test_refus(self):
        body, ct = multipart([("f", "x.txt", "text/plain", b"bonjour")])
        with self.assertRaises(urllib.error.HTTPError) as e:
            self.post(body, ct)
        self.assertEqual(e.exception.code, 400)
        self.srv.max_bytes = 1000
        with self.assertRaises(urllib.error.HTTPError) as e2:
            urllib.request.urlopen(urllib.request.Request(self.base + "upload", data=b"x" * 5000, headers={"Content-Type": "multipart/form-data; boundary=a"}))
        self.assertEqual(e2.exception.code, 413)


if __name__ == "__main__":
    unittest.main()
