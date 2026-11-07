from pathlib import Path

from tsan_animation.model import ReportMeta
from tsan_animation.parser import parse_report
from tsan_animation.layout import assert_in_frame
from tsan_animation.scenes.title import play_summary, play_title, summary_table

FIXTURES = Path(__file__).parent / "fixtures"


def _meta():
    races = parse_report((FIXTURES / "two_races.log").read_text())
    return ReportMeta(source="two_races.log", races=races)


def test_title_renders(render_scene):
    def build(scene):
        play_title(scene, _meta())

    assert render_scene(build, name="title").exists()


def test_summary_renders(render_scene):
    def build(scene):
        play_summary(scene, _meta())

    assert render_scene(build, name="summary").exists()


def test_summary_table_long_paths_fits_frame():
    races = parse_report((FIXTURES / "long_paths.log").read_text())
    meta = ReportMeta(source="long_paths.log", races=races * 3)
    table = summary_table(meta)
    assert_in_frame({"table": table})
