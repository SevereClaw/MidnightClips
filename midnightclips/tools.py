"""Обрезка, сжатие под лимит Discord и отправка клипа по вебхуку (файлом или ссылкой из своего хранилища)."""
import hashlib
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid

from . import APP_NAME, __version__, cloud
from .config import resource_dir

NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0
# шкала, волна и дорожки готовятся, пока клип уже играет (а рядом может идти игра) — с пониженным приоритетом
CALM = NO_WINDOW | 0x00004000 if sys.platform == "win32" else 0
WEBHOOK_RE = re.compile(r"^https://(?:[a-z]+\.)?discord(?:app)?\.com/api/(?:v\d+/)?webhooks/\d+/[\w-]+", re.I)


class Fail(Exception):
    """Ошибка с понятным пользователю текстом."""


def probe(ffmpeg, path):
    """(длительность в секундах, кадров в секунду, высота)."""
    try:
        result = subprocess.run([ffmpeg, "-hide_banner", "-i", path], stdin=subprocess.DEVNULL,
                                stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=30,
                                creationflags=NO_WINDOW)
    except (OSError, subprocess.SubprocessError):
        raise Fail("Не удалось прочитать клип.")
    text = result.stderr.decode("utf-8", "replace")
    found = re.search(r"Duration: (\d+):(\d+):(\d+(?:\.\d+)?)", text)
    if not found:
        raise Fail("Не удалось прочитать клип.")
    duration = int(found.group(1)) * 3600 + int(found.group(2)) * 60 + float(found.group(3))
    fps = re.search(r"Video:.*?(\d+(?:\.\d+)?) fps", text)
    size = re.search(r"Video:.*?\b(\d{2,5})x(\d{2,5})\b", text)
    return duration, float(fps.group(1)) if fps else 30.0, int(size.group(2)) if size else 1080


def media_info(ffmpeg, path):
    """Всё, что нужно для склейки: длительность, частота кадров, размер кадра и число звуковых дорожек."""
    try:
        result = subprocess.run([ffmpeg, "-hide_banner", "-i", path], stdin=subprocess.DEVNULL,
                                stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=30,
                                creationflags=NO_WINDOW)
    except (OSError, subprocess.SubprocessError):
        raise Fail("Не удалось прочитать клип %s." % os.path.basename(path))
    text = result.stderr.decode("utf-8", "replace")
    found = re.search(r"Duration: (\d+):(\d+):(\d+(?:\.\d+)?)", text)
    video = re.search(r"Stream #\d+:\d+.*?Video:.*", text)
    if not found or not video:
        raise Fail("Не удалось прочитать клип %s." % os.path.basename(path))
    line = video.group(0)
    size = re.search(r"\b(\d{2,5})x(\d{2,5})\b", line)
    fps = re.search(r"(\d+(?:\.\d+)?) fps", line)
    return {
        "duration": int(found.group(1)) * 3600 + int(found.group(2)) * 60 + float(found.group(3)),
        "fps": float(fps.group(1)) if fps else 30.0,
        "w": int(size.group(1)) if size else 1920,
        "h": int(size.group(2)) if size else 1080,
        "audio": len(re.findall(r"Stream #\d+:\d+.*?Audio:", text)),
    }


def film_strip(ffmpeg, path, cache_dir, count=24, height=56):
    """Полоса кадров для шкалы в окне клипа: count кадров подряд одной картинкой (data-URL JPEG).
    Берутся только опорные кадры — даже часовая запись разбирается за пару секунд."""
    import base64
    try:
        stat = os.stat(path)
    except OSError:
        return None
    key = hashlib.sha1(("%s|%d|%d|%d|%d" % (path, stat.st_mtime_ns, stat.st_size, count, height)).encode("utf-8")).hexdigest()[:20]
    os.makedirs(cache_dir, exist_ok=True)
    jpg = os.path.join(cache_dir, key + ".jpg")
    if not os.path.isfile(jpg):
        try:
            duration = media_info(ffmpeg, path)["duration"]
        except Fail:
            return None
        rate = max(0.001, count / max(0.5, duration))
        args = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-threads", "2", "-skip_frame", "nokey", "-i", path, "-an",
                "-vf", "fps=%.5f,scale=-2:%d,tile=%dx1" % (rate, height, count), "-frames:v", "1", "-q:v", "6", jpg + ".tmp.jpg"]
        try:
            subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True, timeout=90, creationflags=CALM)
            os.replace(jpg + ".tmp.jpg", jpg)
        except (OSError, subprocess.SubprocessError):
            return None
        now = time.time()
        for name in os.listdir(cache_dir):   # старые полосы не копим
            old = os.path.join(cache_dir, name)
            try:
                if now - os.path.getmtime(old) > 7 * 86400:
                    os.remove(old)
            except OSError:
                pass
    try:
        with open(jpg, "rb") as f:
            return {"image": "data:image/jpeg;base64," + base64.b64encode(f.read()).decode("ascii"), "count": count}
    except OSError:
        return None


