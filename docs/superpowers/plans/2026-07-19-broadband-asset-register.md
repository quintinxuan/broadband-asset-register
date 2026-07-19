# Broadband Asset Register Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (- [ ]) syntax for tracking.

**Goal:** Build a single-administrator web system for managing broadband assets, live-room assignments, transfers, history, exports, and secure NAS deployment.

**Architecture:** FastAPI renders Jinja pages and provides small JSON endpoints for dashboard interactions. SQLAlchemy uses SQLite; service modules own allocation validation, encryption, exports, audit events, and backups. Caddy terminates HTTPS and proxies only to the private application container.

**Tech Stack:** Python 3.12, FastAPI, Jinja2, HTMX, SQLAlchemy 2, Alembic, SQLite, pytest, cryptography, openpyxl, Docker Compose, Caddy.

## Global Constraints

- First release has one application administrator and no department account, workflow, or approval feature.
- A broadband assignment cannot overlap another assignment for the same broadband.
- A live room may have one active primary line and zero or more active backup lines.
- Broadband passwords are encrypted at rest, masked by default, and excluded from default exports.
- Historical broadband, room, and department records are deactivated, never physically deleted.
- The NAS exposes only HTTPS 443 through Caddy; the application, SQLite file, uploads, and fnOS management ports are not public.
- The application uses strong-password login, rate limiting, session expiry, and TOTP second-factor authentication.
- Runtime data/, uploads/, backups/, and .env stay out of Git.

---

## Planned file structure

~~~
app/
  config.py                 # environment-backed settings
  db.py                     # SQLite engine and session dependency
  main.py                   # FastAPI application and router registration
  models/                   # SQLAlchemy entities and constraints
  services/                 # allocation, crypto, audit, export, backup logic
  routers/                  # auth, broadband, room, allocation, dashboard routes
  templates/                # Jinja management screens
  static/                   # local CSS and JavaScript
alembic/                    # schema migration environment and revisions
tests/                      # unit, API, and export tests
deploy/
  Caddyfile                 # HTTPS reverse proxy configuration
  backup.sh                 # NAS scheduled backup entrypoint
Dockerfile
compose.yml
requirements.txt
~~~

### Task 1: Bootstrap the application and container contract

**Files:**
- Create: requirements.txt, app/__init__.py, app/config.py, app/db.py, app/main.py, tests/conftest.py, tests/test_health.py, Dockerfile, compose.yml, .env.example

**Interfaces:**
- Produces create_app() -> FastAPI, get_settings() -> Settings, and get_session() -> Generator[Session, None, None].
- GET /health returns {"status":"ok"}.

- [ ] **Step 1: Write the failing test**

~~~python
def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
~~~

- [ ] **Step 2: Verify failure**

Run: python -m pytest tests/test_health.py -q

Expected: import failure because app.main does not exist.

- [ ] **Step 3: Implement the minimum application**

~~~python
from fastapi import FastAPI

def create_app() -> FastAPI:
    app = FastAPI()

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app

app = create_app()
~~~

Define settings for database_url, data_dir, uploads_dir, backups_dir, secret_key, password_encryption_key, totp_issuer, and session_minutes. Compose must mount data, uploads, and backups under /app and must not publish the app container port.

- [ ] **Step 4: Verify success**

Run: python -m pytest tests/test_health.py -q

Expected: 1 passed.

- [ ] **Step 5: Commit**

Run: git add requirements.txt app tests Dockerfile compose.yml .env.example && git commit -m "feat: bootstrap web application"

### Task 2: Add the schema and first migration

**Files:**
- Create: app/models/base.py, app/models/catalog.py, app/models/broadband.py, app/models/allocation.py, app/models/audit.py, alembic.ini, alembic/env.py, alembic/versions/0001_initial_schema.py, tests/test_models.py

**Interfaces:**
- Produces Department, Room, Broadband, Assignment, Transfer, and AuditEvent SQLAlchemy models.
- Assignment has broadband_id, room_id, department_id, line_role, starts_at, and nullable ends_at.

