# ADR-009: Language and stack

**Status:** Accepted (2026-12-22)

## Context
You chose Python, with HTML and JavaScript for the diagram. The PC has Python 3.11 to 3.14, uv, Node 22 and FFmpeg 9.0.1. Kokoro, the leading local voice, requires Python below 3.14.

## Decision
- **Python 3.13**, managed by uv, although 3.14 is the system default.
- Pydantic for the schema, SQLite from the standard library, FFmpeg called directly.
- Plain HTML, CSS and JavaScript for the artifact, with no build step.
- Speech and voice packages are optional extras. Node is needed only for `capcut-cli`.

## Alternatives considered
- **Python 3.14.** Already the default, but blocks Kokoro.
- **TypeScript throughout.** One language with the page, but weaker local speech tools, and not your choice.
- **A Python video library such as MoviePy.** Friendlier code, but another layer between us and FFmpeg's features.
- **React for the page.** Helpful for large apps; adds a build step here.

## Consequences
- A small core install; heavy AI packages only when wanted.
- Long FFmpeg commands need careful tests.
