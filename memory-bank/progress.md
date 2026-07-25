# 进度记录

## 2026-07-25 (Scheduled backup and LF remediation)

- Added the NAS root crontab schedule: daily 02:00 Asia/Shanghai, running the documented `sh /vol1/1000/app_data/broadband-asset-register/deploy/backup.sh` command and logging to `backups/backup.log`.
- The first live rehearsal found CRLF bytes in the host backup script, causing dash to reject `set -eu`. Commit `53d4ee0` adds `.gitattributes` to force LF checkout for `deploy/backup.sh` plus a regression test; full suite passed 107.
- Published the LF-verified script to NAS and reran the rehearsal. `backup-20260725-072732.zip` passed `unzip -t` and includes `database.sqlite3`, `uploads-manifest.json`, `recovery.env`, and the existing attachment. Cleaned all temporary authentication and deployment files.

## 2026-07-25 (Localization NAS release)

- Published commit `1ba7d95` to `/vol1/1000/app_data/broadband-asset-register` while preserving `.env`, `data/`, `uploads/`, and `backups/`.
- Created a code-only NAS rollback archive before extraction. Both Compose containers are running; Caddy remains bound to `192.168.31.30:8443` and contains only `DOMAIN` among application configuration.
- Domain-routed internal HTTPS validation returned `{"status":"ok"}` from `/health`; `/login` renders `管理员登录`. Removed all temporary deployment archives and credential helpers.

## 2026-07-25 (UI error localization follow-up)

- Translated user-facing HTTP error details to Chinese while preserving status codes and internal field names.
- Added regression coverage for missing-asset and invalid-CSRF responses.
- Verification: focused 18 passed; full suite 106 passed; `git diff --check` passed.

## 2026-07-19（Task 5 事务复核）

- 已提交 `5a04d94 fix: require clean allocation transaction`：当调用方已开启无关 SQLite 写事务时，分配服务返回明确的 `AllocationTransactionError`，要求先提交或回滚；不会降低 `BEGIN IMMEDIATE` 序列化保护。
- 回归测试复现“提交设置、flush 无关宽带、再创建分配”的旧原始数据库异常，现验证受控错误和零分配写入。
- 验证：聚焦 11 passed，完整测试 38 passed。

## 2026-07-19（Task 5 完整性复核）

- 已提交 `4d1ca4c fix: serialize broadband allocation writes`：SQLite 分配写入在校验前执行 `BEGIN IMMEDIATE`；缺失或停用的目标部门会在写入前被拒绝。
- 并发回归测试验证第二写者无法取得立即事务锁，并验证会话提交后再次写入会重新获得锁；转移审计失败后的回滚也已覆盖。
- 验证：聚焦 10 passed，完整测试 37 passed。

## 2026-07-19（Task 5）

- 已提交 `c518f7b feat: record safe broadband transfers`：实现原子宽带转移、重叠分配校验、直播间主线校验和受保护的转移表单。
- RED：新增测试按预期因缺少 `app.services.allocation` 导入失败；GREEN：聚焦 6 passed，完整测试 33 passed。
- 下一步：实现 Task 6 直播间网络看板。

## 2026-07-19

- 确认项目名：broadband-asset-register。
- 确认单管理员模式；部门负责人通过导出数据查看。
- 确认宽带字段、附件图片和敏感密码规则。
- 确认直播间网络看板与防交叉使用规则。
- 确认飞牛 NAS Docker Compose 内网部署和每日备份策略。
- 确认管理员远程访问：独立子域名 + HTTPS 反向代理，仅开放公网 443。
- 当前阶段：设计评审，尚未开始业务代码。

## 2026-07-19（开发进展）

- 在 `feature/broadband-asset-register` 隔离工作区完成并推送应用骨架、数据模型迁移、加密审计、认证基础、限流、唯一管理员和登录会话基础。
- 已完成 17 项自动化测试；Docker CLI 当前未安装，本机不能执行 Compose 运行验证。
- 正在开发宽带台账模块，当前已实现启用宽带查询服务。
- 已完成宽带台账列表密码掩码逻辑并推送 `f15f789`；切回后从“受保护台账路由与页面”继续。

