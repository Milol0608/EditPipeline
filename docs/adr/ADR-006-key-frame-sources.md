# ADR-006: Where key frames come from

**Status:** Accepted (2026-12-22)

## Context
Each section has four key frames. They help you judge the plan before anything is made. Many plans change, so frames should be cheap.

## Decision
Use the first source that works:
1. **Real still** from the footage. `vp` proposes sharp, well-exposed frames near the planned moments, and Claude chooses from one contact sheet.
2. **Drawn storyboard frame**, a simple vector drawing made by Claude, for shots that don't exist.
3. **AI-generated still**, only when you ask, quoted and approved. It can later be a reference for the video.

Every frame is labelled with its origin. Planned motion is previewed by animating the still.

## Alternatives considered
- **AI images for all missing shots.** Better looking, but spends credits on plans that may change, and can suggest a look the video won't match.
- **Automatic choice only.** No tokens, but software can't tell which moment matters to the story.
- **Claude views many full-size frames.** Better choice, much higher token cost.

## Consequences
- A full diagram costs no credits.
- Drawn frames show layout and movement, not final appearance.
