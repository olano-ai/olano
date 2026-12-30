"""Wrenfield Kayaks: a made-up kayak rental site, for the Chrome DevTools example.

Python standard library only. Run it with:  python3 server.py
Every response waits LATENCY seconds, to stand in for a real network: on
localhost a page that makes too many requests would otherwise look fast.
"""

import json
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
PORT = 8790
LATENCY = 0.15


class Handler(SimpleHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(HERE), **kwargs)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def do_GET(self):
        time.sleep(LATENCY)
        path = self.path.split("?")[0]
        trips = json.loads((HERE / "trips.json").read_text())
        if path == "/api/trips":  # every trip, with all its details
            return self.send_json(trips)
        if path.startswith("/api/trips/"):  # one trip
            for trip in trips:
                if trip["id"] == path.rsplit("/", 1)[1]:
                    return self.send_json(trip)
            return self.send_error(404)
        return super().do_GET()

    def send_json(self, data):
        body = json.dumps(data).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    print(f"Wrenfield Kayaks: http://localhost:{PORT}/")
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
