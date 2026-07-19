# Broadband Asset Register Agent Guide

## Start Here

1. Read `memory-bank/activeContext.md` and `memory-bank/progress.md` before changing code.
2. Work on `feature/broadband-asset-register` until the feature is fully reviewed and ready to merge.
3. Read the matching design and plan files under `docs/superpowers/` before starting a new planned task.

## Development Rules

- Follow test-driven development: add a focused failing test, run it, implement the minimum change, then run the relevant and full test suites.
- Do not put plaintext broadband passwords in HTML, logs, tests, exports, commits, or error messages.
- Keep broadband assignment history immutable: deactivate records instead of deleting them, and never overwrite historical allocation rows.
- Enforce no time overlap for a broadband and at most one active primary line per live room.
- Keep individual modules focused: models define persistence, services own business rules, and routes only handle HTTP concerns.

## Local Commands

In this Codex desktop environment, use the bundled Python runtime because the shell `python` shim may be stale:

```powershell
$pythonExe = 'C:\Users\admin\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe'
& $pythonExe -m pytest -p no:cacheprovider tests -q
& $pythonExe -m alembic upgrade head
```

`-p no:cacheprovider` avoids the known local `.pytest_cache` permission warning. Docker CLI is not currently installed locally; run Docker Compose validation on the NAS or another Docker-enabled host.

## Git and Handoff

- Keep runtime directories (`data/`, `uploads/`, `backups/`, `.env`) out of Git.
- Make focused commits only after their tests pass.
- Push verified work to `origin/feature/broadband-asset-register`.
- After each meaningful milestone, update `memory-bank/activeContext.md` and `memory-bank/progress.md` with the commit, tests, completed work, and exact next step.
- Before a session handoff, update the Memory Bank and push the state commit.

## NAS Deployment Constraints

- Deploy with Docker Compose on the Feiniu NAS.
- Expose only HTTPS 443 through Caddy or an equivalent reverse proxy; do not publish the application container port, SQLite file, uploads, or fnOS management ports.
- Preserve persistent `data/`, `uploads/`, and `backups/` directories across image upgrades.
- Keep daily application backups and verify restoration on a separate directory before production use.
