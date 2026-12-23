# ADR-010: People and accounts

**Status:** Accepted (2026-12-22)

## Context
You want people with access to this Claude account to use the pipeline. Anthropic's consumer terms don't allow sharing a login or making an account available to someone else. Higgsfield's terms also bar sharing logins. Footage and rendering are on one PC.

## Decision
- Each person uses **their own** Claude account, and their own Higgsfield access if they need it.
- The repository holds no logins, so anyone can install it and sign in as themselves.
- One operator runs a project. Others can be given access to its diagram.

## Alternatives considered
- **One shared login.** What was asked for, but against both services' terms and a risk to the account.
- **A Claude Team plan.** The best fit if several people will edit diagrams, because members can save suggestions without being Editors. It costs more, so it is your decision.
- **A hosted web app with its own logins.** Proper multi-user access, but needs hosting, footage uploads and API billing.

## Consequences
- This changes your original answer, so it needs your explicit acceptance.
- With separate personal accounts, outside visitors can edit the diagram only as Editors, who can also republish the page.
- Suggestions record who made them where the artifact provides it.
