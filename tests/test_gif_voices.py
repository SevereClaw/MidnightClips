"""Проверка GIF из отрезка и громкости друзей из Discord (работает и на Linux).

Громкость друга: там, где он говорит, звук Discord в клипе тише; выключенный — тишина; где говорят
двое — тише из двух. Проверяется по настоящему звуку в сохранённом файле."""
import array
import math
import os
import shutil
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from midnightclips import tools  # noqa: E402
from midnightclips.config import Config  # noqa: E402
from midnightclips.library import Library  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FFMPEG = os.path.join(ROOT, "ffmpeg.exe") if os.path.isfile(os.path.join(ROOT, "ffmpeg.exe")) else shutil.which("ffmpeg")


def wait(t):
    end = time.time() + 300
    while t.busy:
        assert time.time() < end, "работа не закончилась"
        time.sleep(0.05)


def loudness(path, windows):
    """Громкость (RMS) первой дорожки файла в окнах [(с, по)]."""
    raw = subprocess.run([FFMPEG, "-loglevel", "error", "-i", path, "-map", "0:a:0", "-ac", "1", "-ar", "8000",
                          "-f", "s16le", "-"], capture_output=True, check=True).stdout
    samples = array.array("h")
    samples.frombytes(raw[:len(raw) // 2 * 2])
    if sys.byteorder != "little":
        samples.byteswap()
    out = []
    for a, b in windows:
        part = samples[int(a * 8000):int(b * 8000)]
        out.append(math.sqrt(sum(x * x for x in part) / max(1, len(part))))
    return out


def main():
    # Громкость по времени: тише из двух, 100% не попадает, промежутки одной громкости склеиваются
    lv = tools.voice_levels([(1, 3, 0.3), (2, 4, 1.0), (10, 11, 0.5), (11.2, 12, 0.5)], pad=0)
    assert lv == [(1, 3, 0.3), (10, 12, 0.5)], lv
    assert tools.voice_levels([(0, 1, 1.0)]) == []
    assert tools.voice_levels([(5, 6)], pad=0) == [(5, 6, 0.0)]          # старый вид: фраза выключенного друга
    f = tools.gate_filter([(1, 2, 0.3), (3, 4, 0.0)], offset=0.5, pad=0)
    assert f == "volume=0:enable='between(t,2.500,3.500)',volume=0.3:enable='between(t,0.500,1.500)'", f
    print("громкость по времени: ok")

    tmp = tempfile.mkdtemp(prefix="mc_gif_")
    clip = os.path.join(tmp, "Клип.mp4")
    # клип: видео, общая дорожка и отдельная «Discord» — ровный тон, чтобы мерить громкость
    subprocess.run([FFMPEG, "-loglevel", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=1280x720:rate=30",
                    "-f", "lavfi", "-i", "sine=frequency=500:sample_rate=48000", "-f", "lavfi",
                    "-i", "sine=frequency=500:sample_rate=48000", "-t", "8", "-map", "0:v", "-map", "1:a", "-map", "2:a",
                    "-c:v", "libx264", "-preset", "ultrafast", "-g", "30", "-c:a", "aac",
                    "-metadata:s:a:0", "handler_name=Всё вместе", "-metadata:s:a:1", "handler_name=Discord", clip], check=True)
    assert tools.audio_tracks(FFMPEG, clip) == ["Всё вместе", "Discord"], tools.audio_tracks(FFMPEG, clip)

    cfg = Config(os.path.join(tmp, "s.json"))
    cfg.update({"clips_dir": tmp, "discord_limit_mb": 10})
    lib = Library(cfg, FFMPEG, os.path.join(tmp, "cache"))
    # пометки клипа: громкость друзей хранится, 100% не хранится
    assert lib.set_voices_vol(clip, {"Вася": 0.3, "Петя": 1.0, "": 0.5})
    assert lib.marks_of(clip).get("voices_vol") == {"Вася": 0.3}, lib.marks_of(clip)
    assert lib.set_voices_vol(clip, {})
    assert "voices_vol" not in lib.marks_of(clip)
    print("пометки: ok")

    events = []
    t = tools.ClipTools(cfg, FFMPEG, os.path.join(tmp, "work"), lambda k, p: events.append((k, dict(p))))

    def done():
        return [p for k, p in events if k == "job_done"][-1]

    # Вася (30%) говорит 1–3, Петя (100%) — 2.5–4 (вместе: тише из двух), Коля выключен — 5–6
    gate = {1: [(1, 3, 0.3), (2.5, 4, 1.0), (5, 6, 0.0)]}
    t.start(clip, "trim", 0.0, 8.0, None, None, gate)
    wait(t)
    d = done()
    assert d["ok"] and d["path"], d
    base, vasya, both, petya, kolya, after = loudness(d["path"], [(0.2, 0.7), (1.4, 2.2), (2.7, 2.8), (3.4, 3.8),
                                                                    (5.3, 5.7), (6.5, 7.5)])
    print("громкость: до %.0f · Вася %.0f · вместе %.0f · Петя %.0f · Коля %.0f · после %.0f" % (
        base, vasya, both, petya, kolya, after))
    assert base > 1000 and abs(after - base) / base < 0.15
    assert 0.22 < vasya / base < 0.38, "Вася должен звучать на 30%"
    assert 0.22 < both / base < 0.38, "вместе — тише из двух"
    assert abs(petya - base) / base < 0.15, "Петя — как есть"
    assert kolya / base < 0.02, "Коля выключен"
    print("громкость друзей в клипе: ok")

    # GIF из отрезка: укладывается в предел, это анимация, лежит рядом с клипом
    events.clear()
    t.start(clip, "gif", 1.0, 4.0)
    wait(t)
    d = done()
    assert d["ok"] and d["path"].endswith("(GIF).gif") and os.path.isfile(d["path"]), d
    info = subprocess.run([FFMPEG, "-hide_banner", "-i", d["path"]], capture_output=True).stderr.decode("utf-8", "replace")
    assert "Video: gif" in info and "480x270" in info, info
    size = os.path.getsize(d["path"])
    assert size <= 10 * 1024 * 1024
    print("GIF: ok (%.1f МБ)" % (size / 1048576))

    # не влезает в предел — делается меньше
    cfg.update({"discord_limit_mb": 1})
    noisy = os.path.join(tmp, "Шум.mp4")
    subprocess.run([FFMPEG, "-loglevel", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=1280x720:rate=30",
                    "-vf", "noise=alls=60:allf=t", "-t", "6", "-c:v", "libx264", "-preset", "ultrafast", noisy], check=True)
    events.clear()
    t.start(noisy, "gif", 0.0, 6.0)
    wait(t)
    d = done()
    stages = [p.get("stage") for k, p in events if k == "job"]
    if d["ok"]:
        assert os.path.getsize(d["path"]) <= 1024 * 1024 and "Делаю GIF поменьше…" in stages, (d, stages)
        print("GIF поменьше: ok (%.2f МБ)" % (os.path.getsize(d["path"]) / 1048576))
    else:
        assert "покороче" in d["text"], d
        print("GIF поменьше: не влез даже самый лёгкий — понятная ошибка: ok")
    assert not [n for n in os.listdir(tmp) if n.endswith(".part.gif")], "остался недоделанный файл"

    # длинный отрезок — понятная ошибка
    long_clip = os.path.join(tmp, "Длинный.mp4")
    subprocess.run([FFMPEG, "-loglevel", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=320x240:rate=10", "-t", "40",
                    "-c:v", "libx264", "-preset", "ultrafast", long_clip], check=True)
    events.clear()
    t.start(long_clip, "gif")
    wait(t)
    d = done()
    assert not d["ok"] and "до 30 секунд" in d["text"], d
    print("длинный отрезок: ok")

    shutil.rmtree(tmp, ignore_errors=True)
    print("ВСЁ ХОРОШО")


if __name__ == "__main__":
    main()
