# EditPipeline

Describe a video, point to your footage, and Claude plans it section by section, shows you a clickable diagram with an edit timeline, and renders it once you approve.

## Start
1. Install the [Claude desktop app](https://claude.com/download) and [Git](https://git-scm.com), and sign in to Claude with your own account.
2. Clone this repository and open the folder in Claude Code. Accept the trust prompt, which turns on the spending guard.
3. Say what you want, for example:

   > Set this up, then make a 30-second vertical video from the clips in `D:\Footage\Beach`. Fast cuts, warm look, English captions.

Claude checks your computer and asks before installing anything (uv, FFmpeg, Python 3.13 and a few Python packages).

Your videos and plans stay on your computer, in `Videos/EditPipeline`. They are never added to this repository. The diagram's pictures are stored privately on claude.ai.

## Start from a skeleton
Prefer to write it yourself? Copy [skeleton.txt](skeleton.txt), change it, and give it to Claude with "make the diagram from this". You can also paste it into the box at the bottom of any diagram and say `sync`. No footage needed yet.

- Sections start with a number, a name and a length: `01 Hook | 3s`
- Under each: `Goal`, `Shot`, `Narration`, `Title`, `Sound`, `Leave out`, `Notes`, `KF1` to `KF4`. All are optional, and `Shot` can repeat.
- After a shot, `| push in` sets the camera: still, push in, pull out, punch, pan left, pan right, pan up, pan down, shake or handheld

## Talking to it
- `05: darker tone` or `03 KF4: punch in earlier` suggests a change. Nothing changes until you say yes.
- Edit in the diagram, then say `sync`.
- `undo`, `what's next?`, `show me the rough cut`, `approve sections 1 to 4`

## What it does
| | |
|---|---|
| Cuts, speed, reverse, freeze, camera moves, looks, transitions, stabilising | Free, on your computer |
| Titles, captions, animated graphics, music mixing, loudness | Free, on your computer |
| Narration | Free voice (354 MB download), a rough Windows voice, or your own recording |
| Vertical, wide and square, from seconds to long videos | Yes |
| New or AI-edited shots, music and voices through Higgsfield | Optional. Quoted, approved one by one, capped at 200 credits per video |
| CapCut project | Optional and unofficial. Not yet confirmed in CapCut itself |

See the [plan and what has been tested](docs/plan.md), and the [decisions](docs/adr/README.md).
