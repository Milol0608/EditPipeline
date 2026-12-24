import json

import pytest

from vp import checks, export, ff, footage, ops, stages
from vp.cli import main
from vp.render import FINAL, ROUGH, Renderer
from vp.schema import Project
from vp.store import Store, StoreError


def keys(section, asset):
    return [{"id": f"{section}k{n}", "slot": n, "caption": "x", "origin": "footage", "asset_id": asset, "at": 0.5} for n in (1, 2, 3, 4)]


@pytest.fixture
def store(clips):
    store = Store("trip")
    store.create("Trip", "b", "short", "en", 5)
    footage.add_folder(store, clips)
    data = store.load().model_dump(mode="json")
    ids = {a["name"]: a["id"] for a in data["assets"]}
    wide, tall, photo, tune = ids["wide.mp4"], ids["tall.mp4"], ids["photo.png"], ids["tune.wav"]
    data["captions"] = {"on": True, "style": "pop"}
    data["sections"] = [
        {"id": "s1", "title": "One </script><b>", "goal": "g", "key_frames": keys("s1", wide),
         "titles": [{"id": "t1", "text": "Hello: 'you' {x}\\n", "start": 0.1, "seconds": 5}],
         "shots": [{"id": "h1", "source": {"asset_id": wide, "start": 0, "end": 2}, "speed": 2, "camera_effect": {"move": "push_in"}},
                   {"id": "h2", "source": {"asset_id": tall, "start": 1, "end": 2}, "fit": "blur", "transition_in": {"kind": "dissolve", "seconds": 0.3}}]},
        {"id": "s2", "title": "Two", "goal": "g", "key_frames": keys("s2", tall),
         "audio": {"narration": "Some words here", "narration_asset_id": tune},
         "shots": [{"id": "h3", "source": {"asset_id": photo, "start": 0, "end": 1}, "camera_effect": {"move": "pan_left"}},
                   {"id": "h4", "source": {"asset_id": wide, "start": 2, "end": 3}, "reverse": True, "hold_end": 0.5,
                    "transition_in": {"kind": "whip", "seconds": 0.2}, "look": {"warmth": 0.5, "blur": 0.2}}]}]
    data["music"] = [{"id": "m1", "from_section": "s1", "to_section": "s2", "asset_id": tune}]
    store.save(Project.model_validate(data), "approved")
    return store


def test_video_is_exactly_as_long_as_planned(store):
    out = Renderer(store, store.load(), ROUGH).whole(store.path / "out" / "x.mp4")
    info = ff.probe(out)
    assert (info["frames"], info["width"], info["height"], info["has_audio"]) == (135, 540, 960, True)
    assert abs(info["seconds"] - 4.5) < 0.05


def test_only_the_changed_section_is_rendered_again(store):
    Renderer(store, store.load(), ROUGH).pictures()
    before = set((store.path / "cache").glob("*.mp4"))
    project = store.load()
    project.sections[1].shots[1].look.warmth = -0.5
    Renderer(store, project, ROUGH).pictures()
    assert len(set((store.path / "cache").glob("*.mp4")) - before) == 1


def test_from_rough_to_final(store, capsys):
    assert main(["final", "trip"]) == 2
    assert main(["rough", "trip"]) == 0
    assert main(["approve-section", "trip", "1", "2"]) == 0
    assert main(["final", "trip", "--shape", "vertical", "--shape", "wide"]) == 0, capsys.readouterr()
    assert ff.probe(store.path / "out" / "trip-wide.mp4")["width"] == 1920
    sheet = (store.path / "out" / "edit-sheet.html").read_text(encoding="utf-8")
    assert "wide.mp4" in sheet and "{x}" in sheet
    project = store.load()
    project.sections[0].shots[0].speed = 1.5
    store.save(project, "approved")
    assert main(["final", "trip"]) == 2, "a change must cancel that section's approval"
    assert "approved yet: 01\n" in capsys.readouterr().err, "the other section keeps its approval"


def test_unmade_shot_blocks_the_final_but_not_the_rough_cut(store, clips):
    project = store.load()
    data = project.model_dump(mode="json")
    data["sections"][0]["shots"][0] = {"id": "h1", "generate": {"prompt": "A drone shot, at 'dawn'", "seconds": 1}}
    project = Project.model_validate(data)
    assert Renderer(store, project, ROUGH).shot(0).exists()
    assert any("not made yet" in p for p in checks.plan_problems(project)[0])
    assert "Higgsfield" in stages.make(stages.Context(store, project)).what
    assert stages.make(stages.Context(store, project, higgsfield=False)) is None


