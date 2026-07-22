# Transfer Feedback Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Return administrators to the transfer form with safe Chinese feedback when an allocation transfer is rejected.

**Architecture:** Keep business validation in `app.services.allocation`; the route translates known exceptions to controlled error codes and uses PRG. The GET route maps only those codes to fixed template text.

**Tech Stack:** FastAPI, Jinja2, SQLAlchemy, pytest.

## Global Constraints

- Preserve immutable assignment history and do not alter allocation write logic.
- Show only fixed Chinese business messages; never render exception text, passwords, or submitted values.
- Use a redirect back to the same transfer form on failure.
- Failure must leave no new assignment, transfer, or audit row.

---

### Task 1: Add safe transfer failure feedback

**Files:**
- Modify: `app/routers/assignments.py`
- Modify: `app/templates/assignments/transfer.html`
- Test: `tests/test_operational_time.py`

**Interfaces:**
- Consumes: `AllocationConflict`, `PrimaryLineConflict`, `ValueError`, `RedirectResponse`.
- Produces: controlled `error` query codes and an `error_message` template value.

- [ ] **Step 1: Write the failing conflict-submission test**

```python
def test_transfer_conflict_returns_to_form_with_a_safe_message(
    authenticated_client: TestClient, session: Session
) -> None:
    # Seed an active primary assignment for the target live room, submit a
    # second primary transfer with a valid CSRF token, then follow redirects.
    response = authenticated_client.post(url, data=form_data, follow_redirects=True)

    assert response.status_code == 200
    assert "该直播间已有主线" in response.text
    assert "live room already has an active primary line" not in response.text
    assert assignment_count_after == assignment_count_before
    assert transfer_count_after == transfer_count_before
    assert audit_count_after == audit_count_before
```

- [ ] **Step 2: Run the focused test and verify RED**

Run:

```powershell
$pythonExe = 'C:\Users\admin\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe'
& $pythonExe -m pytest -p no:cacheprovider tests/test_operational_time.py -q
```

Expected: failure because the current route returns HTTP 409 rather than a rendered form with a Chinese message.

- [ ] **Step 3: Implement controlled error mapping and template alert**

```python
TRANSFER_ERROR_MESSAGES = {
    "broadband-conflict": "该宽带在该时间已被占用",
    "primary-conflict": "该直播间已有主线",
    "invalid-target": "目标资料不可用，请检查房间、部门和线路角色",
}

def _transfer_error_redirect(broadband_id: str, error_code: str) -> RedirectResponse:
    return RedirectResponse(f"/broadbands/{broadband_id}/transfer?error={error_code}", status_code=303)
```

Pass `error_message=TRANSFER_ERROR_MESSAGES.get(error)` to the GET template. Catch the three existing exception classes after rollback and return only the corresponding controlled redirect. Add `{% if error_message %}<p role="alert">{{ error_message }}</p>{% endif %}` above the form.

- [ ] **Step 4: Run focused test and verify GREEN**

Run the command from Step 2.

Expected: all operational-time tests pass.

- [ ] **Step 5: Run full verification and commit**

Run:

```powershell
& $pythonExe -m pytest -p no:cacheprovider tests -q
git diff --check
```

Expected: all tests pass and `git diff --check` exits 0.

Commit:

```powershell
git add app/routers/assignments.py app/templates/assignments/transfer.html tests/test_operational_time.py
git commit -m "fix: show transfer validation feedback"
```
