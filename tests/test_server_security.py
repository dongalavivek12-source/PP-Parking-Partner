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


if __name__ == "__main__":
    unittest.main()