- [ ] **Step 1: Write failing model tests**

~~~python
def test_broadband_has_unique_asset_code(session):
    session.add_all([Broadband(asset_code="BB-001"), Broadband(asset_code="BB-001")])
    with pytest.raises(IntegrityError):
        session.commit()

def test_room_defaults_to_active():
    room = Room(name="306", room_type=RoomType.LIVE)
    assert room.is_active is True
~~~

- [ ] **Step 2: Verify failure**

Run: python -m pytest tests/test_models.py -q

Expected: import failure for missing models.

- [ ] **Step 3: Implement models and migration**

Use string UUID primary keys. Broadband includes asset_code, account, bound_name, bound_phone, monthly_fee_cents, carrier, encrypted_password, note, is_active, and timestamps. Room includes name, room_type (live or normal), and is_active. Assignment line_role is primary or backup. Transfer stores old/new assignment IDs, reason, occurred time, and operator ID. AuditEvent stores action, entity type, entity ID, metadata JSON, actor ID, and occurred time. Add a unique index for broadband.asset_code and indexes for assignment broadband and room time ranges.

- [ ] **Step 4: Verify success**

Run: alembic upgrade head && python -m pytest tests/test_models.py -q

Expected: migration completes and tests pass.

- [ ] **Step 5: Commit**

Run: git add app/models alembic tests/test_models.py alembic.ini && git commit -m "feat: add broadband inventory schema"

### Task 3: Secure the administrator and sensitive values

**Files:**
- Create: app/models/admin.py, app/services/crypto.py, app/services/auth.py, app/services/audit.py, app/routers/auth.py, tests/test_auth.py, tests/test_crypto.py
- Modify: app/main.py, app/models/base.py

**Interfaces:**
- Produces encrypt_secret(value: str) -> str, decrypt_secret(token: str) -> str, require_admin(request: Request) -> Admin, and record_audit(...)-> AuditEvent.

- [ ] **Step 1: Write failing security tests**

~~~python
def test_password_round_trip_is_not_plaintext():
    token = encrypt_secret("isp-password")
    assert token != "isp-password"
    assert decrypt_secret(token) == "isp-password"

