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


def test_title_has_vector_clocks_subtitle():
    from tsan_animation.scenes.title import play_title
    texts = []

    class _Stub:
        # нужен _fade_all() из scenes/title.py
        mobjects = []

        def play(self, *anims, **kw):
            texts.extend(getattr(a.mobject, "text", "") for a in anims)

        def wait(self, *a, **kw):
            pass

        def clear(self):
            pass

    play_title(_Stub(), _meta())
    # manim Text.text хранит строку без пробелов — сравниваем нормализованно
    expected = "vector clocks, happens-before-based race detection".replace(" ", "")
    assert any(expected in t.replace(" ", "") for t in texts if t)


def test_summary_renders(render_scene):
    def build(scene):
        play_summary(scene, _meta())

    assert render_scene(build, name="summary").exists()


def test_summary_table_long_paths_fits_frame():
    races = parse_report((FIXTURES / "long_paths.log").read_text())
    meta = ReportMeta(source="long_paths.log", races=races * 3)
    table = summary_table(meta)
    assert_in_frame({"table": table})
