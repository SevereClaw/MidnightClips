"""Эффекты голоса в окне клипа (работает и на Linux): ИИ-шумодав, компрессор и тембр на дорожке «Микрофон»
меняют звук в сохранённом клипе, а остальные дорожки не трогают. Проверяется по настоящему звуку в файле."""
import os
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from midnightclips import tools  # noqa: E402
from midnightclips.config import Config  # noqa: E402
from test_gif_voices import FFMPEG, loudness, wait  # noqa: E402


def band(path, low, high, track=0):
    """Громкость полосы частот (RMS) дорожки файла."""
    out = subprocess.run([FFMPEG, "-hide_banner", "-i", path, "-map", "0:a:%d" % track,
                          "-af", "highpass=f=%d,lowpass=f=%d,volumedetect" % (low, high), "-f", "null", "-"],
                         capture_output=True).stderr.decode("utf-8", "replace")
    return float(out.split("mean_volume:")[1].split("dB")[0])


def main():
    assert tools.clean_fx({"denoise": 0, "comp": 0, "tone": 0}) is None
    assert tools.clean_fx({"denoise": 3, "comp": "x"}) is None
    assert tools.clean_fx({"denoise": 3, "comp": 20, "tone": -9}) == {"denoise": 1.0, "comp": 10.0, "tone": -5.0}
    assert tools.clean_tracks([[1, 1, {"comp": 4}], [2, 0.5, {}], [3, 1, None]]) == [[1, 1.0, {"denoise": 0.0, "comp": 4.0, "tone": 0.0}], [2, 0.5], 3]
    chosen, chains = tools.pick_tracks([[1, 0.5, {"denoise": 0.8, "tone": 2}], 2], 3)
    assert chosen == [1, 2] and chains[1].startswith("arnndn=m=mc_voice.rnnn:mix=0.80,bass=") and chains[1].endswith("volume=0.500") \
        and 2 not in chains, chains
    assert os.path.isfile(tools.voice_model_source()), "нет модели ИИ-шумодава в assets"
    print("разбор эффектов: ok")

    tmp = tempfile.mkdtemp(prefix="mc_fx_")
    try:
        clip = os.path.join(tmp, "Клип.mp4")
        # «Микрофон» — голосоподобный тон 300 Гц с шумом; «Игра» — тон 1000 Гц
        subprocess.run([FFMPEG, "-loglevel", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=30",
                        "-f", "lavfi", "-i", "sine=frequency=300:sample_rate=48000",
                        "-f", "lavfi", "-i", "anoisesrc=a=0.25:c=white:r=48000",
                        "-f", "lavfi", "-i", "sine=frequency=1000:sample_rate=48000",
                        "-filter_complex", "[1][2]amix=inputs=2:normalize=0[mic];[mic]asplit[m1][m2];[m1][3]amix=inputs=2:normalize=0[all]",
                        "-t", "6", "-map", "0:v", "-map", "[all]", "-map", "[m2]", "-map", "3:a",
                        "-c:v", "libx264", "-preset", "ultrafast", "-g", "30", "-c:a", "aac", "-b:a", "192k",
                        "-metadata:s:a:0", "handler_name=Всё вместе", "-metadata:s:a:1", "handler_name=Микрофон",
                        "-metadata:s:a:2", "handler_name=Игра", clip], check=True)
        cfg = Config(os.path.join(tmp, "s.json"))
        cfg.update({"clips_dir": tmp})
        events = []
        t = tools.ClipTools(cfg, FFMPEG, os.path.join(tmp, "work"), lambda k, p: events.append((k, dict(p))))

        def save(tracks):
            events.clear()
            t.start(clip, "trim", 0.0, 6.0, tracks)
            wait(t)
            d = [p for k, p in events if k == "job_done"][-1]
            assert d["ok"] and d["path"], d
            return d["path"]

        # только микрофон: без эффектов и с ИИ-шумодавом — шум (высокие частоты) должен заметно уйти
        plain = save([1])
        clean = save([[1, 1, {"denoise": 1}]])
        noise_before, noise_after = band(plain, 6000, 12000), band(clean, 6000, 12000)
        print("шум 6–12 кГц: без шумодава %.1f дБ, с ним %.1f дБ" % (noise_before, noise_after))
        assert noise_after < noise_before - 10, "ИИ-шумодав должен убрать шум"

        # тембр «ярче»: верх громче, низ тише; «теплее» — наоборот
        bright, warm = save([[1, 1, {"tone": 5}]]), save([[1, 1, {"tone": -5}]])
        assert band(bright, 2500, 8000) > band(warm, 2500, 8000) + 6, "тембр: ярче — больше верха"
        assert band(warm, 40, 140) > band(bright, 40, 140) + 3, "тембр: теплее — больше низа"
        print("тембр: ok")

        # компрессор: громкость выравнивается — тихий голос (−20 дБ) становится громче
        quiet = os.path.join(tmp, "тихий.mp4")
        subprocess.run([FFMPEG, "-loglevel", "error", "-y", "-i", clip, "-map", "0:v", "-map", "0:a:0", "-map", "0:a:1", "-map", "0:a:2",
                        "-c:v", "copy", "-c:a", "aac", "-filter:a:1", "volume=0.1", quiet], check=True)
        events.clear()
        t.start(quiet, "trim", 0.0, 6.0, [1])
        wait(t)
        soft = [p for k, p in events if k == "job_done"][-1]["path"]
        events.clear()
        t.start(quiet, "trim", 0.0, 6.0, [[1, 1, {"comp": 10}]])
        wait(t)
        hard = [p for k, p in events if k == "job_done"][-1]["path"]
        (a,), (b,) = loudness(soft, [(1, 5)]), loudness(hard, [(1, 5)])
        print("компрессор: тихий голос %.0f → %.0f" % (a, b))
        assert b > a * 1.4, "компрессор должен поднять тихий голос"

        # микрофон с эффектами и игра без них: игра (1000 Гц) остаётся как была
        mixed_plain, mixed_fx = clip, save([[1, 1, {"denoise": 1, "comp": 4, "tone": 2}], 2])
        game_plain, game_fx = band(mixed_plain, 950, 1050), band(mixed_fx, 950, 1050)
        assert abs(game_plain - game_fx) < 2.5, ("игра не должна меняться", game_plain, game_fx)
        print("игра без изменений: ok (%.1f / %.1f дБ)" % (game_plain, game_fx))

        # послушать до сохранения: дорожка с эффектами файлом, второй раз — из кэша
        cache = os.path.join(tmp, "tracks")
        files = tools.split_tracks(FFMPEG, clip, cache)
        fx = {"denoise": 1, "comp": 0, "tone": 0}
        first = tools.fx_track(FFMPEG, files[0], cache, fx)
        assert first != files[0] and os.path.getsize(first) > 0
        assert band(first, 6000, 12000) < band(files[0], 6000, 12000) - 10
        stamp = os.path.getmtime(first)
        assert tools.fx_track(FFMPEG, files[0], cache, fx) == first and os.path.getmtime(first) == stamp
        assert tools.fx_track(FFMPEG, files[0], cache, None) == files[0]
        print("просмотр с эффектами: ok")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("ЭФФЕКТЫ ГОЛОСА: ВСЁ ХОРОШО")


if __name__ == "__main__":
    main()
