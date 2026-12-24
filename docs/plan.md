# EditPipeline: full plan

Date: 2026-12-22. Status: outline and timeline style approved; ADRs accepted 2026-12-22. [ADR-016](adr/ADR-016-one-public-repo-local-videos.md) replaces ADR-013 to 015. [ADR-018](adr/ADR-018-shot-list-first-higgsfield-for-cgi.md) puts the shot list first and gives all CGI to Higgsfield.

Labels: **Known** = checked on the development PC, in a live tool response, or in the vendor's documentation. **Reported** = a third party or user says so. **Assumed** = not checked. Sources are in [section 11](#11-sources).

Decisions are recorded in [adr/](adr/README.md) and only summarised here.

## Status on 2026-12-23

All milestones have code. Where the build differs from this plan, [ADR-017](adr/ADR-017-as-built.md) says how; the plan below is otherwise the design it was built from.

| Milestone | State |
|---|---|
| M0 Setup | Works. Installing tools on a blank computer, macOS and Linux are untested |
| M1 Diagram | Works. Suggestions tested by writing to the artifact's database, not by clicking in the online page |
| M2 Short video | Works. A 48-second short from real NASA clips went from skeleton to final render |
| M3 Polish | Works: graphics, two caption styles, three shapes. Captions from real speech are untested |
| M4 Paid tools | Works. New shots, shots from reference pictures and an edit of real footage went through quote, approval, upload, generation and import; a blocked one was refunded. The Kokoro voice is untested |
| M5 Editing by hand | OpenShot works on Windows (4.3.0): a 24-second and a 48-second video rebuilt frame for frame in length (ADR-019). The CapCut export is untested in CapCut |
| M6 Long videos | A 10-minute rough cut with 200 shots took 87 s; changing one section took 22 s. 45 minutes is untested |

---

## 1. Architecture overview

One project file on your computer holds the plan. The pipeline is one public repo that anyone can clone; videos and plans stay on each computer. A Python tool does all mechanical work. Claude is called only for judgement. The diagram artifact is a view of the project file that also collects your edits.

```mermaid
flowchart TB
  user([You])
  subgraph cc [Claude Code, your own account]
    claude[Claude: plans, writes, reviews]
    hook[[Spend and upload guard hook]]
  end
  subgraph pc [Your computer, set up from the public repo]
    cli[vp command-line tool<br/>decides what happens next]
    proj[(project.json<br/>source of truth)]
    state[(ledger.jsonl<br/>approvals and spending)]
    media[(media and cache)]
    ff[FFmpeg]
    local[Local speech and voice]
  end
  art[Diagram artifact<br/>flow, detail, key frames, edit timeline]
  hf[Higgsfield, optional]
  cap[CapCut, optional]

  user -->|prompt, commands, approvals| claude
  user -->|edits| art
  claude <-->|next step, results| cli
  cli <--> proj
  cli <--> state
  cli <--> media
  cli --> ff
  cli --> local
  cli -->|page, data, stills| art
  art -->|suggestions only| claude
  claude --> hook -->|approved calls only| hf
  hf -->|clips, audio| media
  cli -->|project files| cap
```

| Component | Does | Uses Claude tokens? |
|---|---|---|
| `vp` command-line tool | State, validation, routing, budgets, rendering, export | No |
| Claude Code project skill | Teaches Claude the loop: ask `vp` what is next, do it, record it | Yes |
| Guard hook | Blocks paid or upload calls that don't match a recorded approval | No |
| Diagram artifact | Shows the plan, collects suggestions | Only when Claude reads suggestions |
| Adapters | One per external tool, all replaceable | Depends on the tool |

**How data moves**

1. You paste a prompt and give a footage folder. `vp` indexes it and never changes the originals.
2. Local analysis produces scenes, a transcript, quality scores and contact sheets.
3. Claude reads that summary, not the video, and writes the plan. `vp` validates it and saves version 1.
4. `vp` builds the diagram. Claude publishes it from disk, so the page's data doesn't pass through the conversation.
5. Edits come back as suggestions. Approved ones make a new version.
6. `vp` routes sections and collects quotes. You approve, clips and audio are made, and a rough cut is rendered per section.
7. After you approve every section, `vp` renders the final and the edit sheet, plus a CapCut project if you want one.

