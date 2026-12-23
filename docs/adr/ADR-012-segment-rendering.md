# ADR-012: Rendering in segments

**Status:** Accepted (2026-12-22)

## Context
Videos run from 20 seconds to about 45 minutes. The rough cut is approved by section, and one edit shouldn't mean rendering everything again.

## Decision
- Each section renders to its own cached segment, identified by a hash of its inputs.
- A transition across two sections is a separate small segment.
- Audio is mixed once for the whole timeline, then joined to the picture.
- Rough cuts use small proxies. Finals always start from the originals.

## Alternatives considered
- **One FFmpeg command for the whole video.** Fewest joins, but any change repeats everything, and commands become unmanageable.
- **Render audio inside each section.** Simpler, but music would break at section edges.
- **Lossless intermediate files.** Best quality, but very large for 45 minutes. Used only where a clip is processed several times.

## Consequences
- Small changes are quick, and an interrupted render can resume.
- All segments must share exact encoding settings, which the final check verifies.
- The cache uses disk space; `vp` reports its size and can clear it.
