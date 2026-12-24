# ADR-019: OpenShot is the editor for changes by hand

**Status:** Accepted by the project owner on 2026-12-24. Changes the editor choice in [ADR-004](ADR-004-editor-step.md); the rest of it stands.

## Context
FFmpeg makes exact cuts, but leaves nothing a person can open and adjust. ADR-004 filled that gap with an optional CapCut project written by an unofficial tool. It was never confirmed in CapCut, and version 10 is reported to reject projects written that way. The owner asked for a free tool that does a lot and that Claude can control.

## Decision
- `vp openshot` builds an OpenShot project from the plan, through the command line that OpenShot 4.1 and newer provide for scripts and AI agents.
- FFmpeg prepares colour and framing first. Trims, speed, zooms, transitions, titles and sound stay editable in OpenShot. Shots with effects OpenShot can't take arrive finished, and the command lists them.
- Each run uses its own hidden session and writes a new project file, so it never touches an open window or replaces someone's changes.
- FFmpeg remains the default for rough cuts and finals. OpenShot is optional and isn't part of setup.
- Changes made in OpenShot don't come back to the plan.

## Alternatives considered
- **CapCut.** Trendy styles, but no official way to control it. The export stays for people who want to try it.
- **DaVinci Resolve.** The strongest editor, but since 21.1 control from outside needs the paid Studio version.
- **Blender.** Free and fully scriptable, but heavy for ordinary cuts. Still an option for tracking or masking.
- **Remotion.** Good animated titles, but code instead of an editor, and larger teams need a paid licence.

## Consequences
- OpenShot calls this command line experimental, so an update may break it. FFmpeg finals don't depend on it.
- Its preview can differ from its export, for example in fonts. Check the exported file.
- Music doesn't dip under the voice, and captions are saved beside the project instead of on the timeline.
- Tested on Windows with 4.3.0. macOS and Linux may need `OPENSHOT_CLI` set.
