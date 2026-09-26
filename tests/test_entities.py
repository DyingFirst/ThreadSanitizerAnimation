from manim import GREY_B

from tsan_animation.entities import (
    clock_bar,
    code_panel,
    memory_cell,
    report_panel,
    shadow_entry,
    thread_lane,
)
from tsan_animation.theme import PALETTE, thread_color


def test_thread_color_mapping():
    assert thread_color("T1") == PALETTE[0]
    assert thread_color("T2") == PALETTE[1]
    assert thread_color("T7") == PALETTE[(7 - 1) % len(PALETTE)]  # цикл
    assert thread_color("main") == GREY_B


def test_factories_build_visible_groups():
    lane = thread_lane("T1", "tid=123")
    cell = memory_cell("counter", "0x000104a88000")
    sh = shadow_entry("T1", 5, "W")
    empty = shadow_entry(None, None, None)
    bar = clock_bar("clock T2", {"T1": 0, "T2": 3})
    panel = report_panel(["WARNING: ThreadSanitizer: data race", "  #0 worker a.c:5"])
    code = code_panel(["x = x + 1;", "__tsan_write8(&x);"], highlight="__tsan_write8")
    for g in (lane, cell, sh, empty, bar, panel, code):
        assert g.width > 0 and g.height > 0
    assert empty.width > 0  # плейсхолдер «(—, —, —)» тоже видим
