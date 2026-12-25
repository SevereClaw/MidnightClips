"""Подпись на превью: игра или «запись» с друзьями из Discord и тем, что смотрели (работает и на Linux)."""
import os
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from midnightclips import games  # noqa: E402
from midnightclips.activity import Activity  # noqa: E402
from midnightclips.config import Config  # noqa: E402
from midnightclips.library import Library  # noqa: E402


def check_game_names(tmp):
    """Название игры вместо имени программы: из Steam, по папке магазина, а без них — имя exe по-человечески."""
    games.load(os.path.join(tmp, "data"))
    for exe, nice in [("DyingLightGame_x64_rwdi", "Dying Light"), ("DyingLightGame_TheBeast_x64_rwdi.exe", "Dying Light The Beast"),
                      ("gmod_win64", "Garry's Mod"), ("HogwartsLegacy", "Hogwarts Legacy"), ("Cyberpunk2077", "Cyberpunk 2077"),
                      ("VALORANT-Win64-Shipping", "VALORANT"), ("bg3_dx11", "bg3"), ("P3R", "P3R"), ("cs2", "cs2"),
                      ("RDR2", "RDR2"), ("eldenring", "eldenring"), ("Рабочий стол", "Рабочий стол"), ("", "")]:
        assert games.nice_game(exe) == nice, (exe, games.nice_game(exe))
    assert games.nice_clip_name("DyingLightGame_x64_rwdi 2026-12-16 23-27-14") == "Dying Light 2026-12-16 23-27-14"
    assert games.nice_clip_name("gmod_win64 запись 2026-12-17 08-11-46 (2)") == "Garry's Mod запись 2026-12-17 08-11-46 (2)"
    assert games.nice_clip_name("Клип 2026-12-01 10-00-00") == "Клип 2026-12-01 10-00-00"
    assert games.nice_clip_name("Тройное убийство") == "Тройное убийство"
    # дата из имени файла не показывается там, где время написано рядом
    for name, short in [("gmod_win64 2026-12-23 21-23-27", "Garry's Mod"), ("gmod_win64 запись 2026-12-17 08-11-46 (2)", "Garry's Mod — запись"),
                        ("gmod_win64 2026-12-23 21-23-27 (вертикально)", "Garry's Mod (вертикально)"), ("Клип 2026-12-01 10-00-00", "Клип"),
                        ("Запись 2026-12-01 10-00-00", "Запись"), ("Тройное убийство", "Тройное убийство"), ("Финал 2026", "Финал 2026")]:
        assert games.short_clip_name(name) == short, (name, games.short_clip_name(name))
    assert games.date_text(time.mktime((2020, 12, 23, 21, 4, 0, 0, 0, -1))) == "23 декабря 2020, 21:04"

    # Steam: название — из appmanifest библиотеки, где стоит игра
    lib = os.path.join(tmp, "SteamLibrary", "steamapps")
    exe = os.path.join(lib, "common", "Dying Light 2", "ph", "work", "bin", "x64", "DyingLightGame_x64_rwdi.exe")
    os.makedirs(os.path.dirname(exe))
    with open(os.path.join(lib, "appmanifest_534380.acf"), "w", encoding="utf-8") as f:
        f.write('"AppState"\n{\n\t"appid"\t\t"534380"\n\t"name"\t\t"Dying Light 2 Stay Human™"\n'
                '\t"installdir"\t\t"Dying Light 2"\n}\n')
    assert games.title_from_path(exe) == "Dying Light 2 Stay Human", games.title_from_path(exe)
    win = r"D:\SteamLibrary\steamapps\common\Some Game\bin\game.exe"           # манифеста нет — имя папки
    assert games.title_from_path(win) == "Some Game"
    assert games.title_from_path(r"D:\Games\Epic Games\HogwartsLegacy\Phoenix\Binaries\Win64\x.exe") == "Hogwarts Legacy"
    assert games.title_from_path(r"C:\Program Files (x86)\GOG Galaxy\Games\Witcher 3\bin\x64\witcher3.exe") == "Witcher 3"
    assert games.title_from_path(r"C:\Strinova\Strinova.exe") == ""

    # узнанное запоминается: и для новых клипов, и для старых (по имени программы и по папке с названием)
    assert games.learn("dyinglightgame_x64_rwdi.exe", "Dying Light: The Beast")
    assert not games.learn("DyingLightGame_x64_rwdi", "Dying Light: The Beast")
    assert games.nice_game("DyingLightGame_x64_rwdi") == "Dying Light: The Beast"
    assert games.nice_game("Dying Light The Beast") == "Dying Light: The Beast"        # папка клипов без «:»
    games.load(os.path.join(tmp, "data"))                                            # после перезапуска — так же
    assert games.nice_game("dyinglightgame_x64_rwdi") == "Dying Light: The Beast"

    # своё название игры — для старых клипов, новых и папки; Steam его не перебивает; пусто — как было
    assert games.rename("Dying Light: The Beast", "DL Зверь")
    for name in ("DyingLightGame_x64_rwdi", "Dying Light: The Beast", "Dying Light The Beast", "DL Зверь"):
        assert games.nice_game(name) == "DL Зверь", (name, games.nice_game(name))
    assert games.nice_clip_name("DyingLightGame_x64_rwdi 2026-12-16 23-27-14") == "DL Зверь 2026-12-16 23-27-14"
    games.learn("DyingLightGame_x64_rwdi.exe", "Dying Light: The Beast")             # программа снова узнала из Steam
    games.load(os.path.join(tmp, "data"))
    assert games.nice_game("DyingLightGame_x64_rwdi") == "DL Зверь"
    assert games.rename("gmod_win64", "Гаррис мод") and games.nice_game("gmod_win64") == "Гаррис мод"
    assert games.rename("DL Зверь", "")                                              # вернуть как было
    assert games.nice_game("DyingLightGame_x64_rwdi") == "Dying Light: The Beast"
    assert games.nice_game("gmod_win64") == "Гаррис мод"                             # другая игра не тронута
    assert games.rename("Гаррис мод", "") and games.nice_game("gmod_win64") == "Garry's Mod"
    old = os.path.join(tmp, "old")                                                   # файл из 0.1.120 — просто {...}
    os.makedirs(old)
    with open(os.path.join(old, "games.json"), "w", encoding="utf-8") as f:
        f.write('{"dyinglightgame_x64_rwdi": "Dying Light 2"}')
    games.load(old)
    assert games.nice_game("DyingLightGame_x64_rwdi") == "Dying Light 2"
    games.load(os.path.join(tmp, "data"))


