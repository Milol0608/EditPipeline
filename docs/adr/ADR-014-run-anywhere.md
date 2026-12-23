# ADR-014: Run anywhere with GitHub and cloud storage

**Status:** Superseded by [ADR-016](ADR-016-one-public-repo-local-videos.md) (2026-12-22). Superseded [ADR-013](ADR-013-use-from-any-device.md). Amends [ADR-001](ADR-001-diagram-format-and-storage.md).

## Context
The pipeline must work from any PC, and with your own PC off or asleep. ADR-013 needed that PC to be on. GitHub blocks files over 100 MiB, so it can't hold footage. Claude cloud sessions start on a fresh Linux machine with about 4 processors, 16 GB of memory and 30 GB of disk; no graphics card is documented, and files left there can be lost.

## Decision
- **`EditPipeline`** (private GitHub repo): code, Claude's instructions, the guard hook and the setup script.
- **`EditPipeline-projects`** (private GitHub repo): plans, versions, change logs and the approval and spending record.
- **Cloud storage:** footage, generated media, previews and finals. Cloudflare R2 is the first choice, behind an adapter so it can be replaced.
- **Any computer can do the work:** a PC with the repo cloned, or a Claude cloud session. Each keeps only temporary copies.
- Files are identified by a hash of their contents, never by a path on one PC.
- `vp` must run on both Windows and Ubuntu, with or without a graphics card.
- Remote Control still works as a convenience when a PC is on.

## Alternatives considered
- **PC only, with Remote Control (ADR-013).** Free and private, but stops when the PC does.
- **Everything in GitHub with Git LFS.** One service, but the free allowance is 10 GiB of storage and 10 GiB of downloads a month, and each changed file is stored again in full.
- **One repository for code and plans.** Simpler, but mixes video content with code and makes the code harder to share.
- **OneDrive.** Common on Windows, but harder to connect to a cloud session. Can be added as an adapter.
- **A rented server.** Always on, but costs more and needs maintenance.

## Consequences
- Footage is stored online, approved once per project. A project can be marked **local only**.
- R2 is free up to 10 GB, then about $0.0185 per GB a month at the 2027 price.
- 45-minute videos should be rendered on a PC.
- CapCut export still needs a PC with CapCut.
- **To test in M0:** giving a cloud session storage access without exposing the key; and whether the guard hook runs there. The documentation describes project hooks loading in single-repository sessions, so a session with both repos may not load it.
