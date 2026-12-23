# EditPipeline

Describe a video, point to your footage, and Claude builds a section-by-section plan you can change and approve.

## Start
1. Install the [Claude desktop app](https://claude.com/download) and [Git](https://git-scm.com), and sign in to Claude with your own account.
2. Clone this repository and open the folder in Claude Code. Accept the trust prompt, which turns on the spending guard.
3. Say what you want, for example:

   > Set this up, then plan a 30-second vertical video from the clips in `D:\Footage\Beach`. Fast cuts, warm look, English captions.

Claude checks your computer and asks before installing anything (uv, FFmpeg and Python 3.13).

Your videos and plans stay on your computer, in `Videos/EditPipeline`. They are never added to this repository.

## What works today
| | |
|---|---|
| Setup from a prompt | Yes |
| Plan with sections, shots and key-frame notes; suggest, approve, undo | Yes |
| Blocking of paid Higgsfield calls | Yes |
| Clickable diagram and edit timeline | Next |
| Finished videos with FFmpeg | Planned |
| AI clips, voice and music through Higgsfield | Planned |
| CapCut export | Planned |

See the [plan](docs/plan.md) and [decisions](docs/adr/README.md).
