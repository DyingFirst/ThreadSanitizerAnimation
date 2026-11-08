"""Рендерит два ролика про ThreadSanitizer: python main.py."""
import sys

from tsan_animation.runner import NO_RACE_DEMO, RACE_DEMO, run_example
from tsan_animation.scenes.movie import render
from tsan_animation.scenes.simple_race import play_race_movie
from tsan_animation.scenes.simple_safe import play_safe_movie

OUT_RACE = "race_demo.mp4"
OUT_NO_RACE = "no_race_demo.mp4"


def main() -> int:
    race = run_example(RACE_DEMO)
    if not race.races:
        print("Гонок не найдено — нечего анимировать.", file=sys.stderr)
        return 1
    print("Ролик 1/2: гонка (race_demo.c)…")
    render(lambda scene: play_race_movie(scene, race), OUT_RACE)
    print(f"Готово: {OUT_RACE}")
    print("Ролик 2/2: с мьютексом (no_race_demo.c)…")
    safe = run_example(NO_RACE_DEMO)
    render(lambda scene: play_safe_movie(scene, safe), OUT_NO_RACE)
    print(f"Готово: {OUT_NO_RACE}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
