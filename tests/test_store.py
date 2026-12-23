import json

import pytest
from pydantic import ValidationError

from vp.cli import main
from vp.schema import Project
from vp.store import Store, StoreError


@pytest.fixture(autouse=True)
def projects(tmp_path, monkeypatch):
    monkeypatch.setenv("EDITPIPELINE_HOME", str(tmp_path / "projects"))


def plan(title="Opening", end=4.0, **extra):
    frames = [{"id": f"k{n}", "slot": n, "caption": f"Frame {n}", "origin": "footage"} for n in (1, 2, 3, 4)]
    return {
        "title": "Beach", "brief": "Café, sunny", "target_seconds": 30,
        "assets": [{"id": "a1", "kind": "video", "name": "beach.mp4"}],
        "sections": [{"id": "s1", "title": title, "goal": "Hook", "key_frames": frames,
                      "shots": [{"id": "h1", "source": {"asset_id": "a1", "start": 0, "end": end}, "speed": 2}]}],
        **extra,
    }


@pytest.fixture
def store():
    store = Store("beach")
    store.create("Beach", "Café, sunny", "short", "en", 30)
    return store


def suggest(store, tmp_path, data):
    file = tmp_path / "plan.json"
    file.write_text(json.dumps(data), encoding="utf-8")
    return store.propose(file)


def test_plan_survives_saving():
    project = Project.model_validate(plan())
    assert Project.model_validate_json(project.model_dump_json()) == project
    assert project.seconds == 2


def test_nothing_changes_until_approved(store, tmp_path):
    suggest(store, tmp_path, plan())
    assert store.load().sections == [] and store.version() == 1
    store.approve()
    assert store.load().sections[0].title == "Opening" and store.version() == 2


def test_reject_keeps_the_plan(store, tmp_path):
    suggest(store, tmp_path, plan())
    store.reject()
    assert store.version() == 1
    with pytest.raises(StoreError):
        store.approve()


def test_repeated_undo_keeps_going_back(store, tmp_path):
    for title in ("One", "Two"):
        suggest(store, tmp_path, plan(title))
        store.approve()
    assert store.undo().sections[0].title == "One"
    assert store.undo().sections == []
    with pytest.raises(StoreError):
        store.undo()
    assert store.version() == 5


def test_edit_after_undo_can_be_undone(store, tmp_path):
    for title in ("One", "Two"):
        suggest(store, tmp_path, plan(title))
        store.approve()
    store.undo()
    suggest(store, tmp_path, plan("Three"))
    store.approve()
    assert store.undo().sections[0].title == "One"


def test_outdated_suggestion_is_refused(store, tmp_path):
    suggest(store, tmp_path, plan("One"))
    store.approve()
    suggest(store, tmp_path, plan("Two"))
    store.undo()
    with pytest.raises(StoreError, match="changed"):
        store.approve()


@pytest.mark.parametrize("change", [
    {"assets": []}, {"schema_version": 2}, {"surprise": 1},
    {"assets": [{"id": "s1", "kind": "video", "name": "x"}, {"id": "a1", "kind": "video", "name": "y"}]},
])
def test_bad_plans_are_refused(change):
    with pytest.raises(ValidationError):
        Project.model_validate(plan(**change))


def test_names_cannot_leave_the_projects_folder():
    for name in ("../x", "a/b", "", "C:x"):
        with pytest.raises(StoreError):
            Store(name)


def test_command_line_reports_problems_plainly(store, tmp_path, capsys):
    file = tmp_path / "bad.json"
    file.write_text(json.dumps(plan(end=0)), encoding="utf-8")
    assert main(["propose", "beach", str(file)]) == 2
    assert "must end after it starts" in capsys.readouterr().err
    assert main(["show", "missing"]) == 2