def wave_peaks(ffmpeg, path, cache_dir, count=800):
    """Громкость общей дорожки по времени для звуковой волны на шкале: count чисел 0..1 (пик в каждом отрезке).
    Звук разбирается в 2000 Гц моно — часовая запись читается за несколько секунд. Результат кэшируется."""
    import array
    import math
    try:
        stat = os.stat(path)
    except OSError:
        return None
    key = hashlib.sha1(("wave|%s|%d|%d|%d" % (path, stat.st_mtime_ns, stat.st_size, count)).encode("utf-8")).hexdigest()[:20]
    os.makedirs(cache_dir, exist_ok=True)
    cached = os.path.join(cache_dir, key + ".json")
    try:
        with open(cached, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        pass
    args = [ffmpeg, "-hide_banner", "-loglevel", "error", "-i", path, "-vn", "-map", "0:a:0?", "-ac", "1", "-ar", "2000",
            "-f", "s16le", "-"]
    try:
        raw = subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True, timeout=120, creationflags=CALM).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    samples = array.array("h")
    samples.frombytes(raw[:len(raw) // 2 * 2])
    if sys.byteorder != "little":
        samples.byteswap()
    total = len(samples)
    if total < count:
        return None   # нет звука или он совсем короткий
    peaks = []
    for i in range(count):
        part = samples[i * total // count:(i + 1) * total // count]
        peaks.append(max(max(part), -min(part)) / 32768.0 if part else 0.0)
    # громкость в децибелах, чтобы тихие места тоже было видно: −48 дБ и тише — ноль
    out = [round(max(0.0, 1 + 20 * math.log10(p) / 48), 3) if p > 0 else 0.0 for p in peaks]
    result = {"peaks": out}
    try:
        with open(cached + ".tmp", "w", encoding="utf-8") as f:
            json.dump(result, f)
        os.replace(cached + ".tmp", cached)
    except OSError:
        pass
    return result


def video_codec(ffmpeg, path):
    """Формат видео в файле: h264, hevc... (пусто — не удалось узнать)."""
    try:
        text = subprocess.run([ffmpeg, "-hide_banner", "-i", path], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                              stderr=subprocess.PIPE, timeout=30, creationflags=NO_WINDOW).stderr.decode("utf-8", "replace")
    except (OSError, subprocess.SubprocessError):
        return ""
    found = re.search(r"Video: (\w+)", text)
    return found.group(1).lower() if found else ""


def audio_tracks(ffmpeg, path):
    """Названия звуковых дорожек файла по порядку. У клипа с отдельными дорожками первая — «всё вместе»."""
    try:
        text = subprocess.run([ffmpeg, "-hide_banner", "-i", path], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                              stderr=subprocess.PIPE, timeout=30, creationflags=NO_WINDOW).stderr.decode("utf-8", "replace")
    except (OSError, subprocess.SubprocessError):
        return []
    names, current = [], None
    for line in text.splitlines():
        if re.match(r"\s*Stream #0:\d+", line):
            current = None
            if "Audio:" in line:
                names.append("")
                current = len(names) - 1
        elif current is not None and not names[current]:
            found = re.match(r"\s*(?:handler_name|title)\s*:\s*(.+)", line)
            if found and found.group(1).strip() not in ("SoundHandler", ""):
                names[current] = found.group(1).strip()
    return [name or "Дорожка %d" % (i + 1) for i, name in enumerate(names)]


def voice_levels(spans, pad=0.12, gap=0.3):
    """Громкость звука Discord по времени: spans — фразы друзей [(начало, конец)] (такой друг выключен)
    или [(начало, конец, громкость)]. Discord отдаёт всех одним потоком, поэтому там, где говорят двое,
    звучит громкость тише из двух. Возвращает [(начало, конец, громкость)] только там, где она не 100%;
    короткие промежутки (меньше gap) между кусками одной громкости заполняются — выражение короче."""
    items = []
    for sp in spans or []:
        try:
            a, b = float(sp[0]) - pad, float(sp[1]) + pad
            v = max(0.0, min(2.0, float(sp[2]))) if len(sp) > 2 else 0.0
        except (TypeError, ValueError, IndexError):
            continue
        if b > a:
            items.append((a, b, round(v, 3)))
    if not items:
        return []
    cuts = sorted({x for a, b, _v in items for x in (a, b)})
    out = []
    for a, b in zip(cuts, cuts[1:]):
        active = [v for x, y, v in items if x < b and a < y]
        if not active:
            continue
        v = min(active)
        if abs(v - 1) < 0.001:
            continue
        if out and out[-1][2] == v and a - out[-1][1] < gap:
            out[-1][1] = b
        else:
            out.append([a, b, v])
    return [tuple(x) for x in out]


def gate_filter(spans, offset=0.0, pad=0.12):
    """Фильтр ffmpeg с громкостью Discord по фразам друзей (см. voice_levels): выключенный друг — тишина,
    у остальных — своя громкость. offset — с какой секунды клипа начинается обрезка (время в фильтре идёт
    от неё). Пусто — менять нечего."""
    by_vol, count = {}, 0
    for a, b, v in voice_levels(spans, pad):
        if b - offset <= 0 or count >= 400:
            continue
        by_vol.setdefault(v, []).append("between(t,%.3f,%.3f)" % (max(0.0, a - offset), b - offset))
        count += 1
    return ",".join("volume=%s:enable='%s'" % (("%.3f" % v).rstrip("0").rstrip(".") or "0", "+".join(parts))
                    for v, parts in sorted(by_vol.items()))


CLEAN_VOICE = "Голос без эффекта"   # дорожка-запаска: голос до Steal Your Voice, в «Всё вместе» не входит


def extra_tracks(names):
    """Номера дорожек, которых нет в общей («Всё вместе»): чистый голос без эффекта."""
    return {i for i, name in enumerate(names) if i > 0 and name == CLEAN_VOICE}


# ИИ-шумодав для голоса в клипе: модель RNNoise (см. assets/voice.rnnn.txt). ffmpeg запускается в папке
# работ — туда модель и копируется под коротким именем: путь с «C:» в описании фильтров пришлось бы экранировать.
VOICE_MODEL = "mc_voice.rnnn"


def voice_model_source():
    return os.path.join(resource_dir(), "assets", "voice.rnnn")


def put_voice_model(folder):
    """Положить модель шумодава в папку, где запускается ffmpeg."""
    dst = os.path.join(folder, VOICE_MODEL)
    if not os.path.isfile(dst):
        os.makedirs(folder, exist_ok=True)
        with open(voice_model_source(), "rb") as src, open(dst + ".part", "wb") as out:
            out.write(src.read())
        os.replace(dst + ".part", dst)


def clean_fx(fx):
    """Эффекты голоса из интерфейса: denoise 0..1 (сила ИИ-шумодава), comp 0..10 (компрессор), tone -5..5
    (тембр: минус — теплее, плюс — ярче). Всё по нулям или мусор — None."""
    if not isinstance(fx, dict):
        return None
    try:
        out = {"denoise": round(max(0.0, min(1.0, float(fx.get("denoise") or 0))), 2),
               "comp": round(max(0.0, min(10.0, float(fx.get("comp") or 0))), 1),
               "tone": round(max(-5.0, min(5.0, float(fx.get("tone") or 0))), 1)}
    except (TypeError, ValueError):
        return None
    return out if any(abs(v) >= 0.01 for v in out.values()) else None


def fx_filter(fx):
    """Цепочка ffmpeg для эффектов голоса: шумодав → тембр → компрессор (как у микрофона в Steal Your Voice)."""
    fx = clean_fx(fx)
    if not fx:
        return ""
    parts = []
    if fx["denoise"] >= 0.01:
        parts.append("arnndn=m=%s:mix=%.2f" % (VOICE_MODEL, fx["denoise"]))
    if abs(fx["tone"]) >= 0.01:   # теплее — больше низа и меньше верха, ярче — наоборот
        parts.append("bass=g=%.1f:f=180,treble=g=%.1f:f=3500" % (-fx["tone"] * 1.2, fx["tone"] * 1.6))
    if fx["comp"] >= 0.01:   # 0–10, как ручка компрессора в Voicemeeter: сильнее — ниже порог и больше сжатие
        c = fx["comp"]
        parts.append("acompressor=threshold=%.4f:ratio=%.1f:attack=8:release=120:makeup=%.3f" % (
            10 ** ((-8 - c * 2.2) / 20.0), 1 + c * 0.8, 10 ** (c * 0.9 / 20.0)))
    return ",".join(parts)


def clean_tracks(tracks):
    """Выбор дорожек из интерфейса: номер дорожки, [номер, громкость 0..2] или [номер, громкость, эффекты голоса].
    Мусор отбрасывается. None — звук как есть."""
    if tracks is None:
        return None
    out = []
    for t in list(tracks)[:32]:
        try:
            if isinstance(t, (list, tuple)):
                n, v = int(t[0]), max(0.0, min(2.0, float(t[1])))
                fx = clean_fx(t[2]) if len(t) > 2 else None
                out.append([n, round(v, 3), fx] if fx else n if abs(v - 1) < 0.001 else [n, round(v, 3)])
            else:
                out.append(int(t))
        except (TypeError, ValueError, IndexError):
            continue
    return out


def pick_tracks(tracks, total):
    """(номера выбранных дорожек по порядку, {дорожка: фильтр ffmpeg} — только там, где звук меняется:
    громкость не 100% или эффекты голоса)."""
    chains = {}
    for t in clean_tracks(tracks) or []:
        n, v, fx = (t + [None])[:3] if isinstance(t, list) else (t, 1.0, None)
        if 1 <= n < total:
            chains[n] = ",".join(p for p in (fx_filter(fx), vol_filter(v)) if p)
    return sorted(chains), {n: f for n, f in chains.items() if f}


def tracks_need_model(tracks):
    return any(isinstance(t, list) and len(t) > 2 and t[2] and t[2].get("denoise", 0) >= 0.01
               for t in clean_tracks(tracks) or [])


def fx_track(ffmpeg, src, cache_dir, fx):
    """Дорожка голоса с эффектами — файлом, для просмотра в окне клипа. Готовая берётся из кэша."""
    chain = fx_filter(fx)
    if not chain:
        return src
    stat = os.stat(src)
    key = hashlib.sha1(("%s|%d|%s" % (src, stat.st_mtime_ns, chain)).encode("utf-8")).hexdigest()[:16]
    out = os.path.join(cache_dir, "fx_%s.m4a" % key)
    if os.path.isfile(out) and os.path.getsize(out) > 0:
        return out
    if "arnndn" in chain:
        put_voice_model(cache_dir)
    done = subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", src, "-vn", "-af", chain,
                           "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", "-f", "mp4", out + ".part"],
                          stdin=subprocess.DEVNULL, capture_output=True, timeout=600, creationflags=NO_WINDOW, cwd=cache_dir)
    if done.returncode != 0:
        raise Fail("Эффекты голоса не получились: %s" % done.stderr.decode("utf-8", "replace").strip()[-300:])
    os.replace(out + ".part", out)
    return out


# ---- монтаж: скорость, приближение, переходы, музыка

MUSIC_EXT = (".mp3", ".wav", ".m4a", ".aac", ".ogg", ".opus", ".flac", ".wma")
VOICE_TRACKS = ("микрофон", CLEAN_VOICE.lower(), "discord")   # под эти дорожки музыка становится тише


def _number(value, low, high, default):
    try:
        value = float(value)
    except (TypeError, ValueError):
        return default
    return max(low, min(high, value)) if value == value else default


# виды переходов монтажа — названия фильтра xfade; в просмотре их рисует mvPaint в ui/app.js
TRANSITIONS = ("fade", "fadeblack", "fadewhite", "slideleft", "slideup", "wipeleft", "circleopen", "zoomin")
JOINT_FADE = 0.6   # длина перехода, выбранного для одного стыка, если во всём ролике переходов нет


def clean_piece_fx(p):
    """Скорость, приближение и свой переход перед куском монтажа — только то, что отличается от обычного."""
    out = {}
    if p.get("tr") == "none" or p.get("tr") in TRANSITIONS:   # переход на этом стыке, а не как во всём ролике
        out["tr"] = p["tr"]
        length = round(_number(p.get("td"), 0, 2, 0.0), 2)
        if length and out["tr"] != "none":
            out["td"] = length
    speed = round(_number(p.get("speed"), 0.25, 4, 1.0), 3)
    zoom = round(_number(p.get("zoom"), 1, 4, 1.0), 3)
    if speed != 1:
        out["speed"] = speed
    if zoom != 1:   # cx, cy — куда приблизить: 0 — левый (верхний) край кадра, 1 — правый (нижний)
        out.update(zoom=zoom, cx=round(_number(p.get("cx"), 0, 1, 0.5), 4), cy=round(_number(p.get("cy"), 0, 1, 0.5), 4))
    return out


def clean_montage_opts(opts):
    """Настройки всего ролика: {"fade": секунд перехода, "kind": вид перехода, "music": путь, "music_name", "music_vol": 0..1, "duck": bool}."""
    opts = opts if isinstance(opts, dict) else {}
    music = str(opts.get("music") or "")
    return {"fade": round(_number(opts.get("fade"), 0, 2, 0.0), 2),
            "kind": opts.get("kind") if opts.get("kind") in TRANSITIONS else "fade", "music": music,
            "music_name": str(opts.get("music_name") or "")[:200] if music else "",
            "music_vol": round(_number(opts.get("music_vol"), 0, 1, 0.35), 2), "duck": bool(opts.get("duck", True))}


def transition_between(prev, cur, opts):
    """Переход между соседними кусками {"path", "a", "b", "dur", "tr", "td"}: (длина, вид); так же считают mvFade и
    mvKind в ui/app.js. Разрезанный кусок, продолжающий предыдущий, стыкуется без перехода: иначе замедление
    посреди клипа начиналось бы с наплыва. Но переход, выбранный для самого стыка, важнее."""
    own = cur.get("tr")
    if own == "none" or (not own and prev["path"] == cur["path"] and abs(cur["a"] - prev["b"]) < 0.05):
        return 0.0, ""
    length = (cur.get("td") or opts["fade"] or JOINT_FADE) if own else opts["fade"]
    d = min(length, prev["dur"] * 0.4, cur["dur"] * 0.4)
    return (d, own or opts["kind"]) if d >= 0.1 else (0.0, "")


def tempo_filter(speed):
    """Скорость звука без изменения высоты голоса. atempo умеет не медленнее 0,5 — дальше двумя шагами."""
    if abs(speed - 1) < 0.001:
        return ""
    steps = [0.5, speed / 0.5] if speed < 0.5 else [speed]
    return ",".join("atempo=%.4f" % s for s in steps)


def track_chain(*parts):
    """Цепочка фильтров одной дорожки: пустые части пропускаются, совсем пусто — anull."""
    return ",".join(p for p in parts if p) or "anull"


def vol_filter(v):
    return "volume=%.3f" % v if v is not None and abs(v - 1) >= 0.001 else ""


def audio_choice(tracks, total, gate=None, offset=0.0, extra=()):
    """Какой звук положить в готовый файл. tracks — номера выбранных отдельных дорожек (1..total-1) или None.
    gate — {номер дорожки: [(начало, конец[, громкость])]}: фразы друзей из Discord — выключенный молчит,
    у остальных своя громкость (см. voice_levels).
    extra — дорожки, которых нет в общей (чистый голос): «выбрано всё» — это всё, кроме них.
    Возвращает (доп. параметры ffmpeg перед выходным файлом, копируется ли звук без перекодирования)."""
    full = [t for t in range(1, total) if t not in extra]
    vols = {}
    if tracks is not None and total >= 2:
        picked, vols = pick_tracks(tracks, total)
    if (gate or vols) and total >= 2:
        chosen = full if tracks is None else picked
        filters = {t: track_chain(gate_filter((gate or {}).get(t) or (gate or {}).get(str(t)), offset), vols.get(t, ""))
                   for t in chosen}
        if chosen and any(f != "anull" for f in filters.values()):
            # общий звук собирается заново из отдельных дорожек — в нём Discord уже приглушён где нужно,
            # а у дорожек своя громкость
            chains = ["[0:a:%d]%s[mcg%d]" % (t, filters[t], t) for t in chosen]
            mix = "".join("[mcg%d]" % t for t in chosen) + (
                "amix=inputs=%d:normalize=0[mcaudio]" % len(chosen) if len(chosen) > 1 else "anull[mcaudio]")
            return ["-filter_complex", ";".join(chains) + ";" + mix, "-map", "0:v", "-map", "[mcaudio]"], False
    if tracks is None or total < 2:
        return ["-map", "0:v", "-map", "0:a?"], True
    chosen = pick_tracks(tracks, total)[0]
    if not chosen:
        return ["-map", "0:v", "-an"], True
    if chosen == full:
        return ["-map", "0:v", "-map", "0:a:0"], True          # выбрано всё — это и есть общая дорожка
    if len(chosen) == 1:
        return ["-map", "0:v", "-map", "0:a:%d" % chosen[0]], True
    mix = "".join("[0:a:%d]" % i for i in chosen) + "amix=inputs=%d:normalize=0[mcaudio]" % len(chosen)
    return ["-filter_complex", mix, "-map", "0:v", "-map", "[mcaudio]"], False


def split_tracks(ffmpeg, path, cache_dir):
    """Отдельные звуковые дорожки клипа — файлами, чтобы плеер в окне клипа мог играть только выбранные.
    Возвращает пути для дорожек 1..N-1 (нулевая — «всё вместе») или [] — если дорожка одна или не получилось."""
    total = len(audio_tracks(ffmpeg, path))
    if total < 2:
        return []
    stat = os.stat(path)
    key = hashlib.sha1(("%s|%d|%d" % (path, stat.st_mtime_ns, stat.st_size)).encode("utf-8")).hexdigest()[:16]
    os.makedirs(cache_dir, exist_ok=True)
    files = [os.path.join(cache_dir, "%s_%d.m4a" % (key, n)) for n in range(1, total)]
    if all(os.path.isfile(f) and os.path.getsize(f) > 0 for f in files):
        return files
    now = time.time()
    for name in os.listdir(cache_dir):   # старые дорожки от прошлых клипов не копим
        old = os.path.join(cache_dir, name)
        try:
            if name.endswith(".m4a") and now - os.path.getmtime(old) > 6 * 3600:
                os.remove(old)
        except OSError:
            pass
    args = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", path]
    for n, out in enumerate(files, 1):
        args += ["-map", "0:a:%d" % n, "-c", "copy", "-movflags", "+faststart", "-f", "mp4", out + ".part"]
    try:
        done = subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True, timeout=120, creationflags=CALM)
        if done.returncode != 0:
            return []
        for out in files:
            os.replace(out + ".part", out)
    except (OSError, subprocess.SubprocessError):
        return []
    return files


