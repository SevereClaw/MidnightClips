"""Мини-заставка: плашка ложится на начало клипа, остальное видео, звук и длительность не меняются.

Запуск:  python tests/test_intro.py   (нужен ffmpeg; в интернет не ходит)
"""
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from midnightclips import intro, shinri, tools  # noqa: E402
from midnightclips.recorder import find_ffmpeg  # noqa: E402

FF = find_ffmpeg(ROOT)
ICON = os.path.join(ROOT, "assets", "icon.png")


def run(*args):
    r = subprocess.run([FF, "-hide_banner", "-loglevel", "error", "-y"] + list(args), capture_output=True)
    assert r.returncode == 0, r.stderr.decode("utf-8", "replace")
    return r.stdout.decode("utf-8", "replace"), r.stderr.decode("utf-8", "replace")


def frames(path, kind="v"):
    extra = ["-fps_mode", "passthrough"] if kind == "v" else ["-c", "copy"]
    out, err = run("-i", path, "-map", "0:" + kind, *extra, "-f", "framemd5", "-")
    rows = [[x.strip() for x in line.split(",")] for line in out.splitlines() if line and line[0] != "#"]
    return [int(r[2]) for r in rows], [r[5] for r in rows], err


def make(folder, name, seconds, bf=0, codec="libx264", skip=0.0):
    """Клип, собранный как в программе: MPEG-TS с опорным кадром раз в секунду → mp4 без перекодирования."""
    ts, path = os.path.join(folder, name + ".ts"), os.path.join(folder, name + ".mp4")
    run("-f", "lavfi", "-i", "testsrc2=s=640x360:r=30:d=%s" % seconds, "-f", "lavfi", "-i", "sine=d=%s" % seconds,
        "-f", "lavfi", "-i", "sine=900:d=%s" % seconds, "-map", "0", "-map", "1", "-map", "2", "-pix_fmt", "yuv420p",
        "-c:v", codec, "-preset", "ultrafast", "-bf", str(bf), "-g", "30", "-c:a", "aac", "-f", "mpegts", ts)
    run("-i", ts, "-ss", "%.2f" % skip, "-map", "0", "-c", "copy", "-metadata:s:a:1", "title=Игра",
        "-metadata:s:a:1", "handler_name=Игра", "-movflags", "+faststart", path)
    return path


def put_intro(path, card):
    info = tools.media_info(FF, path)
    intro.draw_card(card, info["h"], "Северный Коготь ✨", ICON, "Shinri Trial · Garry's Mod", "Шуичи Сайхара", ICON,
                    ICON, info["w"])
    intro.add(FF, path, card, info, ["-metadata:s:a:1", "title=Игра", "-metadata:s:a:1", "handler_name=Игра"])


def check_video(folder):
    card = os.path.join(folder, "card.png")
    for name, seconds, bf, skip in (("простой", 9, 0, 0.0), ("с B-кадрами, звук раньше", 9, 2, 1.37), ("короткий", 4, 0, 0.0)):
        path = make(folder, name, seconds, bf, skip=skip)
        v0, a0, t0 = frames(path), frames(path, "a"), tools.audio_tracks(FF, path)
        put_intro(path, card)
        v1, a1, t1 = frames(path), frames(path, "a"), tools.audio_tracks(FF, path)
        assert not v1[2], v1[2]
        assert len(v0[1]) == len(v1[1]), (name, len(v0[1]), len(v1[1]))
        drift = max(abs(x - y) for x, y in zip(v0[0], v1[0]))
        assert drift <= 1, (name, "кадры сдвинулись", drift)
        changed = [x != y for x, y in zip(v0[1], v1[1])]
        assert any(changed[30:60]), (name, "заставки не видно")
        if seconds > 6:
            assert not any(changed[180:]), (name, "изменилось видео после заставки")
        assert a0[1] == a1[1] and t0 == t1, (name, "звук изменился", t0, t1)
        print("%s: %d кадров, заставка на первых %d" % (name, len(changed), sum(changed)))
    left = [f for f in os.listdir(folder) if f.endswith(intro.TMP)]
    assert not left, left


