# ADR-016: One public repo, videos local to each computer

**Status:** Accepted (2026-12-22). Supersedes [ADR-014](ADR-014-run-anywhere.md) and [ADR-015](ADR-015-shared-approval-and-spend-record.md). Amends [ADR-001](ADR-001-diagram-format-and-storage.md).

## Context
The owner wants to clone one public repository on any computer, give Claude a prompt, and have it work. Videos stay on whichever computer they are edited on, so a separate projects repo and cloud storage add work without helping.

## Decision
- **One public repo** holds everything needed: code, Claude's instructions, the guard, setup scripts, tests and documents.
- Opening the clone in Claude Code and describing a video is enough to start. Claude checks the setup and runs the setup script if something is missing, after asking.
- **Projects live outside the clone**, in `Videos/EditPipeline` by default. This keeps private footage and plans out of a public repo, and deleting the clone never deletes a video.
- Each project folder is complete: plan, versions, spending record, generated media and finals. Copying the folder moves the project.
- The spending record is a local append-only `ledger.jsonl` in the project folder.
- No footage, project, login or key is ever committed.

## Alternatives considered
- **Private repos with cloud storage (ADR-014).** Works with every PC off and keeps projects in step, but needs a storage account and more setup.
- **Projects inside the clone, ignored by git.** One folder to find, but one wrong command could publish or delete private footage.
- **An installable package instead of a clone.** Shorter to install, but Claude's instructions and guard need the repo folder.

## Consequences
- A project continues on another computer only if its folder is copied there. Two copies would keep separate spending records, so work on one copy at a time.
- Rendering needs the computer that holds the footage to be on. The diagram artifact still opens anywhere.
- Everything in the repo and its history is public.
- Each user signs in with their own Claude and Higgsfield accounts ([ADR-010](ADR-010-people-and-accounts.md)).