---

## 2. Data model

### Files

```
Videos/EditPipeline/<project>/     outside the clone, on this computer only
  project.json          current plan, the source of truth
  versions/0001.json    full copy of every approved version
  changes.jsonl         append-only log of approved, rejected and undone changes
  ledger.jsonl          append-only record of approvals, reservations and costs
  approvals.json        which sections were approved, and what was seen
  analysis/             contact sheets, scene lists, transcripts
  footage.json          originals: name, size, hash (paths are kept per computer)
  media/                generated clips, voice, music, key frames
  cache/                proxies, rendered segments (safe to delete)
  out/                  finals, edit sheet, CapCut export
```

`project.json` holds what the video **should be**. `ledger.jsonl` and `approvals.json` hold what **has happened**. Costs and job status are joined in when the diagram is built, so running a job never creates a new plan version.

### Schema

```
Project     id, title, version, brief, language, tone, budget{credits_cap: 200}
            deliverables[], chapters[]?, sections[], assets[], tracks[]
Deliverable id, preset, aspect, width, height, fps, target_seconds, language
Chapter     id, title, section_ids[]                    (long videos only)
Section     id, number, title, goal, locked
            shots[], key_frames[4], camera_plan, leave_out[]
            audio{clip, narration, music}, route{tool, reason, chosen_by}
Shot        id, source{asset_id, in, out} | generate{prompt, seconds, refs[]}
            speed, camera_position
            camera_effect{name, what, how, why, params}
            effects[], reframe{per deliverable}
KeyFrame    id, slot 1-4, at, caption, image_asset_id
            origin: footage | drawn | generated
CameraPlan  landmarks[], cameras[{id, x, y, label}], path?
Audio       clip{on, gain, duck}, narration{on, text, voice, language}
            music{on, track_id | generate{prompt, tone}, gain}
Track       id, kind: title | caption | music | sfx | overlay
            items[{start_anchor, length, content, params}]
Asset       id, kind, path, hash, origin
            licence{status: own | licensed | generated | unclear, note, source}
```

Kept in `ledger.jsonl` and `approvals.json`:

```
Run         stage, scope, input_hash, status, attempts, error
Job         adapter, request_hash, external_id, status, quoted, actual
Approval    gate, scope, content_hash, amount, decided_at, decision
Spend       job_id, reserved, settled
```

**Section status** is calculated, never typed in: `planned → approved → quoted → making → draft ready → section approved → final`, plus `needs attention`.

**Rules**
- IDs never change. "05" is a display number, looked up when you type the command, so reordering can't send an edit to the wrong section.
- The **edit timeline is calculated** from sections, shots and tracks. It isn't stored separately, so it can't disagree with the diagram.
- Music and titles are anchored to a section plus an offset, so they move when earlier sections change length.
- An unknown schema version is refused, never guessed at.

### Edits and versions

Chat commands, detail-panel edits and timeline drags all become the same thing:

```
Suggestion  id, base_version, source: chat | artifact | claude, text
            operations[{op: set | insert | remove | move, target_id, field, old, new}]
            impact{seconds, credits, sections_to_redo[]}
            status: pending | approved | rejected | outdated
```

1. **Read.** `vp` parses simple cases such as "03: 2 seconds shorter". Claude interprets creative ones such as "05: darker tone".
2. **Check.** The result is validated and the impact calculated: new length, cost, and what must be redone.
3. **Show.** You see before and after, plus Claude's own suggested improvements marked separately.
4. **Decide.** Approve all, some or none. Approval writes the next version.
5. **Undo** restores an earlier version as a new one, so history is never lost.

If `old` no longer matches because something else changed first, the suggestion becomes `outdated` and is shown again.

### Diagram artifact

It follows the reference page: numbered flow, detail panel, overhead camera plan, effect cards and four key frames per section. The CapCut-style edit timeline sits below the detail panel.

