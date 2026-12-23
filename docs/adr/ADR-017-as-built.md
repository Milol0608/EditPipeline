# ADR-017: Simplifications made while building

**Status:** Proposed (2026-12-23). Amends [ADR-001](ADR-001-diagram-format-and-storage.md), [ADR-007](ADR-007-cost-control.md) and [ADR-008](ADR-008-pluggable-stages.md).

## Context
Building every milestone showed a few planned parts weren't needed, or worked better another way.

## Decision
- **No SQLite.** Finished pieces are found by a hash of what made them, and spending lives in `ledger.jsonl`. A database would have repeated both.
- **Stage order is the list in `pipeline.toml`**, not calculated from inputs. A stage is one function that says what to do next, or nothing.
- **Pieces are cached per shot**, not per section, so less is made again. A transition is drawn into the shot it leads into, with the tail of the shot before it.
- **Paid requests go through three recorded steps:** prepared, approved, sent. The guard itself marks a request sent, so each approval works once. Claude Code also asks the user directly before the approve command runs.
- **CapCut projects keep simple clips editable** and receive a finished clip for anything CapCut's format can't carry.
- **A Windows draft voice** was added, because it needs no download.

## Alternatives considered
- **Keep SQLite.** Better for many jobs at once, which one person on one computer doesn't have.
- **Work out stage order automatically.** More flexible, but harder to follow than a list.
- **Cache whole sections.** Fewer files, but one trimmed shot would redo its neighbours.

## Consequences
- Every file in a project except the media is readable text.
- A custom stage has to be placed in the list by hand.
- The cache grows until it is cleared. Deleting a project's `cache` folder is safe.
