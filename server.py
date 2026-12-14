"""Serve Parking Partner and its JSON API.

Admin sessions are server-side, HttpOnly, SameSite cookies. Set PARKING_ADMIN_PASSWORD
in production. For local development, a strong one-time password is generated in
admin.secret and printed once at startup.
"""
import hmac
import json
import os
import secrets
import sqlite3
import threading
import time
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import parking

ACTIONS = {
    "/api/register": parking.register,
    "/api/pass": parking.issue_pass,
    "/api/entry": parking.check_in,
    "/api/exit": parking.check_out,
    "/api/capacity": parking.resize_zone,
    "/api/incidents": parking.log_incident,
}
ADMIN_ACTIONS = {"/api/capacity", "/api/incidents"}
SESSION_SECONDS = 2 * 60 * 60
LOGIN_WINDOW_SECONDS = 15 * 60
MAX_LOGIN_ATTEMPTS = 5
SESSIONS = {}
LOGIN_ATTEMPTS = {}
SESSION_LOCK = threading.Lock()


def load_admin_password():
    configured = os.environ.get("PARKING_ADMIN_PASSWORD")
    if configured:
        if len(configured) < 12:
            raise RuntimeError("PARKING_ADMIN_PASSWORD must contain at least 12 characters.")
        return configured, False
    secret_file = Path(__file__).resolve().parent / "admin.secret"
    if secret_file.exists():
        password = secret_file.read_text(encoding="utf-8").strip()
        if len(password) >= 12:
            return password, False
    password = secrets.token_urlsafe(20)
    secret_file.write_text(password + "\\n", encoding="utf-8")
    try:
        secret_file.chmod(0o600)
    except OSError:
        pass
    return password, True


ADMIN_PASSWORD, GENERATED_PASSWORD = load_admin_password()


def client_ip(handler):
    # Do not trust X-Forwarded-For unless a trusted reverse proxy is configured.
    return handler.client_address[0]


def session_is_valid(token):
    if not token:
        return False
    now = time.time()
    with SESSION_LOCK:
        expiry = SESSIONS.get(token)
        if expiry is None:
            return False
        if expiry <= now:
            SESSIONS.pop(token, None)
            return False
        SESSIONS[token] = now + SESSION_SECONDS
        return True


class Website(BaseHTTPRequestHandler):
    def respond(self, status, content_type, body, extra_headers=()):
        self.send_response(status)
        self.send_header("Content-Type", f"{content_type}; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for name, value in extra_headers:
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def json_response(self, data, status=200, extra_headers=()):
        self.respond(status, "application/json", json.dumps(data).encode(), extra_headers)

    def cookie_token(self):
        cookie = SimpleCookie()
        try:
            cookie.load(self.headers.get("Cookie", ""))
            return cookie["parking_admin"].value if "parking_admin" in cookie else ""
        except Exception:
            return ""

    def is_admin(self):
        return session_is_valid(self.cookie_token())

    def require_same_origin(self):
        origin = self.headers.get("Origin")
        if not origin:
            return True
        host = self.headers.get("Host", "")
        return origin in (f"http://{host}", f"https://{host}")

    def read_json(self):
        size = int(self.headers.get("Content-Length", 0))
        if not 0 < size <= 8192:
            raise ValueError("Invalid request size.")
        return json.loads(self.rfile.read(size))

    def do_GET(self):
        url = urlsplit(self.path)
        if url.path == "/":
            page = parking.ROOT / "static" / "index.html"
            self.respond(200, "text/html", page.read_bytes())
        elif url.path == "/health":
            self.json_response({"status": "ok"})
        elif url.path == "/api/admin/status":
            self.json_response({"authenticated": self.is_admin()})
        elif url.path in ("/api/lookup", "/api/dashboard"):
            query = parse_qs(url.query)
            try:
                with parking.database() as db:
                    if url.path == "/api/lookup":
                        result = parking.lookup(db, query.get("phone", [""])[0])
                    else:
                        result = parking.dashboard(db, query.get("date", [""])[0])
                self.json_response(result)
            except (ValueError, TypeError) as error:
                self.json_response({"message": str(error)}, 400)
        else:
            self.json_response({"message": "Page not found."}, 404)

    def do_POST(self):
        path = urlsplit(self.path).path
        try:
            if path in ("/api/admin/login", "/api/admin/logout") and not self.require_same_origin():
                self.json_response({"message": "Request origin could not be verified."}, 403)
                return

            if path == "/api/admin/login":
                data = self.read_json()
                ip = client_ip(self)
                now = time.time()
                attempts = [stamp for stamp in LOGIN_ATTEMPTS.get(ip, []) if now - stamp < LOGIN_WINDOW_SECONDS]
                if len(attempts) >= MAX_LOGIN_ATTEMPTS:
                    LOGIN_ATTEMPTS[ip] = attempts
                    self.json_response({"message": "Too many login attempts. Try again in 15 minutes."}, 429)
                    return
                if not hmac.compare_digest(str(data.get("password", "")), ADMIN_PASSWORD):
                    attempts.append(now)
                    LOGIN_ATTEMPTS[ip] = attempts
                    self.json_response({"message": "Incorrect admin password."}, 401)
                    return
                LOGIN_ATTEMPTS.pop(ip, None)
                token = secrets.token_urlsafe(32)
                with SESSION_LOCK:
                    SESSIONS[token] = now + SESSION_SECONDS
                secure = "; Secure" if self.headers.get("X-Forwarded-Proto", "").lower() == "https" else ""
                cookie = f"parking_admin={token}; HttpOnly; SameSite=Strict; Path=/; Max-Age={SESSION_SECONDS}" + secure
                self.json_response({"authenticated": True, "message": "Admin access enabled."},
                                   extra_headers=[("Set-Cookie", cookie)])
                return

            if path == "/api/admin/logout":
                token = self.cookie_token()
                with SESSION_LOCK:
                    SESSIONS.pop(token, None)
                self.json_response({"authenticated": False, "message": "Admin signed out."},
                                   extra_headers=[("Set-Cookie", "parking_admin=; HttpOnly; SameSite=Strict; Path=/; Max-Age=0")])
                return

            action = ACTIONS.get(path)
            if action is None:
                self.json_response({"message": "Action not found."}, 404)
                return
            if path in ADMIN_ACTIONS:
                if not self.require_same_origin():
                    self.json_response({"message": "Request origin could not be verified."}, 403)
                    return
                if not self.is_admin():
                    self.json_response({"message": "Admin sign-in is required for this action."}, 401)
                    return
            data = self.read_json()
            with parking.database(write=True) as db:
                result = action(db, data)
            self.json_response(result)
        except (ValueError, TypeError, KeyError, AttributeError, json.JSONDecodeError) as error:
            message = str(error) if isinstance(error, ValueError) else "Please check the submitted fields."
            self.json_response({"message": message}, 400)
        except sqlite3.IntegrityError:
            self.json_response({"message": "The parking record conflicts with an existing entry."}, 409)
        except Exception:
            self.json_response({"message": "The server could not complete this request. Please retry."}, 500)

    def log_message(self, format, *args):
        # Avoid logging phone numbers, vehicle plates, cookies, or request payloads.
        pass


if __name__ == "__main__":
    parking.initialize()
    if GENERATED_PASSWORD:
        print("\\nLOCAL ADMIN PASSWORD (save it securely):", ADMIN_PASSWORD, flush=True)
    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", "8000"))
    print(f"Parking Partner is running at http://{host}:{port}", flush=True)
    with ThreadingHTTPServer((host, port), Website) as website:
        website.serve_forever()
