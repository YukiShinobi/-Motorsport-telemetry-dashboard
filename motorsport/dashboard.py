"""Local-only dashboard server. Run from the workspace root."""
import csv
import json
import tempfile
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from .telemetry import read_samples, summarize
from .quality import audit

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
MAX_UPLOAD = 2 * 1024 * 1024

def payload(path, source):
    samples = read_samples(path)
    return {"source": source, "samples": samples, "laps": summarize(samples),
            "quality": audit(samples)}

class Handler(BaseHTTPRequestHandler):
    def send(self, status, body, content_type="application/json"):
        data = json.dumps(body).encode() if content_type == "application/json" else body
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/api/telemetry":
            return self.send(200, payload(ROOT / "data/session.csv", "synthetic"))
        assets = {"/": ("index.html", "text/html; charset=utf-8"),
                  "/app.js": ("app.js", "text/javascript; charset=utf-8"),
                  "/styles.css": ("styles.css", "text/css; charset=utf-8")}
        if self.path not in assets:
            return self.send(404, {"error": "Not found"})
        name, kind = assets[self.path]
        self.send(200, (WEB / name).read_bytes(), kind)

    def do_POST(self):
        if self.path != "/api/import":
            return self.send(404, {"error": "Not found"})
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return self.send(400, {"error": "Invalid content length"})
        if not 0 < length <= MAX_UPLOAD:
            return self.send(413, {"error": "Choose a non-empty CSV under 2 MiB"})
        if self.headers.get_content_type() != "text/csv":
            return self.send(415, {"error": "Expected text/csv"})
        try:
            text = self.rfile.read(length).decode("utf-8-sig")
            with tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / "upload.csv"
                path.write_text(text, encoding="utf-8")
                result = payload(path, "user upload — provenance unverified")
            return self.send(200, result)
        except (ValueError, UnicodeError, csv.Error) as error:
            return self.send(400, {"error": str(error)})

if __name__ == "__main__":
    print("Telemetry dashboard: http://127.0.0.1:8765", flush=True)
    ThreadingHTTPServer(("127.0.0.1", 8765), Handler).serve_forever()
