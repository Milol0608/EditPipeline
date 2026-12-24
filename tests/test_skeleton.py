from pathlib import Path

import pytest

from vp.cli import main
from vp.skeleton import build
from vp.store import Store, StoreError

EXAMPLE = Path(__file__).parents[1] / "skeleton.txt"


def test_the_example_works():
    plan, _ = build(EXAMPLE.read_text(encoding="utf-8"))
    assert [s.title for s in plan.sections] == ["Hook", "Setup", "Build", "Payoff", "Ending"]
    assert abs(plan.seconds - 30) < 0.01 and plan.captions.style == "pop" and plan.music[0].prompt
    assert plan.sections[0].shots[0].camera_effect.move == "punch"
    assert plan.sections[1].audio.narration.startswith("One sentence")


def test_long_shots_wrapped_lines_and_spanish():
    plan, folder = build("TITLE: Año\nLANGUAGE: Spanish\nFORMAT: documentary\nFOOTAGE: D:\\Clips\n\n1. Inicio | 1:30\n"
                         "Narration: Primera línea\nque sigue aquí.\nKF2: Mapa\n\n2) Fin | 2 min\n")
    assert plan.shape == "wide" and plan.language == "es-419" and folder == "D:\\Clips"
    assert len(plan.sections[0].shots) == 3 and abs(plan.seconds - 210) < 0.01
    assert plan.sections[0].audio.narration == "Primera línea que sigue aquí."
    assert plan.sections[0].key_frames[1].caption == "Mapa"
    assert "Clips" not in plan.model_dump_json()


@pytest.mark.parametrize("text,problem", [
    ("TITLE: x", "no sections"), ("01 A | soon", "isn't a length"), ("01 A | 3s\nShot: x | spin", "isn't one of"),
    ("hello there", "Line 1"), ("SHAPE: round\n01 A | 3s", "SHAPE"),
])
def test_mistakes_are_explained(text, problem):
    with pytest.raises(StoreError, match=problem):
        build(text)


def test_pasting_again_only_suggests(tmp_path):
    file = tmp_path / "s.txt"
    file.write_text(EXAMPLE.read_text(encoding="utf-8"), encoding="utf-8")
    assert main(["skeleton", "mine", str(file)]) == 0
    file.write_text("01 Only | 4s", encoding="utf-8")
    assert main(["skeleton", "mine", str(file)]) == 0
    store = Store("mine")
    assert len(store.load().sections) == 5 and len(store.waiting().sections) == 1
    assert main(["reject", "mine"]) == 0 and main(["diagram", "mine"]) == 0 and main(["rough", "mine"]) == 0


def _with_clip():
    from vp.schema import Project
    return Project.model_validate({"title": "x", "brief": "", "format": "short", "language": "en", "target_seconds": 30, "sections": [],
                                   "assets": [{"id": "a001", "name": "pool.webm", "kind": "video", "seconds": 90}]})


PRO = """TITLE: T
LOOK: clean, tint 40, contrast 10
01 One | 5s
Shot: [pool 0:10-0:14 x2 at 40,30] Hands | ramp in, whip, glitch, push in 20%
Shot: [higgsfield 3s] Station | flash
Callout: 0.5-2 at 25,75 | NICER / telescope
Graphic: kinetic 2-4 | Big *words*
Sound: clip 25%
"""


def test_clips_cgi_effects_and_callouts():
    from vp.skeleton import build
    plan, _ = build(PRO, _with_clip())
    section = plan.sections[0]
    clip, cgi = section.shots
    assert (clip.source.start, clip.source.end, clip.speed, clip.focus_x, clip.ramp) == (10, 14, 2, 0.4, "in")
    assert clip.fx == ["glitch"] and clip.transition_in.kind == "whip" and clip.camera_effect.amount == 0.2
    assert clip.look.tint == 0.4 and section.audio.clip_volume == 0.25
    assert cgi.generate.prompt == "Station" and cgi.generate.graphic is None and cgi.generate.seconds == 3
    assert [(o.graphic, o.start, o.seconds) for o in section.overlays] == [("callout.html", 0.5, 1.5), ("kinetic.html", 2, 2)]


@pytest.mark.parametrize("old, new, says", [
    ("[pool ", "[missing ", "no clip called"), ("whip", "wobble", "isn't one of"), ("| 5s", "| 9s", "add up to"), ("0.5-2 at", "2-1 at", "end after")])
def test_pro_mistakes_are_explained(old, new, says):
    from vp.skeleton import build
    from vp.store import StoreError
    with pytest.raises(StoreError, match=says):
        build(PRO.replace(old, new), _with_clip())


def test_a_finished_effect_shot_keeps_its_own_colour():
    from vp.skeleton import build
    plan, _ = build(PRO.replace("push in 20%", "push in 20%, ungraded"), _with_clip())
    assert plan.sections[0].shots[0].look.tint == 0


def test_glow_keeps_grey_grey(tmp_path):
    from vp import ff
    from vp.render import _fx
    from vp.skeleton import build
    shot = build(PRO.replace("glitch", "glow"), _with_clip())[0].sections[0].shots[0]
    out = tmp_path / "glow.raw"
    ff.run("-f", "lavfi", "-i", "color=0x808080:s=64x64:d=0.1:r=10", "-filter_complex", "[0]format=yuv420p" + _fx(shot, "x", 64, 10) + "[v]",
           "-map", "[v]", "-frames:v", 1, "-pix_fmt", "rgb24", "-f", "rawvideo", out)
    red, green, blue = out.read_bytes()[:3]
    assert max(red, green, blue) - min(red, green, blue) <= 4


def test_the_shot_list_says_who_makes_each_shot():
    from vp.routing import maker, why
    from vp.skeleton import build
    from vp.store import StoreError
    text = PRO.replace("push in 20%\n", "push in 20%\nChange: an armoured glove appears on the hand\n").replace("| flash\n", "| flash\nWhy: nobody filmed this\n")
    plan, _ = build(text, _with_clip())
    changed, new = plan.sections[0].shots
    assert changed.ai_edit.prompt == "an armoured glove appears on the hand" and maker(plan, changed) == "Higgsfield"
    assert maker(plan, new) == "Higgsfield" and why(plan, new) == "nobody filmed this"
    plain, _ = build(PRO, _with_clip())
    assert maker(plain, plain.sections[0].shots[0]) == "Normal editing"
    with pytest.raises(StoreError, match="only a shot with a clip"):
        build(PRO.replace("| flash\n", "| flash\nChange: more light\n"), _with_clip())
