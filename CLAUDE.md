# EditPipeline

Turns a prompt and footage into a video plan, then a finished video. Design: `docs/plan.md`. Decisions: `docs/adr/`.

When the user describes a video or pastes a structure, use the `edit-video` skill. First give them a shot list in the artifact, and judge each shot: **Higgsfield** for CGI or anything that must appear or change, **normal editing** (FFmpeg or CapCut) for the rest. Never build 3D scenes, models or simulated effects in code (ADR-018).

## Setup
Run `uv run vp doctor`. If something is missing, tell the user what the setup script installs (uv, FFmpeg, Python 3.13 and Python packages, a few hundred MB) and ask first. Then run:
- Windows: `powershell -ExecutionPolicy Bypass -File setup.ps1`
- macOS or Linux: `bash setup.sh`

If a tool was just installed and still isn't found, ask the user to restart the app.

## Rules
- **This repository is public.** Never commit footage, project folders, names, emails, account details or keys.
- Projects live in `Videos/EditPipeline`, outside this folder. Never move them here.
- Ask before spending credits, uploading footage or publishing.
- Stage files by name; never `git add -A`.
- Tests: `uv run pytest`. `digest` in `src/vp/paid.py` and `.claude/hooks/guard.py` must match.
