"""Мини-заставка в начале клипа: аватарка и имя из Discord, название игры, а на Shinri Trial — и персонаж.

Поверх игры во время записи ничего не рисуется: плашка ложится уже на готовый файл, на первые секунды видео.
Заново кодируются только эти секунды (до ближайшего опорного кадра), остальное видео и весь звук копируются как
есть — поэтому длительность, отметки и дорожки не меняются, а качество клипа не страдает.

У перекодированного начала свои параметры кодека (SPS/PPS). Чтобы клип играл везде, у них свой номер, а в файл
записываются оба набора. С HEVC так сделать нельзя (номер не выбрать) — клипы в HEVC остаются без заставки.
Если что-то пошло не так, остаётся клип без заставки: исходный файл заменяется только проверенным."""
import json
import os
import re
import struct
import subprocess
import sys
import threading
import time
import unicodedata
import urllib.request

from . import APP_NAME, __version__, safefile

SHOW = 4.0                 # сколько секунд видна плашка
SLIDE = 0.45               # за сколько она выезжает и уезжает
START = 0.25               # когда начинает выезжать
MIN_CLIP = 3.0             # клип короче — без заставки
PARAM_ID = 15              # номер SPS и PPS у начала клипа: у видеокарт он 0
TMP = ".intro.tmp"
RESERVE = 1024 ** 3        # столько места на диске должно остаться
QUIET = (0x08000000 | 0x00004000) if sys.platform == "win32" else 0   # без окна и с низким приоритетом: идёт игра

YELLOW, BLACK, WHITE = (255, 222, 0, 255), (14, 14, 14, 255), (255, 255, 255, 255)


class Skip(Exception):
    """Заставку сделать нельзя — клип остаётся как есть."""


# ---------------------------------------------------------------- кто играет (Discord)

def avatar_url(user):
    ident, avatar = str(user.get("id") or ""), str(user.get("avatar") or "")
    if not ident.isdigit():
        return ""
    if re.fullmatch(r"(?:a_)?[0-9a-f]{32}", avatar):
        return "https://cdn.discordapp.com/avatars/%s/%s.png?size=256" % (ident, avatar)
    return "https://cdn.discordapp.com/embed/avatars/%d.png" % ((int(ident) >> 22) % 6)


class Profile:
    """Имя и аватарка из Discord. Discord сам называет пользователя, когда программа с ним здоровается (ответ READY).
    Запоминаются на диске — заставка не пустеет, если Discord закрыт."""

    def __init__(self, cache_dir, log=None):
        self._json = os.path.join(cache_dir, "discord_user.json")
        self.avatar_file = os.path.join(cache_dir, "discord_avatar.png")
        self._log = log or (lambda text: None)
        self._lock = threading.Lock()
        self.fresh = False         # Discord уже назвал пользователя в этом сеансе
        saved, trouble = safefile.load(self._json)
        self._user = saved if not trouble and isinstance(saved, dict) else {}

    @property
    def name(self):
        return str(self._user.get("name") or "")

    @property
    def avatar(self):
        return self.avatar_file if self._user.get("url") and os.path.isfile(self.avatar_file) else ""

    def remember(self, user):
        """user — поле user из ответа Discord. Аватарка скачивается, только если сменилась."""
        if not isinstance(user, dict) or not user.get("id"):
            return
        with self._lock:
            self.fresh = True
            name, url = str(user.get("global_name") or user.get("username") or ""), avatar_url(user)
            old = self._user
            done = old.get("url") == url and os.path.isfile(self.avatar_file)
            if not done and url:
                try:
                    req = urllib.request.Request(url, headers={"User-Agent": "%s/%s" % (APP_NAME, __version__)})
                    with urllib.request.urlopen(req, timeout=15) as r:
                        data = r.read(8 * 1024 * 1024)
                    with open(self.avatar_file + ".tmp", "wb") as f:
                        f.write(data)
                    os.replace(self.avatar_file + ".tmp", self.avatar_file)
                    done = True
                except (OSError, ValueError) as e:
                    self._log("заставка: аватарка не скачалась: %s" % e)
                    self.fresh = False   # попробовать ещё раз
            # чужую старую аватарку с новым именем не показываем
            new = {"id": str(user["id"]), "name": name, "url": url if done else ""}
            if old.get("id") == new["id"] and not done:
                new["url"] = old.get("url") or ""
            if new != old:
                self._user = new
                safefile.put(self._json, new)


# ---------------------------------------------------------------- плашка

def _font(size, bold=True):
    from PIL import ImageFont
    fonts = os.path.join(os.environ.get("WINDIR") or r"C:\Windows", "Fonts")
    names = ["segoeuib.ttf", "arialbd.ttf"] if bold else ["seguisb.ttf", "segoeui.ttf", "arial.ttf"]
    linux = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
    for path in [os.path.join(fonts, n) for n in names] + [linux]:
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return ImageFont.load_default(size)