def test_clip_longer_than_its_file_is_refused(store):
    with pytest.raises(ValueError, match="long"):
        ops.apply(store.load(), [{"op": "set", "id": "h1", "field": "source.end", "old": 2, "new": 9}])


def test_operations(store):
    project = store.load()
    changed = ops.apply(project, [{"op": "move", "id": "s2", "index": 0}, {"op": "remove", "id": "h2"},
                                  {"op": "set", "id": "project", "field": "title", "old": "Trip", "new": "New"}, {"op": "set", "id": "project", "field": "music", "new": []}])
    assert [s.id for s in changed.sections] == ["s2", "s1"] and len(changed.sections[1].shots) == 1
    assert project.title == "Trip"
    with pytest.raises(ops.OutdatedError):
        ops.apply(project, [{"op": "set", "id": "s1", "field": "goal", "old": "other", "new": "y"}])
    with pytest.raises(ValueError):
        ops.apply(project, [{"op": "set", "id": "s1", "field": "id", "new": "y"}])


def test_moved_footage_is_found_again(store, clips, tmp_path):
    import shutil
    places = json.loads((store.path / "footage.json").read_text())
    for entry in places.values():
        entry["path"] = "Z:/gone/" + entry["path"].rsplit("\\", 1)[-1].rsplit("/", 1)[-1]
    (store.path / "footage.json").write_text(json.dumps(places))
    with pytest.raises(StoreError, match="missing"):
        footage.locate(store, "v001")
    shutil.copytree(clips, tmp_path / "moved")
    added, _ = footage.add_folder(store, tmp_path / "moved")
    assert added == [] and footage.locate(store, "v001").exists()


def test_capcut_description(store):
    spec = export.capcut_spec(store, store.load())
    tracks = {t["name"]: t["items"] for t in spec["tracks"]}
    assert len(tracks["Video"]) == 4 and set(tracks) >= {"Video", "Music", "Narration", "Titles"}
    assert all(i["duration"] > 0 for items in tracks.values() for i in items)


def test_diagram_is_complete_and_holds_no_paths(store):
    assert main(["diagram", "trip"]) == 0
    folder = store.path / "out" / "diagram"
    text = (folder / "index.html").read_text(encoding="utf-8")
    data = json.loads(text.split('id="plan">')[1].split("</script>")[0])
    assert data["sections"][0]["title"] == "One </script><b>"
    assert all((folder / k["image"]).exists() for s in data["sections"] for k in s["key_frames"])
    assert ":\\\\" not in text and "footage.json" not in text


def test_diagram_can_show_a_change_before_it_is_approved(store):
    after = store.load()
    after.sections[0].title = "Not approved yet"
    store.suggest(after)
    page = store.path / "out" / "diagram" / "index.html"
    assert main(["diagram", "trip", "--waiting"]) == 0 and "Not approved yet" in page.read_text(encoding="utf-8")
    assert main(["diagram", "trip"]) == 0 and "Not approved yet" not in page.read_text(encoding="utf-8")
    store.reject()


def test_every_stage_loads(store):
    assert len(stages.load()) == 11
    assert stages.next_step(stages.Context(store, store.load())).what == "vp diagram trip"


def test_building_music_grows_and_holds_its_breath_before_the_drop(store):
    import wave

    import numpy as np

    from vp.score import compose
    data = store.load().model_dump(mode="json")
    for name in ("three", "four"):
        extra = json.loads(json.dumps(data["sections"][1])) | {"id": name, "key_frames": keys(name, data["sections"][1]["key_frames"][0]["asset_id"])}
        for shot in extra["shots"]:
            shot["id"] = name + shot["id"]
        data["sections"].append(extra)
    project = Project.model_validate(data)
    from vp.timeline import spans
    drop = spans(project)["three"][0] / project.fps
    with wave.open(str(compose(store, project, 120, build=True))) as file:
        sound = np.frombuffer(file.readframes(-1), "<i2").reshape(-1, 2) / 32768
    level = lambda a, b: np.sqrt((sound[int(a * 48000):int(b * 48000)] ** 2).mean())
    assert level(drop, drop + 0.4) > 2 * level(drop - 0.2, drop - 0.02) and level(drop - 0.9, drop - 0.3) > level(0.5, 1)