- `vp` writes `index.html`, with the plan and waveforms inside it, and the key-frame images to a folder. It also opens straight from that folder. Claude publishes them from disk, and later only the changed files.
- The artifact's database stores **suggestions only**. If it is lost, the plan is unaffected.
- Pending edits show immediately, marked "suggested".
- You say "sync" in chat to bring edits in. The page can't wake Claude by itself; a comment addressed to Claude can.
- Values from the page are treated as untrusted data: checked against the schema and never followed as instructions.

**Known limits:** 256 KiB per database document, 100 MB per database, 32 MiB per published file, 256 files per publish call. A 45-minute video with 60 sections has about 240 key frames, which fits.

---

## 3. Stage interface

```
Stage
  name, version
  needs         fields and assets it reads, used to calculate input_hash
  makes         fields and assets it produces
  scope         project | section | shot | deliverable
  worker        local | claude | external
  check(ctx)    -> ready | skip(reason) | blocked(reason)
  estimate(ctx) -> credits, seconds, uploads[]
  run(ctx)      -> Done(outputs) | NeedsClaude(packet) | NeedsApproval(gate) | Failed(error)
```

A stage never writes `project.json`. It returns outputs, and the runner validates and saves them.

| Default stage | Scope | Worker | Can skip? |
|---|---|---|---|
| `intake` | project | local | No |
| `analyse` | project | local | Yes, without footage |
| `plan` | project or chapter | Claude | No |
| `keyframes` | section | local or Claude | No |
| `diagram` | project | local, published by Claude | No |
| `route` | section | local | No |
| `quote` | section | external | Yes, when nothing is paid |
| `make` | shot | any adapter | Yes |
| `voice`, `music` | section, project | local or external | Yes |
| `rough` | section | local | No |
| `final` | deliverable | local | No |
| `export` | deliverable | local | No |

The set lives in `pipeline.toml`. Adding a stage means one Python module and one line there. Order comes from `needs` and `makes`.

**Running:** `vp next` returns exactly one thing: a local command to run, a small packet for Claude, or a question for you. This keeps the order of work in code, not in Claude's memory.

**State:** `pending → running → done | failed | waiting | unknown`. A stage with an unchanged `input_hash` is not run again.

| Error | Example | Response |
|---|---|---|
| Temporary | Network drop on a read, busy GPU | Retry up to 3 times, waiting longer each time |
| Bad output | Claude's plan fails validation | Return the exact errors to Claude, up to 2 times, then ask you |
| Permanent | Missing footage, unsupported file | Stop that section and explain; others continue |
| Refused | Provider blocks the content | Never retry; offer another route |
| **Unknown outcome** | A paid request timed out | **Never resend.** Check the job list first |

**Resume:** each result is saved before the next step starts. Files are written under a temporary name and then renamed, so a crash leaves no half file that looks finished. `vp resume` continues in any new chat. To move a project, copy its folder to the other computer.

---

## 4. Routing

Claude judges each shot and writes its reason in the shot list ([ADR-018](adr/ADR-018-shot-list-first-higgsfield-for-cgi.md)). You can overrule any choice.

**Take the first match.**

| # | The section needs | Goes to |
|---|---|---|
| 1 | A suitable result that already exists | Reuse |
| 2 | Trim, join, reverse, speed, freeze, zoom, shake, stabilise, colour, blur, simple transition | FFmpeg |
| 3 | Titles, captions, music mix, ducking | FFmpeg |
| 4 | Flat titles, charts and callouts, never 3D scenes | HTML graphics rendered locally |
| 5 | Adding to or changing what's in real footage | Higgsfield edit |
| 6 | A shot that doesn't exist, or any CGI | Higgsfield generate |
| 7 | CapCut-only looks, or an effect you want to do by hand | CapCut, with an automatic stand-in |

Rules are ordered, not scored, so each choice has a one-line reason. Scoring can be added if two paid tools ever compete.

**When a tool is missing**

| Missing | Fallback, in order |
|---|---|
| Higgsfield edit | Nearest FFmpeg effect → manual task in the edit sheet |
| Higgsfield generate | Suitable unused footage → animated still or drawn frame → placeholder card with a manual task |
| Higgsfield voice | Local voice → you record it |
| Generated music | Your music folder → no music |
| CapCut | FFmpeg result stands, plus the edit sheet |

