# Production Remediation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make a fresh NAS deployment operable and close the final-review data-integrity and security blockers.

**Architecture:** Add an explicit migration/bootstrap entrypoint, complete catalog lifecycle management, centralize "effective now" assignment predicates, and harden proxy/config/export boundaries. Each batch is independently testable.

**Tech Stack:** FastAPI, SQLAlchemy/SQLite, Alembic, Jinja2, pytest, Docker Compose/Caddy.

## Global Constraints

- Never export, render, log, or commit broadband passwords.
- Assignment history is immutable except closing the old record during a transfer.
- Only Caddy publishes TCP 443; application data and application port remain private.
- Every production behavior change has a focused failing regression test before implementation.
- Docker Compose rendering must be verified on a Docker-capable NAS host.

---

### Task 1: Fresh-instance startup and administrator bootstrap

**Files:** Modify `Dockerfile`, `compose.yml`, `app/main.py`, `app/config.py`; create `app/bootstrap_admin.py`, `deploy/entrypoint.sh`, `app/templates/login.html`, tests for bootstrap/startup configuration.

- [ ] Add failing tests proving the image includes Alembic files, startup invokes `alembic upgrade head`, and a no-admin database can be initialized exactly once.
- [ ] Run the focused tests and confirm they fail because migration/bootstrap support is absent.
- [ ] Add an entrypoint that runs migrations before Uvicorn; add a one-time CLI that validates a strong password, creates the singleton admin, and prints TOTP enrollment data without logging the password.
- [ ] Replace the title-only login response with a CSRF-protected HTML form; document the exact NAS initialization command.
- [ ] Run focused and full tests; commit `fix: bootstrap fresh NAS deployments`.

### Task 2: Complete catalog lifecycle and safe deactivation

**Files:** Modify `app/routers/catalog.py`, catalog templates, `app/routers/broadbands.py`, `app/services/allocation.py`; add focused catalog/deactivation tests.

- [ ] Add failing tests for department creation, transfer-form visibility, rejection of deactivating an effectively assigned broadband, and rejection of assignments using inactive/missing broadband or room.
- [ ] Run focused tests and confirm the gaps reproduce.
- [ ] Add authenticated CSRF-protected department management; make allocation validation require active broadband, room, and department; reject deactivation while an assignment is effective at `now`.
- [ ] Add visible management links for transfer, audited reveal, and attachments without exposing credentials.
- [ ] Run focused/full tests; commit `fix: complete catalog and preserve active assignments`.

### Task 3: Time-correct exports and spreadsheet safety

**Files:** Modify `app/services/exports.py`; add export regression tests.

- [ ] Add failing tests proving a future transfer leaves the old assignment current until its start time, and values beginning `=`, `+`, `-`, or `@` are literal cells in both CSV and XLSX.
- [ ] Run focused tests and confirm the current export misreports or emits formulas.
- [ ] Centralize the effective-at-now predicate (`starts_at <= now` and `ends_at is null or ends_at > now`) and apply spreadsheet formula escaping to every user-controlled string export cell.
- [ ] Run focused/full tests; commit `fix: harden effective assignment exports`.

### Task 4: Proxy-aware authentication and production configuration

**Files:** Modify `app/main.py`, `app/config.py`, `Dockerfile`, `deploy/Caddyfile`, `deploy/README.md`; create tests for proxy IP extraction, login audit, and invalid production secrets.

- [ ] Add failing tests that verify trusted proxy forwarding preserves distinct client IP rate-limit keys, login outcomes create audit events, and placeholder/invalid production secrets fail startup.
- [ ] Run focused tests and confirm insecure defaults/current proxy behavior.
- [ ] Configure Uvicorn's trusted proxy boundary for the private network, use only verified forwarded client IPs, audit login outcomes, and validate secrets/key format at startup.
- [ ] Run focused/full tests; commit `fix: harden proxy authentication and secrets`.

### Task 5: Local administration assets and final deployment verification

**Files:** Modify dashboard template/static assets, `app/db.py`, deployment docs, smoke tests.

- [ ] Add failing tests for local HTMX loading/CSP and SQLite foreign-key activation.
- [ ] Replace third-party HTMX with a pinned local asset, add a CSP appropriate for server-rendered forms, and enable SQLite foreign keys on every connection.
- [ ] Run focused/full tests and `git diff --check`; commit `fix: harden local administration runtime`.
- [ ] On NAS run `docker compose config`, an empty-data startup, bootstrap/login smoke test, and separate-directory backup restore.

### Task 6: Normalize China-time operations and make backup scheduling executable

**Files:** Modify `app/services/allocation.py`, dashboard/export/deactivation routes and templates, relevant tests, `deploy/backup.sh`, and NAS documentation.

- [ ] Add failing end-to-end regressions for an Asia/Shanghai `datetime-local` transfer crossing a UTC day boundary, verifying dashboard, deactivation protection, and current export agree; add a deployment test that the scheduled backup entrypoint is executable.
- [ ] Run focused tests and confirm the current mixed naive/aware clocks or script mode fail the intended contract.
- [ ] Introduce one time helper: parse operator wall time in `Asia/Shanghai`, store/compare normalized UTC instants, render operator-facing times in `Asia/Shanghai`, and use the same effective-at predicate everywhere.
- [ ] Commit `deploy/backup.sh` with executable mode `100755`, and document scheduler invocation plus archive verification.
- [ ] Run focused/full tests, `git diff --check`, commit `fix: normalize operational time and backup entrypoint`.