def test_unauthenticated_dashboard_redirects(client):
    response = client.get("/", follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == "/login"
~~~

- [ ] **Step 2: Verify failure**

Run: python -m pytest tests/test_crypto.py tests/test_auth.py -q

Expected: import failure for missing security services.

- [ ] **Step 3: Implement security behavior**

Encrypt broadband credentials with cryptography.fernet.Fernet using PASSWORD_ENCRYPTION_KEY. Hash the administrator password with pwdlib.PasswordHash.recommended(). Use signed HTTP-only, secure, same-site session cookies with configured expiry. Limit failures by client IP and username to five in 15 minutes; require valid TOTP after password verification. Audit successful and failed login, password reveal, and sensitive export.

- [ ] **Step 4: Verify success**

Run: python -m pytest tests/test_crypto.py tests/test_auth.py -q

Expected: tests pass and plaintext is never stored.

- [ ] **Step 5: Commit**

Run: git add app tests/test_auth.py tests/test_crypto.py && git commit -m "feat: secure administrator access"

### Task 4: Manage broadband inventory and reference data

**Files:**
- Create: app/routers/catalog.py, app/routers/broadbands.py, app/templates/base.html, app/templates/broadbands/list.html, app/templates/broadbands/form.html, app/templates/catalog/rooms.html, app/static/app.css, tests/test_broadbands.py
- Modify: app/main.py

**Interfaces:**
- Produces authenticated GET/POST /broadbands, GET/POST /rooms, and POST /broadbands/{id}/deactivate routes.
- List views render masked credentials; reveal is a separate audited POST route.

- [ ] **Step 1: Write failing route tests**

~~~python
def test_broadband_list_masks_password(authenticated_client, broadband):
    response = authenticated_client.get("/broadbands")
    assert response.status_code == 200
    assert "isp-password" not in response.text
    assert "••••••••" in response.text

def test_deactivate_keeps_history(authenticated_client, broadband_with_assignment):
    response = authenticated_client.post(f"/broadbands/{broadband_with_assignment.id}/deactivate")
    assert response.status_code == 303
    assert broadband_with_assignment.is_active is False
~~~

- [ ] **Step 2: Verify failure**

Run: python -m pytest tests/test_broadbands.py -q

Expected: 404 responses because management routes do not exist.

- [ ] **Step 3: Implement inventory management**

Use server-rendered, CSRF-protected forms. Accept JPEG, PNG, and WebP images of at most 10 MiB; store files using opaque UUID filenames and retain original display names in the database. Do not offer physical delete actions. Audit create, edit, attachment, reveal, and deactivation actions.

- [ ] **Step 4: Verify success**

Run: python -m pytest tests/test_broadbands.py -q

Expected: list output is masked and deactivation preserves linked history.

- [ ] **Step 5: Commit**

Run: git add app tests/test_broadbands.py && git commit -m "feat: manage broadband inventory"

### Task 5: Implement atomic assignment and transfer rules

**Files:**
- Create: app/services/allocation.py, app/routers/assignments.py, app/templates/assignments/transfer.html, tests/test_allocation_service.py, tests/test_transfers.py
- Modify: app/models/allocation.py, app/main.py

**Interfaces:**
- Produces transfer_broadband(session, broadband_id, target_room_id, target_department_id, line_role, occurred_at, reason, actor_id) -> Transfer.
- Raises AllocationConflict for broadband overlap and PrimaryLineConflict for a second active primary line in one live room.

- [ ] **Step 1: Write failing allocation tests**

~~~python
def test_transfer_closes_old_assignment_and_creates_history(session, seeded_assignment, live_room):
    transfer = transfer_broadband(session, seeded_assignment.broadband_id, live_room.id,
                                  seeded_assignment.department_id, "backup", dt(2026, 7, 19), "network issue", "admin-1")
    assert transfer.old_assignment.ends_at == dt(2026, 7, 19)
    assert transfer.new_assignment.room_id == live_room.id

def test_same_broadband_cannot_have_overlapping_assignments(session, broadband, room, department):
    create_assignment(session, broadband.id, room.id, department.id, "primary", dt(2026, 7, 1), None)
    with pytest.raises(AllocationConflict):
        create_assignment(session, broadband.id, room.id, department.id, "backup", dt(2026, 7, 2), None)
~~~

- [ ] **Step 2: Verify failure**

Run: python -m pytest tests/test_allocation_service.py tests/test_transfers.py -q

Expected: import failure for missing allocation service.

- [ ] **Step 3: Implement a single transaction per transfer**

Before mutation, query assignments where starts_at <= occurred_at and (ends_at is null or ends_at > occurred_at). Reject broadband overlap. For a transfer, close the prior assignment, create the new assignment, create one transfer record, and create one audit record inside one session transaction. Reject a second active primary line only for live rooms; allow any number of backup lines.

- [ ] **Step 4: Verify success**

Run: python -m pytest tests/test_allocation_service.py tests/test_transfers.py -q

Expected: conflicts create no partial rows; valid transfer has linked old and new history.

- [ ] **Step 5: Commit**

Run: git add app tests/test_allocation_service.py tests/test_transfers.py && git commit -m "feat: record safe broadband transfers"

### Task 6: Deliver the live-room network dashboard

**Files:**
- Create: app/services/dashboard.py, app/routers/dashboard.py, app/templates/dashboard/index.html, app/templates/dashboard/timeline.html, tests/test_dashboard.py
- Modify: app/main.py, app/static/app.css

**Interfaces:**
- Produces get_broadband_timeline(session, broadband_id, now) -> BroadbandTimeline and GET /api/broadbands/{id}/timeline.
- BroadbandTimeline has current_room, recent_transfer_count, segments, and has_conflict.

- [ ] **Step 1: Write failing dashboard test**

~~~python
def test_timeline_reports_current_room_and_recent_moves(authenticated_client, broadband_with_two_transfers):
    response = authenticated_client.get(f"/api/broadbands/{broadband_with_two_transfers.id}/timeline")
    payload = response.json()
    assert payload["current_room"] == "306"
    assert payload["recent_transfer_count"] == 2
    assert payload["has_conflict"] is False
~~~

- [ ] **Step 2: Verify failure**

Run: python -m pytest tests/test_dashboard.py -q

Expected: 404 because dashboard routes do not exist.

- [ ] **Step 3: Implement dashboard query and page**

Count transfers from the preceding 30 days. Render chronological room segments, current room, line role, and move count. Render a prominent conflict warning only when an integrity query finds overlapping assignment rows. Use HTMX to replace the timeline panel when an administrator selects another broadband.

- [ ] **Step 4: Verify success**

Run: python -m pytest tests/test_dashboard.py -q

Expected: API and rendered-page assertions pass.

- [ ] **Step 5: Commit**

Run: git add app tests/test_dashboard.py && git commit -m "feat: add live room network dashboard"

### Task 7: Add exports, backup, and NAS packaging

**Files:**
- Create: app/services/exports.py, app/services/backups.py, app/routers/reports.py, deploy/backup.sh, deploy/Caddyfile, deploy/README.md, tests/test_exports.py, tests/test_backups.py, tests/test_smoke.py
- Modify: app/main.py, Dockerfile, compose.yml, README.md, memory-bank/activeContext.md, memory-bank/progress.md

**Interfaces:**
- Produces export_assignments_xlsx(session) -> bytes, export_transfers_csv(session) -> bytes, and create_backup(settings) -> Path.
- Compose services are app and caddy; only caddy publishes 443:443.

- [ ] **Step 1: Write failing export, backup, and proxy tests**

~~~python
def test_default_xlsx_export_excludes_password(session, broadband_with_password):
    workbook = load_workbook(BytesIO(export_assignments_xlsx(session)))
    values = [cell.value for row in workbook.active.iter_rows() for cell in row]
    assert "isp-password" not in values
    assert "宽带密码" not in values

def test_only_caddy_publishes_a_host_port():
    compose = yaml.safe_load(Path("compose.yml").read_text())
    assert "ports" not in compose["services"]["app"]
    assert compose["services"]["caddy"]["ports"] == ["443:443"]
~~~

- [ ] **Step 2: Verify failure**

Run: python -m pytest tests/test_exports.py tests/test_backups.py tests/test_smoke.py -q

Expected: import failure and missing deployment configuration assertions.

- [ ] **Step 3: Implement reports, backups, and secure deployment**

Create current-assignment, transfer-history, and monthly-fee CSV/XLSX exports. Default export code must not select encrypted or decrypted password fields. Use SQLite backup API to copy the database to a temporary file, package it with uploads-manifest.json and attachments in a dated ZIP, and prune archives older than 30 days. The backup script exits non-zero on failure. Set app command to uvicorn app.main:app --host 0.0.0.0 --port 8000. Place app and caddy on private_net, publish no app port, and set Caddy to reverse_proxy app:8000 for the configured domain. The runbook requires a static NAS LAN IP, DNS record, router forwarding of only 443, certificate validation, random .env values, daily NAS backup task, and a restore test into a separate directory.

- [ ] **Step 4: Verify final system contract**

Run: python -m pytest -q && docker compose config

Expected: all tests pass and Compose renders without interpolation errors.

- [ ] **Step 5: Commit**

Run: git add app deploy tests Dockerfile compose.yml README.md memory-bank && git commit -m "feat: package secure NAS deployment"

## Plan self-review

Coverage: Tasks 1-2 implement the application and schema; Task 3 implements administrator security; Task 4 manages assets and attachments; Task 5 enforces transfer and live-room rules; Task 6 delivers the visual dashboard; Task 7 implements reports, recoverable backups, and secure remote NAS deployment.

Consistency: Assignment.line_role is primary or backup throughout the schema, service, tests, and dashboard. Credential handling flows only through encrypt_secret and default reports cannot include sensitive values. Compose publishes a host port only for Caddy.

