"""Значок игры для статуса Discord: список игр Discord (одинаковые имена exe у разных игр), Steam (appmanifest и
кэш значков самого Steam), поиск в фоне и кэш на диске. Без сети: список Discord подкладывается в кэш."""
import json
import os
import sys
import tempfile
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from midnightclips import gameart  # noqa: E402

APPS = [   # так, как отдаёт Discord
    {"id": "100", "icon_hash": "gmodicon", "name": "Garry's Mod",
     "executables": [{"os": "darwin", "name": ">hl2_osx"}, {"os": "win32", "name": ">hl2.exe"},
                     {"os": "win32", "name": "garrysmod/hl2.exe"}, {"os": "win32", "name": "win64/gmod.exe"}],
     "third_party_skus": [{"distributor": "steam", "id": "4000"}]},
    {"id": "200", "icon_hash": "hl2icon", "executables": [{"os": "win32", "name": "half-life 2/hl2.exe"}]},
    {"id": "300", "icon_hash": "dl2icon", "executables": [{"os": "win32", "name": "x64/dyinglightgame_x64_rwdi.exe"},
                                                           {"os": "linux", "name": "dl2"}]},
    {"id": "400", "icon_hash": None, "executables": [{"os": "win32", "name": "noicon.exe"}]},
    {"id": "500", "icon_hash": "steamonly", "executables": [],
     "third_party_skus": [{"distributor": "epic", "id": "x"}, {"distributor": "steam", "id": "777"}]},
]


def main():
    idx = gameart.index_detectable(APPS)
    # одно имя exe — одна игра: берётся по имени
    assert gameart.discord_icon(idx, "DyingLightGame_x64_rwdi.exe") == gameart.DISCORD_ICON % ("300", "dl2icon")
    assert gameart.discord_icon(idx, "gmod.exe", r"D:\SteamLibrary\steamapps\common\GarrysMod\bin\win64\gmod.exe") \
        == gameart.DISCORD_ICON % ("100", "gmodicon")
    # hl2.exe у двух игр — решает хвост пути, без него — ничего
    assert gameart.discord_icon(idx, "hl2.exe", r"C:\Games\Steam\steamapps\common\Half-Life 2\hl2.exe") \
        == gameart.DISCORD_ICON % ("200", "hl2icon")
    assert gameart.discord_icon(idx, "hl2.exe", r"C:\x\GarrysMod\hl2.exe") == gameart.DISCORD_ICON % ("100", "gmodicon")
    assert gameart.discord_icon(idx, "hl2.exe", r"C:\other\hl2.exe") == "", "неясно, какая игра — без значка"
    assert gameart.discord_icon(idx, "noicon.exe") == "" and gameart.discord_icon(idx, "unknown.exe") == ""
    assert gameart.discord_icon_steam(idx, "777") == gameart.DISCORD_ICON % ("500", "steamonly")
    assert gameart.discord_icon_steam(idx, "4000") == gameart.DISCORD_ICON % ("100", "gmodicon")
    assert gameart.discord_icon_steam(idx, "1") == "" and gameart.discord_icon_steam(idx, "") == ""
    assert gameart.steam_of(idx, "gmod.exe", r"E:\Games\GarrysMod\bin\win64\gmod.exe") == "4000"
    assert gameart.steam_of(idx, "DyingLightGame_x64_rwdi.exe") == "", "у этой игры в Discord нет номера Steam"
    print("список Discord: ok")

    root = tempfile.mkdtemp(prefix="mc_art_")
    lib = os.path.join(root, "SteamLibrary", "steamapps")
    os.makedirs(os.path.join(lib, "common", "Some Game", "bin"))
    with open(os.path.join(lib, "appmanifest_555.acf"), "w", encoding="utf-8") as f:
        f.write('"AppState"\n{\n\t"appid"\t\t"555"\n\t"name"\t\t"Some Game"\n\t"installdir"\t\t"Some Game"\n}\n')
    with open(os.path.join(lib, "appmanifest_9.acf"), "w", encoding="utf-8") as f:
        f.write('"AppState"\n{\n\t"appid"\t\t"9"\n\t"installdir"\t\t"Other"\n}\n')
    game = os.path.join(lib, "common", "Some Game", "bin", "some.exe")
    assert gameart.steam_appid(game) == "555", gameart.steam_appid(game)
    assert gameart.steam_appid(r"C:\Games\x.exe") == ""
    steam = os.path.join(root, "Steam")
    cache = os.path.join(steam, "appcache", "librarycache", "555")
    os.makedirs(cache)
    h = "0123456789abcdef0123456789abcdef01234567"
    for name in ("header.jpg", "library_600x900.jpg", h + ".jpg", "logo.png"):
        open(os.path.join(cache, name), "wb").close()
    assert gameart.steam_icon_hash("555", [os.path.join(root, "nope"), steam]) == h
    print("Steam: ok")

    # поиск в фоне: сначала "", потом значок и on_found; Steam — по кэшу самого Steam
    cdir = os.path.join(root, "cache")
    os.makedirs(cdir)
    with open(os.path.join(cdir, "discord_games.json"), "w", encoding="utf-8") as f:
        json.dump(APPS, f)
    real_dirs, real_online = gameart.steam_dirs, gameart.steam_icon_online
    gameart.steam_dirs = lambda path="": [steam]
    asked = []
    gameart.steam_icon_online = lambda appid: asked.append(appid) or ("f" * 40 if appid == "4000" else "")
    found = []
    art = gameart.GameArt(cdir, on_found=lambda: found.append(1))
    assert art.url("some.exe", game) == ""
    end = time.time() + 5
    while not found and time.time() < end:
        time.sleep(0.05)
    assert art.url("some.exe", game) == gameart.STEAM_ICON % ("555", h), art._known
    assert art.url("gmod.exe", r"D:\s\steamapps\common\GarrysMod\bin\win64\gmod.exe") == ""
    end = time.time() + 5
    while len(found) < 2 and time.time() < end:
        time.sleep(0.05)
    # игра из Steam, но не из этой библиотеки: номер — из списка Discord, значок — из Steam
    assert art.url("gmod.exe") == gameart.STEAM_ICON % ("4000", "f" * 40), art._known
    assert asked == ["4000"], asked
    # игра не из Steam — значок из списка Discord
    assert art.url("dyinglightgame_x64_rwdi.exe", r"C:\DL2\ph\work\bin\x64\DyingLightGame_x64_rwdi.exe") == ""
    end = time.time() + 5
    while len(found) < 3 and time.time() < end:
        time.sleep(0.05)
    assert art.url("dyinglightgame_x64_rwdi.exe") == gameart.DISCORD_ICON % ("300", "dl2icon"), art._known
    # кэш на диске: новый запуск знает значки сразу
    again = gameart.GameArt(cdir)
    assert again.url("gmod.exe") == gameart.STEAM_ICON % ("4000", "f" * 40)
    gameart.steam_dirs, gameart.steam_icon_online = real_dirs, real_online
    print("поиск в фоне и кэш: ok")
    print("ВСЁ ПРОШЛО")


if __name__ == "__main__":
    main()
