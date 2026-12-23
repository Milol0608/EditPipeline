# ADR-002: Orchestration model

**Status:** Accepted (2026-12-22)

## Context
The work mixes exact steps (cutting, budgets) with judgement (planning, tone). It runs in Claude Code on your plan, may span many chats, and should use few tokens.

## Decision
A Python tool, `vp`, owns the order of work. `vp next` returns one step at a time: a local command, a small packet for Claude, or a question for you. A Claude Code project skill teaches Claude to follow that loop. All progress is saved, so any new chat can resume.

## Alternatives considered
- **Claude decides every step from a long prompt.** Fastest to start and closest to today, but it can skip steps, forgets between chats and spends tokens on bookkeeping.
- **Python calls Claude through the API or Agent SDK.** Good for unattended runs, but adds separate billing or plan-usage questions, and loses the chat you want.
- **A workflow engine such as Temporal or Prefect.** Built for many machines and users; too much for one PC.

## Consequences
- Budget and approval rules are testable code, not instructions Claude might miss.
- Someone must be in the chat; there are no overnight runs in version one.
- An API-driven mode can be added later, because Claude's packets are already well defined.