## 2026-07-19（Task 6）

- 已完成 `4316dcd feat: add live room network dashboard`。
- 看板 API 和 HTMX 片段只暴露分配历史数据：按时间顺序的房间片段、当前房间、线路角色、近 30 天转移次数及 SQL 检测的时间重叠告警；不暴露宽带凭据。
- TDD 证据：初始 `tests/test_dashboard.py` 因缺少路由按预期得到 `404`；实现后看板加根页认证聚焦测试 6/6 通过，完整测试 42/42 通过。
- 报告：`.superpowers/sdd/task-6-report.md`；下一步为 Task 7 导出、可恢复备份与 NAS 打包。
## 2026-07-19 (Task 7)

- Completed password-safe reports, recoverable SQLite-and-uploads ZIP backups with 30-day pruning, Caddy HTTPS packaging, and NAS operations documentation. TDD: RED import failures observed; focused suite 9 passed; full suite 51 passed. Docker Compose config was attempted but blocked by missing local Docker CLI; validate on NAS.
## 2026-07-19 (Task 7 P1 follow-up)

- Fixed backup archive publication in `3849846 fix: publish backups atomically`: build each ZIP in `backups/` as a temporary file, close it, atomically replace the dated final archive, and clean temporary ZIPs if writing fails. Review regression: RED 2 failed/2 passed; GREEN backup tests 4 passed and full suite 53 passed.

## 2026-07-19 (Production remediation Task 1)

- Added a migration-first Docker entrypoint, an interactive one-time administrator bootstrap CLI, and a CSRF-protected login form. The bootstrap command never accepts a password argument or prints the password; it emits only TOTP enrollment data after successful initialization.
- Added the empty-database Alembic regression test. It initially reproduced a migration graph issue where `0001` used full metadata and pre-created the later `admins` table; `0001` now creates only its own historical tables.
- Verification: focused startup/bootstrap suite 4 passed; complete suite 58 passed; `git diff --check` passed. Docker CLI is unavailable locally, so the NAS must still run `docker compose config` and an empty-volume bootstrap/login smoke test.

## 2026-07-19 (Production remediation Task 2)

- Commit `209ef5c fix: complete catalog and preserve active assignments` adds authenticated, CSRF-protected department management with a creation audit event. The catalog has a visible navigation link.
- Broadband-list actions now link to transfer and attachment management and submit the existing audited CSRF-protected reveal route; credentials remain masked in the rendered list.
- Deactivation rejects an assignment effective at `now` and leaves the asset, immutable assignment history, and audit log unchanged. Allocation validation rejects missing or inactive broadband assets and rooms, alongside the pre-existing active-department check.
- Verification: focused `tests/test_broadbands.py tests/test_allocation_service.py tests/test_transfers.py` 27 passed; full suite 65 passed; `git diff --check` passed.

## 2026-07-19 (Production remediation Task 3)

- Current-assignment CSV/XLSX reports now query the assignment effective at the supplied report instant, so a future scheduled transfer does not become current early.
- A common CSV/XLSX cell transformation prefixes user-controlled text beginning `=`, `+`, `-`, or `@` with an apostrophe. Password-safe explicit export selects remain unchanged.
- TDD evidence: the two new tests first failed (`2 failed, 3 passed`) because exports lacked a report-time parameter and emitted formula-prefixed values unchanged. Verification after the minimal fix: focused 5 passed; full suite 67 passed; `git diff --check` passed.

## 2026-07-19 (Production remediation Task 4, `be89f0e`)

- The private Compose network is now explicitly `172.28.0.0/24`. Uvicorn accepts proxy headers only from that network, and Caddy first removes public-client `X-Forwarded-*` values before reconstructing them from the direct peer.
- Successful, failed, and rate-limited login attempts write separate audit actions. Metadata is restricted to username and client IP; passwords and TOTP values are not supplied to the audit service.
- Production configuration fails closed for placeholder/weak session secrets and invalid Fernet encryption keys. `.env.example` selects production mode and `deploy/README.md` contains exact random-secret generation commands.
- TDD: focused RED observed 5 failures; the final focused suite passed 6 tests. Full verification: `73 passed in 5.92s`; `git diff --check` passed. `docker compose config` cannot run locally because Docker CLI is absent, so Compose rendering remains a NAS check.

