# Broadband Ledger Search Design

## Purpose

Let the single administrator find an active broadband asset quickly once the ledger contains more than a few records. The search must not broaden access to credentials or alter allocation history.

## Scope

- Add one optional `q` query parameter to the protected `GET /broadbands` page.
- Match active assets case-insensitively against asset code, carrier, account, bound name, and bound phone.
- Preserve the submitted query in the search input and show a clear empty-state message when it has no matches.
- Continue to render the existing password-safe list row only; encrypted passwords, attachment contents, and assignment history remain absent.

## Alternatives considered

1. Client-side filtering is simple but only works on already-rendered rows and becomes less useful as the ledger grows.
2. Server-side filtering is the selected approach: it keeps the page payload scoped and allows future pagination without a redesign.
3. A separate report/export workflow is not suitable for rapid operational lookup.

## Data flow and errors

The router trims `q`, delegates filtered active-asset retrieval to the broadband service, and passes the existing safe row projection to the template. An empty or whitespace-only query behaves exactly like the current list. Search is read-only and returns the standard authenticated page; no new failure mode or business write is introduced.

## Verification

Tests will first demonstrate that an authenticated query cannot filter the list, then cover matching across the allowed fields, nonmatching empty state, whitespace behavior, protected access, and absence of stored credential values in the rendered response. The focused tests and the full suite will pass before deployment.
