# Orbit Desk

Orbit Desk is an offline-first prototype for a business second brain. It keeps
projects, decisions, commitments, notes, and deliverables in one searchable
workspace, then surfaces open items that need attention.

The current version uses synthetic sample data, Python's standard library,
SQLite, and browser JavaScript. It has no external services, third-party
packages, AI features, or live business data.

## Run locally

Requirements: Python 3.10 or newer.

```bash
python3 app/server.py
```

Open <http://127.0.0.1:8765>. The database is created at
`app/data/orbit-desk.sqlite3` on first run. Create one local owner account in
the browser using synthetic details such as `operator@example.test`. Stop the
server with `Ctrl+C`.

To reset the sample workspace, stop the server and delete the generated
database file. The next start will recreate the synthetic starter records.

## Current functionality

- View open commitments and recently updated records.
- Search records by title or summary.
- Filter by record type and status.
- Capture a note, decision, commitment, or deliverable and link it to a project.
- Mark an open record as waiting or done.
- Keep an activity history for record creation and status changes.
- Persist records locally in SQLite across restarts.
- Register one local owner, sign in, and sign out with an expiring session.
- Read a project with its linked records or fetch one record by ID.

## Local API

- `GET /api/auth/status`
- `POST /api/auth/register` (also `POST /api/auth/create-account`) for the first local owner only
- `POST /api/auth/login`, `POST /api/auth/logout`, and `GET /api/auth/me`
- `GET /api/overview` and `GET /api/projects`
- `GET /api/projects/{id}` and `GET /api/records/{id}`
- `GET /api/records?q=...&type=...&status=...`
- `POST /api/records` and `PATCH /api/records/{id}`

## Scope

This is a single-user local prototype. It is not a hosted SaaS yet. It does not
include password recovery, multiple workspaces, tenant isolation, external
integrations, notifications, or AI-assisted retrieval. The sample records are
fictional and should stay that way during evaluation work. The local login is
prototype functionality, not a production identity system.
