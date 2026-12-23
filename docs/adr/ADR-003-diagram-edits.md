# ADR-003: How diagram edits are applied

**Status:** Accepted (2026-12-22)

## Context
Edits come from chat ("05: darker tone"), the artifact and Claude. You asked that every manual change be reviewed, with suggestions, before it applies. An edit can change length, cost and work already done.

## Decision
- Every edit becomes a **suggestion**: a list of small typed operations with old and new values, plus its effect on time and cost.
- You approve all, some or none. Approval creates a new version; undo restores an old one as a new version.
- Operations target permanent IDs, not display numbers.
- If the old value no longer matches, the suggestion is marked outdated and shown again.
- You say "sync" to bring artifact edits in.

## Alternatives considered
- **Apply edits at once, with undo.** Faster, but goes against your request and could make paid work useless without warning.
- **Claude rewrites the whole plan for each edit.** Simple, but costs tokens and can change things you didn't mention.
- **Live co-editing with automatic merging.** Needed only if several people edit together.
- **Checking the artifact on a timer.** Uses tokens while nothing is happening.

## Consequences
- Every change is traceable and reversible.
- One extra confirmation per edit. Related edits are grouped into one approval to limit this.
