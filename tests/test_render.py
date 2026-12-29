"""Smoke tests: a frame renders, vertical crop works, music synth runs."""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from toon_video_maker import Renderer, synth_music  # noqa: E402

STORY_PATH = os.path.join(os.path.dirname(__file__), "..",
                          "examples", "basketball_timer.json")


def load_story():
    with open(STORY_PATH, encoding="utf-8") as fh:
        return json.load(fh)


def test_example_story_is_valid():
    story = load_story()
    assert story["duration"] > 0
    assert story["scenes"]
    for scene in story["scenes"]:
        assert scene["end"] > scene["start"]


def test_frame_renders_landscape_and_vertical():
    renderer = Renderer(load_story())
    frame = renderer.frame(12.0, 1280, 720)
    assert frame.size == (1280, 720)
    reel = renderer.frame(12.0, 720, 1280)
    assert reel.size == (720, 1280)


def test_music_synth_writes_wav(tmp_path):
    out = tmp_path / "music.wav"
    synth_music(str(out), 2.0)
    assert out.stat().st_size > 10000
