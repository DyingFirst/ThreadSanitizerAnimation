from tsan_animation.scenes.intro import play_intro


def test_intro_renders(render_scene):
    def build(scene):
        play_intro(scene)

    assert render_scene(build, name="intro").exists()
