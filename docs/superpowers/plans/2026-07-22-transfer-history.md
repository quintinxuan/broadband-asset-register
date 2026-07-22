# Transfer History Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a protected, password-safe page that displays the latest 100 broadband transfer chains.

**Architecture:** Add a focused read-only router that joins `Transfer` to its old/new assignments, broadband, and room names. Render the resulting rows through one template and expose it from the common navigation; no allocation write path changes.

**Tech Stack:** FastAPI, Jinja2, SQLAlchemy, SQLite, pytest.

## Global Constraints

- Preserve immutable assignment history and do not add any write operation.
- Require an authenticated administrator on the history route.
- Render China-time timestamps through `format_operator_time`.
- Do not render passwords, attachment data, or audit metadata.
- Limit the page to the most recent 100 transfers ordered by `occurred_at` descending.

---

### Task 1: Add the protected transfer-history route and page

**Files:**
- Create: `app/routers/transfer_history.py`
- Create: `app/templates/transfer-history/list.html`
- Modify: `app/main.py`
- Modify: `app/templates/base.html`
- Test: `tests/test_dashboard.py`

**Interfaces:**
- Consumes: `Transfer.old_assignment_id`, `Transfer.new_assignment_id`, `Assignment`, `Broadband`, `Room`, `require_admin`, and `format_operator_time`.
- Produces: `GET /transfer-history`, returning HTML rows with `occurred_at`, `asset_code`, `old_room`, `new_room`, `line_role`, and `reason`.

- [ ] **Step 1: Write the failing route test**

```python
def test_transfer_history_shows_a_password_safe_transfer_chain(
    authenticated_client: TestClient, broadband_with_two_transfers: Broadband
) -> None:
    response = authenticated_client.get("/transfer-history")

    assert response.status_code == 200
    assert broadband_with_two_transfers.asset_code in response.text
    assert "304" in response.text
    assert "305" in response.text
    assert "move to 305" in response.text
    assert "never-render-this" not in response.text
```

- [ ] **Step 2: Run the focused test and verify RED**

Run:

```powershell
$pythonExe = 'C:\Users\admin\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe'
& $pythonExe -m pytest -p no:cacheprovider tests/test_dashboard.py -q
```

Expected: the new test fails with `404` because `/transfer-history` does not exist.

- [ ] **Step 3: Implement the minimal read-only router and template**

```python
new_assignment = aliased(Assignment, name="new_assignment")
old_assignment = aliased(Assignment)
new_room = aliased(Room, name="new_room")
old_room = aliased(Room, name="old_room")
statement = (
    select(Transfer, Broadband.asset_code, old_room.name.label("old_room"), new_room.name.label("new_room"), new_assignment.line_role)
    .join(new_assignment, new_assignment.id == Transfer.new_assignment_id)
    .join(Broadband, Broadband.id == new_assignment.broadband_id)
    .outerjoin(old_assignment, old_assignment.id == Transfer.old_assignment_id)
    .outerjoin(old_room, old_room.id == old_assignment.room_id)
    .join(new_room, new_room.id == new_assignment.room_id)
    .order_by(Transfer.occurred_at.desc(), Transfer.id.desc())
    .limit(100)
)
```

Register the router in `app/main.py`, add a `/transfer-history` navigation link, and render only the listed business fields. Use `旧分配` when the outer-joined old room is absent.

- [ ] **Step 4: Run the focused test and verify GREEN**

Run the command from Step 2.

Expected: all dashboard tests pass.

- [ ] **Step 5: Run full verification and commit**

Run:

```powershell
& $pythonExe -m pytest -p no:cacheprovider tests -q
git diff --check
```

Expected: all tests pass and `git diff --check` exits 0.

Commit:

```powershell
git add app/main.py app/routers/transfer_history.py app/templates/transfer-history/list.html app/templates/base.html tests/test_dashboard.py
git commit -m "feat: add transfer history page"
```
