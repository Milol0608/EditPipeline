# ADR-004: How the editor step is integrated

**Status:** Accepted (2026-12-22). The editor for changes by hand is now OpenShot, see [ADR-019](ADR-019-openshot-for-editing-by-hand.md)

## Context
Titles, captions, shake, transitions and music are done by hand in CapCut today. Your reference video has Claude write a CapCut project while CapCut is closed. No official CapCut interface was found. Third-party reports say some versions accept written projects (Windows 9.5.0) and others reject them (8.7.0 with old templates, 10.x). FFmpeg on this PC has the filters needed for the basic versions of all these effects.

## Decision
- One neutral timeline, calculated from the plan, feeds every output.
- **FFmpeg** always makes the rough cut and a complete final.
- An **edit sheet** is always produced.
- A **CapCut project** is an optional export, using `capcut-cli` (MIT) behind an adapter. You accepted the terms risk on 2026-12-22; it is built only after a test on your installed version.

## Alternatives considered
- **CapCut as the main renderer, as in the video.** Best access to its styles, but it needs the app, an unofficial format and a manual export, and one update could stop the whole pipeline.
- **Edit sheet only.** Lowest risk, but keeps the manual work you want to remove.
- **DaVinci Resolve.** Has a real scripting interface, but Python scripting is reported to need the paid Studio version since 21.1.
- **pyCapCut in place of capcut-cli.** Capable, but no licence was found in its repository.
- **Higgsfield's Editing Room.** Can export for free, but would make an optional tool essential and require uploading footage.

## Consequences
- A finished video never depends on CapCut.
- Automatic styling will be plainer than CapCut's templates. Local HTML graphics narrow the gap.
- Changes made in CapCut don't return to the diagram.
