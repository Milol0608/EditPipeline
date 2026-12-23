# ADR-015: Shared approval and spending record

**Status:** Superseded by [ADR-016](ADR-016-one-public-repo-local-videos.md) (2026-12-22). Amended [ADR-001](ADR-001-diagram-format-and-storage.md) and [ADR-007](ADR-007-cost-control.md).

## Context
Approvals and spending were to be kept in a database on one PC. With several computers, a second one could miss earlier spending, pass the 200-credit cap or pay for the same clip twice.

## Decision
- Each project has an append-only `ledger.jsonl` in `EditPipeline-projects`: approvals, reservations, results and settled costs.
- `state.db` becomes a local cache that can be rebuilt from the ledger.
- **One computer at a time:** a small lock file is committed and pushed before work starts. If two computers try, GitHub accepts only the first push.
- Before a paid request, the reservation must be **pushed successfully**. If that fails, nothing is sent.
- `vp` prepares a paid request only after the guard hook has proved it is running in this session.
- An abandoned lock is never removed automatically. You are shown who holds it and since when, and decide.

## Alternatives considered
- **Copy the SQLite file between computers.** Git can't merge it, so one computer could overwrite the other's record.
- **A hosted database.** Handles this well, but is another service, login and cost.
- **Rely on the Higgsfield balance.** Shows the total, not which project or approval it belongs to.

## Consequences
- The cap and duplicate protection hold on every computer.
- Paid steps need an internet connection, which they need anyway.
- Each paid step adds a few seconds for syncing.