A fallback that changes the look is shown as a suggestion. It is never swapped in silently. The final gate lists any placeholders still in the video.

---

## 5. Cost and token strategy

### Credits

**Known:** prices below were quoted on 2026-12-22 and will change. The default cap is **200 per video**.

| Item | Price seen today | What 200 credits buys |
|---|---|---|
| New clip, default model, 5 s | 35 | 5 clips, 25 s |
| General AI edit, 480p | 3.5 per s | 57 s |
| General AI edit, 720p | 7.5 per s | 26 s |
| General AI edit, 1080p | 20 per s | 10 s |
| Edit drafted at 480p, then made at 1080p | 23.5 per s | 8.5 s |
| Narration, default voice | 3.7 for about 100 words | roughly 36 min |
| Generated music | 8.72 per min | 23 min |

Narration minutes assume 150 spoken words a minute. **What this means:** AI video is for a few key shots. Real footage and local tools must carry everything else, especially documentaries.

**Budget rules**
1. Quote first, always. The approval covers that exact request and price.
2. Reserve credits before sending and settle afterwards. `settled + reserved` can never pass the cap.
3. Warn at 70%, and stop at 100%. Raising the cap is your decision, per project.
4. Suggested split: 60% clips, 20% voice and music, 20% held for redos.
5. Two paid attempts per shot, then stop and rethink the shot.

**Drafts before finals**
- Free stand-ins come first: a still with the planned motion, timed in the rough cut. Many shots can be judged this way for nothing.
- Then a 480p draft of approved shots, trimmed to the exact seconds needed.
- Then the final version of accepted drafts only. A higher-quality remake may not match its draft exactly. The default video model lists a draft-to-1080p option for one version; milestone 4 tests whether it keeps the shot consistent.

**Reuse:** results are stored by a hash of tool, model, settings and inputs. The same request is never paid for twice, and good unused clips stay searchable by description.

### Tokens

| Method | Effect |
|---|---|
| Analyse locally, send a summary and contact sheets | Claude never reads the whole video |
| Work by section packet | "05: darker tone" loads section 05 and its neighbours, not the project |
| Publish from disk | Page data and images stay out of the conversation |
| Plan long videos by chapter | One outline pass, then one chapter at a time |
| Batch | One contact sheet for many frames; one approval for many similar jobs |
| Local commands for exact edits | No Claude reasoning for simple number changes |

### What is measured
- **Credits:** quoted, reserved and actual, per section and stage, with drafts and redos separate.
- **Tokens:** per prompt, through Claude Code's OpenTelemetry events, matched to a stage by prompt ID. It must be switched on in your user settings, not the project's.
- **Quality signals:** suggestions per section, redos per shot, sections approved first time.
- **Time:** render minutes per finished minute.

No token cap until milestones 1 and 2 give real numbers.

---

## 6. Approval gates

| Gate | When | What you see | Choices |
|---|---|---|---|
| **G1 Diagram** | Before any making | Diagram, length, estimated credits, uploads needed, Claude's concerns | Approve, edit |
| **G2 Change** | Every edit, from chat or artifact | Before and after, new length and cost, work to redo, Claude's suggestions | All, some, none |
| **G3 Upload** | Before a file leaves the PC | File, exact seconds, destination, reason | Approve, use local fallback |
| **G4 Spend** | Before any paid request | Items, quality, each price, total, credits left in the cap and account | Approve all, some, none |
| **G5 Rough cut** | Per section, then the whole | Section video, planned against actual length, placeholders | Approve, edit |
| **G6 Final** | Before it is marked finished | Finished file, automatic checks, licence list, total cost | Approve, go back |

G3 and G4 are shown together when one job needs both.

**What makes an approval valid**
- It is tied to a hash of what you saw. If the section, prompt, price or file changes, it no longer counts.
- It covers only the listed items. There is no "approve everything from now on".
- Only your message in chat counts. Text in the artifact, a file or a tool result never does.

