---
name: edit-video
description: Plan and edit a video with EditPipeline. Use when the user describes a video they want, gives footage, pastes a video brief, or asks to change, continue or undo a video plan.
---

# Edit a video

1. **Check setup.** Run `uv run vp doctor`. If it fails, or `uv` is missing, follow "Setup" in CLAUDE.md first.
2. **Find or start the project.** `uv run vp list`, then `uv run vp show <name>`. For a new one, save the user's brief to a temporary text file and run `uv run vp new <name> --title "..." --brief-file <file> --format short|youtube|documentary --language en|es-419`. Ask only for what the brief leaves out and you can't sensibly assume.
3. **Look at the footage cheaply.** Use `ffprobe` for length and size. Use FFmpeg to make a small contact sheet in the project's `cache` folder and look at that. Never change or move the originals.
4. **Write the plan** as JSON in the project's `cache` folder. `uv run vp schema` prints the format. Each section needs a goal, shots, things to leave out, and four key frames. Keep existing ids when changing a plan.
5. **Suggest it.** `uv run vp propose <name> <file>`. Fix any problems it reports. Show the user what changes, add your own suggestions separately, and ask.
6. **Wait.** Run `uv run vp approve <name>` only after the user says yes in chat. Use `reject` if they say no and `undo` to go back a version.

"05: darker tone" means the fifth section shown by `vp show`. Change only what was asked.

**Not built yet:** the clickable diagram, automatic rendering, AI clips, and CapCut export. Say so plainly if asked. Never call a paid Higgsfield tool or work around the guard.
