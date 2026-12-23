import pytest

from vp import ff


@pytest.fixture(autouse=True)
def projects(tmp_path, monkeypatch):
    monkeypatch.setenv("EDITPIPELINE_HOME", str(tmp_path / "projects"))


@pytest.fixture(scope="session")
def clips(tmp_path_factory):
    """Tiny real media: a wide clip with sound, a tall silent clip, a picture and some music."""
    folder = tmp_path_factory.mktemp("clips")
    ff.run("-f", "lavfi", "-i", "testsrc2=s=320x180:r=30", "-f", "lavfi", "-i", "sine=f=440:r=44100", "-t", 3,
           "-pix_fmt", "yuv420p", folder / "wide.mp4")
    ff.run("-f", "lavfi", "-i", "testsrc=s=180x320:r=25", "-t", 2, "-pix_fmt", "yuv420p", folder / "tall.mp4")
    ff.run("-f", "lavfi", "-i", "color=c=teal:s=200x200", "-frames:v", 1, folder / "photo.png")
    ff.run("-f", "lavfi", "-i", "sine=f=220:r=48000", "-t", 1.5, folder / "tune.wav")
    return folder
