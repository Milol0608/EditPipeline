# EditPipeline

Describe a video or paste its structure, and Claude gives you a shot list you can click through and change. It decides which shots need Higgsfield (CGI, or anything that must appear or change) and which are normal editing, shows the price, and makes the video once you approve.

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

For a full example with real clips, Higgsfield shots and effects, see [examples/space-repair.txt](examples/space-repair.txt). It uses these extras:

| Write | To get |
| --- | --- |
| `Shot: [clip 0:10-0:14 x2 at 40,30] What we see` | Part of a clip, at double speed, framed around a point (percent from the left and top) |
| `Shot: [higgsfield 4s] What we see` | A shot Higgsfield creates, after you approve its price |
| `Change: an armored glove appears on my hand` | Under a clip: Higgsfield changes something in that footage |
| `Why: nobody filmed this` | Under a shot: the reason shown in the shot list |
| `\| ramp in, whip, push in 20%` | Effects, separated by commas: a camera move, `ramp in`, `ramp out`, `glitch`, `flash`, `glow`, `grain`, `vignette`, `stabilise`, `ungraded` (skip `LOOK` for a clip that is already finished), and a transition: `whip`, `zoom`, `slide`, `dissolve`, `fade black`, `fade white` |
| `Graphic: kinetic 0.3-2 at 7,12 \| Big *words*` | Animated title. Stars colour a word |
| `Callout: 1-3 at 74,46 \| Name / detail` | A label pointing at something |
| `LOOK: tint 70, contrast 20` | Colour, from -100 to 100: `warmth`, `tint` (plus removes green), `brightness`, `contrast`, `saturation` |
| `MUSIC: built-in 120` | Original music made on your computer at 120 bpm |
| `MUSIC: built-in 120 build` | The same, but tension keeps rising until a drop on the section before last |
| `Sound: clip 0%` | How loud the clip's own sound is |
| `FOOTAGE: D:\Footage\trip` | The folder your clips are in |
- After a shot, `| push in` sets the camera: still, push in, pull out, punch, pan left, pan right, pan up, pan down, shake or handheld

## Talking to it
- `05: darker tone` or `03 KF4: punch in earlier` suggests a change. Nothing changes until you say yes.
- Edit in the diagram, then say `sync`.
- `undo`, `what's next?`, `show me the rough cut`, `approve sections 1 to 4`

## What it does
| | |
|---|---|
| Cuts, speed, reverse, freeze, camera moves, looks, transitions, stabilising | Free, on your computer |
| Titles, captions, labels, music mixing, loudness | Free, on your computer |
| Narration | Free voice (354 MB download), a rough Windows voice, or your own recording |
| Vertical, wide and square, from seconds to long videos | Yes |
| CGI, new shots and changes to your footage, plus music and voices, through Higgsfield | Needs a Higgsfield account. Quoted, approved one by one, capped at 200 credits per video |
| OpenShot project you can open and change yourself: `vp openshot` | Free. Needs [OpenShot](https://www.openshot.org/download) 4.1 or newer (238 MB). Tested on Windows with 4.3.0 |
| CapCut project | Optional and unofficial. Not yet confirmed in CapCut itself, and CapCut 10 is reported to reject it |

See the [plan and what has been tested](docs/plan.md), and the [decisions](docs/adr/README.md).
