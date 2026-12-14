"""Serve the website and route browser requests to parking.py."""
import json
import sqlite3
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

import parking

ACTIONS = {"/api/register": parking.register, "/api/pass": parking.issue_pass,
           "/api/entry": parking.check_in, "/api/exit": parking.check_out,
           "/api/capacity": parking.resize_zone}


class Website(BaseHTTPRequestHandler):
    def respond(self, status, content_type, body):
        self.send_response(status)
        self.send_header("Content-Type", f"{content_type}; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def json_response(self, data, status=200):
        self.respond(status, "application/json", json.dumps(data).encode())

    def do_GET(self):
        url = urlsplit(self.path)
        if url.path == "/":
            page = parking.ROOT / "static" / "index.html"
            self.respond(200, "text/html", page.read_bytes())
        elif url.path in ("/api/lookup", "/api/dashboard"):
            query = parse_qs(url.query)
            try:
                with parking.database() as db:
                    if url.path == "/api/lookup":
                        result = parking.lookup(db, query.get("phone", [""])[0])
                    else:
                        result = parking.dashboard(db, query.get("date", [""])[0])
                self.json_response(result)
            except ValueError as error:
                self.json_response({"message": str(error)}, 400)
        else:
            self.json_response({"message": "Page not found."}, 404)

    def do_POST(self):
        action = ACTIONS.get(urlsplit(self.path).path)
        if action is None:
            self.json_response({"message": "Action not found."}, 404)
            return
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size <= 8192:
                raise ValueError("Invalid request size.")
            data = json.loads(self.rfile.read(size))
            with parking.database(write=True) as db:
                result = action(db, data)
            self.json_response(result)
        except (ValueError, TypeError, KeyError, AttributeError) as error:
            self.json_response({"message": str(error) if isinstance(error, ValueError)
                                else "Please check the submitted fields."}, 400)
        except sqlite3.IntegrityError:
            self.json_response({"message": "The parking record conflicts with an existing entry."}, 409)

    def log_message(self, format, *args):
        # Phone lookups include query parameters, so omit URLs from console logs.
        pass


if __name__ == "__main__":
    parking.initialize()
    with ThreadingHTTPServer(("127.0.0.1", 8000), Website) as website:
        print("Parking Partner is running at http://127.0.0.1:8000", flush=True)
        website.serve_forever()
