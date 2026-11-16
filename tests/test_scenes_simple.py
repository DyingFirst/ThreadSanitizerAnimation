"""Смоуки «даунских» сцен на детерминированных данных (clang не нужен)."""
from pathlib import Path

from tsan_animation.parser import parse_report
from tsan_animation.runner import ExampleRun
from tsan_animation.scenes.simple_race import (
    counter_line,
    created_by_lines,
    play_race_movie,
    warning_line,
)
from tsan_animation.scenes.simple_safe import counter_line as safe_counter_line
from tsan_animation.scenes.simple_safe import play_safe_movie

FIXTURES = Path(__file__).parent / "fixtures"


def _race_run():
    log = (FIXTURES / "golden_apple_clang.log").read_text()
    return ExampleRun(
        stdout="counter=173521\n", stderr=log, races=parse_report(log),
    )


def _safe_run():
    return ExampleRun(stdout="counter=200000\n", stderr="", races=[])


def test_counter_and_warning_lines():
    assert counter_line(_race_run()) == "counter=173521"
    assert counter_line(ExampleRun(stdout="", stderr="", races=[])) == "counter=?"
    assert warning_line(_race_run()).startswith("WARNING: ThreadSanitizer: data race")
    assert safe_counter_line(ExampleRun(stdout="", stderr="", races=[])) == "counter=200000"


def test_created_by_lines():
    assert created_by_lines(_race_run()) == [
        "Thread T1 created by main thread at: race_demo.c:13",
        "Thread T2 created by main thread at: race_demo.c:14",
    ]
    assert created_by_lines(ExampleRun(stdout="", stderr="", races=[])) == []


def test_race_scene_renders(render_scene):
    def build(scene):
        play_race_movie(scene, _race_run())

    assert render_scene(build, name="simple_race").exists()


def test_safe_scene_renders(render_scene):
    def build(scene):
        play_safe_movie(scene, _safe_run())

    assert render_scene(build, name="simple_safe").exists()


class _TextSnap:
    """Собирает тексты всех mobject-ов, попадающих на сцену (без рендера)."""

    def __init__(self):
        self.mobjects, self.texts = [], set()

    def play(self, *anims, **kw):
        for a in anims:
            m = getattr(a, "mobject", None)
            if m is not None and m not in self.mobjects:
                self.mobjects.append(m)
                for sub in m.get_family():
                    t = getattr(sub, "text", None)
                    if t:
                        self.texts.add(t.replace(" ", ""))

    def wait(self, *a, **kw):
        pass

    def clear(self):
        pass


def test_race_movie_how_caught():
    scene = _TextSnap()
    play_race_movie(scene, _race_run())
    joined = "".join(scene.texts)
    for needle in [
        "КакThreadSanitizerловит",
        "ThreadSanitizerAlgorithm",
        "примернастоящий",
        "встроеннаявкомпиляторпроверка",
        "прочитать→+1→записать",
        "T1иT2—чтоэто?",
        "T—отсловаThread",
        "поток—частьпрограммы",
        "работаетотдельноиодновременно",
        "createanewthread",
        "первый—T1,второй—T2",
        "считатьодновременно:такбыстрее",
        "создатьновыйпоток",
        "двапотокаодновременновыполняютworker",
        "независимоинедоговариваясь",
        "100000+100000=200000",
        "потокимешаютдругдругу",
        "этогонкаданных",
        "обалезуткcounterбезочереди",
        "поток№1",
        "поток№2",
        "компилятор(переводиткодвпрограмму)",
        "(предупреждение)",
        "ШАГ1:Чтоclangвставил",
        "ШАГ2:Укаждойячейки—записка",
        "ШАГ3:Проверкаприкаждомкасании",
        "ШАГ4:Дневниксобытий",
        "__tsan_func_entry(caller_pc);",
        "__tsan_read4(&counter);",
        "__tsan_write4(&counter);",
        "__tsan_func_exit();",
        "уКАЖДОЙячейкипамяти—своязаписка",
        "какойпотоктрогал",
        "последнимтрогал:T1—писал",
        "потокT1тронулcounter—запискатутжеобновилась",
        "глянутьвзаписку",
        "ДРУГОЙпоток",
        "T2НЕВИДЕЛработуT1→ГОНКА!",
        "взаписке:трогалT1—писал",
        "сейчас:T2—читает",
        "трогалиодновременно",
        "КАЖДОЕкасаниепамятивдневник",
        "тесамыепотоки",
        "строкиихкода",
        "WARNING:ThreadSanitizer:datarace",
        "ThreadT1createdbymainthreadat:race_demo.c:13",
        "ThreadT2createdbymainthreadat:race_demo.c:14",
        "mainсоздалобапотока",
        "вместо200000",
        "TSanПОЙМАЛ",
        "вставленныепроверки→записка",
        "ктокогоневидел",
    ]:
        assert needle in joined, f"в ролике нет строки: {needle!r}"
    for forbidden in [
        "Shadow", "shadow", "StateMachine", "HappensBefore", "ReportRace",
        "EventTrace", "инструментаци", "мьютекс", "IsWrite", "TID",
        "маппинг", "кольцевой", "happens-before", "стек",
        "stderr", "дока", "тень", "копия", "Тень", "Копии", "работник",
    ]:
        assert forbidden not in joined, f"в ролике остался жаргон: {forbidden!r}"


def test_safe_movie_plain_language():
    scene = _TextSnap()
    play_safe_movie(scene, _safe_run())
    joined = "".join(scene.texts)
    assert "сзамком" in joined
    assert "мьютекс" not in joined
    assert "предупрежденийнет—ниодного" in joined
    assert "stderr" not in joined
    assert "поток№1" in joined
    assert "работник" not in joined
    assert "тень" not in joined
    assert "копия" not in joined
