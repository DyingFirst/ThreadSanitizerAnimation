from pathlib import Path

from tsan_animation.parser import parse_report
from tsan_animation.scenes.race import play_race

FIXTURES = Path(__file__).parent / "fixtures"


def test_race_scene_renders_golden(render_scene):
    report = parse_report((FIXTURES / "golden_apple_clang.log").read_text())[0]

    def build(scene):
        play_race(scene, report, index=1, total=1)

    assert render_scene(build, name="race_golden").exists()


def test_race_scene_renders_heap(render_scene):
    report = parse_report((FIXTURES / "race_heap.log").read_text())[0]

    def build(scene):
        play_race(scene, report, index=1, total=2)

    assert render_scene(build, name="race_heap").exists()