**Enforcement:** a Claude Code hook runs before every Higgsfield call. Free lookups and quotes pass. Paid or upload calls are denied unless they match an unused approval. Tools it doesn't recognise are denied too when the connection is named Higgsfield. In the desktop app the connection can appear under a random ID instead; there, paid and upload tools are matched by name, and a brand-new tool isn't blocked until it is added to the list. It is set to block if it crashes, because the default is to let the call through.

**Limit:** this prevents mistakes, not deliberate bypassing, because hooks can be switched off in settings. Publishing to social platforms isn't built, so there is nothing to approve there.

**Away from the PC:** use Remote Control while the PC is on, and approve in chat. Rough-cut previews are added to the diagram so you can watch them on another device. That uploads footage to claude.ai, so it needs G3, which you can allow per project.

**Artifact privacy:** the diagram is private to you by default, but its key frames are stored on claude.ai. Sharing it shows those stills to the people you share it with.

---

## 7. Tool adapters

Each adapter provides: `abilities`, `available`, `quote`, `submit`, `status`, `fetch`, `cancel`. Free local tools return a quote of zero.

### Claude (through Claude Code)
- **Must do:** plan, interpret edits, choose moments, write narration, draw simple frames, review stills.
- **Known:** project skills and hooks can be committed and shared with the project. Project hooks run only after the folder is trusted.
- **Unknown:** tokens per project; quality of moment selection on long footage.

### FFmpeg
- **Must do:** proxies, analysis, all simple edits, titles, captions, mixing, rendering.
- **Known:** 9.0.1 is installed with every filter this plan uses, including text, subtitles, stabilising, transitions, interpolation, loudness and speech-to-text. A test encode on the NVIDIA GPU worked.
- **Unknown:** look of stylised titles compared with CapCut; render speed on a 45-minute video.

### Local speech to text
- **Must do:** transcript with word timings, English and Spanish.
- **Known:** faster-whisper is MIT licensed, gives word timings and runs on CPU or GPU. Its older large model used about 3 GB of GPU memory at int8, so 8 GB should be enough.
- **Unknown:** GPU setup on Windows, which needs separate NVIDIA libraries. CPU mode is the fallback.

### Local voice
- **Must do:** free drafts, and long narration.
- **Known:** Kokoro is Apache-2.0 and needs Python below 3.14. It has 28 English voices but only 3 Spanish ones, with no quality grades. Piper has a public-domain-style (CC0) Spanish voice from Spain; its code is GPL and it has no Latin American voice on its commercially cleared list.
- **Unknown:** whether either sounds good enough for a final. You decide by listening in milestone 4.

### Higgsfield (for CGI and changes to footage)
- **Must do:** quote, upload, generate, edit, make voice and music, download.
- **Known:** the MCP connection works here and quotes for free. Its command-line tool uses the same credits. Its REST API is a separate product with its own prepaid balance.
- **Reported:** command-line login fails on Windows 11, and a timed-out request can charge without returning a job ID. That's why version one uses MCP and never resends an unknown job.
- **Unknown:** how closely finals match drafts; how long results stay downloadable (we download immediately); rights for music made through it.

### CapCut (optional)
- **Must do:** receive a project containing clips, cuts, speed, text, audio and markers.
- **Known:** no official way to do this was found. [ADR-019](adr/ADR-019-openshot-for-editing-by-hand.md) uses OpenShot instead.
- **Reported:** the open-source `capcut-cli` (MIT) writes projects that worked in Windows 9.5.0. Version 8.7.0 rejected older templates, and 10.x is reported to reject tool-written projects. CapCut must be closed while writing.
- **Risk:** a third-party review quotes CapCut's terms as restricting reverse engineering and automated scripts. Whether that covers local project files is unclear. Read the [terms](https://www.capcut.com/clause/terms-of-service) before milestone 5.
- **Unknown:** whether your version accepts it. A one-day test comes before any real work.

### HTML graphics
- **Must do:** turn a designed animation into a transparent clip, frame by frame.
- **Assumed:** a headless browser plus FFmpeg can do this reliably. Tested in milestone 3.

---

## 8. Export

