"""Тесты движка наглядной анимации (walkthrough)."""
from manim import RED

from tsan_animation.layout import assert_in_frame, assert_no_overlaps
from tsan_animation.runner import NO_RACE_DEMO, RACE_DEMO
from tsan_animation.scenes.walkthrough import (
    CodeWalkthrough,
    ExecSim,
    big_caption,
    result_screen,
    source_lines,
)


def test_source_lines_cuts_functions():
    race = source_lines(RACE_DEMO, "void *worker")
    assert race[0].startswith("void *worker")
    assert any("counter++" in ln for ln in race)
    assert race[-1].startswith("}")
    safe = source_lines(NO_RACE_DEMO, "void *worker")
    assert any("mutex_lock" in ln for ln in safe)
    assert any("mutex_unlock" in ln for ln in safe)
    assert safe[-1].startswith("}")
    assert len(safe) > len(race)


def test_code_walkthrough_find_and_light():
    lines = source_lines(RACE_DEMO, "void *worker")
    cw = CodeWalkthrough(lines)
    k = cw.find("counter++")
    assert k == 2 and lines[1].strip().startswith("for (int i = 0; i < 4; i++)")
    assert cw.find_all("counter") != []
    assert cw.find("нет такой строки") == -1
    import numpy as np
    assert np.array_equal(cw.line_center(0), cw.panel[1][0].get_center())
    assert cw.light(k) is not None  # animate-объект для scene.play
    assert cw.unlight(k) is not None


def test_exec_sim_layout_clean():
    sim = ExecSim(with_lock=True)
    assert_no_overlaps({
        "lanes": sim.lanes, "cell": sim.cell,
        "value": sim.value, "lock": sim.lock,
    })
    assert_in_frame({
        "lanes": sim.lanes, "cell": sim.cell,
        "value": sim.value, "lock": sim.lock,
        "caption": big_caption("подпись — проверка кадра"),
    })
    a1, a2 = sim.arrow("T1"), sim.arrow("T2")
    assert a1.get_start()[1] != a2.get_start()[1]


def test_result_screen_fits_frame():
    screen = result_screen("ИТОГ: ТЕСТ", ["строка один", "строка два"], RED)
    assert_in_frame({"screen": screen})
