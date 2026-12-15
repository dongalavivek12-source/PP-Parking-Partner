"""Serve Parking Partner and its JSON API.

Admin sessions are server-side, HttpOnly, SameSite cookies. Set PARKING_ADMIN_PASSWORD
in production. For local development, a strong one-time password is generated in
admin.secret and printed once at startup.
"""
import hmac
import json
import hashlib
import re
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
USER_SESSIONS = {}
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



def password_hash(password, salt=None):
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 310000)
    return salt.hex() + "$" + digest.hex()


def password_matches(password, stored):
    try:
        salt_hex, digest_hex = stored.split("$", 1)
        candidate = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"),
                                        bytes.fromhex(salt_hex), 310000).hex()
        return hmac.compare_digest(candidate, digest_hex)
    except (ValueError, TypeError):
        return False


def create_user_session(user_id, role, email):
    token = secrets.token_urlsafe(32)
    with SESSION_LOCK:
        USER_SESSIONS[token] = {
            "user_id": user_id, "role": role, "email": email,
            "expires": time.time() + SESSION_SECONDS,
        }
    return token


def get_user_session(token):
    if not token:
        return None
    now = time.time()
    with SESSION_LOCK:
        session = USER_SESSIONS.get(token)
        if not session:
            return None
        if session["expires"] <= now:
            USER_SESSIONS.pop(token, None)
            return None
        session["expires"] = now + SESSION_SECONDS
        return dict(session)


def valid_email(value):
    value = str(value or "").strip().lower()
    if len(value) > 254 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", value):
        raise ValueError("Enter a valid email address.")
    return value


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

    def user_cookie_token(self):
        cookie = SimpleCookie()
        try:
            cookie.load(self.headers.get("Cookie", ""))
            return cookie["parking_session"].value if "parking_session" in cookie else ""
        except Exception:
            return ""

    def is_admin(self):
        return session_is_valid(self.cookie_token())

    def current_user(self):
        return get_user_session(self.user_cookie_token())

    def is_authenticated(self):
        return self.is_admin() or self.current_user() is not None

    def set_session_cookie(self, name, token, max_age=SESSION_SECONDS):
        secure = "; Secure" if self.headers.get("X-Forwarded-Proto", "").lower() == "https" else ""
        return f"{name}={token}; HttpOnly; SameSite=Strict; Path=/; Max-Age={max_age}" + secure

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
        elif url.path == "/api/auth/status":
            user = self.current_user()
            self.json_response({
                "authenticated": self.is_admin() or user is not None,
                "role": "admin" if self.is_admin() else (user["role"] if user else None),
                "email": user["email"] if user else None,
            })
        elif url.path in ("/api/lookup", "/api/dashboard"):
            if not self.is_authenticated():
                self.json_response({"message": "Please sign in to access Parking Partner."}, 401)
                return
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
            if path in ("/api/auth/login", "/api/auth/register", "/api/auth/logout",
                        "/api/admin/login", "/api/admin/logout", "/api/admin/invites") and not self.require_same_origin():
                self.json_response({"message": "Request origin could not be verified."}, 403)
                return

            if path == "/api/auth/login":
                data = self.read_json()
                email = valid_email(data.get("email"))
                password = str(data.get("password", ""))
                ip = client_ip(self)
                now = time.time()
                attempts = [stamp for stamp in LOGIN_ATTEMPTS.get(ip, []) if now - stamp < LOGIN_WINDOW_SECONDS]
                if len(attempts) >= MAX_LOGIN_ATTEMPTS:
                    LOGIN_ATTEMPTS[ip] = attempts
                    self.json_response({"message": "Too many login attempts. Try again in 15 minutes."}, 429)
                    return
                with parking.database() as db:
                    user = db.execute("SELECT id, email, password_hash, role, active FROM users WHERE email = ?",
                                      (email,)).fetchone()
                if not user or not user["active"] or not password_matches(password, user["password_hash"]):
                    attempts.append(now)
                    LOGIN_ATTEMPTS[ip] = attempts
                    self.json_response({"message": "Email or password is incorrect, or the account is inactive."}, 401)
                    return
                LOGIN_ATTEMPTS.pop(ip, None)
                token = create_user_session(user["id"], user["role"], user["email"])
                self.json_response({"authenticated": True, "role": user["role"], "email": user["email"]},
                                   extra_headers=[("Set-Cookie", self.set_session_cookie("parking_session", token))])
                return

            if path == "/api/auth/register":
                data = self.read_json()
                email = valid_email(data.get("email"))
                password = str(data.get("password", ""))
                invite_code = str(data.get("invite_code", "")).strip()
                if len(password) < 12 or len(password) > 256:
                    raise ValueError("Choose a password containing at least 12 characters.")
                if not re.fullmatch(r"[A-Za-z0-9_-]{20,100}", invite_code):
                    raise ValueError("Enter a valid invitation code.")
                code_hash = hashlib.sha256(invite_code.encode()).hexdigest()
                with parking.database(write=True) as db:
                    invite = db.execute("""
                        SELECT id, email, role FROM invites
                        WHERE code_hash = ? AND used_at IS NULL AND expires_at > ?
                    """, (code_hash, int(time.time()))).fetchone()
                    if not invite or invite["email"] != email:
                        self.json_response({"message": "Invitation is invalid, expired, already used, or for another email."}, 400)
                        return
                    db.execute("INSERT INTO users(email, password_hash, role, active, created_at) VALUES (?, ?, ?, 1, ?)",
                               (email, password_hash(password), invite["role"], int(time.time())))
                    user_id = db.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()["id"]
                    db.execute("UPDATE invites SET used_at = ? WHERE id = ?", (int(time.time()), invite["id"]))
                token = create_user_session(user_id, invite["role"], email)
                self.json_response({"authenticated": True, "role": invite["role"], "email": email},
                                   extra_headers=[("Set-Cookie", self.set_session_cookie("parking_session", token))])
                return

            if path == "/api/auth/logout":
                token = self.user_cookie_token()
                with SESSION_LOCK:
                    USER_SESSIONS.pop(token, None)
                self.json_response({"authenticated": False},
                                   extra_headers=[("Set-Cookie", self.set_session_cookie("parking_session", "", 0))])
                return

            if path == "/api/admin/invites":
                if not self.is_admin():
                    self.json_response({"message": "Administrator sign-in is required."}, 401)
                    return
                data = self.read_json()
                email = valid_email(data.get("email"))
                role = data.get("role")
                if role not in ("student", "staff"):
                    raise ValueError("Choose Student or Staff.")
                code = secrets.token_urlsafe(24)
                code_hash = hashlib.sha256(code.encode()).hexdigest()
                with parking.database(write=True) as db:
                    if db.execute("SELECT 1 FROM users WHERE email = ?", (email,)).fetchone():
                        raise ValueError("An account already exists for this email.")
                    db.execute("INSERT INTO invites(email, role, code_hash, created_at, expires_at) VALUES (?, ?, ?, ?, ?)",
                               (email, role, code_hash, int(time.time()), int(time.time()) + 48 * 60 * 60))
                self.json_response({"message": "Invitation created. Share this code privately; it expires in 48 hours.",
                                    "email": email, "role": role, "invite_code": code})
                return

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
                cookie = self.set_session_cookie("parking_admin", token)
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
            if not self.is_authenticated():
                self.json_response({"message": "Please sign in to use Parking Partner."}, 401)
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
