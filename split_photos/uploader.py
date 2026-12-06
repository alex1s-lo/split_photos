"""Envoi vers un compte Google Photos via l'API officielle (portée appendonly).

Aucune dépendance externe : urllib + OAuth « application de bureau » avec PKCE.
"""
from __future__ import annotations

import base64
import hashlib
import http.server
import json
import mimetypes
import secrets
import threading
import time
import urllib.parse
import urllib.request
import webbrowser
from pathlib import Path

from .prepare import MANIFEST

SCOPE = "https://www.googleapis.com/auth/photoslibrary.appendonly"
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
API = "https://photoslibrary.googleapis.com/v1"
MIME_FIX = {".heic": "image/heic", ".heif": "image/heif", ".mov": "video/quicktime", ".mts": "video/mp2t"}


def _post(url: str, data: dict | None = None, headers: dict | None = None, raw: bytes | None = None) -> bytes:
    body = raw if raw is not None else urllib.parse.urlencode(data or {}).encode()
    req = urllib.request.Request(url, data=body, headers=headers or {}, method="POST")
    with urllib.request.urlopen(req, timeout=600) as r:
        return r.read()


def login(client_file: Path, token_file: Path) -> dict:
    cfg = json.loads(client_file.read_text())
    cfg = cfg.get("installed") or cfg.get("web") or cfg
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    result: dict = {}

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            result["code"] = q.get("code", [""])[0]
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write("<h3>Connecté. Vous pouvez fermer cet onglet.</h3>".encode())

        def log_message(self, *a):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    redirect = f"http://127.0.0.1:{srv.server_port}"
    url = AUTH_URL + "?" + urllib.parse.urlencode({
        "client_id": cfg["client_id"], "redirect_uri": redirect, "response_type": "code",
        "scope": SCOPE, "code_challenge": challenge, "code_challenge_method": "S256",
        "access_type": "offline", "prompt": "consent",
    })
    print("Ouvrez ce lien et connectez-vous avec le compte DESTINATION :\n" + url)
    webbrowser.open(url)
    t = threading.Thread(target=srv.handle_request)
    t.start()
    t.join()
    srv.server_close()
    tok = json.loads(_post(TOKEN_URL, {
        "code": result["code"], "client_id": cfg["client_id"], "client_secret": cfg.get("client_secret", ""),
        "redirect_uri": redirect, "grant_type": "authorization_code", "code_verifier": verifier,
    }))
    tok.update(client_id=cfg["client_id"], client_secret=cfg.get("client_secret", ""),
               expires_at=time.time() + tok["expires_in"])
    token_file.write_text(json.dumps(tok))
    token_file.chmod(0o600)
    return tok


def _access_token(token_file: Path) -> str:
    tok = json.loads(token_file.read_text())
    if tok["expires_at"] < time.time() + 60:
        new = json.loads(_post(TOKEN_URL, {
            "client_id": tok["client_id"], "client_secret": tok["client_secret"],
            "refresh_token": tok["refresh_token"], "grant_type": "refresh_token"}))
        tok.update(access_token=new["access_token"], expires_at=time.time() + new["expires_in"])
        token_file.write_text(json.dumps(tok))
    return tok["access_token"]


def _retry(fn, tries=5):
    for i in range(tries):
        try:
            return fn()
        except Exception:
            if i == tries - 1:
                raise
            time.sleep(2 ** i * 2)


def upload(folder: Path, token_file: Path, album: str | None = None) -> tuple[int, int]:
    mf_path = folder / MANIFEST
    manifest = json.loads(mf_path.read_text())
    todo = [f for f in manifest["files"] if not f["uploaded"]]
    auth = lambda: {"Authorization": f"Bearer {_access_token(token_file)}"}  # noqa: E731
    album_id = None
    if album:
        album_id = manifest.get("album_id") or json.loads(_post(
            API + "/albums", headers={**auth(), "Content-Type": "application/json"},
            raw=json.dumps({"album": {"title": album}}).encode()))["id"]
        manifest["album_id"] = album_id
    ok = failed = 0
    pending: list[tuple[dict, str]] = []

    def flush():
        nonlocal ok, failed
        if not pending:
            return
        body = {"newMediaItems": [{"description": "", "simpleMediaItem": {"uploadToken": t, "fileName": Path(f["path"]).name}}
                                  for f, t in pending]}
        if album_id:
            body["albumId"] = album_id
        res = json.loads(_retry(lambda: _post(API + "/mediaItems:batchCreate",
                                              headers={**auth(), "Content-Type": "application/json"},
                                              raw=json.dumps(body).encode())))
        for (f, _), r in zip(pending, res.get("newMediaItemResults", [])):
            if r.get("status", {}).get("message") in ("Success", "OK") or r.get("mediaItem"):
                f["uploaded"] = True
                ok += 1
            else:
                failed += 1
                print("  échec :", f["path"], r.get("status"))
        mf_path.write_text(json.dumps(manifest, indent=1))  # reprise possible à tout moment
        pending.clear()

    for i, f in enumerate(todo, 1):
        p = folder / f["path"]
        mime = MIME_FIX.get(p.suffix.lower()) or mimetypes.guess_type(p.name)[0] or "application/octet-stream"
        h = {**auth(), "Content-Type": "application/octet-stream", "X-Goog-Upload-Content-Type": mime,
             "X-Goog-Upload-Protocol": "raw", "X-Goog-Upload-File-Name": urllib.parse.quote(p.name)}
        try:
            token = _retry(lambda: _post(API + "/uploads", headers=h, raw=p.read_bytes())).decode()
        except Exception as e:  # noqa: BLE001
            failed += 1
            print("  échec envoi :", f["path"], e)
            continue
        pending.append((f, token))
        print(f"[{i}/{len(todo)}] {f['path']}")
        if len(pending) >= 50:
            flush()
    flush()
    return ok, failed
