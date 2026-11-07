# tests/test_textfit.py
"""Юнит-тесты текстовых хелперов layout.py."""
from tsan_animation.layout import fit_text, short_loc, wrap_lines


def test_short_loc_short_untouched():
    assert short_loc("race_demo.c:7") == "race_demo.c:7"


def test_short_loc_basenames_long_path():
    assert short_loc("/tmp/build/workspace/src/race_demo.c:7") == "race_demo.c:7"


def test_short_loc_truncates_overlong_tail_kept():
    s = "x" * 80 + ".c:123:9"
    out = short_loc(s)
    assert out.startswith("…")
    assert out.endswith(".c:123:9")
    assert len(out) == 24


def test_short_loc_respects_max_chars():
    assert len(short_loc("abcdefgh", 4)) == 4


def test_wrap_lines_fits():
    assert wrap_lines("aaa bbb", 10) == ["aaa bbb"]


def test_wrap_lines_wraps_by_words():
    assert wrap_lines("aa bb cc", 5) == ["aa bb", "cc"]


def test_wrap_lines_hard_splits_long_word():
    assert wrap_lines("abcdef", 3) == ["abc", "def"]


def test_wrap_lines_empty():
    assert wrap_lines("", 10) == [""]


def test_fit_text_keeps_font_when_fits():
    t = fit_text("ok", 30, 5.0)
    assert t.font_size == 30
    assert t.width <= 5.0


def test_fit_text_shrinks_then_truncates():
    t = fit_text("очень длинная строка без смысла и конца", 30, 1.5)
    assert t.width <= 1.5