def clean_text(text):
    """Без эмодзи и украшений: в обычном шрифте их нет, вместо них были бы квадратики."""
    text = unicodedata.normalize("NFKC", str(text or ""))
    text = "".join(c for c in text if unicodedata.category(c) not in ("So", "Cs", "Co", "Cn", "Cf", "Cc", "Sk")
                   and not 0xFE00 <= ord(c) <= 0xFE0F)
    return re.sub(r"\s+", " ", text).strip()


def _fit(draw, text, size, width, bold=True):
    """Шрифт, с которым текст влезает в ширину; если и мелким не влез — обрезать с многоточием."""
    smallest = max(8, int(size * 0.7))
    font = _font(size, bold)
    while size > smallest and draw.textlength(text, font=font) > width:
        size -= 1
        font = _font(size, bold)
    if draw.textlength(text, font=font) > width:
        while text and draw.textlength(text + "…", font=font) > width:
            text = text[:-1]
        text = text.rstrip() + "…"
    return text, font


def _picture(path, size):
    """Картинка, обрезанная до квадрата, или None."""
    from PIL import Image, ImageOps
    if not path:
        return None
    try:
        with Image.open(path) as im:
            return ImageOps.fit(im.convert("RGBA"), (size, size), Image.LANCZOS, centering=(0.5, 0.0))
    except (OSError, ValueError, SyntaxError):
        return None


