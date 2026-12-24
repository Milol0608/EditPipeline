import json

import pytest

from vp import footage, openshot
from vp.schema import Project
from vp.store import Store, StoreError

KINDS = ["cut", "dissolve", "dissolve", "whip", "black", "white", "zoom"]


@pytest.fixture
def store(clips):
    store = Store("hand")
    store.create("Hand", "b", "short", "en", 5)
    footage.add_folder(store, clips)
    data = store.load().model_dump(mode="json")
    ids = {a["name"]: a["id"] for a in data["assets"]}
    shots = [{"id": f"h{n}", "source": {"asset_id": ids["wide.mp4"], "start": 0.5, "end": 1.5}, "speed": 2 if n == 1 else 1,
              "transition_in": {"kind": kind, "seconds": 0.2}} for n, kind in enumerate(KINDS)]
    shots[3]["camera_effect"] = {"move": "shake", "amount": 0.1}
    data["sections"] = [{
        "id": "s1", "title": "One", "goal": "g", "shots": shots,
        "titles": [{"id": "t1", "text": "Hello 'you'", "start": 0.2, "seconds": 1}],
        "key_frames": [{"id": f"k{n}", "slot": n, "caption": "x", "origin": "footage", "asset_id": ids["wide.mp4"], "at": 0.5} for n in (1, 2, 3, 4)]}]
    data["music"] = [{"id": "m1", "from_section": "s1", "to_section": "s1", "asset_id": ids["tune.wav"]}]
    store.save(Project.model_validate(data), "approved")
    return store


def test_plan_becomes_commands(store):
    build = openshot.Build(store, store.load(), store.path / "out" / "openshot" / "media")
    groups = build.all()
    clips = [g[0]["params"] for g in groups if g[0].get("as", "").startswith("c")]
    assert [round(c["position"], 3) for c in clips] == [0, 1, 1.5, 2.5, 3.5, 4.5, 5.5]
    assert clips[0]["end"] - clips[0]["start"] == pytest.approx(1.2)            # plays on under the dissolve
    assert clips[0]["layer"] != clips[1]["layer"] != clips[2]["layer"]
    assert any(c["method"] == "clip.speed" and c["params"]["factor"] == 2 for g in groups for c in g)
    assert [g for g in groups if g[0]["method"] == "text.add"][0][0]["params"]["text"] == "Hello 'you'"
    assert "4" in build.notes[0] and "fixed" in build.notes[0]                  # the shaking shot arrives finished
    music = [g[0]["params"] for g in groups if g[0].get("as", "").startswith("m")]
    assert sum(m["end"] - m["start"] for m in music) == pytest.approx(6.5, abs=0.05) and len(music) == 5    # repeats to the end
    assert all(f.is_file() for f in build.files)


def test_a_clip_and_its_settings_stay_in_one_batch():
    groups = [[{"n": n}] * 7 for n in range(100)]
    found = openshot.batches(groups)
    assert all(len(b) <= openshot.MOST for b in found) and sum(map(len, found)) == 700
    assert all(sum(c["n"] == n for c in b) in (0, 7) for b in found for n in range(100))


def test_an_edited_project_is_never_replaced(tmp_path):
    (tmp_path / "a.osp").write_text("mine")
    (tmp_path / "a-2.osp").write_text("mine too")
    assert openshot._free(tmp_path, "a", ".osp").name == "a-3.osp"


def test_missing_openshot_is_explained(store, monkeypatch):
    monkeypatch.setattr(openshot, "find", lambda: None)
    with pytest.raises(StoreError, match="openshot.org"):
        openshot.make(store, store.load())


@pytest.mark.skipif(openshot.find() is None, reason="OpenShot isn't installed")
def test_real_openshot_project(store):
    project, video, notes = openshot.make(store, store.load())
    assert video is None and not any("timeline is" in n for n in notes)
    assert len(json.loads(project.read_text(encoding="utf-8"))["clips"]) >= 13
