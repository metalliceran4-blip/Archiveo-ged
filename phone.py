# -*- coding: utf-8 -*-
"""Archiveo - capture depuis le telephone : petit serveur LOCAL (reseau domestique) qui recoit des photos ou des PDF.
Demarre a la demande, protege par une adresse secrete a usage unique, arrete a la fermeture de la fenetre. Aucune donnee ne quitte votre reseau."""
import io
import re
import secrets
import socket
import threading
from email.parser import BytesParser
from email import policy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from datetime import datetime

try:
    from PIL import Image, ImageOps
except Exception:          # pragma: no cover
    Image = ImageOps = None

PAGE = """<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Archiveo - envoyer un document</title>
<style>body{font-family:system-ui,Segoe UI,Arial;margin:0;background:#eef3f6;color:#1f2d3a}main{max-width:520px;margin:0 auto;padding:22px}
h1{font-size:1.5em;margin:6px 0 4px}.card{background:#fff;border-radius:14px;padding:18px;margin-top:14px;box-shadow:0 1px 4px #0002}
input[type=file]{width:100%;padding:14px;border:2px dashed #0e8fa3;border-radius:10px;background:#f7fcfd;box-sizing:border-box}
button{width:100%;margin-top:14px;padding:16px;font-size:1.1em;border:0;border-radius:10px;background:#0e8fa3;color:#fff;font-weight:600}
label{display:block;margin-top:12px}.muted{color:#6b7c8a;font-size:.9em}</style></head><body><main>
<h1>Archiveo</h1><div class="muted">Envoyer un document vers votre ordinateur</div>
<form class="card" method="post" action="upload" enctype="multipart/form-data">
<input type="file" name="f" accept="image/*,application/pdf" multiple required>
<label><input type="checkbox" name="un" value="1" checked> Plusieurs photos = un seul document (pages dans l'ordre)</label>
<button type="submit">Envoyer</button></form>
<div class="card muted">Prenez la photo bien à plat, avec de la lumière, puis choisissez « Appareil photo » ou « Photothèque ».</div>
</main></body></html>"""

DONE = """<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Archiveo</title>
<style>body{font-family:system-ui,Segoe UI,Arial;margin:0;background:#eef3f6}main{max-width:520px;margin:0 auto;padding:22px}.card{background:#fff;border-radius:14px;padding:18px;box-shadow:0 1px 4px #0002}
a{display:block;text-align:center;margin-top:14px;padding:14px;border-radius:10px;background:#0e8fa3;color:#fff;text-decoration:none;font-weight:600}</style></head>
<body><main><div class="card"><h2 style="color:#0a7a3d">✔ %s</h2><p>Le document est sur votre ordinateur : Archiveo vous proposera de le classer.</p><a href="./">Envoyer un autre document</a></div></main></body></html>"""


def local_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


def images_to_pdf(images, dest):
    """Photos -> un PDF (une page par photo), redressees selon l'orientation EXIF et reduites a 2400 px."""
    if Image is None:
        raise RuntimeError("Pillow est requis pour convertir les photos.")
    pages = []
    for data in images:
        im = Image.open(io.BytesIO(data))
        im = ImageOps.exif_transpose(im).convert("RGB")
        im.thumbnail((2400, 2400))
        pages.append(im)
    if not pages:
        raise ValueError("Aucune image.")
    pages[0].save(str(dest), "PDF", resolution=200.0, save_all=True, append_images=pages[1:], quality=85)
    return str(dest)


def _safe(name, default="document"):
    n = re.sub(r"[^\w .()-]+", "_", (name or default))[:80].strip(" .")
    return n or default


class PhoneServer:
    """Serveur de reception. on_file(chemin_pdf) est appele (depuis un thread) pour chaque document recu."""

    def __init__(self, dest_dir, on_file=None, port=0, max_mb=60, host="0.0.0.0"):
        self.dest = Path(dest_dir)
        self.on_file = on_file
        self.port = port
        self.max_bytes = int(max_mb) * 1048576
        self.host = host
        self.token = secrets.token_urlsafe(12)
        self.httpd = None
        self.thread = None
        self.received = []

    def url(self, ip=None):
        return f"http://{ip or local_ip()}:{self.port}/{self.token}/"

    def start(self):
        self.dest.mkdir(parents=True, exist_ok=True)
        srv = self

        class H(BaseHTTPRequestHandler):
            server_version = "Archiveo"

            def log_message(self, *a):
                pass

            def _send(self, code, body, ctype="text/html; charset=utf-8"):
                b = body.encode("utf-8") if isinstance(body, str) else body
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(b)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(b)

            def _route(self):
                m = re.match(r"^/([\w-]+)/(upload)?$", self.path.split("?")[0])
                if not m or not secrets.compare_digest(m.group(1), srv.token):
                    return None
                return m.group(2) or ""

            def do_GET(self):
                if self._route() is None:
                    return self._send(404, "Introuvable")
                self._send(200, PAGE)

            def do_POST(self):
                if self._route() != "upload":
                    return self._send(404, "Introuvable")
                n = int(self.headers.get("Content-Length") or 0)
                if n <= 0 or n > srv.max_bytes:
                    return self._send(413, "Fichier trop volumineux (limite %d Mo)." % (srv.max_bytes // 1048576))
                ctype = self.headers.get("Content-Type", "")
                if not ctype.lower().startswith("multipart/form-data"):
                    return self._send(400, "Requête invalide")
                body = self.rfile.read(n)
                try:
                    msg = BytesParser(policy=policy.default).parsebytes(b"Content-Type: " + ctype.encode("latin-1") + b"\r\nMIME-Version: 1.0\r\n\r\n" + body)
                    imgs, pdfs, grouped = [], [], False
                    for part in msg.iter_parts():
                        if part.get_param("name", header="content-disposition") == "un":
                            grouped = True
                            continue
                        fn = part.get_filename() or ""
                        data = part.get_payload(decode=True) or b""
                        if not data:
                            continue
                        (pdfs if data[:5] == b"%PDF-" else imgs).append((fn, data))
                    stamp = f"{datetime.now():%Y%m%d_%H%M%S}"
                    out = []
                    for fn, data in pdfs:
                        p = srv.dest / f"Telephone_{stamp}_{_safe(Path(fn).stem)}.pdf"
                        p.write_bytes(data); out.append(p)
                    if imgs and grouped:
                        p = srv.dest / f"Telephone_{stamp}_photos.pdf"
                        images_to_pdf([d for _, d in imgs], p); out.append(p)
                    else:
                        for k, (fn, d) in enumerate(imgs, 1):
                            p = srv.dest / f"Telephone_{stamp}_{k}_{_safe(Path(fn).stem)}.pdf"
                            images_to_pdf([d], p); out.append(p)
                    if not out:
                        return self._send(400, "Aucun fichier lisible : envoyez des photos (JPEG, PNG) ou des PDF. Les photos HEIC doivent être réglées sur « Le plus compatible » dans les réglages de l'appareil photo.")
                except Exception as e:
                    return self._send(400, "Fichier illisible : %s" % e)
                for p in out:
                    srv.received.append(str(p))
                    if srv.on_file:
                        try:
                            srv.on_file(str(p))
                        except Exception:
                            pass
                self._send(200, DONE % (f"{len(out)} document(s) reçu(s)"))

        self.httpd = ThreadingHTTPServer((self.host, self.port), H)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        return self

    def stop(self):
        if self.httpd:
            self.httpd.shutdown()
            self.httpd.server_close()
            self.httpd = None