def check_show_titles():
    """Что смотрели: заголовок вкладки или видеофайла без браузера, сайта, «смотреть онлайн» и номера серии."""
    cases = [
        ("firefox.exe", "Смотреть аниме Невероятные приключения ДжоДжо онлайн бесплатно в хорошем качестве — AnimeGO"
                        " — Mozilla Firefox", "Невероятные приключения ДжоДжо"),
        ("firefox.exe", "ДжоДжо 1 сезон 3 серия смотреть онлайн на Jut.su — Mozilla Firefox", "ДжоДжо 1 сезон"),
        ("firefox.exe", "Невероятные приключения ДжоДжо / JoJo no Kimyou na Bouken | AniLibria.TV — Mozilla Firefox",
         "Невероятные приключения ДжоДжо"),
        ("chrome.exe", "(3) Zoro vs King full fight - YouTube - Google Chrome", "Zoro vs King full fight"),
        ("msedge.exe", "JoJo's Bizarre Adventure - Watch on Crunchyroll and 2 more pages - Personal - Microsoft\u200b Edge",
         "JoJo's Bizarre Adventure"),
        ("browser.exe", "Магическая битва 2 сезон 5 серия — смотреть онлайн — Яндекс Браузер", "Магическая битва 2 сезон"),
        ("firefox.exe", "xQc - Twitch — Mozilla Firefox", "xQc"),
        ("vlc.exe", "[SubsPlease] JoJo no Kimyou na Bouken - 03 (1080p) [A1B2C3D4].mkv - VLC media player",
         "JoJo no Kimyou na Bouken"),
        ("mpv.exe", "JoJo.no.Kimyou.na.Bouken.S01E03.1080p.WEB-DL.mkv - mpv", "JoJo no Kimyou na Bouken"),
        # не видео — подписи нет
        ("chrome.exe", "YouTube - Google Chrome", ""),
        ("firefox.exe", "GitHub - severeclaw/midnightclips — Mozilla Firefox", ""),
        ("firefox.exe", "аниме джоджо - Поиск в Google — Mozilla Firefox", ""),
        ("firefox.exe", "Новая вкладка — Mozilla Firefox", ""),
        ("firefox.exe", "Mozilla Firefox", ""),
        ("mpv.exe", "No file - mpv", ""),
        ("discord.exe", "Discord", ""),
    ]
    for exe, title, want in cases:
        assert games.show_title(exe, title) == want, (title, games.show_title(exe, title))
    # браузер во весь монитор — видео, даже если сайт незнакомый
    assert games.show_title("firefox.exe", "Какой-то плеер — Mozilla Firefox", fullscreen=True) == "Какой-то плеер"
    assert games.show_title("firefox.exe", "Какой-то плеер — Mozilla Firefox") == ""


