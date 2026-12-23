"""Paid requests and uploads: prepare, approve, send once, record. See ADR-007.

`ledger.jsonl` is the record. The guard hook (.claude/hooks/guard.py) reads it before every
Higgsfield call and adds a "sent" line, which uses up the approval.
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from uuid import uuid4

from .schema import Project
from .store import Store, StoreError

UPLOADS = {"media_upload", "media_import_url"}


def digest(tool: str, arguments: dict) -> str:
    """Must match the guard's version exactly. `context` is only a note to the provider."""
    kept = {k: v for k, v in arguments.items() if k != "context"}
    return hashlib.sha256(json.dumps([tool, kept], sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def entries(store: Store) -> list[dict]:
    file = store.path / "ledger.jsonl"
    return [json.loads(x) for x in file.read_text(encoding="utf-8").splitlines() if x] if file.exists() else []


def _add(store: Store, event: str, request: str, **extra) -> None:
    line = {"at": datetime.now(UTC).isoformat(timespec="seconds"), "event": event, "request": request, **extra}
    with (store.path / "ledger.jsonl").open("a", encoding="utf-8", newline="\n") as file:
        file.write(json.dumps(line) + "\n")


def requests(store: Store) -> dict[str, dict]:
    """The latest state of every request: prepared, approved, sent, done, failed or cancelled."""
    found: dict[str, dict] = {}
    for line in entries(store):
        if line["event"] == "prepared":
            found[line["request"]] = {**line, "status": "prepared", "actual": None}
        elif line["request"] in found:
            found[line["request"]]["status"] = line["event"]
            if "credits" in line:
                found[line["request"]]["actual"] = line["credits"]
    return found


def spent(store: Store) -> tuple[float, float]:
    """(settled, still reserved). An unknown outcome stays reserved, because it may have been charged."""
    settled = reserved = 0.0
    for item in requests(store).values():
        if item["status"] in ("done", "failed"):
            settled += item["actual"] or 0
        elif item["status"] in ("approved", "sent"):
            reserved += item["credits"]
    return settled, reserved


def prepare(store: Store, project: Project, tool: str, arguments: dict, credits: float, what: str,
            shot: str | None) -> str:
    if not 0 <= credits < 1e6:
        raise StoreError("The quote must be a number of credits, zero or more.")
    if credits == 0 and tool not in UPLOADS:
        raise StoreError("Get a quote first. Only uploads can be prepared at zero credits.")
    if shot and shot not in {s.id for section in project.sections for s in section.shots}:
        raise StoreError(f"There is no shot '{shot}' in the plan.")
    mark = digest(tool, arguments)
    for request, item in requests(store).items():
        if item["digest"] == mark and item["status"] == "sent":
            raise StoreError(f"The same request, {request}, was already sent and its result isn't known. "
                             "Check the provider's job list before doing anything else.")
        if item["digest"] == mark and item["status"] in ("prepared", "approved"):
            return request
    if shot:
        tries = sum(1 for i in requests(store).values() if i["shot"] == shot and i["status"] in ("sent", "done")
                    and i["tool"] not in UPLOADS)
        if tries >= 2:
            raise StoreError(f"Shot '{shot}' has already had two paid attempts. Rethink the shot with the user first.")
    request = uuid4().hex[:8]
    _add(store, "prepared", request, tool=tool, arguments=arguments, digest=mark, credits=credits, what=what, shot=shot)
    return request


def _get(store: Store, request: str, *allowed: str) -> dict:
    item = requests(store).get(request)
    if not item:
        raise StoreError(f"There is no request '{request}'.")
    if item["status"] not in allowed:
        raise StoreError(f"Request {request} is '{item['status']}', so this can't be done.")
    return item


def approve(store: Store, project: Project, request_ids: list[str]) -> None:
    items = [_get(store, r, "prepared") for r in dict.fromkeys(request_ids)]
    settled, reserved = spent(store)
    total = settled + reserved + sum(i["credits"] for i in items)
    if total > project.credits_cap:
        raise StoreError(f"That would bring this video to {total:g} credits, over its cap of {project.credits_cap:g}. "
                         "Nothing was approved.")
    for item in items:
        _add(store, "approved", item["request"])


def finish(store: Store, request: str, credits: float) -> dict:
    item = _get(store, request, "sent")
    if credits < 0:
        raise StoreError("Credits can't be negative.")
    _add(store, "done", request, credits=credits)
    return item


def fail(store: Store, request: str, credits: float) -> None:
    """Only once the provider has confirmed the job failed or was never created."""
    _get(store, request, "sent")
    _add(store, "failed", request, credits=credits)


def cancel(store: Store, request: str) -> None:
    _get(store, request, "prepared", "approved")
    _add(store, "cancelled", request)
