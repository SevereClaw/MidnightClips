"""Список сохранённых клипов, превью и длительность."""
import base64
import hashlib
import json
import os
import re
import subprocess
import sys
import threading
import time

from . import marks as marks_file
from .games import nice_clip_name, nice_game
from .storage import TRASH_DIR

NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0
CALM = NO_WINDOW | 0x00004000 if sys.platform == "win32" else 0   # превью — с пониженным приоритетом
VIDEO_EXT = (".mp4", ".mkv", ".mov", ".webm")
# что ещё хранится о клипе: отметки, фразы друзей, игра на экране («game») или рабочий стол («desk»),
# что смотрели в браузере или плеере («show»), кто был в Discord, своя подпись на превью («label»),
# когда клип вернули из корзины («restored»)
EXTRA_MARKS = ("markers", "voices", "voices_off", "voices_vol", "game", "desk", "show", "people", "label", "restored")


class Library:
    def __init__(self, cfg, ffmpeg, cache_dir):
        self.cfg = cfg
        self.ffmpeg = ffmpeg
        self.thumbs = os.path.join(cache_dir, "thumbs")
        os.makedirs(self.thumbs, exist_ok=True)
        self._meta_path = os.path.join(cache_dir, "meta.json")
        self._lock = threading.Lock()
        try:
            with open(self._meta_path, "r", encoding="utf-8") as f:
                self._meta = json.load(f)
        except (OSError, ValueError):
            self._meta = {}
        self._marks = {}
        self._marks_dir = None
        self._marks_state = marks_file.OK
        self.on_marks_trouble = None   # on_marks_trouble(marks.RESTORED / LOST / LOCKED) — предупредить пользователя

    # ------------------------------------------------- избранное и теги

    def _load_marks(self):
        """Пометки хранятся рядом с клипами: {относительный путь: {"fav": bool, "tags": [...]}}.
        Если файл сейчас не читается, _marks_dir остаётся None: пометки неизвестны, и писать поверх нельзя."""
        root = self.cfg.clips_dir()
        if self._marks_dir != root:
            self._marks, state = marks_file.read(root)
            self._marks_dir = None if state == marks_file.LOCKED else root
            if state == marks_file.LOST:   # что было в избранном, неизвестно — автоочистка могла бы его удалить
                self.cfg.update({"cleanup_days": 0, "cleanup_gb": 0})
            if state != self._marks_state:
                self._marks_state = state
                if state != marks_file.OK and self.on_marks_trouble:
                    threading.Thread(target=self.on_marks_trouble, args=(state,), daemon=True).start()
        return self._marks

    def _save_marks(self):
        return self._marks_dir is not None and marks_file.write(self._marks_dir, self._marks)

    def rel(self, path):
        return os.path.relpath(os.path.realpath(path), os.path.realpath(self.cfg.clips_dir())).replace(os.sep, "/")

    def _set_mark(self, path, **values):
        if not self.inside(path):
            return False
        with self._lock:
            marks = self._load_marks()
            if self._marks_dir is None:
                return False
            entry = dict(marks.get(self.rel(path), {}))
            entry.update(values)
            if any(entry.get(k) for k in ("fav", "tags") + EXTRA_MARKS):
                clean = {"fav": bool(entry.get("fav")), "tags": entry.get("tags") or []}
                for key in EXTRA_MARKS:
                    if entry.get(key):
                        clean[key] = entry[key]
                marks[self.rel(path)] = clean
            else:
                marks.pop(self.rel(path), None)
            return self._save_marks()

    def set_favorite(self, path, value):
        return self._set_mark(path, fav=bool(value))

    def set_tags(self, path, tags):
        clean, seen = [], set()
        for tag in tags or []:
            tag = " ".join(str(tag).replace("#", " ").replace(",", " ").split())[:24]
            if tag and tag.lower() not in seen:
                seen.add(tag.lower())
                clean.append(tag)
        return self._set_mark(path, tags=clean[:8])

    def set_markers(self, path, seconds):
        """Отметки в клипе (секунды от начала): поставлены клавишей во время игры или в окне клипа."""
        clean = []
        for value in list(seconds or [])[:300]:
            try:
                value = round(float(value), 2)
            except (TypeError, ValueError):
                continue
            if value >= 0 and all(abs(value - v) > 0.3 for v in clean):
                clean.append(value)
        return self._set_mark(path, markers=sorted(clean))

    def set_voices(self, path, voices):
        """Кто и когда говорил в Discord (из Steal Your Voice): [{"name", "s", "e"}] — секунды от начала клипа."""
        clean = []
        for v in list(voices or [])[:5000]:
            try:
                s, e = round(float(v["s"]), 2), round(float(v["e"]), 2)
                name = str(v["name"]).strip()[:40] or "Друг"
            except (KeyError, TypeError, ValueError):
                continue
            if e - s >= 0.05:
                clean.append({"name": name, "s": s, "e": e})
        return self._set_mark(path, voices=clean)

    def set_voices_off(self, path, names):
        """Друзья, которых в этом клипе не должно быть слышно (Discord приглушается в их фразы)."""
        return self._set_mark(path, voices_off=sorted({str(n)[:40] for n in names or [] if str(n).strip()}))

    def set_voices_vol(self, path, levels):
        """Своя громкость друзей из Discord в этом клипе: {имя: 0..2}; 100% не хранится."""
        clean = {}
        for name, v in list((levels or {}).items())[:50]:
            name = str(name).strip()[:40]
            try:
                v = round(max(0.0, min(2.0, float(v))), 2)
            except (TypeError, ValueError):
                continue
            if name and abs(v - 1) >= 0.001:
                clean[name] = v
        return self._set_mark(path, voices_vol=clean)

    def set_activity(self, path, summary):
        """Что было на экране: {"game": имя} или {"desk": True, "show": что смотрели} (см. activity.Activity.summary)."""
        summary = summary or {}
        return self._set_mark(path, game=str(summary.get("game") or "")[:60], desk=bool(summary.get("desk")),
                              show=str(summary.get("show") or "")[:60])

    def set_label(self, path, text):
        """Своя подпись на превью: название игры или что смотрели. Пусто — как определила программа."""
        return self._set_mark(path, label=" ".join(str(text or "").split())[:60])

    def set_people(self, path, names):
        """Кто сидел со мной в голосовом канале Discord за время клипа — по порядку, без повторов."""
        clean = []
        for n in names or []:
            n = str(n).strip()[:40]
            if n and n not in clean:
                clean.append(n)
        return self._set_mark(path, people=clean[:25])

    def marks_of(self, path):
        with self._lock:
            return dict(self._load_marks().get(self.rel(path), {})) if self.inside(path) else {}

    def put_marks(self, path, mark):
        """Вернуть клипу все пометки сразу (из корзины)."""
        return self._set_mark(path, **{k: v for k, v in mark.items() if k in ("fav", "tags") + EXTRA_MARKS})

    def forget(self, path):
        """Клип удалён — убрать его пометки."""
        with self._lock:
            if self._load_marks().pop(self.rel(path), None) is not None:
                self._save_marks()

    def _move_mark(self, old, new):
        with self._lock:
            marks = self._load_marks()
            entry = marks.pop(self.rel(old), None)
            if entry is not None:
                marks[self.rel(new)] = entry
                self._save_marks()

    # -------------------------------------------------------- автоочистка

    def cleanup_plan(self, days, gigabytes, now=None):
        """Какие клипы уйдут при таких настройках. Избранное и только что записанное не трогаем."""
        now = now or time.time()
        clips = self.list()
        doomed = []
        candidates = [c for c in clips if not c["favorite"] and now - c["since"] > 600]
        if days > 0:
            doomed = [c for c in candidates if now - c["since"] > days * 86400]
        if gigabytes > 0:
            total = sum(c["size"] for c in clips) - sum(c["size"] for c in doomed)
            limit = gigabytes * 1024 ** 3
            gone = {c["path"] for c in doomed}
            for clip in sorted(candidates, key=lambda c: c["since"]):   # от самых старых
                if total <= limit:
                    break
                if clip["path"] not in gone:
                    doomed.append(clip)
                    total -= clip["size"]
        return doomed

    def cleanup(self, delete):
        """Выполнить автоочистку по настройкам. delete(path) -> bool. Возвращает (сколько, байт)."""
        with self._lock:
            self._load_marks()
            if self._marks_dir is None:   # избранное сейчас не прочитать — не рискуем
                return 0, 0
        days, gigabytes = int(self.cfg["cleanup_days"]), int(self.cfg["cleanup_gb"])
        if days <= 0 and gigabytes <= 0:
            return 0, 0
        count = freed = 0
        for clip in self.cleanup_plan(days, gigabytes):
            if self.inside(clip["path"]) and delete(clip["path"]):   # пометки и пустую папку убирает Trash.put
                count += 1
                freed += clip["size"]
        return count, freed

    def inside(self, path):
        """Путь должен лежать внутри папки клипов — интерфейсу нельзя трогать чужие файлы."""
        root = os.path.realpath(self.cfg.clips_dir())
        real = os.path.realpath(path)
        try:
            return os.path.commonpath([root, real]) == root and real != root
        except ValueError:
            return False

    def _key(self, path, stat):
        raw = "%s|%d|%d" % (os.path.normcase(path), stat.st_size, int(stat.st_mtime))
        return hashlib.sha1(raw.encode("utf-8")).hexdigest()

    def list(self):
        root = self.cfg.clips_dir()
        clips = []
        with self._lock:
            marks = dict(self._load_marks())
        real_root = os.path.realpath(root)
        for folder, dirs, files in os.walk(root):
            dirs[:] = [d for d in dirs if d != TRASH_DIR]
            for name in files:
                if not name.lower().endswith(VIDEO_EXT):
                    continue
                path = os.path.join(folder, name)
                try:
                    stat = os.stat(path)
                except OSError:
                    continue
                rel = os.path.relpath(folder, root)
                key = self._key(path, stat)
                mark = marks.get(os.path.relpath(os.path.realpath(path), real_root).replace(os.sep, "/"), {})
                clips.append({
                    "favorite": bool(mark.get("fav")),
                    "tags": list(mark.get("tags") or []),
                    "markers": list(mark.get("markers") or []),
                    "voices": list(mark.get("voices") or []),
                    "voices_off": list(mark.get("voices_off") or []),
                    "voices_vol": dict(mark.get("voices_vol") or {}),
                    "shown_game": nice_game(mark.get("game") or ""),   # игра, которая была на экране
                    "desk": bool(mark.get("desk")),           # часто был рабочий стол или Discord
                    "show": mark.get("show") or "",           # что смотрели в браузере или плеере
                    "people": list(mark.get("people") or []), # кто был со мной в Discord
                    "label": mark.get("label") or "",         # своя подпись на превью
                    "path": path,
                    "name": os.path.splitext(name)[0],
                    "title": nice_clip_name(os.path.splitext(name)[0]),   # имя для показа: игра вместо имени программы
                    "game": "" if rel == "." else rel.split(os.sep)[0],
                    "game_title": nice_game("" if rel == "." else rel.split(os.sep)[0]),
                    "size": stat.st_size,
                    "mtime": stat.st_mtime,
                    "since": max(stat.st_mtime, mark.get("restored") or 0),   # от этого дня автоочистка считает возраст
                    "duration": self._meta.get(key, {}).get("duration"),
                    "recording": name.startswith("Запись") or " запись " in name,
                })
        clips.sort(key=lambda c: c["mtime"], reverse=True)
        return clips

    def thumb_file(self, path):
        """Готовый кадр-превью (JPEG) клипа или None, если его ещё не делали."""
        try:
            jpg = os.path.join(self.thumbs, self._key(path, os.stat(path)) + ".jpg")
        except OSError:
            return None
        return jpg if os.path.isfile(jpg) else None

    def thumb(self, path, force=False):
        """Вернуть {'image': data-URL, 'duration': секунды} — кадр делает ffmpeg и кладёт в кэш.
        force — файл вне папки клипов, но его можно показывать (видео, добавленное в монтаж)."""
        if not force and not self.inside(path):
            return None
        try:
            stat = os.stat(path)
        except OSError:
            return None
        key = self._key(path, stat)
        jpg = os.path.join(self.thumbs, key + ".jpg")
        duration = self._meta.get(key, {}).get("duration")
        if not os.path.isfile(jpg) or duration is None:
            try:
                result = subprocess.run(
                    [self.ffmpeg, "-hide_banner", "-y", "-ss", "1", "-i", path, "-frames:v", "1",
                     "-vf", "scale=400:-2", "-q:v", "5", jpg],
                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                    timeout=30, creationflags=CALM)
                text = result.stderr.decode("utf-8", "replace")
            except (OSError, subprocess.SubprocessError):
                text = ""
            found = re.search(r"Duration: (\d+):(\d+):(\d+(?:\.\d+)?)", text)
            if found:
                duration = int(found.group(1)) * 3600 + int(found.group(2)) * 60 + float(found.group(3))
                with self._lock:
                    self._meta[key] = {"duration": duration}
                    if len(self._meta) > 5000:
                        for old in list(self._meta)[:1000]:
                            del self._meta[old]
                    try:
                        with open(self._meta_path, "w", encoding="utf-8") as f:
                            json.dump(self._meta, f)
                    except OSError:
                        pass
        image = None
        try:
            with open(jpg, "rb") as f:
                image = "data:image/jpeg;base64," + base64.b64encode(f.read()).decode("ascii")
        except OSError:
            pass
        return {"image": image, "duration": duration}

    def rename(self, path, new_name):
        if not self.inside(path):
            return None
        clean = "".join(c for c in new_name if c not in '<>:"/\\|?*' and ord(c) >= 32).strip(" .")[:120]
        if not clean:
            return None
        target = os.path.join(os.path.dirname(path), clean + os.path.splitext(path)[1])
        if os.path.exists(target):
            return None
        try:
            os.rename(path, target)
        except OSError:
            return None
        self._move_mark(path, target)
        return target

    def list_mics(self):
        """Имена микрофонов, как их видит ffmpeg (DirectShow)."""
        if sys.platform != "win32":
            return []
        try:
            result = subprocess.run(
                [self.ffmpeg, "-hide_banner", "-list_devices", "true", "-f", "dshow", "-i", "dummy"],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                timeout=15, creationflags=NO_WINDOW)
        except (OSError, subprocess.SubprocessError):
            return []
        text = result.stderr.decode("utf-8", "replace")
        return re.findall(r'"([^"@][^"]*)"\s+\(audio\)', text)
