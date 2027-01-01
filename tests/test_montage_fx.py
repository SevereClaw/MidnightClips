"""Монтаж: замедление, приближение, плавные переходы и музыка, которая тише под голос.

Запуск:  python tests/test_montage_fx.py   (работает и на Linux)
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from midnightclips import tools  # noqa: E402
from midnightclips.recorder import find_ffmpeg  # noqa: E402

FF = find_ffmpeg(ROOT)


def ff(*args):
    done = subprocess.run([FF, "-hide_banner", "-y"] + [str(a) for a in args], capture_output=True)
    assert done.returncode == 0, done.stderr.decode("utf-8", "replace")[-1500:]
    return done


def level(path, a, b, freq):
    """Средняя громкость одной частоты на отрезке, дБ."""
    text = ff("-ss", a, "-t", b - a, "-i", path, "-map", "0:a:0", "-af",
              "bandpass=f=%d:width_type=h:w=40,bandpass=f=%d:width_type=h:w=40,volumedetect" % (freq, freq),
              "-f", "null", "-").stderr.decode("utf-8", "replace")
    return float(re.search(r"mean_volume: (-?[\d.]+) dB", text).group(1))


def pixel(path, t, x=0.5, y=0.5):
    """Цвет точки кадра (R, G, B)."""
    raw = ff("-loglevel", "error", "-ss", t, "-i", path, "-frames:v", "1", "-vf",
             "crop=8:8:(iw-8)*%s:(ih-8)*%s,scale=1:1" % (x, y), "-f", "rawvideo", "-pix_fmt", "rgb24", "-").stdout
    return tuple(raw[:3])


def frames(path):
    text = ff("-i", path, "-map", "0:v", "-f", "null", "-").stderr.decode("utf-8", "replace")
    return int(re.findall(r"frame=\s*(\d+)", text)[-1])


def main():
    work = tempfile.mkdtemp(prefix="mc_fx_")
    done, result = threading.Event(), {}

    def event(kind, payload):
        if kind == "job_done":
            result.clear()
            result.update(payload)
            done.set()
    tool = tools.ClipTools({"bitrate_mbps": 8}, FF, os.path.join(work, "tmp"), event)

    def join(name, pieces, opts=None, ok=True):
        done.clear()
        out = os.path.join(work, name + ".mp4")
        assert tool.montage(pieces, out, opts)
        assert done.wait(120), "склейка не закончилась"
        assert result["ok"] is ok, result
        return out

    def length(path, want):
        got = tools.media_info(FF, path)["duration"]
        assert abs(got - want) < 0.06, (path, got, want)

    try:
        enc = ["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac"]
        red, blue = os.path.join(work, "red.mp4"), os.path.join(work, "blue.mp4")
        # красный: в правом нижнем углу зелёный квадрат, звук 400 Гц
        ff("-f", "lavfi", "-i", "color=red:s=640x360:r=30:d=6,drawbox=x=480:y=270:w=160:h=90:color=lime:t=fill",
           "-f", "lavfi", "-i", "sine=400:sample_rate=48000:d=6", *enc, red)
        ff("-f", "lavfi", "-i", "color=blue:s=640x360:r=30:d=6", "-f", "lavfi", "-i", "sine=900:sample_rate=48000:d=6", *enc, blue)

        # замедление вдвое и вчетверо, ускорение; высота звука прежняя
        for speed, want in ((0.5, 4.0), (0.25, 8.0), (2, 1.0)):
            out = join("speed%s" % speed, [{"path": red, "start": 1, "end": 3, "tracks": None, "speed": speed}])
            length(out, want)
            assert abs(frames(out) - want * 30) <= 1, frames(out)
            assert level(out, 0.2, want - 0.2, 400) > level(out, 0.2, want - 0.2, int(400 * speed) if speed != 1 else 900) + 15
        print("скорость: ok", flush=True)

        # приближение в угол с квадратом: он занимает весь кадр; в центре — только красный
        corner = join("zoom", [{"path": red, "start": 0, "end": 1, "tracks": None, "zoom": 4, "cx": 1, "cy": 1}])
        r, g, _b = pixel(corner, 0.5, 0.1, 0.1)
        assert g > 200 and r < 60, (r, g)
        middle = join("zoom2", [{"path": red, "start": 0, "end": 1, "tracks": None, "zoom": 2}])
        r, g, _b = pixel(middle, 0.5, 0.98, 0.98)
        assert r > 200 and g < 60, (r, g)
        info = tools.media_info(FF, corner)
        assert (info["w"], info["h"]) == (640, 360), info
        print("приближение: ok", flush=True)

        # переход: ролик короче на его длину, посередине — смесь цветов; разрезанный клип — без перехода
        cut = [{"path": red, "start": 0, "end": 1, "tracks": None}, {"path": red, "start": 1, "end": 2, "tracks": None, "speed": 0.5},
               {"path": blue, "start": 0, "end": 2, "tracks": None}, {"path": red, "start": 4, "end": 6, "tracks": None}]
        out = join("fade", cut, {"fade": 0.5})
        length(out, 1 + 2 + 2 + 2 - 1.0)
        r, _g, b = pixel(out, 2.75)
        assert 60 < r < 200 and 60 < b < 200, (r, b)
        assert pixel(out, 1.0)[0] > 200 and pixel(out, 3.5)[2] > 200 and pixel(out, 5.5)[0] > 200
        assert level(out, 3.1, 3.9, 900) > level(out, 3.1, 3.9, 400) + 15, "звук разошёлся с картинкой"
        length(join("nofade", cut), 7)
        print("переходы: ok", flush=True)

        # виды переходов: что в кадре через четверть и три четверти пути (точки: слева, посередине, справа)
        two = [{"path": red, "start": 0, "end": 2, "tracks": None}, {"path": blue, "start": 0, "end": 2, "tracks": None}]
        R, B = (254, 0, 0), (0, 0, 254)
        look = {   # те же формулы рисуют переход в просмотре (mvPaint в ui/app.js)
            "fade": [[(190, 0, 63)] * 3, [(63, 0, 190)] * 3], "fadeblack": [[(0, 0, 0)] * 3, [(0, 0, 185)] * 3],
            "fadewhite": [[(255, 255, 255)] * 3, [(70, 70, 255)] * 3], "slideleft": [[R, R, B], [R, B, B]], "slideup": [[R] * 3, [B] * 3],
            "wipeleft": [[R, R, B], [R, B, B]], "circleopen": [[R] * 3, [B] * 3], "zoomin": [[R] * 3, [(127, 0, 127)] * 3]}
        assert set(look) == set(tools.TRANSITIONS)
        for kind, want in look.items():
            out = join("tr_" + kind, two, {"fade": 0.8, "kind": kind})
            length(out, 3.2)
            assert pixel(out, 0.5)[0] > 200 and pixel(out, 2.7)[2] > 200, kind
            for t, row in zip((1.4, 1.8), want):
                got = [pixel(out, t, x, 0.3) for x in (0.1, 0.5, 0.9)]
                assert all(abs(g - w) < 25 for a, b in zip(got, row) for g, w in zip(a, b)), (kind, t, got, row)

        # свой переход на стыке важнее общего, «none» его убирает, разрез клипа со своим переходом — с переходом
        out = join("own", [two[0], dict(two[1], tr="slideleft", td=0.4), dict(two[0], tr="none"), dict(two[0], start=2, end=4, tr="fadeblack")], {"fade": 0.8})
        length(out, 8 - 0.4 - 0.8)
        length(join("own2", [two[0], dict(two[1], tr="circleopen")]), 4 - tools.JOINT_FADE)
        assert tools.clean_piece_fx({"tr": "rm -rf", "td": 5}) == {} and tools.clean_montage_opts({"kind": "x"})["kind"] == "fade"
        assert tools.clean_piece_fx({"tr": "none", "td": 1}) == {"tr": "none"}
        print("виды переходов: ok", flush=True)

        # музыка короче ролика (повторяется) и тише, пока в микрофон говорят (2–4 с)
        game = os.path.join(work, "game.mp4")
        ff("-f", "lavfi", "-i", "color=gray:s=320x180:r=30:d=8", "-f", "lavfi", "-i",
           "sine=500:sample_rate=48000:d=8,volume='between(t,2,4)':eval=frame", "-f", "lavfi", "-i", "sine=1300:sample_rate=48000:d=8",
           "-filter_complex", "[1:a]asplit=2[m1][m2];[2:a]asplit=2[g1][g2];[m1][g1]amix=2:normalize=0[all]",
           "-map", "0:v", "-map", "[all]", "-map", "[m2]", "-map", "[g2]", "-metadata:s:a:0", "handler_name=Всё вместе",
           "-metadata:s:a:1", "handler_name=Микрофон", "-metadata:s:a:2", "handler_name=Игра", *enc, game)
        song = os.path.join(work, "Песня 'a', б.mp3")
        ff("-f", "lavfi", "-i", "sine=3000:sample_rate=44100:d=3", song)
        piece = [{"path": game, "start": 0, "end": 8, "tracks": None}]
        out = join("music", piece, {"music": song, "music_vol": 0.5, "duck": True})
        length(out, 8)
        free, talk, later = level(out, 0.5, 1.8, 3000), level(out, 2.5, 3.8, 3000), level(out, 5, 6, 3000)
        print("музыка: %.1f дБ, под голос %.1f, после %.1f" % (free, talk, later), flush=True)
        assert talk < free - 6 and abs(later - free) < 2
        assert level(out, 7.8, 8, 3000) < free - 6, "музыка должна затихать в конце"
        out = join("music2", piece, {"music": song, "music_vol": 0.5, "duck": False})
        assert abs(level(out, 2.5, 3.8, 3000) - level(out, 0.5, 1.8, 3000)) < 2
        assert level(out, 2.5, 3.8, 500) > level(out, 0.5, 1.8, 500) + 15, "голос на месте"
        join("music3", [dict(cut[0]), dict(cut[2])], {"music": song, "duck": True, "fade": 1})   # клипы без отдельных дорожек
        join("music4", [piece[0], cut[2], dict(piece[0], speed=0.5)], {"music": song, "duck": True, "fade": 1})
        join("lost", piece, {"music": song + ".нет"}, ok=False)
        assert "не найден" in result["text"], result

        # монтаж из старой версии — список; мусор отбрасывается; музыку можно только выбранную
        import main as program
        old = program.App.clean_montage([{"path": red, "a": 1, "b": 2}])
        assert old["pieces"][0] == {"path": red, "name": "", "a": 1.0, "b": 2.0, "tracks": None} and old["opts"]["fade"] == 0
        new = program.App.clean_montage({"pieces": [{"path": red, "speed": 99, "zoom": "x"}, 5, {}], "opts": {"fade": float("nan")}})
        assert len(new["pieces"]) == 1 and new["pieces"][0]["speed"] == 4 and "zoom" not in new["pieces"][0]
        json.dumps(new, allow_nan=False)
        app = program.App.__new__(program.App)
        app.music = {song}
        assert app.montage_opts({"music": song})["music"] == song and not app.montage_opts({"music": red})["music"]
        print("МОНТАЖ, ЭФФЕКТЫ: ВСЁ ПРОШЛО", flush=True)
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
