"""Small typed changes to a plan. Chat commands and diagram edits both use these.

  {"op": "set",    "id": "s1", "field": "goal", "old": "...", "new": "..."}
  {"op": "set",    "id": "s1h1", "field": "source.start", "old": 0, "new": 1.5}
  {"op": "insert", "id": "s1", "field": "shots", "index": 1, "value": {...}}
  {"op": "remove", "id": "s1h2"}
  {"op": "move",   "id": "s2", "index": 0}

The id "project" means the plan itself.
"""

from __future__ import annotations

from typing import Any

from .schema import Project

FIXED = {"id", "schema_version"}


class OutdatedError(Exception):
    """The plan no longer holds the value this change expected."""


def _walk(node: Any):
    """Yield (item, the list holding it) for everything with an id."""
    if isinstance(node, dict):
        for value in node.values():
            yield from _walk(value)
    elif isinstance(node, list):
        for item in node:
            if isinstance(item, dict) and "id" in item:
                yield item, node
            yield from _walk(item)


def _find(data: dict, target: str) -> tuple[dict, list | None]:
    if target == "project":
        return data, None
    for item, holder in _walk(data):
        if item["id"] == target:
            return item, holder
    raise OutdatedError(f"'{target}' is no longer in the plan")


def _same(a: Any, b: Any) -> bool:
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b) < 1e-6
    return a == b


def apply(project: Project, operations: list[dict]) -> Project:
    data = project.model_dump(mode="json")
    if not isinstance(operations, list) or not operations:
        raise ValueError("there are no changes to apply")
    for change in operations:
        kind = change.get("op")
        item, holder = _find(data, str(change.get("id")))
        if kind == "set":
            *path, last = str(change["field"]).split(".")
            for step in path:
                if not isinstance(item.get(step), dict):
                    raise OutdatedError(f"'{change['id']}' has no '{change['field']}'")
                item = item[step]
            if last in FIXED or last not in item:
                raise ValueError(f"'{change['field']}' can't be changed")
            if "old" in change and not _same(item[last], change["old"]):
                raise OutdatedError(f"'{change['field']}' of '{change['id']}' has changed since this was suggested")
            item[last] = change["new"]
        elif kind == "insert":
            target = item.get(change["field"])
            if not isinstance(target, list):
                raise ValueError(f"'{change['field']}' isn't a list")
            target.insert(int(change.get("index", len(target))), change["value"])
        elif kind in ("remove", "move"):
            if holder is None:
                raise ValueError("the plan itself can't be moved or removed")
            holder.remove(item)
            if kind == "move":
                holder.insert(int(change["index"]), item)
        else:
            raise ValueError(f"unknown change '{kind}'")
    return Project.model_validate(data)