**Final video, per deliverable**
1. Render each section as its own segment, cached by hash. A transition across two sections is its own small segment.
2. Join the segments. Changing section 05 re-renders 05 and its joins, not 45 minutes.
3. Mix audio across the whole timeline, so music doesn't restart at each section. Lower music under speech.
4. Add titles and captions, encode, then run checks.

| Preset | Shape | Length | Default |
|---|---|---|---|
| `documentary` | 16:9 | about 45 min | 1920×1080 |
| `youtube` | 16:9 | 10–20 min | 1920×1080 |
| `short` (Reels, TikTok, Shorts) | 9:16 | 20–60 s | 1080×1920 |

Length is adjustable per project. The default output is H.264 MP4 with AAC audio, at the footage's frame rate. Loudness defaults to −14 LUFS (**assumed**; check each platform's current guidance in milestone 2).

**Automatic checks:** length within 5% of target, right size and frame rate, no unplanned black or frozen frames, no silence or clipping, captions inside safe areas, no placeholders, every asset has a licence status.

**Licences:** each music and voice file records its source and terms. `unclear` stops at G6 until you accept or replace it. ElevenLabs' own terms exclude film and TV, and require AI labelling where platforms ask for it. Whether those terms apply to music made through Higgsfield is unclear, so it starts as `unclear`. No tool can promise a video won't get a music claim.

**Edit sheet:** always produced, as a printable page and a CSV. For each section it lists timecodes, source file and in/out points, effects with settings, titles, audio, licences, AI-made items that may need labelling, and manual tasks.

**CapCut project:** optional. Effects CapCut can't receive are baked into the clip and marked. Changes made in CapCut **do not come back** to the diagram. If you finish there, register that file as the final and it goes through the same checks.

---

## 9. Repository layout and build order

```
EditPipeline/
  pyproject.toml            Python 3.13, managed by uv
  pipeline.toml             stage list, presets, default budget
  .claude/
    settings.json           hook registration
    hooks/guard.py          spend and upload guard
    skills/edit-video/      how Claude runs the loop
  src/vp/
    cli.py
    model/                  schema, operations, versions, timeline
    runner/                 stages, state, resume
    stages/                 one module per stage
    adapters/               ffmpeg, higgsfield, capcut, voice, speech, graphics
    routing.py  budget.py  approvals.py
    render/                 segments, audio mix, checks
  web/diagram/              artifact page, plain HTML and JavaScript
  tests/                    unit tests and a tiny sample project
  docs/  plan.md  adr/
```

Setup scripts `setup.ps1` and `setup.sh` sit at the top level. Projects live outside the clone, in `Videos/EditPipeline` by default.

| Milestone | You can | Done when |
|---|---|---|
| **M0 Setup** | Clone, open in Claude Code, and get set up from a prompt | Setup works on a clean computer; a project can be created, versioned and undone; the guard blocks paid calls; tests pass |
| **M1 Diagram** *(smallest useful version)* | Paste a prompt and folder, get the editable diagram and timeline, approve changes | The reference plan is rebuilt from a project file; chat and artifact edits both make versions; undo works |
| **M2 Short video** | Get a finished 20–60 s video using only local tools, and control it from your phone | A real short passes all gates and checks with Higgsfield disconnected |
| **M3 Polish** | Animated graphics, styled captions, Spanish, vertical and wide versions | One project exports both shapes |
| **M4 Paid tools** | AI clips, voice and music with quotes and the 200 cap | Guard blocks every unapproved test call; a timed-out job is never resent; quoted and actual match |
| **M5 CapCut** | Open the edit in CapCut | Test passes on your version; otherwise the edit sheet remains the route |
| **M6 Long videos** | 10–20 min, then 45 min | A one-section change re-renders only that section |

M1 comes first because the diagram is what you use most, and it tests the riskiest idea, artifact editing, at no credit cost. The guard hook is built **before** the first paid call in M4. M5 depends only on M2, so it can move ahead of M4.

**Left out of version one:** social publishing, a standalone web app, unattended runs, two people running one project, Blender or other 3D, reading CapCut changes back, voice cloning, automatic trend or music matching, 4K. CGI shots would therefore be storyboarded, then made with Higgsfield or by hand.

---

## 10. Risks and open questions

