"""Google desktop OAuth. Fixed endpoints, single-use loopback callback, Windows Credential Manager."""

import base64
import hashlib
import json
import os
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

import httpx
import pywintypes
import win32cred

from ..registry import Failure, Unverified

TOKEN = "https://oauth2.googleapis.com/token"
AUTHORIZE = "https://accounts.google.com/o/oauth2/v2/auth"
EMAIL = "https://www.googleapis.com/auth/userinfo.email"


def exchange(payload):
    try:
        r = httpx.post(TOKEN, data=payload, timeout=6, trust_env=False)
        if r.status_code == 200:
            return r.json()
    except httpx.HTTPError:
        pass
    raise Failure("Connexion Google impossible. Vérifiez le réseau et reconnectez le compte.")


def callback(query, cancel):
    code = []
    state = secrets.token_urlsafe(32)

    class Handler(BaseHTTPRequestHandler):
        timeout = 2

        def log_message(self, *args):
            pass

        def do_GET(self):
            url = urlsplit(self.path)
            params = parse_qs(url.query)
            if (
                self.headers.get("Host") != host
                or url.path != "/"
                or not secrets.compare_digest(params.get("state", [""])[0].encode(), state.encode())
            ):
                self.send_error(400)
                return
            code.append(params.get("code", [""])[0])
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write("Retournez dans les réglages d’Ava pour vérifier la connexion.".encode())

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        server.timeout = 0.4
        host = f"127.0.0.1:{server.server_port}"
        redirect = f"http://{host}/"
        os.startfile(AUTHORIZE + "?" + urlencode(dict(query, state=state, redirect_uri=redirect)))
        end = time.monotonic() + 150
        while not code and not cancel.is_set() and time.monotonic() < end:
            server.handle_request()
    if not code or not code[0] or cancel.is_set():
        raise Failure("Connexion annulée ou expirée.")
    return code[0], redirect


class Service:
    def __init__(self, key, title, scopes, base, install):
        self.target = "Ava/Google/" + key
        self.title = title
        self.scopes = ["openid", EMAIL, *["https://www.googleapis.com/auth/" + s for s in scopes]]
        self.base = base
        self.install = install
        self.lock = threading.Lock()
        self.token = None

    def read(self):
        try:
            blob = win32cred.CredRead(self.target, win32cred.CRED_TYPE_GENERIC)["CredentialBlob"]
            value = json.loads(blob)
            return value if isinstance(value, dict) else {}
        except (pywintypes.error, ValueError, KeyError):
            return {}

    def account(self):
        return self.read().get("email", "")

    def disconnect(self):
        with self.lock:
            self.token = None
            win32cred.CredDelete(self.target, win32cred.CRED_TYPE_GENERIC)

    def connect(self, path, cancel):
        try:
            client = json.loads(Path(path).read_bytes())["installed"]
            creds = {k: client[k] for k in ("client_id", "client_secret")}
            if not creds["client_id"].endswith(".apps.googleusercontent.com"):
                raise ValueError()
        except (ValueError, TypeError, KeyError, AttributeError, OSError) as exc:
            raise Failure("Choisissez le fichier OAuth Google pour application de bureau.") from exc
        verifier = secrets.token_urlsafe(64)
        digest = hashlib.sha256(verifier.encode()).digest()
        code, redirect = callback(
            dict(
                client_id=creds["client_id"],
                access_type="offline",
                scope=" ".join(self.scopes),
                response_type="code",
                prompt="consent",
                code_challenge_method="S256",
                code_challenge=base64.urlsafe_b64encode(digest).decode().rstrip("="),
            ),
            cancel,
        )
        token = exchange(
            dict(
                **creds,
                code=code,
                code_verifier=verifier,
                redirect_uri=redirect,
                grant_type="authorization_code",
            )
        )
        if not set(self.scopes) <= set(token.get("scope", "").split()) or not token.get("refresh_token"):
            raise Failure("Autorisations incomplètes. Reconnectez le service.")
        user = httpx.get(
            "https://openidconnect.googleapis.com/v1/userinfo",
            timeout=6,
            trust_env=False,
            headers={"Authorization": "Bearer " + token["access_token"]},
        ).json()
        if user.get("email_verified") is not True or not user.get("email"):
            raise Failure("Compte Google non vérifié.")
        creds.update(refresh_token=token["refresh_token"], email=user["email"])
        with self.lock:
            if cancel.is_set():
                raise Failure("Connexion annulée.")
            win32cred.CredWrite(
                dict(
                    Type=win32cred.CRED_TYPE_GENERIC,
                    TargetName=self.target,
                    UserName=creds["email"],
                    CredentialBlob=json.dumps(creds),
                    Persist=win32cred.CRED_PERSIST_LOCAL_MACHINE,
                )
            )
            self.token = None

    def access(self, account):
        with self.lock:
            creds = self.read()
            if not account or creds.pop("email", None) != account:
                raise PermissionError("Compte déconnecté ou modifié.")
            if not self.token or self.token[0] != account or self.token[1] <= time.monotonic():
                t = exchange(dict(**creds, grant_type="refresh_token"))
                self.token = (account, time.monotonic() + int(t["expires_in"]) - 60, t["access_token"])
            return self.token[2]

    def request(self, reg, method, path, **options):
        token = self.access(reg.local.approved["compte"])
        reg.checkpoint()
        try:
            r = httpx.request(
                method,
                self.base + path,
                headers={"Authorization": "Bearer " + token},
                timeout=6,
                trust_env=False,
                follow_redirects=False,
                **options,
            )
            if r.status_code == 401:
                self.token = None
                raise Failure("Reconnectez le compte Google dans les réglages.")
            if 200 <= r.status_code < 300:
                return r.json()
            if r.status_code < 500:
                raise Failure("Demande refusée par Google. Vérifiez les accès et les paramètres.")
        except (httpx.HTTPError, ValueError):
            pass
        if method != "GET":
            raise Unverified("Réponse Google manquante. Vérifiez le compte avant de recommencer.")
        raise Failure("Service Google indisponible.")
