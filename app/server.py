#!/usr/bin/env python3
"""Local HTTP server and SQLite API for the Orbit Desk prototype."""

from __future__ import annotations

import hashlib
import hmac
import json
import mimetypes
import os
import secrets
import sqlite3
from http.cookies import SimpleCookie
from datetime import date, datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from api.router import api_router
from schemas.auth import Credentials, RegistrationRequest
from schemas.records import CreateRecordRequest, UpdateRecordRequest


APP_DIR = Path(__file__).resolve().parent
STATIC_DIR = APP_DIR / "static"
DATA_DIR = APP_DIR / "data"
DATABASE_PATH = DATA_DIR / "orbit-desk.sqlite3"
HOST = "127.0.0.1"
PORT = 8765

RECORD_TYPES = {"note", "decision", "commitment", "deliverable"}
RECORD_STATUSES = {"open", "waiting", "done"}
SESSION_COOKIE = "orbit_session"
SESSION_HOURS = 8
PASSWORD_ROUNDS = 310_000


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def connect_database() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def seed_records(connection: sqlite3.Connection) -> None:
    project_count = connection.execute("SELECT COUNT(*) FROM projects").fetchone()[0]
    if project_count:
        return

    created = now_utc()
    projects = [
        ("proj-northstar", "Northstar launch", "Product", "active", created),
        ("proj-ops", "Operations playbook", "Operations", "active", created),
        ("proj-library", "Reference library", "Research", "active", created),
    ]
    connection.executemany(
        """INSERT INTO projects (id, name, area, status, updated_at)
           VALUES (?, ?, ?, ?, ?)""",
        projects,
    )

    sample_records = [
        (
            "rec-001",
            "Confirm launch checklist owner",
            "The release checklist needs one accountable owner before the review.",
            "commitment",
            "open",
            "proj-northstar",
            date.today().isoformat(),
            created,
        ),
        (
            "rec-002",
            "Keep the first release local-only",
            "Use a local database and synthetic examples until the workflow is stable.",
            "decision",
            "open",
            "proj-northstar",
            None,
            created,
        ),
        (
            "rec-003",
            "Collect deployment notes",
            "Waiting for the example environment notes before updating the runbook.",
            "deliverable",
            "waiting",
            "proj-ops",
            None,
            created,
        ),
        (
            "rec-004",
            "Search should include summaries",
            "A title-only search misses useful context. Include the summary field too.",
            "note",
            "done",
            "proj-library",
            None,
            created,
        ),
    ]
    connection.executemany(
        """INSERT INTO records
           (id, title, summary, record_type, status, project_id, due_on, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        sample_records,
    )
    connection.executemany(
        """INSERT INTO activity (record_id, event_type, detail, created_at)
           VALUES (?, ?, ?, ?)""",
        [
            (record[0], "created", "Sample record added", created)
            for record in sample_records
        ],
    )
    connection.commit()


def initialize_database() -> None:
    with connect_database() as connection:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS projects (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                area TEXT NOT NULL,
                status TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS records (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                summary TEXT NOT NULL,
                record_type TEXT NOT NULL,
                status TEXT NOT NULL,
                project_id TEXT REFERENCES projects(id),
                due_on TEXT,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS activity (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                record_id TEXT NOT NULL REFERENCES records(id),
                event_type TEXT NOT NULL,
                detail TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS users (
                id TEXT PRIMARY KEY,
                email TEXT NOT NULL UNIQUE,
                password_salt TEXT NOT NULL,
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS sessions (
                token_hash TEXT PRIMARY KEY,
                user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL
            );
            """
        )
        seed_records(connection)


def row_to_dict(row: sqlite3.Row | None) -> dict | None:
    return dict(row) if row is not None else None