## 2026-07-19 (Production remediation Task 4 P2, `6a95bc7`)

- Review identified that all non-production modes bypassed secret checks. The only allowed bypass is now `APP_ENV=test`; development and production require the same non-placeholder, non-repeating session secret and valid Fernet key.
- TDD: new development-mode regressions first returned `2 failed, 7 passed`; after the minimal condition change, focused tests passed `9` and the full suite passed `76`. `git diff --check` passed.

## 2026-07-19 (Production remediation Task 5)

- Dashboard HTMX 2.0.4 is vendored in `app/static/vendor/htmx-2.0.4.min.js` (SHA-384 `1C67F3B687E8B5FB21705EFEF27E382502F6A099A8C150A13D3838F12FA3BD9A33B4F7EFC03EFD382FCB4ED1BA74CA7E`), so the administrative UI makes no browser-side CDN request.
- A self-only CSP is emitted on application responses. The dynamic dashboard selection handler moved from an inline attribute to a local static script; HTMX eval, response scripts, and injected indicator styles are disabled to remain compatible with the policy.
- SQLAlchemy now enables `PRAGMA foreign_keys=ON` at each SQLite connection while preserving non-SQLite engine compatibility.
- TDD: the two initial regressions failed because the page used unpkg and SQLite returned `PRAGMA foreign_keys=0`; focused dashboard/SQLite tests passed `6`, and the complete suite passed `78`. `git diff --check` passed.
- NAS-only follow-up: run `docker compose config`, empty-data startup with administrator bootstrap/login smoke, and a separate-directory restore rehearsal.

## 2026-07-22 (Production remediation Task 6)

- Committed `c1897fd fix: normalize operational time and backup entrypoint`. The shared operational-time helper parses Asia/Shanghai form values to UTC, renders Asia/Shanghai output, and centralizes effective-assignment comparisons for transfer, dashboard, deactivation, and current exports.
- Backup scheduler documentation now uses `sh ./deploy/backup.sh` and the NAS absolute-path `sh` command, so daily scheduling does not rely on executable Git mode.
- TDD: RED 2 failures; focused 27 passed; full suite 80 passed; `git diff --check` passed. Independent review found no Critical/Important issue.
- Next: final branch review then NAS Docker Compose, empty-data bootstrap/login, and separate-directory restore validation at `/vol1/1000/app_data/broadband-asset-register`.

## 2026-07-22 (UI follow-up)

- Commit `7aaa686 feat: add assignment management entry` adds the protected `/assignments` navigation entry and page. It lists active broadband assets, links every action to the existing audited transfer route, and shows every active live room with its current primary and backup broadband or `Unassigned`.
- Failed and rate-limited login attempts redirect to one generic `用户名或密码错误` alert, without disclosing which check failed. Deployment documentation now states the intended username/password-only login flow.
- TDD: the assignment-page test first received the expected 404, and the login-feedback test first failed because no alert rendered. Final verification: focused 11 passed; full suite 82 passed; `git diff --check` passed.

## 2026-07-22 (Audit UI follow-up)

- Commit `da655e3 feat: add protected audit event page` adds `/audit-events` and a navigation link. The page shows at most 100 newest audit events with operator-local timestamps, action, entity type/ID, and actor ID. It deliberately never renders `metadata_json`.
- TDD: the initial route test first returned 404. Final verification: focused 7 passed; full suite 83 passed; `git diff --check` passed.

## 2026-07-22 (Transfer-history follow-up)

- Commits `7a95644 feat: add transfer history page` and `785b3a7 fix: correct transfer history fallback` add protected `/transfer-history`, ordered by occurrence time and limited to 100. Each row renders China time, asset code, old room or `初始分配`, new room, target line role, and reason.
- It only selects display-safe fields; passwords, attachments, and audit metadata are absent. No allocation write path was changed.
- TDD: the route test first returned 404. Final verification: focused 10 passed; full suite 86 passed; `git diff --check` passed. Independent task and final reviews found no Critical or Important issue.