def main():
    tmp = tempfile.mkdtemp(prefix="mc_activity_")
    check_game_names(tmp)
    check_show_titles()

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
    for t in range(200, 260, 2):                          # минута в браузере: смотрели ДжоДжо…
        a.add(1000 + t, "", "ДжоДжо" if t < 250 else "")
    assert a.summary(1200, 1260) == {"desk": True, "show": "ДжоДжо"}, a.summary(1200, 1260)
    for t in range(260, 300, 2):                          # …а игра со своим «смотрели» не путается
        a.add(1000 + t, "cs2", "ДжоДжо")
    assert a.summary(1260, 1300) == {"game": "cs2"}
    for t in range(300, 400, 2):                          # видео было мельком — не пишется
        a.add(1000 + t, "", "Ролик" if t < 310 else "")
    assert a.summary(1300, 1400) == {"desk": True}

    cfg = Config(os.path.join(tmp, "s.json"))
    cfg.update({"clips_dir": tmp})
    lib = Library(cfg, "ffmpeg", os.path.join(tmp, "cache"))
    game = os.path.join(tmp, "P3R", "P3R 2026-12-03 21-00-00.mp4")
    desk = os.path.join(tmp, "Запись 2026-12-03 21-48-52.mp4")
    os.makedirs(os.path.dirname(game))
    for path in (game, desk):
        open(path, "wb").close()
    assert lib.set_activity(game, {"game": "P3R"})
    assert lib.set_activity(desk, {"desk": True, "show": "Невероятные приключения ДжоДжо"})
    assert lib.set_people(desk, ["Вася", "Петя", "Вася", " "])
    dying = os.path.join(tmp, "DyingLightGame_x64_rwdi", "DyingLightGame_x64_rwdi 2026-12-16 23-27-14.mp4")
    os.makedirs(os.path.dirname(dying))
    open(dying, "wb").close()
    assert lib.set_activity(dying, {"game": "DyingLightGame_x64_rwdi"})
    clips = {c["path"]: c for c in lib.list()}
    assert clips[game]["shown_game"] == "P3R" and not clips[game]["desk"] and clips[game]["show"] == ""
    assert clips[desk]["desk"] and clips[desk]["people"] == ["Вася", "Петя"] and clips[desk]["recording"]
    assert clips[desk]["show"] == "Невероятные приключения ДжоДжо"
    # старый клип с длинным именем программы — показывается названием игры (файл и папка не меняются)
    assert clips[dying]["shown_game"] == "Dying Light: The Beast", clips[dying]["shown_game"]
    assert clips[dying]["game_title"] == "Dying Light: The Beast" and clips[dying]["game"] == "DyingLightGame_x64_rwdi"
    assert clips[dying]["title"] == "Dying Light: The Beast 2026-12-16 23-27-14"
    # своя подпись одного клипа: хранится отдельно от того, что определила программа; пусто — убрать
    assert clips[desk]["label"] == ""
    assert lib.set_label(desk, "  ДжоДжо   3 сезон ")
    clips = {c["path"]: c for c in lib.list()}
    assert clips[desk]["label"] == "ДжоДжо 3 сезон" and clips[desk]["show"] == "Невероятные приключения ДжоДжо"
    assert lib.set_label(desk, "") and lib.marks_of(desk).get("label") is None
    lib.set_favorite(desk, True)                          # другие пометки не стирают подпись
    assert lib.marks_of(desk)["people"] == ["Вася", "Петя"]
    assert lib.marks_of(desk)["show"] == "Невероятные приключения ДжоДжо"
    print("ok")


if __name__ == "__main__":
    main()
