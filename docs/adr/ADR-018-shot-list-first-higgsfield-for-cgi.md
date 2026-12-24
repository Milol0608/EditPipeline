# ADR-018: The shot list comes first, and Higgsfield makes the CGI

**Status:** Accepted by the project owner on 2026-12-23. Supersedes [ADR-005](ADR-005-higgsfield-optional.md).

## Context
ADR-005 treated Higgsfield as an optional extra, and routing always preferred free local tools. While making the first video, that led to CGI being written by hand in code: a space station, a telescope, a flying saucer and lighting effects. It was free but slow, needed custom work for every shot, and wasn't what the project is for.

## Decision
- The user gives a prompt or a video structure. The first thing they get back is a **shot list** in the artifact.
- Claude judges each shot and writes down why:
  - **Normal editing** when the footage already shows it: cuts, speed, camera moves, colour, transitions, titles, captions, sound. Done with FFmpeg, or in CapCut when the user wants its styles.
  - **Higgsfield** when something must appear, change or be created: CGI, objects or armour added to a person, creatures, places, and shots that don't exist.
- Claude never builds 3D scenes, models or simulated effects in code. Flat titles, captions and labels are still fine; they are normal editing.
- Each Higgsfield shot shows its quoted credits in the shot list before anything is sent. Approval, the 200-credit cap and the guard from ADR-007 stay.
- Drafts come first, and full quality only once the edit is approved.

## Alternatives considered
- **Keep preferring free local tools.** Cheapest, but it produced the custom-coded CGI described above.
- **Send every shot to Higgsfield.** Simple, but it spends credits on cuts and titles, and redraws footage that didn't need to change.
- **Let the user choose the tool for each shot.** Full control, but they asked Claude to be the judge. They can still overrule any choice.

## Consequences
- Videos with CGI need a Higgsfield account and credits. Videos without it still work with no credits.
- Results vary between tries, and Higgsfield can refuse a shot under its content policy.
- An edit returns a whole new clip, so parts that shouldn't change have to be checked.
- Plans made before this decision may contain code-made scenes. They still open and render, but no new ones can be written.