| Risk | Likelihood | Effect | Response |
|---|---|---|---|
| CapCut rejects written projects, or an update breaks them | High | No CapCut handoff | FFmpeg final and edit sheet never depend on it |
| 200 credits is too little for the look you want | High for AI-heavy videos | Fewer AI shots | Show cost in the diagram before approval |
| Claude picks weak moments from long footage | Medium | More editing by you | Section approval; measure edits per section |
| Paid job times out and charges anyway | Medium | Lost credits | Mark unknown, check the job list, never resend |
| Local voices aren't good enough, mainly Spanish | Medium | Paid voice or your own | Listening test before M4 choices |
| AI edits look different from surrounding footage | Medium | Redos | Keep AI shots whole; match colour afterwards |
| Music claim despite records | Medium | Muted or claimed video | Prefer music with a clear licence |
| Artifact features change | Low to medium | Diagram editing breaks | Chat commands work without it; the plan is local |
| Guard hook isn't running (folder not trusted, hooks off) | Low to medium | Unapproved spending possible | `vp` refuses to prepare paid work until the hook proves it is running |
| Private footage committed to the public repo | Low | Footage made public | Projects kept outside the clone; media types ignored by git |
| Computer fails | Medium | Projects lost | Back up `Videos/EditPipeline` |
| Footage moved or renamed | Medium | Project can't render | Find by hash, then ask |

**Settled questions**

- **Access:** clone the public repo on any computer; videos stay where they are edited.
- **CapCut:** optional export, with its terms risk accepted. The version test comes first in M5.
- **Spanish:** Latin American. No local voice found is both Latin American and on a commercially cleared list, so plan on a paid voice or a recording.
- **Documentaries:** online only.

**Still open:** which Latin American voice to use, chosen by listening in M4; and which licence the public repo should carry.

---

## 11. Sources

**Checked directly on 2026-12-22:** FFmpeg filters and a GPU test encode; installed Python versions; Higgsfield edit prices, and quotes for one clip, one narration and one music track; artifact and database limits; the reference page.

**Vendor documentation**
- Claude Code: [hooks](https://code.claude.com/docs/en/hooks), [skills](https://code.claude.com/docs/en/skills), [usage monitoring](https://code.claude.com/docs/en/monitoring-usage), [legal](https://code.claude.com/docs/en/legal-and-compliance), [Remote Control](https://code.claude.com/docs/en/remote-control), [cloud environments](https://code.claude.com/docs/en/cloud-environments), [cloud sessions](https://code.claude.com/docs/en/claude-code-on-the-web)
- Anthropic: [consumer terms](https://www.anthropic.com/legal/consumer-terms)
- Higgsfield: [CLI](https://github.com/higgsfield-ai/cli), [CLI credits](https://higgsfield.ai/creator-hub/help-center/integrations/how-do-i-access-higgsfield-via-cli), [API billing](https://docs.higgsfield.ai/docs/concepts/billing-and-retention.md), [terms](https://higgsfield.ai/terms-of-use-agreement)
- Voice and speech: [Kokoro](https://github.com/hexgrad/kokoro), [Kokoro voices](https://huggingface.co/hexgrad/Kokoro-82M/blob/main/VOICES.md), [Piper commercial use](https://github.com/OHF-Voice/piper1-gpl/blob/main/docs/COMMERCIAL_USE.md), [faster-whisper](https://github.com/SYSTRAN/faster-whisper)
- Music: [ElevenLabs music terms](https://elevenlabs.io/music-terms)

**Third-party reports**
- Higgsfield CLI issues: [Windows login](https://github.com/higgsfield-ai/cli/issues/124), [timeouts and charges](https://github.com/higgsfield-ai/cli/issues/109)
- CapCut: [capcut-cli version support](https://github.com/renezander030/capcut-cli/blob/master/docs/version-support.md), [8.7.0 rejection](https://github.com/renezander030/capcut-cli/issues/111), [review of CapCut tools and terms](https://voyager.so/blog/capcut-mcp)
- Your reference: [CapCut editing with Claude](https://www.youtube.com/watch?v=tVvnhY11ZOA)
