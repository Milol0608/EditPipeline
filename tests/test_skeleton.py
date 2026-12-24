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