def check_skip(folder):
    """Заставку сделать нельзя — файл не тронут."""
    card = os.path.join(folder, "card.png")
    for name, seconds, codec in (("hevc", 6, "libx265"), ("крошечный", 2, "libx264")):
        path = make(folder, name, seconds, codec=codec)
        before = open(path, "rb").read()
        try:
            put_intro(path, card)
            raise AssertionError(name + ": ожидался отказ")
        except intro.Skip as e:
            print("%s: %s" % (name, e))
        assert open(path, "rb").read() == before


def check_card(folder):
    card = os.path.join(folder, "card.png")
    w, h = intro.draw_card(card, 1080, "Ы" * 90, "", "Очень длинное название игры " * 5, "", "", ICON, 608)
    assert w <= 608 and h < 200, (w, h)
    assert intro.clean_text("𝓝eko ✨🐾  Box\u200b") == "Neko Box"
    try:
        intro.draw_card(card, 1080)
        raise AssertionError("пустая плашка")
    except intro.Skip:
        pass


def check_profile(folder):
    from unittest import mock
    png = open(ICON, "rb").read()
    asked = []

    class Reply:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self, n=-1): return png

    def fake(req, timeout=0):
        asked.append(req.full_url)
        return Reply()
    user = {"id": "80351110224678912", "username": "neko", "global_name": "Неко", "avatar": "a" * 32}
    with mock.patch("urllib.request.urlopen", fake):
        p = intro.Profile(folder)
        assert p.name == "" and p.avatar == "" and not p.fresh
        p.remember(None)
        p.remember(user)
        p.remember(user)
        assert p.name == "Неко" and p.avatar and p.fresh and len(asked) == 1, asked
        p = intro.Profile(folder)                 # Discord закрыт — помним с прошлого раза
        assert p.name == "Неко" and p.avatar
        p.remember(dict(user, avatar=None))
        assert "/embed/avatars/" in asked[-1], asked
    with mock.patch("urllib.request.urlopen", side_effect=OSError("нет сети")):
        p.remember({"id": "99", "username": "other", "avatar": "b" * 32})
        assert p.name == "other" and p.avatar == "" and not p.fresh   # чужая аватарка не показывается


def check_shinri(folder):
    from unittest import mock
    match = lambda ident, start, end, who, **kw: dict(
        {"id": ident, "state": "ended", "startedAt": start * 1000, "endedAt": end and end * 1000,
         "players": [{"playerId": 7, "character": who, "characterId": "character3_1"},
                     {"playerId": 8, "character": "Чужой", "characterId": "character1_1"}]}, **kw)
    items = [match(3, 5000, None, "Идёт сейчас", state="started"), match(2, 2000, 3000, "Второй"), match(1, 100, 1000, "Первый")]
    assert shinri.pick(items, "7", 5100, 5160)[0] == "Идёт сейчас"
    assert shinri.pick(items, "7", 2500, 2560)[0] == "Второй"
    assert shinri.pick(items, "7", 1100, 1200) is None             # между матчами
    assert shinri.pick(items, "9", 2500, 2560) is None             # в матче не играл
    assert shinri.pick([match(4, 100, 900, "X", state="cancelled")], "7", 200, 260) is None
    assert shinri.pick(items, "7", 5000 + 10 * 3600, 5060 + 10 * 3600) is None
    assert shinri.is_gmod("gmod.exe") and shinri.is_gmod("Garry's Mod") and not shinri.is_gmod("P3R.exe")
    assert shinri.FACES["character3_1"] == "shuichi_1" and shinri.FACES["character2_13"] == "byakuya_2"
    with mock.patch.dict(os.environ, {"APPDATA": folder, "LOCALAPPDATA": ""}):
        assert shinri.tracker_uid() == ("", "")
        os.makedirs(os.path.join(folder, shinri.TRACKER))
        for data, want in (({"selfUid": 123}, ("123", shinri.SITE)), ({"selfUid": None}, ("", "")), ([], ("", "")),
                           ({"selfUid": 1, "selfUidGlobal": 2, "lastSite": "global"}, ("2", shinri.GLOBAL_SITE))):
            with open(os.path.join(folder, shinri.TRACKER, "settings.json"), "w") as f:
                json.dump(data, f)
            assert shinri.tracker_uid() == want, (data, shinri.tracker_uid())


if __name__ == "__main__":
    for check in (check_card, check_profile, check_shinri, check_skip, check_video):
        with tempfile.TemporaryDirectory(prefix="mc_intro_") as tmp:
            check(tmp)
    print("ВСЁ ПРОШЛО")
