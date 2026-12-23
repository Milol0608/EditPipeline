# ADR-008: Pluggable stages

**Status:** Accepted (2026-12-22)

## Context
The stages aren't decided and must be replaceable. A short and a documentary need different sets.

## Decision
- Every stage has the same interface: what it needs, what it makes, a readiness check, an estimate and a run step.
- `pipeline.toml` lists the active stages. Order is calculated from what each needs and makes.
- Stages return results; only the runner saves them.
- A stage is skipped when its inputs haven't changed.

## Alternatives considered
- **A fixed sequence in code.** Less to build, but every change touches the core.
- **Separately installed plugins.** Useful for outside developers, which this project doesn't have.
- **Stages defined only as prompts.** Flexible, but can't be tested or resumed reliably.

## Consequences
- A stage can be swapped or tested alone.
- Stages must state their inputs honestly, or old results could be reused. Tests check this.
