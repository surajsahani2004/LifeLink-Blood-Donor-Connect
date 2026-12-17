"""LifeLink WSGI application and offline development server."""

import argparse
import json
from http import HTTPStatus
from http.cookies import SimpleCookie, CookieError
import secrets
from socketserver import ThreadingMixIn
from wsgiref.simple_server import WSGIServer, make_server
from pathlib import Path
import threading
import time
from urllib.parse import parse_qs

import donors

STATIC = Path(__file__).resolve().parent / "static"
FILES = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
         "/styles.css": ("styles.css", "text/css"), "/icons.js": ("icons.js", "text/javascript"),
         "/mumbai.svg": ("mumbai.svg", "image/svg+xml"), "/logo.svg": ("logo.svg", "image/svg+xml")}


def validate_id(value):
    if type(value) is not int or not 0 < value < 2**63:
        raise donors.ValidationError("Invalid record ID.")
    return value


def save(db, route, data, now):
    if route == "/api/reset" and data.get("confirm") is True:
        donors.reset_demo(db, now)
        return {"ok": True}
    if route == "/api/register":
        return {"id": donors.register(db, data, now)}
    if route == "/api/availability":
        donors.set_availability(db, validate_id(data.get("id")), data.get("action"), now)
    elif route == "/api/requests":
        donor_id = validate_id(data.get("donor"))
        return {"id": donors.create_request(db, donor_id, data.get("area"), now, data)}
    elif route == "/api/requests/status":
        donors.update_request(db, validate_id(data.get("id")), data.get("status"), now)
    else:
        raise donors.ValidationError("Unknown operation.")
    return {"ok": True}


class LifeLink:
    """One temporary SQLite database per browser. Run one WSGI process."""

    def __init__(self, clock=time.time):
        self.clock = clock
        self.lock = threading.Lock()
        self.sessions = {}

    def database(self, env, now, headers):
        cookie = SimpleCookie()
        try:
            cookie.load(env.get("HTTP_COOKIE", ""))
        except CookieError:
            cookie.clear()
        sid = cookie["lifelink"].value if "lifelink" in cookie else None
        for key, (db, last) in list(self.sessions.items()):
            if last <= now - 4 * 3600:
                del self.sessions[key]
                db.close()
        if sid not in self.sessions:
            if env["REQUEST_METHOD"] != "GET":
                raise donors.ValidationError("Demo session ended. Reload the page to start again.")
            if len(self.sessions) >= 128:
                oldest = min(self.sessions, key=lambda k: self.sessions[k][1])
                self.sessions.pop(oldest)[0].close()
            sid = secrets.token_urlsafe(32)
            secure = "; Secure" if env["wsgi.url_scheme"] == "https" else ""
            headers.append(("Set-Cookie", f"lifelink={sid}; HttpOnly; SameSite=Lax; Path=/{secure}"))
            db = donors.create_database(now)
        else:
            db = self.sessions[sid][0]
        self.sessions[sid] = db, now
        return db

    def route(self, env, headers):
        method, path = env["REQUEST_METHOD"], env["PATH_INFO"]
        if method in ("GET", "HEAD") and path in FILES:
            name, mime = FILES[path]
            return 200, (STATIC / name).read_bytes(), mime
        if method in ("GET", "HEAD") and path == "/healthz":
            return 200, {"status": "ok"}, "application/json"
        if method == "GET" and path == "/api/donors":
            params = parse_qs(env.get("QUERY_STRING", ""), keep_blank_values=True, max_num_fields=8)
            if set(params) - {"radius"} != {"group", "area", "scope"} or any(len(v) != 1 for v in params.values()):
                raise donors.ValidationError("Provide a blood group, area and scope.")
            radius = None
            if "radius" in params:
                if params["radius"][0] not in {str(r) for r in donors.RADII}:
                    raise donors.ValidationError("Invalid distance filter.")
                radius = int(params["radius"][0])
            with self.lock:
                now = int(self.clock())
                with self.database(env, now, headers) as db:
                    result = donors.dashboard(db, params["group"][0], params["area"][0],
                                              params["scope"][0], now, radius)
        elif method == "POST" and path in ("/api/register", "/api/availability", "/api/reset",
                                           "/api/requests", "/api/requests/status"):
            origin = env.get("HTTP_ORIGIN")
            expected = env["wsgi.url_scheme"] + "://" + env.get("HTTP_HOST", "")
            if origin and origin != expected:
                return 403, {"error": "Invalid request origin."}, "application/json"
            if env.get("CONTENT_TYPE", "").split(";")[0] != "application/json":
                return 415, {"error": "Use JSON."}, "application/json"
            size = int(env.get("CONTENT_LENGTH") or 0)
            if not 0 < size <= 4096:
                raise donors.ValidationError("Invalid request length.")
            payload = json.loads(env["wsgi.input"].read(size).decode("utf-8"))
            if not isinstance(payload, dict):
                raise donors.ValidationError("Expected an object.")
            with self.lock:
                now = int(self.clock())
                with self.database(env, now, headers) as db:
                    result = save(db, path, payload, now)
        else:
            return 404, {"error": "Page not found."}, "application/json"
        return 200, result, "application/json"

    def __call__(self, env, start_response):
        headers = [
            ("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff"),
            ("Referrer-Policy", "no-referrer"),
            ("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; "
             "object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"),
        ]
        try:
            status, content, mime = self.route(env, headers)
        except donors.ValidationError as exc:
            status, content, mime = 400, {"error": str(exc)}, "application/json"
        except (ValueError, RecursionError):
            status, content, mime = 400, {"error": "Invalid input."}, "application/json"
        if mime == "application/json":
            content = json.dumps(content, ensure_ascii=False).encode()
        headers += [("Content-Type", mime + "; charset=utf-8"), ("Content-Length", str(len(content)))]
        start_response(f"{status} {HTTPStatus(status).phrase}", headers)
        return [content] if env["REQUEST_METHOD"] != "HEAD" else []

    def close(self):
        with self.lock:
            for db, _ in self.sessions.values():
                db.close()
            self.sessions.clear()


class LocalServer(ThreadingMixIn, WSGIServer):
    daemon_threads = True


app = LifeLink()

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run the LifeLink local prototype.")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    with make_server("127.0.0.1", args.port, app, LocalServer) as server:
        print(f"LifeLink is running at http://127.0.0.1:{server.server_port}/", flush=True)
        print("Fictional data only. Press Ctrl+C to stop and clear this session.", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            app.close()
