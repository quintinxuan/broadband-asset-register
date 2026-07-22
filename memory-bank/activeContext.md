# 当前上下文

日期：2026-07-19

已完成：业务方案、看板交互草图、核心规则、飞牛 NAS 部署方案及管理员远程访问方案均已获确认；设计与实施计划已审阅通过。应用开发正在隔离分支 `feature/broadband-asset-register` 上进行。

已验证实现：FastAPI 健康检查、SQLite/Alembic 基础模型与迁移、宽带密码 Fernet 加密、审计事件、Argon2 管理员口令、TOTP、登录失败限流、唯一管理员账户、登录会话基础、退出登录、启用宽带查询服务及列表密码掩码。当前测试：18 passed（使用 Python 3.12 bundled runtime，pytest 禁用缓存提供器）。

下一步：完成受保护宽带台账路由和页面，再做新增/编辑/停用、附件校验；之后实现原子调换登记、直播间网络看板、报表、备份和 NAS 部署文件。

仓库：git@github.com:quintinxuan/broadband-asset-register.git

最近功能分支提交：`5a04d94 fix: require clean allocation transaction`。

2026-07-19 Task 5 已完成：分配服务禁止同一宽带的时间重叠；直播间仅允许一条同时生效的主线路但允许多个备线路；转移在一个事务内关闭旧记录、创建新记录、创建转移和审计事件。完整性复核追加 SQLite `BEGIN IMMEDIATE` 写入序列化和目标部门存在/启用校验，并拒绝含无关未提交写入的 SQLite 会话。验证：聚焦 11 passed；完整测试 38 passed。

2026-07-19 Task 6 已完成：提交 `4316dcd feat: add live room network dashboard`，增加已认证看板及 `/api/broadbands/{id}/timeline`。看板展示按时间顺序的分配片段、当前房间、线路角色和近 30 天转移次数；冲突告警由 SQL 时间重叠完整性查询驱动。选择宽带时 HTMX 只替换 `#timeline-panel`。不会查询或渲染宽带密码。验证：看板与根页认证聚焦测试 6 passed；完整测试 42 passed。下一步：Task 7 导出、备份和 NAS 打包。
2026-07-19 Task 7 completed in `83d5d13 feat: package secure NAS deployment`: password-safe CSV/XLSX reports, SQLite backup ZIPs with manifests and 30-day retention, Caddy-only HTTPS packaging, and NAS runbook. Verification: focused 9 passed; full suite 51 passed. Docker Compose validation is blocked locally because the Docker CLI is not installed; run `docker compose config` on the NAS.
2026-07-19 Remediation Task 1 completed: the Docker entrypoint applies Alembic migrations before Uvicorn, fresh-database migrations have a regression test and no longer create later revision tables early, and an interactive one-time administrator bootstrap command validates strong passwords and outputs only TOTP enrollment data. `/login` is now a CSRF-protected HTML form. Verification: focused 4 passed; full suite 58 passed; `git diff --check` passed. Docker Compose remains unverified locally because the Docker CLI is unavailable.

2026-07-19 Remediation Task 2 completed in `209ef5c fix: complete catalog and preserve active assignments`: authenticated, CSRF-protected department creation and audit logging; visible transfer, audited reveal, and attachment-management links; effective-now broadband deactivation rejection; and active broadband/room/department validation for allocations. Verification: focused 27 passed; full suite 65 passed; `git diff --check` passed. Next: Remediation Task 3 exports and spreadsheet safety.
2026-07-19 Remediation Task 3 completed: current-assignment reports now use an effective-at-report-time predicate, and all CSV/XLSX user-controlled text cells receive a shared formula-injection escape for `=`, `+`, `-`, and `@`. Explicit password-safe export selections are preserved. Verification: focused 5 passed; full suite 67 passed; `git diff --check` passed. Next: Remediation Task 4 proxy-aware authentication and production configuration.
2026-07-19 Remediation Task 4 completed in `be89f0e fix: harden proxy authentication and secrets`: Caddy overwrites client-provided forwarded headers and Uvicorn trusts them only from Compose private network `172.28.0.0/24`; login success, failure, and rate-limit outcomes are persisted as password/code-free audit events; production startup rejects placeholder, weak/repeating, and invalid-Fernet secrets. Verification: focused 6 passed; full suite 73 passed; `git diff --check` passed. Local `docker compose config` is blocked because Docker CLI is absent; run it on the NAS before deployment.
2026-07-19 Remediation Task 4 P2 follow-up completed in `6a95bc7 fix: validate development secrets`: runtime secret validation now bypasses only `APP_ENV=test`; development and production both reject placeholders and invalid Fernet keys. Verification: focused 9 passed; full suite 76 passed; `git diff --check` passed.
2026-07-19 Remediation Task 5 completed: dashboard HTMX 2.0.4 is now bundled at `app/static/vendor/htmx-2.0.4.min.js` (SHA-384 `1C67F3B687E8B5FB21705EFEF27E382502F6A099A8C150A13D3838F12FA3BD9A33B4F7EFC03EFD382FCB4ED1BA74CA7E`), loaded only from `/static`, and guarded by a self-only CSP. The inline dashboard event handler was moved to a local script, while HTMX response-script/eval/inline-style features are disabled. A SQLAlchemy Engine connection listener enables `PRAGMA foreign_keys=ON` for every SQLite DB-API connection and leaves non-SQLite connections untouched. Verification: focused 6 passed; full suite 78 passed; `git diff --check` passed. Next: run Docker Compose rendering, empty-data startup/bootstrap/login smoke, and isolated backup restore on the NAS.
2026-07-22 Remediation Task 6 completed in `c1897fd fix: normalize operational time and backup entrypoint`: all operator wall-clock input/output uses Asia/Shanghai while transfer, dashboard, deactivation, and exports normalize/compare UTC instants; legacy naive SQLite timestamps are treated as UTC. Backup scheduling now explicitly invokes `sh ./deploy/backup.sh`, so its non-executable Git mode is safe. Verification: focused 27 passed; full suite 80 passed; task review passed. Next: final branch review and NAS validation at `/vol1/1000/app_data/broadband-asset-register`.
