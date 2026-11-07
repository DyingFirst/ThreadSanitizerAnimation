from manim import GrowArrow, Write

from tsan_animation.scenes.intro import play_intro


class _Stub:
    def __init__(self):
        self.mobjects, self.titles = [], []

    def play(self, *anims, **kw):
        for a in anims:
            m = getattr(a, "mobject", None)
            if m is not None and m not in self.mobjects:
                self.mobjects.append(m)
            if isinstance(a, Write) and getattr(m, "text", "").startswith(("1.", "3.")):
                self.titles.append(m.text)

    def wait(self, *a, **kw):
        pass

    def clear(self):
        self.mobjects = []


def test_intro_titles():
    scene = _Stub()
    play_intro(scene)
    # manim Text.text хранит строку без пробелов — сравниваем без пробелов
    titles = [t.replace(" ", "") for t in scene.titles]
    assert "1.Сборкасинструментацией".replace(" ", "") in titles
    assert "3.Векторныечасы(vectorclocks)иhappens-before".replace(" ", "") in titles


def test_intro_renders(render_scene):
    def build(scene):
        play_intro(scene)

    assert render_scene(build, name="intro").exists()
