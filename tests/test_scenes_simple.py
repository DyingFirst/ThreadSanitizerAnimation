"""Смоуки «даунских» сцен на детерминированных данных (clang не нужен)."""
from pathlib import Path

from tsan_animation.parser import parse_report
from tsan_animation.runner import ExampleRun
from tsan_animation.scenes.simple_race import (
    counter_line,
    play_race_movie,
    warning_line,
)
from tsan_animation.scenes.simple_safe import counter_line as safe_counter_line
from tsan_animation.scenes.simple_safe import play_safe_movie

FIXTURES = Path(__file__).parent / "fixtures"


def _race_run():
    return ExampleRun(
        stdout="counter=173521\n", stderr="",
        races=parse_report((FIXTURES / "golden_apple_clang.log").read_text()),
    )


def _safe_run():
    return ExampleRun(stdout="counter=200000\n", stderr="", races=[])


def test_counter_and_warning_lines():
    assert counter_line(_race_run()) == "counter=173521"
    assert counter_line(ExampleRun(stdout="", stderr="", races=[])) == "counter=?"
    assert warning_line(_race_run()).startswith("WARNING: ThreadSanitizer: data race")
    assert safe_counter_line(ExampleRun(stdout="", stderr="", races=[])) == "counter=200000"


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
        "запустиновуюкопиюworker",
        "Копии—T1иT2—работаютОДНОВРЕМЕННО",
        "этоиестьгонкаданных",
        "T1иT2—двеодновременноработающиекопии",
        "компилятор(переводиткодвпрограмму)",
        "(предупреждение)",
        "копияworker№1",
        "копияworker№2",
        "counter++—прочитать→+1→записать",
        "ШАГ1:Чтоclangвставил",
        "ШАГ2:Тенькаждойячейки—дневник",
        "ШАГ3:Проверкаприкаждомкасании",
        "ШАГ4:Дневниксобытий",
        "__tsan_func_entry(caller_pc);",
        "__tsan_read4(&counter);",
        "__tsan_write4(&counter);",
        "__tsan_func_exit();",
        "номерпотока|меткавремени|читалилиписал|размер|гдеименно",
        "укаждых8байтпамяти—своятень",
        "T1,метка5,писал,4байта",
        "старое:T1,метка5,писал",
        "сейчас:T2,метка6,читал",
        "метка5>увидено0",
        "НЕВИДЕЛстарый",
        "длякаждойстаройзаписивтени",
        "ГОНКА—нашёл!",
        "T2невиделзаписьT1—касанияодновременны",
        "КАЖДОЕкасаниепамятивдневник",
        "строкикодаОБОИХкасаний",
        "WARNING:ThreadSanitizer:datarace",
        "вместо200000",
        "TSanПОЙМАЛ",
        "вставленныепроверки→тень",
    ]:
        assert needle in joined, f"в ролике нет строки: {needle!r}"
    for forbidden in [
        "Shadow", "shadow", "StateMachine", "HappensBefore", "ReportRace",
        "EventTrace", "инструментаци", "мьютекс", "IsWrite", "TID",
        "маппинг", "кольцевой", "happens-before", "стек",
        "stderr", "дока",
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
