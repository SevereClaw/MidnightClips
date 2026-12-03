"""Подпись на превью: игра или «запись» с друзьями из Discord (работает и на Linux)."""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from midnightclips.activity import Activity  # noqa: E402
from midnightclips.config import Config  # noqa: E402
from midnightclips.library import Library  # noqa: E402


def main():
    a = Activity()
    assert a.summary(0, 100) is None                      # отметок нет — подписи тоже
    for t in range(0, 60, 2):                             # минута игры…
        a.add(1000 + t, "P3R")
    for t in range(60, 70, 2):                            # …и 10 секунд в Discord
        a.add(1000 + t, "")
    assert a.summary(1000, 1070) == {"game": "P3R"}, a.summary(1000, 1070)
    for t in range(70, 130, 2):                           # потом минута на рабочем столе
        a.add(1000 + t, "")
    assert a.summary(1060, 1130) == {"desk": True}
    assert a.summary(1000, 1130) == {"desk": True}        # почти половина — не игра
    for t in range(130, 200, 2):
        a.add(1000 + t, "cs2")
    assert a.summary(1130, 1200) == {"game": "cs2"}

    tmp = tempfile.mkdtemp(prefix="mc_activity_")
    cfg = Config(os.path.join(tmp, "s.json"))
    cfg.update({"clips_dir": tmp})
    lib = Library(cfg, "ffmpeg", os.path.join(tmp, "cache"))
    game = os.path.join(tmp, "P3R", "P3R 2026-12-03 21-00-00.mp4")
    desk = os.path.join(tmp, "Запись 2026-12-03 21-48-52.mp4")
    os.makedirs(os.path.dirname(game))
    for path in (game, desk):
        open(path, "wb").close()
    assert lib.set_activity(game, {"game": "P3R"})
    assert lib.set_activity(desk, {"desk": True})
    assert lib.set_people(desk, ["Вася", "Петя", "Вася", " "])
    clips = {c["path"]: c for c in lib.list()}
    assert clips[game]["shown_game"] == "P3R" and not clips[game]["desk"]
    assert clips[desk]["desk"] and clips[desk]["people"] == ["Вася", "Петя"] and clips[desk]["recording"]
    lib.set_favorite(desk, True)                          # другие пометки не стирают подпись
    assert lib.marks_of(desk)["people"] == ["Вася", "Петя"]
    print("ok")


if __name__ == "__main__":
    main()
