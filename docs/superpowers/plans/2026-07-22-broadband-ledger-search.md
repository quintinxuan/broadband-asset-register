# Broadband Ledger Search Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add password-safe, server-side search to the protected active broadband ledger.

**Architecture:** `GET /broadbands` receives an optional query string, delegates active-asset matching to the broadband service, then retains the current safe row projection when rendering the existing Jinja template. No schema, write route, credential decryption, or assignment behavior changes.

**Tech Stack:** FastAPI, SQLAlchemy, Jinja2, pytest, SQLite.

## Global Constraints

- Search only active broadband assets.
- Match asset code, carrier, account, bound name, and bound phone case-insensitively.
- Do not query, decrypt, render, log, or export credential values through this feature.
- Keep unauthenticated access protected by the existing admin dependency.
- Preserve an empty or whitespace-only search as the normal active-asset list.

---

### Task 1: Filter active assets and render the search form

**Files:**
- Modify: `app/services/broadbands.py`
- Modify: `app/routers/broadbands.py`
- Modify: `app/templates/broadbands/list.html`
- Modify: `tests/test_broadbands.py`

**Interfaces:**
- Consumes: `list_active_broadbands(session: Session) -> list[Broadband]` and the existing `GET /broadbands` router.
- Produces: `list_active_broadbands(session: Session, query: str = "") -> list[Broadband]`; template context values `broadbands` and `query`.

- [ ] **Step 1: Write the failing search-route regression tests**

```python
def test_broadband_list_searches_safe_active_fields(authenticated_client, session):
    selected = Broadband(
        asset_code="BB-Search",
        account="operator-account",
        bound_name="Search Owner",
        bound_phone="13800000000",
        carrier="Carrier Search",
        encrypted_password="never-render",
    )
    inactive = Broadband(asset_code="BB-Inactive", carrier="Carrier Search", is_active=False)
    session.add_all([selected, inactive])
    session.commit()

    response = authenticated_client.get("/broadbands?q=search+owner")

    assert response.status_code == 200
    assert "BB-Search" in response.text
    assert "BB-Inactive" not in response.text
    assert "never-render" not in response.text
    assert 'value="search owner"' in response.text


def test_broadband_list_search_empty_state_and_whitespace_query(authenticated_client, session):
    session.add(Broadband(asset_code="BB-Whitespace", carrier="Carrier"))
    session.commit()

    no_match = authenticated_client.get("/broadbands?q=not-found")
    all_active = authenticated_client.get("/broadbands?q=+++ ")

    assert no_match.status_code == 200
    assert "No matching active broadband" in no_match.text
    assert all_active.status_code == 200
    assert "BB-Whitespace" in all_active.text
```

- [ ] **Step 2: Run the focused tests to verify they fail**

Run:

```powershell
$pythonExe = 'C:\Users\admin\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe'
$baseTemp = Join-Path (Get-Location) ('.pytest-tmp-' + [guid]::NewGuid().ToString('N'))
& $pythonExe -m pytest -p no:cacheprovider --basetemp $baseTemp tests/test_broadbands.py -q
```

Expected: FAIL because the route ignores `q`, the template has no search field or no-match copy, and active fields are not filtered.

- [ ] **Step 3: Implement the minimal service, route, and template changes**

In `app/services/broadbands.py`, normalize `query = query.strip()`. When it is nonempty, add an `or_` predicate using `func.lower(column).contains(query.lower())` for `asset_code`, `carrier`, `account`, `bound_name`, and `bound_phone`; retain the active predicate and asset-code ordering. Import `func` and `or_` from SQLAlchemy.

In `app/routers/broadbands.py`, accept `q: str = ""`, pass it to `list_active_broadbands`, and pass the trimmed query as `query` in the template context. Keep the existing admin dependency and safe row projection.

In `app/templates/broadbands/list.html`, add a GET form targeting `/broadbands` with a text input named `q`, `value="{{ query }}"`, and a submit button. In the table's existing `else` block, use `No matching active broadband` only when `query` is nonempty; otherwise retain the current empty-list copy. Do not add account, phone, bound-name, or password cells to the table.

- [ ] **Step 4: Run focused and full verification**

Run:

```powershell
$pythonExe = 'C:\Users\admin\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe'
$baseTemp = Join-Path (Get-Location) ('.pytest-tmp-' + [guid]::NewGuid().ToString('N'))
& $pythonExe -m pytest -p no:cacheprovider --basetemp $baseTemp tests/test_broadbands.py -q
$baseTemp = Join-Path (Get-Location) ('.pytest-tmp-' + [guid]::NewGuid().ToString('N'))
& $pythonExe -m pytest -p no:cacheprovider --basetemp $baseTemp tests -q
git diff --check
```

Expected: all focused and full tests pass; the diff has no whitespace errors.

- [ ] **Step 5: Update handoff and commit**

Append the implementation summary, test totals, and next priority to `memory-bank/activeContext.md` and `memory-bank/progress.md`, then run:

```powershell
git add app/services/broadbands.py app/routers/broadbands.py app/templates/broadbands/list.html tests/test_broadbands.py memory-bank/activeContext.md memory-bank/progress.md
git commit -m "feat: add broadband ledger search"
git push origin feature/broadband-asset-register
```
