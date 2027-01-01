"""Корзина внутри программы: удалённый клип какое-то время лежит рядом с остальными и возвращается
со всеми пометками — избранным, тегами, отметками, подписью.

<папка клипов>/.midnightclips-trash/<номер>/<имя клипа>.mp4 и info.json (прежнее место, пометки, когда удалён).
У каждого клипа своя карточка: испортится одна — остальные это не затронет, а сам клип всё равно вернётся.
"""
import os
import shutil
import sys
import threading
import time
import uuid

from . import safefile
from .games import nice_clip_name, nice_game
from .storage import TRASH_DIR, VIDEO_EXT, free_space

INFO = "info.json"
LOW_SPACE = 10 * 1024 ** 3   # свободно меньше — корзина начинает освобождать место сама
DEFAULT_DAYS = 30            # корзину выключили, а в ней что-то осталось — долежит этот срок
KEEP_FRESH = 86400           # ...но удалённое за последние сутки не трогает


class Trash:
    def __init__(self, library, recycle):
        self.library = library
        self.recycle = recycle        # recycle(path) -> bool: в корзину Windows
        self._lock = threading.RLock()

    def _root(self):
        return os.path.join(self.library.cfg.clips_dir(), TRASH_DIR)

    def _days(self):
        return int(self.library.cfg["trash_days"]) or DEFAULT_DAYS

    def _folder(self, ident):
        """Папка клипа в корзине. Номер приходит из интерфейса — чужую папку по нему не открыть."""
        ident = str(ident)
        if len(ident) != 32 or any(c not in "0123456789abcdef" for c in ident):
            return None
        return os.path.join(self._root(), ident)

    @staticmethod
    def _clip(folder):
        try:
            for name in os.listdir(folder):
                if name.lower().endswith(VIDEO_EXT):
                    return os.path.join(folder, name)
        except OSError:
            pass
        return None

    # ------------------------------------------------------------ удалить и вернуть

    def put(self, path):
        """Удалить клип: в корзину программы, а если она выключена или не вышло — в корзину Windows."""
        library = self.library
        if not library.inside(path) or not os.path.isfile(path):
            return False
        with self._lock:
            ok = int(library.cfg["trash_days"]) > 0 and self._keep(path)
            if not ok:
                ok = self.recycle(path)
            if not ok:
                return False
            library.forget(path)
        folder = os.path.dirname(path)
        try:   # убрать опустевшую папку игры
            if library.inside(folder) and not os.listdir(folder):
                os.rmdir(folder)
        except OSError:
            pass
        return True

    def _keep(self, path):
        folder = os.path.join(self._root(), uuid.uuid4().hex)
        try:
            os.makedirs(folder)
            self._hide()
            info = {"rel": self.library.rel(path), "deleted": time.time(), "mark": self.library.marks_of(path)}
            if safefile.put(os.path.join(folder, INFO), info):   # сначала карточка, потом клип
                os.rename(path, os.path.join(folder, os.path.basename(path)))
                return True
        except OSError:
            pass
        if not self._clip(folder):
            shutil.rmtree(folder, ignore_errors=True)
        return False

    def _hide(self):
        if sys.platform == "win32":
            try:
                import ctypes
                ctypes.windll.kernel32.SetFileAttributesW(self._root(), 0x2)   # скрытая папка
            except Exception:
                pass

    def restore(self, ident):
        """Вернуть клип на прежнее место с пометками. Возвращает новый путь или None."""
        with self._lock:
            folder = self._folder(ident)
            clip = self._clip(folder) if folder else None
            if not clip:
                return None
            info = self._info(folder)
            root = self.library.cfg.clips_dir()
            target = os.path.join(root, *str(info.get("rel") or "").split("/"))
            if not info.get("rel") or not self.library.inside(target) or not target.lower().endswith(VIDEO_EXT):
                target = os.path.join(root, os.path.basename(clip))   # карточка испорчена — хотя бы сам клип
            base, ext = os.path.splitext(target)
            n = 2
            while os.path.exists(target):
                target = "%s (%d)%s" % (base, n, ext)
                n += 1
            try:
                os.makedirs(os.path.dirname(target), exist_ok=True)
                os.rename(clip, target)
            except OSError:
                return None
            mark = dict(info["mark"]) if isinstance(info.get("mark"), dict) else {}
            mark["restored"] = int(time.time())   # автоочистка считает возраст с этого дня, а не заберёт клип обратно
            if self.library.put_marks(target, mark):
                shutil.rmtree(folder, ignore_errors=True)
            # пометки сейчас не записать — карточка остаётся на диске, её можно достать вручную
            return target

    # ------------------------------------------------------------ что внутри

    @staticmethod
    def _info(folder):
        info, trouble = safefile.load(os.path.join(folder, INFO))
        return {} if trouble else info

    def _entries(self):
        """[(номер, папка, клип, карточка, когда удалён, размер)] — от недавно удалённых."""
        out = []
        try:
            names = os.listdir(self._root())
        except OSError:
            return out
        for name in names:
            folder = self._folder(name)
            clip = self._clip(folder) if folder else None
            if not clip:
                continue
            info = self._info(folder)
            try:
                when, size = os.path.getmtime(folder), os.path.getsize(clip)
            except OSError:
                continue
            if isinstance(info.get("deleted"), (int, float)):   # карточка испорчена — считаем от даты папки
                when = info["deleted"]
            out.append((name, folder, clip, info, when, size))
        return sorted(out, key=lambda e: e[4], reverse=True)

    def list(self):
        days = self._days()
        out = []
        for ident, _folder, clip, info, when, size in self._entries():
            name = os.path.splitext(os.path.basename(clip))[0]
            mark = info.get("mark") if isinstance(info.get("mark"), dict) else {}
            rel = str(info.get("rel") or "").split("/")
            out.append({"id": ident, "path": clip, "name": name, "title": nice_clip_name(name), "size": size,
                        "mtime": os.path.getmtime(clip), "deleted": when,
                        "game_title": nice_game(mark.get("game") or (rel[0] if len(rel) > 1 else "")),
                        "left": max(0, int((when + days * 86400 - time.time()) // 86400) + 1),
                        "favorite": bool(mark.get("fav")), "tags": list(mark.get("tags") or []),
                        "markers": len(mark.get("markers") or [])})
        return out

    def summary(self):
        entries = self._entries()
        return {"count": len(entries), "bytes": sum(e[5] for e in entries)}

    # ------------------------------------------------------------ удалить насовсем

    @staticmethod
    def _drop(folder, clip):
        try:
            os.remove(clip)
        except OSError:
            return False   # файл занят — карточка остаётся, попробуем в другой раз
        shutil.rmtree(folder, ignore_errors=True)
        return True

    def empty(self, idents=None):
        """Удалить насовсем: выбранные клипы или все (None). Возвращает (сколько, байт)."""
        wanted = None if idents is None else {str(i) for i in idents}
        count = freed = 0
        with self._lock:
            for ident, folder, clip, _info, _when, size in self._entries():
                if (wanted is None or ident in wanted) and self._drop(folder, clip):
                    count += 1
                    freed += size
        return count, freed

    def expire(self, now=None, free=free_space):
        """Убрать то, что пролежало свой срок, а когда на диске тесно — и более свежее, начиная со старого."""
        now = now or time.time()
        days = self._days()
        count = freed = 0
        with self._lock:
            for _ident, folder, clip, _info, when, size in reversed(self._entries()):
                age = now - when
                if age <= days * 86400:
                    left = free(self._root())
                    if age <= KEEP_FRESH or left is None or left >= LOW_SPACE:
                        continue
                if self._drop(folder, clip):
                    count += 1
                    freed += size
        return count, freed
