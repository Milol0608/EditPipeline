# ADR-001: Diagram format and storage

**Status:** Accepted (2026-12-22). Amended by [ADR-016](ADR-016-one-public-repo-local-videos.md): projects live outside the clone

## Context
The diagram must be the single source of truth, and you want to edit it in an artifact. In the reference page the plan is written into the page's code, so changing it means rewriting the page. Rendering happens on your PC and needs the plan there.

## Decision
- `project.json` on your PC is the source of truth, checked against a versioned schema.
- Each approved version is saved as a full copy, with an append-only change log.
- The artifact is built from that file and published from disk. Its database holds suggestions only.
- Running state (jobs, approvals, spend) is kept apart in SQLite.

## Alternatives considered
- **Artifact database as the source of truth.** Edits would be live, but every render would depend on an online store that only Claude can read for us, and moving the plan back and forth would cost tokens.
- **Plan inside the page's HTML, as today.** Simple, but hard to validate, compare or edit safely.
- **SQLite for everything.** Strong consistency, but the plan is harder to read, compare and back up.
- **Markdown or YAML.** Easy to read, but easy to break by hand.

## Consequences
- Works offline and survives losing the artifact.
- Artifact edits aren't final until synced and approved.
- Key-frame stills are stored on claude.ai while the artifact exists.
