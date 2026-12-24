# Architecture Decision Records

Accepted by the project owner on 2026-12-22, except where marked. A changed decision gets a new ADR that supersedes the old one.

| ADR | Decision | Status |
|---|---|---|
| [001](ADR-001-diagram-format-and-storage.md) | The plan is a local JSON file; the artifact is a view of it | Accepted |
| [002](ADR-002-orchestration.md) | A Python tool controls the order of work; Claude does judgement tasks | Accepted |
| [003](ADR-003-diagram-edits.md) | Every edit is a suggestion that you approve into a new version | Accepted |
| [004](ADR-004-editor-step.md) | FFmpeg makes the final; CapCut is an optional export | Accepted |
| [005](ADR-005-higgsfield-optional.md) | Higgsfield is an optional adapter, reached through MCP first | Superseded by 018 |
| [006](ADR-006-key-frame-sources.md) | Key frames come from footage, then drawings, then paid images | Accepted |
| [007](ADR-007-cost-control.md) | Exact approvals, a hard cap, and a guard that blocks by default | Accepted |
| [008](ADR-008-pluggable-stages.md) | Stages share one interface and are listed in a config file | Accepted |
| [009](ADR-009-language-and-stack.md) | Python 3.13 with uv, plain HTML and JavaScript for the page | Accepted |
| [010](ADR-010-people-and-accounts.md) | Everyone uses their own accounts; one operator per project | Accepted |
| [011](ADR-011-audio-and-licences.md) | Audio is chosen per section, and every track has a licence record | Accepted |
| [012](ADR-012-segment-rendering.md) | Render by section, mix audio across the whole video | Accepted |
| [013](ADR-013-use-from-any-device.md) | The PC does the work; you control it from any device | Superseded by 014, then 016 |
| [014](ADR-014-run-anywhere.md) | GitHub holds code and plans, cloud storage holds media, any computer does the work | Superseded by 016 |
| [015](ADR-015-shared-approval-and-spend-record.md) | Approvals and spending are recorded in the projects repo and locked to one computer at a time | Superseded by 016 |
| [016](ADR-016-one-public-repo-local-videos.md) | One public repo with everything in it; videos stay on each computer | Accepted |
| [017](ADR-017-as-built.md) | Simplifications made while building | Proposed |
| [018](ADR-018-shot-list-first-higgsfield-for-cgi.md) | The shot list comes first; Higgsfield makes the CGI, normal editing does the rest | Accepted |
| [019](ADR-019-openshot-for-editing-by-hand.md) | OpenShot is the editor for changes by hand; FFmpeg still makes the final | Accepted |
