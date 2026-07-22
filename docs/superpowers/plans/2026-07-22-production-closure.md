# Production Closure Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Resolve the validated merge-blocking rate-limit, NAS exposure, assignment-display, migration-drift, and ledger-search issues.

**Architecture:** Preserve existing public routes and allocation invariants. Add bounded state only to the in-process limiter, project assignment/search data into safe display shapes, and make deployment/migration history explicit rather than runtime-model driven.

**Tech Stack:** FastAPI, SQLAlchemy, Alembic, Jinja2, Docker Compose, pytest.

## Global Constraints

- Never reveal, decrypt, log, or export broadband credentials through these changes.
- Preserve one active primary and zero-or-more backup assignments per room.
- Preserve existing Alembic revision IDs and upgrade compatibility.
- Bind Caddy only to `NAS_LAN_IP:8443`; app secrets must not enter Caddy.
- Do not claim Docker runtime validation until it runs on the NAS.

---

### Task 1: Bound login limiter state and rate-limit auditing

**Files:** `app/services/auth.py`, `app/main.py`, `tests/test_login_rate_limit.py`, `tests/test_production_security.py`.

- [ ] Add failing tests proving unknown prechecks do not create limiter entries, tracked failure keys are capped and expired keys are removed, and repeated blocked login POSTs produce one `auth.login.rate_limited` event while ordinary failure and successful login behavior remains intact.
- [ ] Replace `defaultdict` mutation on reads with explicit pruning, a bounded ordered failure-key store, and a transition-returning blocked check. Keep the five-failures-in-fifteen-minutes behavior for a `(client_ip, username)` pair.
- [ ] In the login route, audit only the first transition into a blocked window; retain generic redirects, CSRF validation, password-free metadata, success audit, and failure audit.
- [ ] Run focused and full suites with workspace-local unique `--basetemp`; commit `fix: bound login rate limit state`.

### Task 2: Restrict Caddy secrets and NAS listener

**Files:** `compose.yml`, `.env.example`, `deploy/README.md`, deployment configuration tests.

- [ ] Add failing/static tests for Caddy receiving only `DOMAIN` and Compose publishing HTTPS at `${NAS_LAN_IP}:8443:443`.
- [ ] Replace Caddy `env_file` with an explicit `DOMAIN` environment entry, add `NAS_LAN_IP=192.168.31.30` to the example configuration, and document the exact LAN binding and NAS runtime checks.
- [ ] Run focused tests and `git diff --check`; commit `fix: restrict Caddy deployment boundary`.

### Task 3: Render all current backup assignments safely

**Files:** `app/routers/assignments.py`, `app/templates/assignments/list.html`, `tests/test_dashboard.py` or a new assignment-route test.

- [ ] Add a failing authenticated page test with one active primary plus two active backups, an ended backup, and a future backup; require all and only current asset links to render.
- [ ] Project each room role to a deterministically ordered list of safe broadband values and render every list entry, preserving `Unassigned` for empty roles and never rendering credentials.
- [ ] Run focused/full suites and `git diff --check`; commit `fix: show all current backup assignments`.

### Task 4: Freeze historical migrations and safe ledger projection

**Files:** `alembic/versions/0001_initial_schema.py`, `alembic/versions/0002_admin_account.py`, `alembic/versions/0003_broadband_attachments.py`, `app/services/broadbands.py`, `app/routers/broadbands.py`, `tests/test_bootstrap_startup.py`, `tests/test_broadbands.py`.

- [ ] Add migration regressions proving staged upgrades contain only their historical tables and a runtime metadata probe cannot alter fresh-head DDL. Add ledger-search regressions proving `%` and `_` are literal and encrypted-password values are not selected for the list projection.
- [ ] Replace dynamic metadata/model migration calls with explicit historical `op.create_table`, foreign keys, uniqueness constraints, defaults, and indexes matching the current schema snapshot. Preserve downgrade order and revision IDs.
- [ ] Use `contains(..., autoescape=True)` for allowed search fields and return a safe row projection with an `has_password` boolean rather than full `Broadband` objects; keep matching fields out of rendered table cells.
- [ ] Run migration, focused, full-suite, and diff checks; commit `fix: freeze migrations and harden ledger search`.

### Task 5: NAS validation, handoff, and release review

**Files:** `memory-bank/activeContext.md`, `memory-bank/progress.md`.

- [ ] On the NAS, run `docker compose config`; check Caddy receives `DOMAIN` but not app secrets; verify port binding is exactly `192.168.31.30:8443`; redeploy and verify internal HTTPS `/health`.
- [ ] Update both handoff files with commits, test totals, and runtime evidence; run full local tests and `git diff --check`.
- [ ] Complete independent task and whole-branch review, then push the verified branch.
