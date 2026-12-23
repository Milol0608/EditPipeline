# ADR-013: Using the pipeline from any device

**Status:** Superseded by [ADR-014](ADR-014-run-anywhere.md) (2026-12-22), before it was accepted; see also [ADR-016](ADR-016-one-public-repo-local-videos.md)

## Context
You want to use the pipeline from any device by logging in. Footage, FFmpeg and the graphics card are on your PC. Claude Code's Remote Control lets you continue or start sessions on the PC from any browser or the Claude phone app, signed in to your own account. The PC must be on, awake and online, with the app open. I found no documented way to watch the PC's video files through it.

## Decision
- The PC does all the work. You control it from anywhere with **Remote Control**.
- The diagram artifact opens on any device, and edits can be made while the PC is off. They wait until you sync.
- Rough-cut sections and finals get small **preview copies** in the diagram, so they can be reviewed away from the PC. Each preview must fit the 32 MiB file limit. This puts footage on claude.ai, so it goes through the upload gate (G3); you can allow it per project.
- Full-quality finals stay on the PC. Copying them to a cloud-drive folder you already use is an optional export setting.

## Alternatives considered
- **Claude cloud sessions.** Work with the PC off, but start on a fresh machine with about 30 GB of disk, no documented graphics card and no lasting file storage. Poor fit for large footage.
- **A rented server with our own web app.** Truly independent of your PC, but adds monthly cost, footage uploads, security work and API billing.
- **Remote desktop.** Shows everything, but is awkward on a phone. Still useful as a backup.

## Consequences
- No new software to build beyond previews, and the PC accepts no incoming connections.
- If the PC is off or asleep, you can view and edit the diagram but not render or talk to the project.
- New footage must reach the PC. Photos and files can be attached from a phone; the size limit for large video is unconfirmed, so a synced folder is safer.
- This is for you on your own login. It doesn't replace ADR-010 for other people.