def draw_card(out, video_h, name="", avatar="", game="", character="", character_image="", icon="", video_w=None):
    """Плашка в жёлто-чёрном стиле программы, PNG с прозрачностью. Возвращает (ширина, высота)."""
    from PIL import Image, ImageDraw
    name, game, character = clean_text(name), clean_text(game), clean_text(character)
    k = 2                                     # рисуем вдвое крупнее: края получаются гладкими
    u = video_h / 1080.0 * k
    px = lambda v: max(1, int(round(v * u)))
    rows = []                                 # (текст, размер, жирный, цвет)
    if name:
        rows.append((name, 42, True, WHITE))
    if game:
        rows.append((game, 30 if name else 42, not name, YELLOW))
    if character:
        rows.append(("Персонаж: " + character, 28, True, BLACK))
    if not rows:
        raise Skip("показывать нечего")
    high, slant, photo = px(156), px(26), px(116)
    # на узком видео (вертикальный экран) плашка не шире кадра
    limit = min(px(620), int((video_w or 10 ** 6) * k * 0.9) - px(300))
    probe = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    fitted = [_fit(probe, t, px(s), max(px(80), limit), b) + (px(s), c) for t, s, b, c in rows]
    text_w = max(int(probe.textlength(t, font=f)) for t, f, _s, _c in fitted)
    face = _picture(character_image, photo) if character else None
    left = px(30) + photo + px(24)
    wide = left + text_w + px(34) + (photo + px(10) if face else 0) + slant
    im = Image.new("RGBA", (wide + px(16), high + px(10)), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    shape = lambda dx, dy: [(dx + slant, dy), (dx + wide, dy), (dx + wide - slant, dy + high), (dx, dy + high)]
    d.polygon(shape(px(14), px(8)), fill=YELLOW)        # жёлтая тень
    d.polygon(shape(0, 0), fill=BLACK)

    def circle(picture, x):
        y = (high - photo) // 2
        ring = px(5)
        d.ellipse((x - ring, y - ring, x + photo + ring, y + photo + ring), fill=YELLOW)
        mask = Image.new("L", (photo, photo), 0)
        ImageDraw.Draw(mask).ellipse((0, 0, photo - 1, photo - 1), fill=255)
        back = Image.new("RGBA", (photo, photo), BLACK)
        back.alpha_composite(picture)
        im.paste(back, (x, y), mask)

    picture = _picture(avatar, photo) or _picture(icon, photo)
    if picture:
        circle(picture, px(30))
    if face:
        circle(face, wide - slant - photo - px(12))
    gap = px(9)
    total = sum(s for _t, _f, s, _c in fitted) + gap * (len(fitted) - 1)
    y = (high - total) // 2
    for text, font, size, color in fitted:
        if color == BLACK:                    # персонаж — чёрным на жёлтой полоске
            tw = d.textlength(text, font=font)
            d.polygon([(left - px(4), y - px(4)), (left + tw + px(14), y - px(4)),
                       (left + tw + px(8), y + size + px(6)), (left - px(10), y + size + px(6))], fill=YELLOW)
        d.text((left, y + size / 2.0), text, font=font, fill=color, anchor="lm")
        y += size + gap
    im = im.resize((max(2, im.width // k), max(2, im.height // k)), Image.LANCZOS)
    im.save(out)
    return im.size


# ---------------------------------------------------------------- параметры H.264 внутри mp4

_INSIDE = {b"moov": 0, b"trak": 0, b"mdia": 0, b"minf": 0, b"stbl": 0, b"stsd": 8, b"avc1": 78, b"avc3": 78}


def _find_avcc(moov):
    """Путь к avcC внутри moov: [(где начинается коробка, её размер), …], последняя — сама avcC."""
    def walk(start, end, path):
        at = start
        while at + 8 <= end:
            size, kind = struct.unpack(">I4s", moov[at:at + 8])
            if size < 8 or at + size > end:
                return None
            if kind == b"avcC":
                return path + [(at, size)]
            if kind in _INSIDE:
                found = walk(at + 8 + _INSIDE[kind], at + size, path + [(at, size)])
                if found:
                    return found
            at += size
        return None
    return walk(0, len(moov), [])


def _read_moov(f):
    """(где moov в файле, его байты, последняя ли это коробка)."""
    f.seek(0, 2)
    total, at = f.tell(), 0
    while at + 8 <= total:
        f.seek(at)
        head = f.read(16)
        size, kind = struct.unpack(">I4s", head[:8])
        if size == 1:
            size = struct.unpack(">Q", head[8:16])[0]
        elif size == 0:
            size = total - at
        if size < 8:
            break
        if kind == b"moov":
            f.seek(at)
            return at, f.read(size), at + size >= total
        at += size
    raise Skip("в файле нет оглавления")


def _split_avcc(body):
    """Содержимое avcC: (начало, [SPS], [PPS], хвост)."""
    def units(at, count):
        out = []
        for _ in range(count):
            size = struct.unpack(">H", body[at:at + 2])[0]
            out.append(body[at + 2:at + 2 + size])
            at += 2 + size
        return out, at
    sps, at = units(6, body[5] & 31)
    pps, at = units(at + 1, body[at])
    return body[:5], sps, pps, body[at:]


def read_params(path):
    """(SPS, PPS) видео в mp4. Skip — это не H.264."""
    with open(path, "rb") as f:
        _at, moov, _last = _read_moov(f)
    found = _find_avcc(moov)
    if not found:
        raise Skip("видео не в H.264")
    at, size = found[-1]
    _head, sps, pps, _tail = _split_avcc(moov[at + 8:at + size])
    return sps, pps


def add_params(path, sps, pps):
    """Дописать в mp4 ещё параметры кодека. Оглавление должно быть в конце файла — тогда кадры не сдвигаются."""
    with open(path, "r+b") as f:
        start, moov, last = _read_moov(f)
        found = _find_avcc(moov)
        if not found or not last:
            raise Skip("неожиданное устройство файла")
        at, size = found[-1]
        head, own_sps, own_pps, tail = _split_avcc(moov[at + 8:at + size])
        pack = lambda units: b"".join(struct.pack(">H", len(x)) + x for x in units)
        all_sps, all_pps = own_sps + sps, own_pps + pps
        body = (head + bytes([0xE0 | len(all_sps)]) + pack(all_sps) + bytes([len(all_pps)]) + pack(all_pps) + tail)
        grow = len(body) + 8 - size
        out = bytearray(moov[:at + 8] + body + moov[at + size:])
        for box, old in found:
            out[box:box + 4] = struct.pack(">I", old + grow)
        f.seek(start)
        f.write(out)


# ---------------------------------------------------------------- наложение на клип

def _run(cmd, cwd=None, timeout=600):
    try:
        result = subprocess.run(cmd, cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=subprocess.PIPE, creationflags=QUIET, timeout=timeout)
    except (OSError, subprocess.SubprocessError) as e:
        raise Skip("ffmpeg: %s" % e)
    return result.returncode, result.stderr.decode("utf-8", "replace")


def _must(cmd, timeout=600):
    code, text = _run(cmd, timeout=timeout)
    if code:
        raise Skip("ffmpeg (код %s): %s" % (code, text[-1500:]))


def key_times(ffmpeg, path, until):
    """(времена опорных кадров в начале клипа, с какой секунды начинается сам файл: ffmpeg считает времена от неё)."""
    _code, text = _run([ffmpeg, "-hide_banner", "-skip_frame", "nokey", "-t", "%.3f" % until, "-i", path,
                        "-map", "0:v:0", "-an", "-fps_mode", "passthrough", "-vf", "showinfo", "-f", "null", "-"])
    origin = re.search(r"Duration: [^\n]*?start: (-?[\d.]+)", text)
    return ([float(x) for x in re.findall(r"Parsed_showinfo.*? pts_time:\s*(-?[\d.]+)", text)],
            float(origin.group(1)) if origin else 0.0)


def _decode(ffmpeg, path, seconds):
    """(сколько кадров раскодировалось, были ли ошибки)."""
    _code, text = _run([ffmpeg, "-hide_banner", "-loglevel", "level+info", "-nostats", "-t", "%.3f" % seconds, "-i", path,
                        "-map", "0:v:0", "-an", "-fps_mode", "passthrough", "-vf", "showinfo", "-f", "null", "-"])
    return len(re.findall(r"Parsed_showinfo.*? n: *\d+ ", text)), bool(re.search(r"\[(?:error|fatal)\]", text))


def add(ffmpeg, path, card, info, titles=()):
    """Положить плашку card (PNG) на начало клипа path. info — tools.media_info(path);
    titles — ключи ffmpeg с названиями дорожек. Skip — не вышло, файл не тронут."""
    if info["duration"] < MIN_CLIP:
        raise Skip("клип слишком короткий")
    sps, pps = read_params(path)
    import shutil
    if shutil.disk_usage(os.path.dirname(os.path.abspath(path))).free < os.path.getsize(path) + RESERVE:
        raise Skip("мало места на диске")
    length = min(SHOW, info["duration"] - 1.0)
    keys, origin = key_times(ffmpeg, path, length + 16)
    if not keys:
        raise Skip("нет опорных кадров")
    start = keys[0] + START    # звук в файле может начинаться на мгновение раньше картинки
    end = start + length
    cut = next((t for t in keys[1:] if t >= end), None)
    if cut is None and info["duration"] > length + 16:
        raise Skip("опорные кадры слишком редко")
    base = path + ".%d" % threading.get_ident()
    head, whole, listing = base + ".head" + TMP, base + TMP, base + ".list" + TMP
    try:
        m = max(8, int(info["h"] * 0.045))
        inn = "pow(1-min(1,max(0,(t-%.3f)/%.3f)),3)" % (start, SLIDE)
        out = "pow(min(1,max(0,(t-%.3f)/%.3f)),3)" % (end - SLIDE, SLIDE)
        graph = ("[1:v]format=rgba,scale=out_color_matrix=bt709:out_range=tv,format=yuva420p[card];"
                 "[0:v]%s[v];[v][card]overlay=x='%d-(w+%d)*(%s+%s)':y=%d:eval=frame:eof_action=pass:format=yuv420,"
                 "format=yuv420p[out]") % (
                     "trim=end=%.6f" % (cut - 0.0005) if cut is not None else "null", m, m + 4, inn, out,
                     int(info["h"] * 0.72))
        threads = max(2, (os.cpu_count() or 4) // 2)
        cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y"]
        if cut is not None:
            cmd += ["-t", "%.3f" % (cut + 1)]
        cmd += ["-i", path, "-loop", "1", "-framerate", "60", "-t", "%.3f" % end, "-i", card,
                "-filter_complex", graph, "-map", "[out]", "-an", "-sn", "-dn", "-fps_mode", "passthrough",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-bf", "0", "-threads", str(threads),
                "-x264-params", "sps-id=%d" % PARAM_ID, "-video_track_timescale", "90000", "-f", "mp4", head]
        _must(cmd)
        add_params(head, sps, pps)
        name = lambda p: "file '%s'\n" % os.path.abspath(p).replace("\\", "/").replace("'", "'\\''")
        with open(listing, "w", encoding="utf-8") as f:
            f.write("ffconcat version 1.0\n" + name(head))
            if cut is not None:
                # кусок начинается точно с опорного кадра; его место в клипе — там же, где и было
                f.write("duration %.6f\n" % (cut - keys[0]) + name(path) + "inpoint %.6f\n" % (cut + origin))
        _must([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-itsoffset", "%.6f" % keys[0],
               "-f", "concat", "-safe", "0", "-i", listing, "-i", path, "-map", "0:v:0", "-map", "1:a?",
               "-map_metadata", "1", "-c", "copy"] + list(titles) + ["-movflags", "+faststart", "-f", "mp4", whole],
              timeout=3600)
        # проверка: столько же кадров, что и было, и стык играет без ошибок
        till = min(info["duration"], (cut or info["duration"]) + 2)
        was, was_bad = _decode(ffmpeg, path, till)
        now, now_bad = _decode(ffmpeg, whole, till)
        if abs(was - now) > 1 or (now_bad and not was_bad):
            raise Skip("проверка не прошла: кадров %d из %d%s" % (now, was, ", есть ошибки" if now_bad else ""))
        for attempt in range(10):             # файл на мгновение могут держать антивирус или проводник
            try:
                os.replace(whole, path)
                break
            except OSError as e:
                if attempt == 9:
                    raise Skip("файл занят: %s" % e)
                time.sleep(0.3)
    finally:
        for tmp in (head, whole, listing):
            try:
                os.remove(tmp)
            except OSError:
                pass