## 2026-07-22 (Transfer-feedback follow-up)

- Commits `cf5d26e fix: show transfer validation feedback` and `dd3e7a3 fix: preserve Chinese transfer feedback` replace technical transfer validation errors with fixed Chinese feedback after a 303 redirect to the same form. The three message literals use Python Unicode escapes to preserve correct runtime Chinese through the Windows editing path.
- Regression coverage asserts the primary-conflict POST returns 303 with the exact location, the subsequent GET shows the fixed Chinese alert and no English exception, and assignment/transfer/audit row counts remain unchanged.
- TDD: RED returned 409; final verification: focused 3 passed; full suite 87 passed; `git diff --check` passed. Task review and final re-review found no remaining issue.

## 2026-07-22 (NAS backup restore rehearsal)

- Ran `sh ./deploy/backup.sh` on the NAS. The latest resulting archive was `backup-20260722-110606.zip`; ZIP validation confirmed the database, upload manifest, and recovery environment entry are present.
- Extracted the database only into an isolated `/tmp` directory, copied it to the app container, and received `ok` from SQLite `PRAGMA integrity_check`. A follow-up check confirmed the container copy and temporary restore directory were removed. Production data was not overwritten.

## 2026-07-23 (Production closure NAS validation)

- Deployed the production-closure commits to `/vol1/1000/app_data/broadband-asset-register` without overwriting `.env`, `data/`, `uploads/`, or `backups`.
- NAS validation passed: `docker compose config --quiet`; Caddy has `DOMAIN` but no app secret variables; listener is exactly `192.168.31.30:8443`; both containers are running; internal HTTPS `/health` returned `{"status":"ok"}`.
- Deployment exposed a Windows CRLF entrypoint issue (`exec /app/deploy/entrypoint.sh: no such file or directory`). Commit `e5853ff` makes the Docker build normalize the copied entrypoint to LF, after which the app started normally.

## 2026-07-25 (Merge and session handoff)

- Merged `feature/broadband-asset-register` into `main` with `bdbe5d1` and pushed `origin/main`. The merged worktree passed the complete suite: `104 passed`.
- The NAS release remains healthy: Caddy only has `DOMAIN`, listens at `192.168.31.30:8443`, and internal HTTPS `/health` returns `{"status":"ok"}`. Persistent `.env`, `data/`, `uploads/`, and `backups/` were preserved during release deployment.
- Optional next work is operational/UX only: schedule and test daily backup execution in 1Panel/fnOS; import the Compose stack into 1Panel; defer public DNS/forwarding until authorized; or add attachment management, catalog editing/deactivation, and pagination.
- Cleanup note: Git worktree registration and feature branch were removed. The old worktree directory could not be physically deleted because it contains inaccessible sandbox-owned pytest temporary directories; it does not contain tracked or runtime project state.

## 2026-07-25 (UI localization follow-up)

- Replaced remaining English page labels with Chinese across assignment management, transfer form, department management, empty search state, room types, dashboard timeline, and transfer history.
- Updated existing page assertions and added `tests/test_ui_localization.py` to guard the visible labels on authenticated pages.
- Static verification passed: test file compilation and `git diff --check`. The current bundled Python environment lacks FastAPI and pytest, so the focused and full suites could not be rerun in this session.

## 2026-07-22 (Broadband ledger search)

- Added authenticated `GET /broadbands?q=` search for active assets. Input is trimmed and case-insensitively matches asset code, carrier, account, bound name, or bound phone; the page still projects only safe list fields and never renders stored credentials.
- Added GET search form, trimmed query retention, and a no-match message while retaining the existing empty active-list message.
- TDD: RED `2 failed, 12 passed`; focused GREEN `14 passed`; full suite `89 passed`; `git diff --check` passed. Next: remaining planned ledger work or NAS deployment validation.