def plan(limit_mb, duration):
    """Подобрать битрейт, разрешение и кадры под нужный размер файла."""
    total = limit_mb * 8 * 1024 * 1024 / duration / 1000 * 0.955   # кбит/с, с запасом на контейнер
    audio = 128 if total > 3000 else 96 if total > 700 else 64 if total > 300 else 48
    video = total - audio
    if video < 110:
        raise Fail("В %d МБ столько не уместить — обрежьте клип покороче." % limit_mb)
    if video >= 4500:
        height, fps = 1080, 60
    elif video >= 2200:
        height, fps = 720, 60
    elif video >= 900:
        height, fps = 720, 30
    elif video >= 420:
        height, fps = 480, 30
    else:
        height, fps = 360, 30
    return int(video), audio, height, fps


def plural(n, one, few, many):
    n = abs(int(n)) % 100
    if 11 <= n <= 19:
        return many
    return one if n % 10 == 1 else few if 2 <= n % 10 <= 4 else many


def clock(seconds):
    seconds = int(round(seconds))
    return "%d:%02d:%02d" % (seconds // 3600, seconds // 60 % 60, seconds % 60) if seconds >= 3600 else "%d:%02d" % (seconds // 60, seconds % 60)


def unique(path):
    base, ext = os.path.splitext(path)
    n, out = 2, path
    while os.path.exists(out):
        out = "%s %d%s" % (base, n, ext)
        n += 1
    return out


def post_file(url, path, filename):
    """Отправить файл на вебхук Discord (multipart/form-data)."""
    boundary = "----MidnightClips" + uuid.uuid4().hex
    with open(path, "rb") as f:
        data = f.read()
    safe = filename.replace('"', "'").replace("\r", " ").replace("\n", " ")
    body = b"".join([
        ("--%s\r\nContent-Disposition: form-data; name=\"payload_json\"\r\n"
         "Content-Type: application/json\r\n\r\n%s\r\n" % (boundary, json.dumps({"attachments": [{"id": 0, "filename": safe}]}))).encode("utf-8"),
        ("--%s\r\nContent-Disposition: form-data; name=\"files[0]\"; filename=\"%s\"\r\n"
         "Content-Type: video/mp4\r\n\r\n" % (boundary, safe)).encode("utf-8"),
        data,
        ("\r\n--%s--\r\n" % boundary).encode("utf-8"),
    ])
    request = urllib.request.Request(url, data=body, method="POST", headers={
        "Content-Type": "multipart/form-data; boundary=" + boundary,
        "User-Agent": "%s (https://github.com/SevereClaw/MidnightClips, %s)" % (APP_NAME, __version__),
    })
    try:
        with urllib.request.urlopen(request, timeout=600) as response:
            if not 200 <= response.status < 300:
                raise Fail("Discord ответил кодом %d." % response.status)
    except urllib.error.HTTPError as exc:
        reasons = {
            401: "Discord не принял вебхук — проверьте ссылку в настройках.",
            403: "Discord не принял вебхук — проверьте ссылку в настройках.",
            404: "Такого вебхука нет — возможно, его удалили. Проверьте ссылку в настройках.",
            413: "Файл больше, чем разрешает этот сервер. Уменьшите лимит в настройках.",
            429: "Discord просит подождать — слишком много отправок подряд.",
        }
        raise Fail(reasons.get(exc.code, "Discord ответил ошибкой %d." % exc.code))
    except (urllib.error.URLError, OSError) as exc:
        raise Fail("Нет связи с Discord: %s" % getattr(exc, "reason", exc))


def post_message(url, content):
    """Отправить на вебхук Discord сообщение-текст (ссылку на клип: Discord сам покажет по ней видео)."""
    request = urllib.request.Request(url, data=json.dumps({"content": content}).encode("utf-8"), method="POST", headers={
        "Content-Type": "application/json",
        "User-Agent": "%s (https://github.com/SevereClaw/MidnightClips, %s)" % (APP_NAME, __version__),
    })
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            if not 200 <= response.status < 300:
                raise Fail("Discord ответил кодом %d." % response.status)
    except urllib.error.HTTPError as exc:
        reasons = {
            401: "Discord не принял вебхук — проверьте ссылку в настройках.",
            403: "Discord не принял вебхук — проверьте ссылку в настройках.",
            404: "Такого вебхука нет — возможно, его удалили. Проверьте ссылку в настройках.",
            429: "Discord просит подождать — слишком много отправок подряд.",
        }
        raise Fail(reasons.get(exc.code, "Discord ответил ошибкой %d." % exc.code))
    except (urllib.error.URLError, OSError) as exc:
        raise Fail("Нет связи с Discord: %s" % getattr(exc, "reason", exc))


def _setting(cfg, key):
    try:
        return str(cfg[key] or "")
    except (KeyError, TypeError):
        return ""


def channels(cfg):
    """Каналы Discord из настроек: [{"name", "url"}]. Старая одиночная ссылка — как единственный канал."""
    out, seen = [], set()
    try:
        data = json.loads(_setting(cfg, "discord_channels") or "[]")
    except ValueError:
        data = []
    for item in data if isinstance(data, list) else []:
        if not isinstance(item, dict):
            continue
        url = str(item.get("url") or "").strip()
        if not url or url in seen:
            continue
        seen.add(url)
        out.append({"name": str(item.get("name") or "").strip() or "Канал %d" % (len(out) + 1), "url": url})
    legacy = _setting(cfg, "discord_webhook").strip()
    if not out and legacy:
        out.append({"name": "Канал", "url": legacy})
    return out


def pick_channel(cfg, url=None):
    """Канал для отправки: названный, иначе последний выбранный, иначе первый. None — каналов нет."""
    found = channels(cfg)
    for want in (url, _setting(cfg, "discord_channel")):
        for ch in found:
            if want and ch["url"] == want:
                return ch
    return found[0] if found else None


def webhook_name(url, timeout=8):
    """Имя вебхука из Discord (по ссылке, без входа в аккаунт) — подсказка для названия канала."""
    if not WEBHOOK_RE.match(url or ""):
        return ""
    request = urllib.request.Request(url.strip(), headers={
        "User-Agent": "%s (https://github.com/SevereClaw/MidnightClips, %s)" % (APP_NAME, __version__)})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return str(json.loads(response.read().decode("utf-8", "replace")).get("name") or "")
    except (urllib.error.URLError, OSError, ValueError, AttributeError):
        return ""


class ClipTools:
    def __init__(self, cfg, ffmpeg, tmp_dir, on_event, log_path=None):
        self.log_path = log_path
        self.cfg = cfg
        self.ffmpeg = ffmpeg
        self.tmp_dir = tmp_dir
        # "job" {id, action, name, channel, stage, percent} / "job_done" {id, action, name, channel, ok, text, path}
        self.on_event = on_event
        self._cancel = False
        self._proc = None
        # Работы идут по очереди: отправка в Discord не занимает окно клипа — можно сразу браться за следующий.
        self._lock = threading.Lock()
        self._queue = []              # ждущие работы: {"id", "action", "name", "channel", "run": (функция, аргументы)}
        self._current = None          # работа, которая идёт сейчас
        self._next_id = 0
        self._job = None
        self._audio, self._audio_copy = ["-map", "0:v", "-map", "0:a?"], True
        self.encoders = lambda: []    # кодировщики, найденные при записи (видеокарта) — задаёт программа
        os.makedirs(tmp_dir, exist_ok=True)

    @property
    def busy(self):
        return self._current is not None or bool(self._queue)

    def jobs(self):
        """Идущая и ждущие работы — для панели отправок после перезагрузки окна."""
        with self._lock:
            items = ([self._current] if self._current else []) + list(self._queue)
            return [{k: job[k] for k in ("id", "action", "name", "channel")} for job in items]

    def start(self, path, action, start=None, end=None, tracks=None, segments=None, gate=None, channel=None, crop=None):
        """tracks — номера отдельных звуковых дорожек, которые оставить (None — звук как есть).
        segments — несколько оставленных кусков [[начало, конец], ...]: они склеиваются по порядку.
        channel — ссылка вебхука канала для отправки (None — последний выбранный или первый).
        Возвращает номер работы (она встаёт в очередь) или 0."""
        if action not in ("trim", "compress", "send", "vertical", "link", "gif"):
            return 0
        name = os.path.splitext(os.path.basename(path))[0]
        url = label = ""
        if action == "send":
            ch = pick_channel(self.cfg, channel)
            if ch:
                url, label = ch["url"], ch["name"]
        elif action == "link":
            label = "ссылка"
        try:
            crop = max(0.0, min(1.0, float(0.5 if crop is None else crop)))
        except (TypeError, ValueError):
            crop = 0.5
        return self._enqueue(action, name, label, self._run, (path, action, start, end, tracks, segments, gate, url, label, crop))

    def montage(self, pieces, out_path, opts=None):
        """Склеить куски разных клипов в один ролик: pieces = [{"path", "start", "end", "tracks", "speed", "zoom", "cx", "cy"}, ...],
        opts — переходы и музыка (см. clean_montage_opts)."""
        if not pieces:
            return 0
        return self._enqueue("montage", os.path.splitext(os.path.basename(out_path))[0], "",
                             self._run_montage, (pieces, out_path, opts))

    def _enqueue(self, action, name, channel, fn, args):
        with self._lock:
            self._next_id += 1
            job = {"id": self._next_id, "action": action, "name": name, "channel": channel, "run": (fn, args)}
            waiting = self._current is not None or bool(self._queue)
            self._queue.append(job)
            if self._current is None:
                self._current = self._queue.pop(0)
                threading.Thread(target=self._worker, daemon=True, name="clip-tools").start()
        if waiting:
            self._emit(job, "job", {"stage": "В очереди…", "percent": None})
        return job["id"]

    def _worker(self):
        while True:
            job = self._current
            self._cancel = False
            self._job = job
            fn, args = job["run"]
            try:
                fn(*args)
            except Exception as exc:  # не оставлять интерфейс в «занято»
                self._emit(job, "job_done", {"ok": False, "text": "Ошибка: %s" % exc, "path": ""})
            self._proc = None
            with self._lock:
                self._current = self._queue.pop(0) if self._queue else None
                if self._current is None:
                    return

    def _emit(self, job, kind, payload):
        data = {"id": job["id"], "action": job["action"], "name": job["name"], "channel": job["channel"]}
        data.update(payload)
        self.on_event(kind, data)

    def _run_montage(self, pieces, out_path, opts=None):
        try:
            total = self._join(pieces, out_path, "Склеиваю…", opts)
            self._done("montage", "Ролик склеен: %d %s, %s" % (len(pieces), plural(len(pieces), "кусок", "куска", "кусков"),
                                                             clock(total)), out_path)
        except Fail as exc:
            self._emit(self._job, "job_done", {"ok": False,
                                                 "text": "Отменено." if self._cancel else str(exc), "path": ""})
        except Exception as exc:  # не оставлять интерфейс в «занято»
            self._emit(self._job, "job_done", {"ok": False, "text": "Ошибка: %s" % exc, "path": ""})
        finally:
            self._proc = None

    def _join(self, pieces, out_path, label, opts=None):
        """Склейка с перекодированием: каждый кусок режется точно по кадру, приводится к размеру и частоте
        первого куска (другое разрешение — с чёрными полями), звук — к 48 кГц стерео. Кодирует видеокарта,
        если она есть; не вышло — процессор."""
        opts = clean_montage_opts(opts)
        music = opts["music"]
        if music and not os.path.isfile(music):
            raise Fail("Файл с музыкой не найден: %s. Выберите другой или уберите музыку." % os.path.basename(music))
        duck = bool(music) and opts["duck"]
        if len(pieces) > 80:
            raise Fail("Слишком много кусков — больше 80 за раз не склеить.")
        infos = {}
        for p in pieces:
            if p["path"] not in infos:
                infos[p["path"]] = media_info(self.ffmpeg, p["path"])
        first = infos[pieces[0]["path"]]
        w, h = first["w"] & ~1, first["h"] & ~1
        fps = max(10, min(120, int(round(first["fps"])) or 60))
        args, chains, spans, voiced = [], [], [], False
        for i, p in enumerate(pieces):
            info = infos[p["path"]]
            a = max(0.0, float(p["start"]))
            end = float(p["end"])
            b = info["duration"] if end <= 0 else min(info["duration"], end)   # 0 — до конца клипа
            if b - a < 0.1:
                raise Fail("Кусок из %s слишком короткий." % os.path.basename(p["path"]))
            fx = clean_piece_fx(p)
            speed = fx.get("speed", 1.0)
            args += ["-ss", "%.3f" % a, "-t", "%.3f" % (b - a), "-i", p["path"]]
            # длина — целое число кадров: иначе картинка и звук расходились бы на долю кадра с каждым стыком
            dur = max(1, round((b - a) / speed * fps)) / fps
            spans.append({"path": p["path"], "a": a, "b": b, "dur": dur, "tr": fx.get("tr"), "td": fx.get("td")})
            pre = ""
            if "zoom" in fx:
                pre += "crop=iw/%.3f:ih/%.3f:(iw-ow)*%.4f:(ih-oh)*%.4f," % (fx["zoom"], fx["zoom"], fx["cx"], fx["cy"])
            if speed != 1:
                pre += "setpts=(PTS-STARTPTS)/%.3f," % speed
            chains.append("[%d:v:0]%sscale=%d:%d:force_original_aspect_ratio=decrease,pad=%d:%d:(ow-iw)/2:(oh-ih)/2:color=black,"
                          "setsar=1,fps=%d,format=yuv420p,setpts=PTS-STARTPTS,tpad=stop_mode=clone:stop_duration=1,"
                          "trim=duration=%.5f[v%d]" % (i, pre, w, h, w, h, fps, dur, i))
            n = info["audio"]
            names = audio_tracks(self.ffmpeg, p["path"]) if n >= 2 else []
            extra = extra_tracks(names)
            full = [t for t in range(1, n) if t not in extra]
            tracks = p.get("tracks")
            chosen, vols = pick_tracks(tracks, n) if tracks is not None and n >= 2 else (None, {})
            gate = p.get("gate") or {}
            gates = {}
            if (gate or vols) and n >= 2:   # друзья из Discord выключены или у дорожек своя громкость: собираем звук заново
                every = chosen if chosen is not None else full
                gates = {t: track_chain(gate_filter(gate.get(t) or gate.get(str(t)), a), vols.get(t, "")) for t in every}
                gates = {t: f for t, f in gates.items() if f != "anull"}
                if gates:
                    chosen = every
                else:
                    gates = {}
            fix = track_chain("aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo", tempo_filter(speed),
                              "apad,atrim=duration=%.5f,asetpts=PTS-STARTPTS" % dur)
            if duck:   # отдельно собираем только голоса: по ним музыка становится тише
                talk = [t for t in (chosen if chosen is not None else full) if t < len(names) and names[t].lower() in VOICE_TRACKS]
                voiced = voiced or bool(talk)
                for t in talk:
                    own = track_chain(gate_filter(gate.get(t) or gate.get(str(t)), a), vols.get(t, ""))
                    chains.append("[%d:a:%d]%s[t%d_%d]" % (i, t, own, i, t))
                if talk:
                    chains.append("%samix=inputs=%d:normalize=0,%s[k%d]" % (
                        "".join("[t%d_%d]" % (i, t) for t in talk), len(talk), fix, i))
                else:
                    chains.append("anullsrc=r=48000:cl=stereo,atrim=duration=%.5f[k%d]" % (dur, i))
            if n == 0 or (chosen is not None and not chosen):
                chains.append("anullsrc=r=48000:cl=stereo,atrim=duration=%.5f[a%d]" % (dur, i))
            elif gates:
                for t in chosen:
                    chains.append("[%d:a:%d]%s[g%d_%d]" % (i, t, gates.get(t) or "anull", i, t))
                mix = "".join("[g%d_%d]" % (i, t) for t in chosen)
                chains.append("%samix=inputs=%d:normalize=0,%s[a%d]" % (mix, len(chosen), fix, i) if len(chosen) > 1
                              else "%sanull,%s[a%d]" % (mix, fix, i))
            elif chosen is None or chosen == full:
                chains.append("[%d:a:0]%s[a%d]" % (i, fix, i))
            elif len(chosen) == 1:
                chains.append("[%d:a:%d]%s[a%d]" % (i, chosen[0], fix, i))
            else:
                mix = "".join("[%d:a:%d]" % (i, t) for t in chosen)
                chains.append("%samix=inputs=%d:normalize=0,%s[a%d]" % (mix, len(chosen), fix, i))
        total = self._join_graph(chains, spans, fps, opts, ["a", "k"] if duck else ["a"])
        if music:
            args += ["-stream_loop", "-1", "-i", music]   # короткая музыка повторяется
            out = min(2.0, total / 4)
            chains.append("[%d:a:0]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,atrim=duration=%.3f,"
                          "asetpts=PTS-STARTPTS,volume=%.3f,afade=t=out:st=%.3f:d=%.3f[music]" % (
                              len(pieces), total, opts["music_vol"], total - out, out))
            tune = "[music]"
            if duck and voiced:
                chains.append("[music][outk]sidechaincompress=threshold=0.02:ratio=8:attack=60:release=700[tune]")
                tune = "[tune]"
            elif duck:
                chains.append("[outk]anullsink")
            chains.append("[outa]%samix=inputs=2:normalize=0:duration=first,alimiter=limit=0.97:level=0[a]" % tune)
        else:
            chains.append("[outa]anull[a]")
        graph = ";".join(chains)
        if sys.platform == "win32" and len(graph) + sum(len(x) + 3 for x in args) > 31000:   # предел командной строки Windows
            raise Fail("Кусков слишком много для одной склейки — склейте ролик двумя частями.")
        mbps = max(6, min(80, int(self.cfg["bitrate_mbps"])))
        part = out_path + ".part"
        last = None
        for enc in self._join_encoders():
            if enc == "libx264":
                video = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "19"]
            elif enc.endswith("nvenc"):
                video = ["-c:v", enc, "-preset", "p5", "-rc", "vbr", "-cq", "21", "-b:v", "%dM" % mbps, "-maxrate", "%dM" % (mbps * 2)]
            elif enc.endswith("amf"):
                video = ["-c:v", enc, "-quality", "quality", "-rc", "vbr_peak", "-b:v", "%dM" % mbps, "-maxrate", "%dM" % (mbps * 2)]
            else:
                video = ["-c:v", enc, "-preset", "medium", "-b:v", "%dM" % mbps, "-maxrate", "%dM" % (mbps * 2)]
            cmd = args + ["-filter_complex", graph, "-map", "[outv]", "-map", "[a]"] + video + [
                "-g", str(fps * 2), "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", "-f", "mp4", part]
            try:
                self._ffmpeg(cmd, total, 0, 100, label)
                if os.path.isfile(part) and os.path.getsize(part) > 0:
                    os.replace(part, out_path)
                    return total
                last = Fail("Склейка не получилась.")
            except Fail as exc:
                last = exc
                if self._cancel:
                    break
            finally:
                try:
                    os.remove(part)
                except OSError:
                    pass
        raise last or Fail("Склейка не получилась.")

    @staticmethod
    def _join_graph(chains, spans, fps, opts, sounds):
        """Дописать в chains стыковку кусков [v0][a0]… в [outv][outa] (и [outk] — голоса для музыки).
        Куски без перехода склеиваются встык, такие группы — с переходом. Возвращает длину ролика."""
        groups, fades = [[0]], []   # fades — [(длина, вид)]
        for i in range(1, len(spans)):
            d, kind = transition_between(spans[i - 1], spans[i], opts)
            if d:
                fades.append((max(1, round(d * fps)) / fps, kind))
                groups.append([i])
            else:
                groups[-1].append(i)
        last = len(groups) - 1
        for g, items in enumerate(groups):
            name = (lambda s, _g=g: "[out%s]" % s if not last else "[g%s%d]" % (s, _g))
            chains.append("%sconcat=n=%d:v=1:a=%d[c%d]%s" % (
                "".join("[v%d]" % i + "".join("[%s%d]" % (s, i) for s in sounds) for i in items),
                len(items), len(sounds), g, "".join(name(s) for s in sounds)))
            chains.append("[c%d]settb=AVTB,fps=%d%s" % (g, fps, name("v")))
        total = sum(spans[i]["dur"] for i in groups[0])
        before = {s: "[g%s0]" % s for s in ["v"] + sounds}
        for g in range(1, len(groups)):
            d, kind = fades[g - 1]
            for s in ["v"] + sounds:
                out = "[out%s]" % s if g == last else "[j%s%d]" % (s, g)
                how = "xfade=transition=%s:duration=%.5f:offset=%.5f" % (kind, d, total - d) if s == "v" else "acrossfade=d=%.5f:c1=tri:c2=tri" % d
                chains.append("%s[g%s%d]%s%s" % (before[s], s, g, how, out))
                before[s] = out
            total += sum(spans[i]["dur"] for i in groups[g]) - d
        return total

    def _join_encoders(self):
        """Кодировщики для склейки: сначала видеокарта (быстро), последним — процессор (работает всегда)."""
        try:
            found = [e for e in (self.encoders() or []) if e.startswith("h264_")]
        except Exception:
            found = []
        return found[:1] + ["libx264"]

    def cancel(self, job_id=None):
        """Отменить работу: идущую (job_id не указан или совпадает) или ждущую в очереди."""
        with self._lock:
            job = next((j for j in self._queue if j["id"] == job_id), None)
            if job is not None:
                self._queue.remove(job)
            current = self._current
        if job is not None:
            self._emit(job, "job_done", {"ok": False, "text": "Отменено.", "path": ""})
            return True
        if current is None or (job_id is not None and current["id"] != job_id):
            return False
        self._cancel = True
        proc = self._proc
        if proc and proc.poll() is None:
            try:
                proc.terminate()
            except OSError:
                pass
        return True

    # ---------------------------------------------------------------- работа

    def _stage(self, text, percent=None):
        self._emit(self._job, "job", {"stage": text, "percent": percent})

    def _run(self, path, action, start, end, tracks=None, segments=None, gate=None, url="", channel="", crop=0.5):
        temps = []
        send_base = None
        try:
            if not self.ffmpeg:
                raise Fail("Не найден ffmpeg.")
            if segments and len(segments) > 1:
                # Несколько кусков одного клипа: сначала склеиваем (с выбранными дорожками), дальше — как с целым клипом.
                pieces = [{"path": path, "start": float(a), "end": float(b), "tracks": tracks, "gate": gate} for a, b in segments]
                base = os.path.splitext(path)[0]
                if action == "trim":
                    out = unique(base + " (склейка).mp4")
                    self._join(pieces, out, "Склеиваю куски…")
                    self._done(action, "Склейка сохранена: %d %s" % (len(pieces), plural(len(pieces), "кусок", "куска", "кусков")), out)
                    return
                joined = os.path.join(self.tmp_dir, "joined.mp4")
                temps.append(joined)
                self._join(pieces, joined, "Склеиваю куски…")
                if action == "vertical":
                    out = unique(base + " (склейка, вертикально).mp4")
                    duration = probe(self.ffmpeg, joined)[0]
                    self._audio, self._audio_copy = ["-map", "0:v", "-map", "0:a?"], True
                    self._vertical(joined, out, 0.0, duration, crop)
                    self._done(action, "Вертикальное видео сохранено", out)
                    return
                if action == "compress":   # сжатая склейка ложится рядом с исходным клипом
                    limit = max(1, int(self.cfg["discord_limit_mb"]))
                    out = unique("%s (склейка, %d МБ).mp4" % (base, limit))
                    temps.append(out)
                    duration, fps, _h = probe(self.ffmpeg, joined)
                    self._audio, self._audio_copy = ["-map", "0:v", "-map", "0:a?"], True
                    self._compress(joined, out, limit, 0.0, duration, fps)
                    temps.remove(out)
                    self._done(action, "Сжатая склейка сохранена: %.1f МБ" % (os.path.getsize(out) / 1048576), out)
                    return
                path, start, end, tracks = joined, None, None, None
                send_base = base + " (склейка)"   # сжатая копия и имя в Discord — от исходного клипа
            duration, fps, _height = probe(self.ffmpeg, path)
            s = max(0.0, float(start or 0))
            e = min(duration, float(end) if end else duration)
            if e - s < 0.3:
                raise Fail("Отрезок слишком короткий.")
            ranged = s > 0.05 or e < duration - 0.05
            names = audio_tracks(self.ffmpeg, path) if tracks is not None or gate else []
            total, extra = len(names), extra_tracks(names)
            self._audio, self._audio_copy = audio_choice(tracks, total, gate, s, extra)
            picked = (tracks is not None and total >= 2
                      and pick_tracks(tracks, total)[0] != [t for t in range(1, total) if t not in extra]) \
                or not self._audio_copy   # друзья из Discord приглушены — звук уже не тот, что в исходном клипе
            base = send_base or os.path.splitext(path)[0]
            limit = max(1, int(self.cfg["discord_limit_mb"]))
            limit_bytes = limit * 1024 * 1024

            if action == "trim":
                if not ranged and not picked:
                    raise Fail("Сначала выберите отрезок ползунками под видео или снимите галочки с дорожек.")
                out = unique(base + (" (обрезка).mp4" if ranged else " (дорожки).mp4"))
                self._trim(path, out, s, e)
                self._done(action, "Обрезка сохранена" if ranged else "Клип с выбранными дорожками сохранён", out)
            elif action == "vertical":
                out = unique(base + " (вертикально).mp4")
                self._vertical(path, out, s, e, crop)
                self._done(action, "Вертикальное видео сохранено", out)
            elif action == "gif":
                out = unique(base + " (GIF).gif")
                temps.append(out)
                self._gif(path, out, s, e, limit_bytes)
                temps.remove(out)
                self._done(action, "GIF сохранён: %.1f МБ" % (os.path.getsize(out) / 1048576), out)
            elif action == "compress":
                out = unique("%s (%d МБ).mp4" % (base, limit))
                temps.append(out)
                self._compress(path, out, limit, s, e, fps)
                temps.remove(out)
                self._done(action, "Сжатый клип сохранён: %.1f МБ" % (os.path.getsize(out) / 1048576), out)
            else:
                url = (url or "").strip()
                if action == "link" and not cloud.target(self.cfg):
                    raise Fail("Сначала выберите, куда загружать: Настройки → Ссылки.")
                if action == "send" and not WEBHOOK_RE.match(url):
                    raise Fail("Сначала добавьте канал: Настройки → Discord." if not url
                               else "Ссылка вебхука канала «%s» не похожа на настоящую — проверьте её в настройках." % channel)
                source, kept = path, ""
                if ranged or picked:
                    source = os.path.join(self.tmp_dir, "send_trim.mp4")
                    temps.append(source)
                    self._trim(path, source, s, e)
                link_mode = cloud.mode(self.cfg)
                if action == "link" or link_mode == "always" or (
                        link_mode == "big" and os.path.getsize(source) > limit_bytes):
                    try:
                        link = self._link(path if source == path else source, base, whole=source == path)
                    except Fail as exc:
                        if action == "link" or self._cancel:
                            raise
                        # хранилище не ответило — клип всё равно уйдёт, как раньше: сжатым файлом
                        self._stage("Хранилище не ответило (%s) — отправляю файлом…" % exc)
                    else:
                        if action == "link":
                            self._emit(self._job, "job_done", {"ok": True, "path": "", "link": link,
                                                               "text": "Ссылка скопирована — вставьте её в чат (Ctrl+V)"})
                            return
                        self._stage("Отправляю ссылку в Discord…")
                        post_message(url, link)
                        self._emit(self._job, "job_done", {"ok": True, "path": "", "link": link,
                                                           "text": "Ссылка на клип отправлена в «%s»" % channel})
                        return
                # HEVC в чате Discord не проигрывается — такой клип отправляем перекодированным в H.264
                if os.path.getsize(source) > limit_bytes or video_codec(self.ffmpeg, path) == "hevc":
                    # Сжатый клип остаётся рядом с исходным: если Discord не примет, его можно отправить самому.
                    ready = "%s (%d МБ).mp4" % (base, limit)
                    if not ranged and not picked and self._fresh(ready, path, limit_bytes):
                        source = kept = ready          # уже сжимали целиком — второй раз не нужно
                    else:
                        source = unique(ready)
                        temps.append(source)
                        self._compress(path, source, limit, s, e, fps)
                        temps.remove(source)
                        kept = source
                self._stage("Отправляю в Discord…")
                try:
                    if self._cancel:
                        raise Fail("Отменено.")
                    post_file(url, source, os.path.basename(base) + ".mp4")
                except Fail as exc:
                    if not kept:
                        raise
                    self._emit(self._job, "job_done", {"ok": False, "path": kept,
                        "text": "%s Сжатый клип сохранён рядом с исходным (%s) — его можно отправить самому." % (
                            "Отправка отменена." if self._cancel else str(exc), os.path.basename(kept))})
                    return
                self._done(action, "Клип отправлен в «%s»" % channel + (". Сжатая копия сохранена рядом" if kept else ""), kept)
        except Fail as exc:
            self._emit(self._job, "job_done", {"ok": False,
                                                 "text": "Отменено." if self._cancel else str(exc), "path": ""})
        except Exception as exc:  # не оставлять интерфейс в «занято»
            self._emit(self._job, "job_done", {"ok": False, "text": "Ошибка: %s" % exc, "path": ""})
        finally:
            for temp in temps:
                try:
                    os.remove(temp)
                except OSError:
                    pass
            self._proc = None

    def _done(self, action, text, path):
        self._emit(self._job, "job_done", {"ok": True, "text": text, "path": path})

    def _ffmpeg(self, args, duration=None, base=0, span=100, label=""):
        """Запустить ffmpeg и передавать ход работы в интерфейс."""
        cmd = [self.ffmpeg, "-hide_banner", "-loglevel", "error", "-nostats", "-y",
               "-progress", "pipe:1"] + args
        if any(VOICE_MODEL in str(a) for a in args):   # ИИ-шумодав голоса: модель — рядом, в папке запуска
            put_voice_model(self.tmp_dir)
        err_path = os.path.join(self.tmp_dir, "tools_err.log")
        with open(err_path, "w", encoding="utf-8", errors="replace") as err:
            proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=err,
                                    creationflags=NO_WINDOW, cwd=self.tmp_dir)
            self._proc = proc
            last = -1
            for raw in proc.stdout:
                line = raw.decode("ascii", "replace").strip()
                if duration and (line.startswith("out_time_us=") or line.startswith("out_time_ms=")):
                    try:
                        done = int(line.split("=", 1)[1]) / 1e6
                    except ValueError:
                        continue
                    percent = int(base + span * max(0.0, min(1.0, done / duration)))
                    if percent != last:
                        last = percent
                        self._stage(label, percent)
            proc.wait()
        if self._cancel:
            raise Fail("Отменено.")
        if proc.returncode != 0:
            try:
                detail = open(err_path, encoding="utf-8", errors="replace").read().strip().splitlines()[-1]
            except (OSError, IndexError):
                detail = ""
            try:   # полный ответ ffmpeg — в общий журнал, чтобы причину было видно
                if self.log_path:
                    with open(self.log_path, "a", encoding="utf-8", errors="replace") as log:
                        log.write("\n*** работа с клипом не удалась\n%s\n%s\n" % (
                            " ".join(cmd)[:1500], open(err_path, encoding="utf-8", errors="replace").read()[-2500:]))
            except OSError:
                pass
            raise Fail("ffmpeg не справился. " + detail[:200])

    def _trim(self, src, out, s, e):
        """Быстрая обрезка без перекодирования (начало встаёт на ближайший опорный кадр, до секунды раньше)."""
        self._stage("Обрезаю…")
        codecs = ["-c", "copy"] if self._audio_copy else ["-c:v", "copy", "-c:a", "aac", "-b:a", "160k"]
        self._ffmpeg(["-ss", "%.3f" % s, "-i", src, "-t", "%.3f" % (e - s)] + self._audio + codecs + [
                      "-avoid_negative_ts", "make_zero", "-movflags", "+faststart", out])
        if not os.path.isfile(out) or os.path.getsize(out) == 0:
            raise Fail("Обрезка не получилась.")

    def _vertical(self, src, out, s, e, x=0.5):
        """Вертикальное видео 9:16 для Shorts, TikTok и Reels: из кадра вырезается полоса во всю высоту,
        x — где она (0 — слева, 1 — справа). Перекодируется, звук — выбранные дорожки."""
        part = out + ".part.mp4"
        vf = ("crop=w='2*trunc(min(iw,ih*9/16)/2)':h='2*trunc(min(ih,iw*16/9)/2)':x='(iw-ow)*%.4f':y='(ih-oh)/2',"
              "scale=-2:'2*trunc(min(ih,1920)/2)',setsar=1,format=yuv420p" % x)
        try:
            self._ffmpeg(["-ss", "%.3f" % s, "-i", src, "-t", "%.3f" % (e - s), "-vf", vf] + self._audio + [
                          "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "aac", "-b:a", "160k", "-ac", "2",
                          "-movflags", "+faststart", part], duration=e - s, label="Делаю вертикальное видео…")
            if not os.path.isfile(part) or os.path.getsize(part) == 0:
                raise Fail("Вертикальное видео не получилось.")
            os.replace(part, out)
        finally:
            try:
                os.remove(part)
            except OSError:
                pass

    def _link(self, src, base, whole=False):
        """Загрузить клип на catbox.moe или в своё хранилище и вернуть ссылку. Целый клип второй раз не загружается —
        ссылка берётся из памяти. HEVC браузеры и Discord часто не играют — такой клип сначала перекодируется
        в H.264. Для catbox клип больше 200 МБ сначала ужимается."""
        s = cloud.target(self.cfg)
        if not s:
            raise Fail("Не выбрано, куда загружать клипы.")
        memo_key = ""
        if whole:
            try:
                st = os.stat(src)
                where = "catbox" if s["service"] == "catbox" else "%s|%s" % (s["endpoint"], s["bucket"])
                memo_key = "%s|%d|%d|%s" % (os.path.normcase(os.path.abspath(src)), st.st_size, st.st_mtime_ns, where)
            except OSError:
                pass
            known = self._links().get(memo_key) if memo_key else None
            if known:
                return known
        temps = []
        try:
            if len(audio_tracks(self.ffmpeg, src)) > 1:
                # отдельные дорожки (и «Голос без эффекта») наружу не уходят — только общий звук, как слышно в клипе
                plain = os.path.join(self.tmp_dir, "link_plain.mp4")
                temps.append(plain)
                self._stage("Готовлю видео для ссылки…")
                self._ffmpeg(["-i", src, "-map", "0:v", "-map", "0:a:0", "-c", "copy", "-movflags", "+faststart", plain])
                src = plain
            if s["service"] == "catbox" and os.path.getsize(src) > cloud.CATBOX_LIMIT_MB * 1024 * 1024:
                # catbox берёт до 200 МБ — клип побольше ужимается (а заодно HEVC становится H.264)
                small = os.path.join(self.tmp_dir, "link_small.mp4")
                temps.append(small)
                duration, fps = probe(self.ffmpeg, src)[:2]
                keep = self._audio   # в src уже одна общая дорожка — берём её
                self._audio = ["-map", "0:v", "-map", "0:a?"]
                try:
                    self._compress(src, small, cloud.CATBOX_LIMIT_MB, 0.0, duration, fps or 60)
                finally:
                    self._audio = keep
                src = small
            elif video_codec(self.ffmpeg, src) == "hevc":
                temps.append(os.path.join(self.tmp_dir, "link_h264.mp4"))
                self._h264(src, temps[-1])
                src = temps[-1]
            label = "Загружаю на catbox.moe…" if s["service"] == "catbox" else "Загружаю в хранилище…"
            self._stage(label, 0)
            try:
                link = cloud.upload_clip(s, src, os.path.basename(base) + ".mp4",
                                         progress=lambda p: self._stage(label, p), cancelled=lambda: self._cancel)
            except cloud.CloudError as exc:
                raise Fail(str(exc))
        finally:
            for temp in temps:
                try:
                    os.remove(temp)
                except OSError:
                    pass
        if memo_key:
            links = self._links()
            links[memo_key] = link
            try:
                path = self._links_path()
                with open(path + ".tmp", "w", encoding="utf-8") as f:
                    json.dump(dict(list(links.items())[-500:]), f, ensure_ascii=False)
                os.replace(path + ".tmp", path)
            except OSError:
                pass
        return link

    def _links_path(self):
        """Память загруженных клипов — рядом с настройками."""
        where = getattr(self.cfg, "path", None)
        if where:
            return os.path.join(os.path.dirname(where), "cloud_links.json")
        from .config import data_dir
        return os.path.join(data_dir(), "cloud_links.json")

    def _links(self):
        try:
            with open(self._links_path(), encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def _h264(self, src, out):
        """Перекодировать клип в H.264 почти без потери качества (для ссылки: HEVC в браузере часто не играет)."""
        duration = probe(self.ffmpeg, src)[0]
        self._ffmpeg(["-i", src, "-map", "0:v", "-map", "0:a?", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                      "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out],
                     duration=duration, label="Готовлю видео для ссылки…")
        if not os.path.isfile(out) or os.path.getsize(out) == 0:
            raise Fail("Не получилось подготовить видео для ссылки.")

    GIF_MAX_SECONDS = 30
    GIF_STEPS = ((480, 15), (400, 12), (320, 10), (240, 10), (200, 8))   # ширина и кадры: от лучшего к самому лёгкому

    def _gif(self, src, out, s, e, limit_bytes):
        """GIF из отрезка — для чатов, где видео не играет. Своя палитра на клип (цвета не «грязные»),
        и он уменьшается, пока не уложится в предел Discord."""
        length = e - s
        if length > self.GIF_MAX_SECONDS:
            raise Fail("GIF — для коротких моментов: выберите отрезок до %d секунд (сейчас %s)." % (
                self.GIF_MAX_SECONDS, clock(length)))
        part = out + ".part.gif"
        try:
            for k, (width, fps) in enumerate(self.GIF_STEPS):
                vf = ("fps=%d,scale='min(%d,iw)':-2:flags=lanczos,split[a][b];[a]palettegen=max_colors=128:stats_mode=diff[p];"
                      "[b][p]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle" % (fps, width))
                self._ffmpeg(["-ss", "%.3f" % s, "-i", src, "-t", "%.3f" % length, "-an", "-filter_complex", vf,
                              "-loop", "0", part], duration=length, label="Делаю GIF…" if k == 0 else "Делаю GIF поменьше…")
                if not os.path.isfile(part) or os.path.getsize(part) == 0:
                    raise Fail("GIF не получился.")
                if os.path.getsize(part) <= limit_bytes:
                    os.replace(part, out)
                    return
            raise Fail("GIF не укладывается в %d МБ — выберите отрезок покороче." % (limit_bytes // 1048576))
        finally:
            try:
                os.remove(part)
            except OSError:
                pass

    def _fresh(self, ready, src, limit_bytes):
        """Готовый сжатый клип годится для отправки: не старее исходника, в пределах лимита, H.264
        и той же длины (под этим именем мог сохраниться и сжатый отрезок)."""
        try:
            return (os.path.isfile(ready) and 0 < os.path.getsize(ready) <= limit_bytes
                    and os.path.getmtime(ready) >= os.path.getmtime(src)
                    and video_codec(self.ffmpeg, ready) == "h264"
                    and abs(probe(self.ffmpeg, ready)[0] - probe(self.ffmpeg, src)[0]) < 0.5)
        except (OSError, Fail):
            return False

    def _compress(self, src, out, limit_mb, s, e, src_fps):
        duration = e - s
        video, audio, height, fps = plan(limit_mb, duration)
        limit_bytes = limit_mb * 1024 * 1024
        two_pass = True
        for attempt in range(4):
            filters = "scale=-2:'trunc(min(ih,%d)/2)*2'" % height
            if src_fps > fps + 1:
                filters += ",fps=%d" % fps
            sound = [] if self._audio == ["-map", "0:v", "-map", "0:a?"] else self._audio   # по умолчанию — первая дорожка
            # Журнал проходов — короткое имя в рабочей папке (ffmpeg запускается в ней): путь к папке
            # с нелатинскими буквами в имени пользователя кодировщику тогда не нужен.
            common = ["-ss", "%.3f" % s, "-i", src, "-t", "%.3f" % duration, "-vf", filters,
                      "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p", "-b:v", "%dk" % video]
            tail = ["-c:a", "aac", "-b:a", "%dk" % audio, "-ac", "2", "-movflags", "+faststart", out]
            label = "Сжимаю до %d МБ…" % limit_mb
            if two_pass:
                try:
                    self._ffmpeg(common + ["-passlogfile", "pass", "-pass:v", "1", "-an", "-f", "null", "-"],
                                 duration, 0, 45, label)
                    self._ffmpeg(common + sound + ["-passlogfile", "pass", "-pass:v", "2"] + tail, duration, 45, 55, label)
                except Fail:
                    if self._cancel:
                        raise
                    two_pass = False   # два прохода не получились — сжимаем в один, без журнала проходов
            if not two_pass:
                self._ffmpeg(common + sound + ["-maxrate", "%dk" % int(video * 1.3), "-bufsize", "%dk" % (video * 2)] + tail,
                             duration, 0, 100, label)
            if not os.path.isfile(out) or os.path.getsize(out) == 0:
                raise Fail("Сжатие не получилось — подробности в Настройки → Программа → Журнал.")
            size = os.path.getsize(out)
            if size <= limit_bytes:
                break
            video = int(video * limit_bytes / size * 0.94)   # не уложились — ещё раз, чуть скромнее
            if video < 80:
                raise Fail("В %d МБ столько не уместить — обрежьте клип покороче." % limit_mb)
        else:
            raise Fail("Не удалось уложиться в %d МБ — обрежьте клип покороче." % limit_mb)
        for name in os.listdir(self.tmp_dir):
            if name.startswith("pass"):
                try:
                    os.remove(os.path.join(self.tmp_dir, name))
                except OSError:
                    pass
        return True