class OrbitDeskHandler(BaseHTTPRequestHandler):
    server_version = "OrbitDesk/0.1"

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if self.dispatch_api("GET", parsed.path, parsed.query):
            return
        self.serve_static(parsed.path)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        if not self.dispatch_api("POST", parsed.path, parsed.query):
            self.send_error(404, "Not found")

    def do_PATCH(self) -> None:
        parsed = urlparse(self.path)
        if not self.dispatch_api("PATCH", parsed.path, parsed.query):
            self.send_error(404, "Not found")

    def dispatch_api(self, method: str, path: str, query: str = "") -> bool:
        if not path.startswith("/api/"):
            return False

        route = api_router.resolve(method, path)
        if route is None:
            self.send_json({"error": "Not found"}, status=404)
            return True
        if route.protected and self.require_user() is None:
            return True

        handler = getattr(self, route.handler_name)
        if route.handler_name == "handle_auth_me":
            user = self.get_session_user()
            if user is not None:
                self.send_json({"id": user["id"], "email": user["email"]})
        elif route.handler_name == "handle_list_records":
            handler(parse_qs(query))
        elif route.handler_name in {"handle_get_project", "handle_get_record", "handle_update_record"}:
            handler(*route.params.values())
        else:
            handler()

        return True

    def log_message(self, format_string: str, *args: object) -> None:
        print(f"[{self.log_date_time_string()}] {format_string % args}")

    def read_json_body(self) -> dict:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError as exc:
            raise ValueError("Invalid content length") from exc

        if length <= 0 or length > 16_384:
            raise ValueError("Request body must be between 1 and 16384 bytes")

        raw_body = self.rfile.read(length)
        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("Request body must be valid JSON") from exc

        if not isinstance(payload, dict):
            raise ValueError("Request body must be a JSON object")
        return payload

    def send_json(self, payload: dict | list, status: int = 200) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def set_session_cookie(self, token: str, max_age: int) -> None:
        cookie = (
            f"{SESSION_COOKIE}={token}; Path=/; HttpOnly; SameSite=Strict; "
            f"Max-Age={max_age}"
        )
        if os.environ.get("ORBIT_COOKIE_SECURE") == "1":
            cookie += "; Secure"
        self.send_header("Set-Cookie", cookie)

    def get_session_user(self) -> sqlite3.Row | None:
        cookie_header = self.headers.get("Cookie", "")
        cookie = SimpleCookie()
        try:
            cookie.load(cookie_header)
        except Exception:
            return None
        morsel = cookie.get(SESSION_COOKIE)
        if morsel is None or not morsel.value:
            return None

        token_hash = hashlib.sha256(morsel.value.encode("utf-8")).hexdigest()
        current_time = now_utc()
        with connect_database() as connection:
            connection.execute("DELETE FROM sessions WHERE expires_at <= ?", (current_time,))
            row = connection.execute(
                """SELECT users.id, users.email
                   FROM sessions
                   JOIN users ON users.id = sessions.user_id
                   WHERE sessions.token_hash = ? AND sessions.expires_at > ?""",
                (token_hash, current_time),
            ).fetchone()
        return row

    def require_user(self) -> sqlite3.Row | None:
        user = self.get_session_user()
        if user is None:
            self.send_json({"error": "Sign in to continue"}, status=401)
            return None
        return user

    def handle_auth_status(self) -> None:
        with connect_database() as connection:
            user_count = connection.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        self.send_json({"registration_open": user_count == 0})

    def handle_register(self) -> None:
        try:
            request = RegistrationRequest.from_payload(self.read_json_body())

            with connect_database() as connection:
                existing_user = connection.execute(
                    "SELECT id FROM users LIMIT 1"
                ).fetchone()
                if existing_user is not None:
                    self.send_json({"error": "Workspace owner is already registered"}, status=409)
                    return

                user_id = f"user-{secrets.token_hex(12)}"
                salt = secrets.token_bytes(16)
                password_hash = hashlib.pbkdf2_hmac(
                    "sha256", request.password.encode("utf-8"), salt, PASSWORD_ROUNDS
                )
                connection.execute(
                    """INSERT INTO users (id, email, password_salt, password_hash, created_at)
                       VALUES (?, ?, ?, ?, ?)""",
                    (
                        user_id,
                        request.email,
                        salt.hex(),
                        password_hash.hex(),
                        now_utc(),
                    ),
                )
                connection.commit()

            self.create_session(user_id)
        except ValueError as exc:
            self.send_json({"error": str(exc)}, status=400)
        except sqlite3.IntegrityError:
            self.send_json({"error": "That email address is already registered"}, status=409)

    def handle_login(self) -> None:
        try:
            request = Credentials.from_payload(self.read_json_body())
        except ValueError as exc:
            self.send_json({"error": str(exc)}, status=400)
            return

        with connect_database() as connection:
            user = connection.execute(
                "SELECT id, password_salt, password_hash FROM users WHERE email = ?",
                (request.email,),
            ).fetchone()

        if user is None:
            self.send_json({"error": "Invalid email or password"}, status=401)
            return

        candidate = hashlib.pbkdf2_hmac(
            "sha256",
            request.password.encode("utf-8"),
            bytes.fromhex(user["password_salt"]),
            PASSWORD_ROUNDS,
        )
        if not hmac.compare_digest(candidate.hex(), user["password_hash"]):
            self.send_json({"error": "Invalid email or password"}, status=401)
            return

        self.create_session(user["id"])

    def create_session(self, user_id: str) -> None:
        raw_token = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
        created_at = datetime.now(timezone.utc)
        expires_at = created_at.replace(microsecond=0) + timedelta(hours=SESSION_HOURS)
        with connect_database() as connection:
            connection.execute(
                """INSERT INTO sessions (token_hash, user_id, created_at, expires_at)
                   VALUES (?, ?, ?, ?)""",
                (token_hash, user_id, created_at.isoformat(), expires_at.isoformat()),
            )
            user = connection.execute(
                "SELECT id, email FROM users WHERE id = ?", (user_id,)
            ).fetchone()
            connection.commit()

        body = json.dumps({"id": user["id"], "email": user["email"]}).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.set_session_cookie(raw_token, SESSION_HOURS * 60 * 60)
        self.end_headers()
        self.wfile.write(body)

    def handle_logout(self) -> None:
        user = self.get_session_user()
        if user is not None:
            cookie = SimpleCookie()
            cookie.load(self.headers.get("Cookie", ""))
            morsel = cookie.get(SESSION_COOKIE)
            if morsel is not None:
                token_hash = hashlib.sha256(morsel.value.encode("utf-8")).hexdigest()
                with connect_database() as connection:
                    connection.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash,))
                    connection.commit()

        body = json.dumps({"message": "Signed out"}).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.set_session_cookie("", 0)
        self.end_headers()
        self.wfile.write(body)

    def serve_static(self, requested_path: str) -> None:
        relative_path = "index.html" if requested_path == "/" else requested_path.lstrip("/")
        target = (STATIC_DIR / relative_path).resolve()
        if not target.is_relative_to(STATIC_DIR.resolve()) or not target.is_file():
            self.send_error(404, "File not found")
            return

        content = target.read_bytes()
        content_type = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        if content_type.startswith("text/") or content_type == "application/javascript":
            content_type += "; charset=utf-8"
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(content)

    def handle_overview(self) -> None:
        with connect_database() as connection:
            projects = connection.execute(
                """SELECT projects.*,
                          COUNT(records.id) AS record_count,
                          SUM(CASE WHEN records.status = 'open' THEN 1 ELSE 0 END) AS open_count
                   FROM projects
                   LEFT JOIN records ON records.project_id = projects.id
                   GROUP BY projects.id
                   ORDER BY projects.name"""
            ).fetchall()
            open_count = connection.execute(
                "SELECT COUNT(*) FROM records WHERE status = 'open'"
            ).fetchone()[0]
            waiting_count = connection.execute(
                "SELECT COUNT(*) FROM records WHERE status = 'waiting'"
            ).fetchone()[0]
            due_count = connection.execute(
                """SELECT COUNT(*) FROM records
                   WHERE status != 'done' AND due_on IS NOT NULL AND due_on <= ?""",
                (date.today().isoformat(),),
            ).fetchone()[0]
            recent_activity = connection.execute(
                """SELECT activity.*, records.title, records.record_type
                   FROM activity
                   JOIN records ON records.id = activity.record_id
                   ORDER BY activity.created_at DESC, activity.id DESC
                   LIMIT 8"""
            ).fetchall()

        self.send_json(
            {
                "counts": {
                    "open": open_count,
                    "waiting": waiting_count,
                    "due": due_count,
                },
                "projects": [dict(row) for row in projects],
                "activity": [dict(row) for row in recent_activity],
            }
        )

    def handle_list_projects(self) -> None:
        with connect_database() as connection:
            rows = connection.execute(
                "SELECT * FROM projects ORDER BY name"
            ).fetchall()
        self.send_json([dict(row) for row in rows])

    def handle_get_project(self, project_id: str) -> None:
        with connect_database() as connection:
            project = connection.execute(
                "SELECT * FROM projects WHERE id = ?", (project_id,)
            ).fetchone()
            if project is None:
                self.send_json({"error": "Project not found"}, status=404)
                return
            records = connection.execute(
                """SELECT records.*
                   FROM records
                   WHERE records.project_id = ?
                   ORDER BY records.updated_at DESC""",
                (project_id,),
            ).fetchall()
        self.send_json({"project": dict(project), "records": [dict(row) for row in records]})

    def handle_get_record(self, record_id: str) -> None:
        with connect_database() as connection:
            record = connection.execute(
                """SELECT records.*, projects.name AS project_name
                   FROM records
                   LEFT JOIN projects ON projects.id = records.project_id
                   WHERE records.id = ?""",
                (record_id,),
            ).fetchone()
        if record is None:
            self.send_json({"error": "Record not found"}, status=404)
            return
        self.send_json(dict(record))

    def handle_list_records(self, query_params: dict[str, list[str]]) -> None:
        search = query_params.get("q", [""])[0].strip()
        record_type = query_params.get("type", [""])[0].strip()
        status = query_params.get("status", [""])[0].strip()
        clauses = []
        parameters: list[str] = []

        if search:
            clauses.append("(records.title LIKE ? OR records.summary LIKE ?)")
            wildcard = f"%{search}%"
            parameters.extend([wildcard, wildcard])
        if record_type in RECORD_TYPES:
            clauses.append("records.record_type = ?")
            parameters.append(record_type)
        if status in RECORD_STATUSES:
            clauses.append("records.status = ?")
            parameters.append(status)

        where_clause = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"""SELECT records.*, projects.name AS project_name
                  FROM records
                  LEFT JOIN projects ON projects.id = records.project_id
                  {where_clause}
                  ORDER BY CASE records.status
                      WHEN 'open' THEN 0 WHEN 'waiting' THEN 1 ELSE 2 END,
                      CASE WHEN records.due_on IS NULL THEN 1 ELSE 0 END,
                      records.due_on,
                      records.updated_at DESC"""
        with connect_database() as connection:
            rows = connection.execute(sql, parameters).fetchall()
        self.send_json([dict(row) for row in rows])

    def handle_create_record(self) -> None:
        try:
            request = CreateRecordRequest.from_payload(self.read_json_body(), RECORD_TYPES)

            record_id = f"rec-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S%f')}"
            created_at = now_utc()
            with connect_database() as connection:
                if request.project_id is not None:
                    project = connection.execute(
                        "SELECT id FROM projects WHERE id = ?", (request.project_id,)
                    ).fetchone()
                    if project is None:
                        raise ValueError("Selected project does not exist")

                connection.execute(
                    """INSERT INTO records
                       (id, title, summary, record_type, status, project_id, due_on, updated_at)
                       VALUES (?, ?, ?, ?, 'open', ?, ?, ?)""",
                    (
                        record_id,
                        request.title,
                        request.summary,
                        request.record_type,
                        request.project_id,
                        request.due_on,
                        created_at,
                    ),
                )
                connection.execute(
                    """INSERT INTO activity (record_id, event_type, detail, created_at)
                       VALUES (?, 'created', 'Record captured', ?)""",
                    (record_id, created_at),
                )
                row = connection.execute(
                    """SELECT records.*, projects.name AS project_name
                       FROM records
                       LEFT JOIN projects ON projects.id = records.project_id
                       WHERE records.id = ?""",
                    (record_id,),
                ).fetchone()
                connection.commit()
            self.send_json(row_to_dict(row) or {}, status=201)
        except ValueError as exc:
            self.send_json({"error": str(exc)}, status=400)
        except sqlite3.IntegrityError:
            self.send_json({"error": "Record could not be saved"}, status=400)

    def handle_update_record(self, record_id: str) -> None:
        try:
            request = UpdateRecordRequest.from_payload(self.read_json_body(), RECORD_STATUSES)

            updated_at = now_utc()
            with connect_database() as connection:
                record = connection.execute(
                    "SELECT id, status FROM records WHERE id = ?", (record_id,)
                ).fetchone()
                if record is None:
                    self.send_json({"error": "Record not found"}, status=404)
                    return

                connection.execute(
                    "UPDATE records SET status = ?, updated_at = ? WHERE id = ?",
                    (request.status, updated_at, record_id),
                )
                connection.execute(
                    """INSERT INTO activity (record_id, event_type, detail, created_at)
                       VALUES (?, 'status_changed', ?, ?)""",
                    (
                        record_id,
                        f"Status changed from {record['status']} to {request.status}",
                        updated_at,
                    ),
                )
                updated_record = connection.execute(
                    """SELECT records.*, projects.name AS project_name
                       FROM records
                       LEFT JOIN projects ON projects.id = records.project_id
                       WHERE records.id = ?""",
                    (record_id,),
                ).fetchone()
                connection.commit()
            self.send_json(row_to_dict(updated_record) or {})
        except ValueError as exc:
            self.send_json({"error": str(exc)}, status=400)

def main() -> None:
    initialize_database()
    server = ThreadingHTTPServer((HOST, PORT), OrbitDeskHandler)
    print(f"Orbit Desk is running at http://{HOST}:{PORT}")
    print(f"Local database: {DATABASE_PATH}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping Orbit Desk")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
