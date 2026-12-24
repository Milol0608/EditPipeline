# ADR-005: How Higgsfield is made optional

**Status:** Superseded by [ADR-018](ADR-018-shot-list-first-higgsfield-for-cgi.md) (2026-12-23)

## Context
The pipeline must work without Higgsfield. It can be reached through MCP (works in this session), a command-line tool (same credits, but a user reports login failing on Windows 11), or a REST API (separate prepaid balance).

## Decision
- Higgsfield is one adapter that declares what it can do and whether it is available.
- Routing and stages ask for an ability, such as "edit footage", and never name Higgsfield.
- Every ability has a fallback, shown to you before it is used.
- Version one uses **MCP**: `vp` prepares the exact request, Claude sends it, and `vp` records the result.
- Milestones 1 to 3 are built and tested with it disconnected.

## Alternatives considered
- **Command-line tool first.** Would use almost no tokens and is the likely replacement once login works here. The adapter allows the switch without changing the plan format.
- **REST API.** Good for servers, but wouldn't use plan credits.
- **Local AI video models.** No credits, but quality and speed on an 8 GB laptop GPU are unproven.

## Consequences
- Losing Higgsfield reduces the look, never the ability to finish.
- MCP calls use some tokens for each request.
- The adapter needs a simulated version for tests, so tests never spend credits.
