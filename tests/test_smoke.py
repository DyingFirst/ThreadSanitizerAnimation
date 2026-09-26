from manim import Text, Write


def test_manim_renders_mp4(render_scene):
    def build(scene):
        scene.play(Write(Text("Теневая память", font_size=40)))
        scene.wait(0.2)

    mp4 = render_scene(build, name="smoke")
    assert mp4.exists()
    assert mp4.suffix == ".mp4"
    assert mp4.stat().st_size > 10_000
