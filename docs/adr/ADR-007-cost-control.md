# ADR-007: Cost control

**Status:** Accepted (2026-12-22)

## Context
You set about 200 credits per video. At today's prices that is about 10 seconds of 1080p AI editing or five 5-second new clips. A user reports that timed-out command-line requests can charge without returning a job ID.

## Decision
- Every paid request is quoted, then approved for that exact content and price.
- 200 credits is a **hard cap** per project. Credits are reserved before sending.
- A Claude Code hook checks every Higgsfield call against recorded approvals. Unapproved and unrecognised calls are denied, and the hook is set to block if it fails.
- Free stand-in first, then a 480p draft, then the final.
- Two paid attempts per shot, then stop.
- A request with an unknown outcome is never resent before checking the job list.
- Identical requests reuse the stored result.

## Alternatives considered
- **Instructions to Claude only.** No code needed, but one missed instruction can spend real credits.
- **One approval for the whole budget.** Fewer interruptions, but you would see problems only after paying.
- **Warnings without a cap.** Easy to run past during redos.
- **Straight to final quality.** Cheaper when the first try is right, more expensive when it isn't.

## Consequences
- More pauses, reduced by grouping similar jobs into one approval.
- Drafts add about 18% to an accepted 1080p edit (3.5 on top of 20 per second).
- The hook stops mistakes, not someone who turns hooks off.
- New Higgsfield tools stay blocked until they are added to the list, but only where the connection is named Higgsfield. In the desktop app it can show only a random ID (seen on 2026-12-23); there, a new paid tool would pass until it is listed.
