import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]


class AdminApiSecurityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        cls.port = sock.getsockname()[1]
        sock.close()
        cls.temp = tempfile.TemporaryDirectory()
        env = os.environ.copy()
        env.update({
            "HOST": "127.0.0.1",
            "PORT": str(cls.port),
            "PARKING_DB_PATH": str(Path(cls.temp.name) / "test.sqlite3"),
            "PARKING_ADMIN_PASSWORD": "IntegrationTestPassword!123",
        })
        cls.process = subprocess.Popen(
            [sys.executable, "server.py"], cwd=PROJECT, env=env,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )
        cls.base = f"http://127.0.0.1:{cls.port}"
        for _ in range(120):
            try:
                cls.call("/health")
                break
            except Exception:
                time.sleep(0.2)
        else:
            raise RuntimeError("Test server did not start.")

    @classmethod
    def tearDownClass(cls):
        cls.process.terminate()
        try:
            cls.process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            cls.process.kill()
        cls.temp.cleanup()

    @classmethod
    def call(cls, path, data=None, cookie=None):
        body = None if data is None else json.dumps(data).encode()
        headers = {}
        if body is not None:
            headers["Content-Type"] = "application/json"
        if cookie:
            headers["Cookie"] = cookie
        request = urllib.request.Request(
            cls.base + path, data=body, headers=headers,
            method="POST" if body is not None else "GET"
        )
        try:
            with urllib.request.urlopen(request, timeout=3) as response:
                return response.status, response.headers, response.read()
        except urllib.error.HTTPError as error:
            return error.code, error.headers, error.read()

    def test_admin_routes_require_login_and_logout_revokes_session(self):
        payload = {
            "zone": "A",
            "capacity": {"Two-wheeler": 10, "Four-wheeler": 10, "Large vehicle": 10},
        }
        status, _, _ = self.call("/api/capacity", payload)
        self.assertEqual(status, 401)

        status, headers, body = self.call(
            "/api/admin/login", {"password": "IntegrationTestPassword!123"}
        )
        self.assertEqual(status, 200)
        cookie = headers.get("Set-Cookie").split(";", 1)[0]
        self.assertTrue(json.loads(body)["authenticated"])

        status, _, _ = self.call("/api/capacity", payload, cookie)
        self.assertEqual(status, 200)

        status, _, _ = self.call("/api/admin/logout", {}, cookie)
        self.assertEqual(status, 200)
        status, _, _ = self.call("/api/capacity", payload, cookie)
        self.assertEqual(status, 401)


    def test_public_parking_actions_and_private_data_require_login(self):
        status, _, _ = self.call("/api/dashboard")
        self.assertEqual(status, 401)
        status, _, _ = self.call("/api/register", {
            "name": "Test User", "phone": "9876543210", "category": "Student",
            "vehicle_type": "Car", "plate": "TS09AB1234"
        })
        self.assertEqual(status, 401)
        status, _, _ = self.call("/api/admin/invites", {
            "email": "student@example.edu", "role": "student"
        })
        self.assertEqual(status, 401)

    def test_invitation_is_admin_only_email_bound_and_single_use(self):
        status, headers, _ = self.call(
            "/api/admin/login", {"password": "IntegrationTestPassword!123"}
        )
        self.assertEqual(status, 200)
        admin_cookie = headers.get("Set-Cookie").split(";", 1)[0]

        status, _, body = self.call("/api/admin/invites", {
            "email": "student@example.edu", "role": "student"
        }, admin_cookie)
        self.assertEqual(status, 200)
        invite = json.loads(body)["invite_code"]

        status, _, _ = self.call("/api/auth/register", {
            "invite_code": invite, "email": "someone-else@example.edu",
            "password": "LongSecurePassword!123"
        })
        self.assertEqual(status, 400)

        status, headers, body = self.call("/api/auth/register", {
            "invite_code": invite, "email": "student@example.edu",
            "password": "LongSecurePassword!123"
        })
        self.assertEqual(status, 200)
        user_cookie = headers.get("Set-Cookie").split(";", 1)[0]
        self.assertEqual(json.loads(body)["role"], "student")

        status, _, _ = self.call("/api/auth/register", {
            "invite_code": invite, "email": "student@example.edu",
            "password": "AnotherSecurePassword!123"
        })
        self.assertEqual(status, 400)

        status, _, _ = self.call("/api/register", {
            "name": "Test User", "phone": "9876543210", "category": "Student",
            "vehicle_type": "Car", "plate": "TS09AB1234"
        }, user_cookie)
        self.assertEqual(status, 200)

        status, _, _ = self.call("/api/capacity", {
            "zone": "A",
            "capacity": {"Two-wheeler": 10, "Four-wheeler": 10, "Large vehicle": 10}
        }, user_cookie)
        self.assertEqual(status, 401)

        status, _, _ = self.call("/api/auth/logout", {}, user_cookie)
        self.assertEqual(status, 200)
        status, _, _ = self.call("/api/dashboard", cookie=user_cookie)
        self.assertEqual(status, 401)


if __name__ == "__main__":
    unittest.main()
