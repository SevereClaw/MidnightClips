"""Картинки для фильтров галереи: аватарки друзей из Discord и значки игр вместо надписей.

Друзья: номер в Discord присылает Steal Your Voice (у тех, кто говорил), а у старых клипов, где есть только имя, его
находит бот — среди участников своих серверов, по точному совпадению. Аватарку по номеру называет тоже бот.
Игры: по названию в списке игр Discord (gameart). Всё лежит в кэше; новое ищется в фоне, по очереди и не спеша."""
import base64
import hashlib
import io
import os
import threading
import time
import urllib.error

from . import discord_bot, gameart, safefile
from .intro import avatar_url

FRESH = 7 * 86400          # аватарку друга проверять раз в неделю
RETRY = 86400              # не нашлось — попробовать снова через день
SIZE = 96
PAUSE = 0.4                # между запросами: у Discord есть предел


class Faces:
    """look(имена, игры) — что уже есть; остальное ищется в фоне, и когда нашлось — on_found()."""

    def __init__(self, data_dir, cache_dir, art, token, log=None, on_found=None):
        self.folder = os.path.join(cache_dir, "faces")
        self._file = os.path.join(data_dir, "faces.json")
        self.art, self.token = art, token      # token() — токен бота или ""
        self._log = log or (lambda text: None)
        self.on_found = on_found or (lambda: None)
        self._lock = threading.Lock()
        self._todo = []
        self._running = False
        saved, trouble = safefile.load(self._file)
        saved = saved if not trouble else {}
        # people: имя → {"id", "url", "at"}; games: название → {"url", "at"}
        self.people = {k: v for k, v in (saved.get("people") or {}).items() if isinstance(v, dict)}
        self.games = {k: v for k, v in (saved.get("games") or {}).items() if isinstance(v, dict)}

    def learn(self, name, ident):
        """Steal Your Voice назвал номер друга."""
        name, ident = str(name or "").strip()[:40], str(ident or "")
        if not name or name == "Друг" or not ident.isdigit():
            return
        with self._lock:
            if (self.people.get(name) or {}).get("id") != ident:
                self.people[name] = {"id": ident, "url": "", "at": 0}
                self._save()

    def _save(self):
        safefile.put(self._file, {"people": self.people, "games": self.games})

    def _path(self, url):
        return os.path.join(self.folder, hashlib.sha1(url.encode("utf-8")).hexdigest() + ".png")

    def _image(self, url):
        if not url:
            return ""
        try:
            with open(self._path(url), "rb") as f:
                return "data:image/png;base64," + base64.b64encode(f.read()).decode("ascii")
        except OSError:
            return ""

    def look(self, names, games):
        """names — имена друзей, games — {название: папка клипов}.
        {"people": {имя: {"id", "image"}}, "games": {название: картинка}}; нет картинки — пусто."""
        now, out, todo = time.time(), {"people": {}, "games": {}}, []
        token = bool(self.token())
        with self._lock:
            for name in names:
                item = self.people.get(name) or {}
                image = self._image(item.get("url"))
                out["people"][name] = {"id": item.get("id") or "", "image": image}
                if token and now - (item.get("at") or 0) > (FRESH if image else RETRY):
                    todo.append(("people", name, ""))
            for title, folder in games.items():
                item = self.games.get(title) or {}
                image = self._image(item.get("url"))
                out["games"][title] = image
                if not image and now - (item.get("at") or 0) > RETRY:
                    todo.append(("games", title, folder))
            self._todo = todo
            if todo and not self._running:
                self._running = True
                threading.Thread(target=self._work, daemon=True, name="faces").start()
        return out

    def _work(self):
        changed = False
        while True:
            with self._lock:
                if not self._todo:
                    self._running = False
                    break
                kind, key, folder = self._todo.pop(0)
            try:
                changed = (self._person(key) if kind == "people" else self._game(key, folder)) or changed
            except Exception as e:          # нет связи, предел запросов — до следующего открытия галереи
                self._log("картинки в фильтрах: %s: %s" % (key, e))
                with self._lock:
                    self._todo = [t for t in self._todo if t[0] != kind]
            time.sleep(PAUSE)
        if changed:
            self.on_found()

    def _person(self, name):
        token = self.token()
        ident = (self.people.get(name) or {}).get("id") or ""
        try:
            who = discord_bot.user(token, ident) if ident else discord_bot.find_member(token, name)
        except discord_bot.BotError as e:
            if e.code != 404:
                raise
            who = None
        url = avatar_url(who) if who else ""
        fetched = self._fetch(url)
        with self._lock:
            old = self.people.get(name) or {}
            if not ident and old.get("id"):    # пока искали по имени, номер прислал Steal Your Voice — он вернее
                return False
            new = {"id": str(who["id"]) if who else ident, "url": url or old.get("url") or "", "at": time.time()}
            self.people[name] = new
            self._save()
        return fetched or new["id"] != (old.get("id") or "")

    def _game(self, title, folder):
        url = self.art.find_title(title, folder)
        fetched = self._fetch(url)
        with self._lock:
            # список игр не скачался — это не «игры нет», спросить при следующем открытии
            if url or self.art.detectable()["name"]:
                self.games[title] = {"url": url, "at": time.time()}
                self._save()
        return fetched

    def _fetch(self, url):
        """Скачать и уменьшить картинку. True — появилась новая."""
        if not url or os.path.isfile(self._path(url)):
            return False
        from PIL import Image
        try:
            data = gameart._get(url, timeout=15)
        except urllib.error.HTTPError as e:
            if e.code == 429:
                raise
            return False                   # картинки по этому адресу нет — остальные всё равно искать
        try:
            with Image.open(io.BytesIO(data)) as im:
                small = im.convert("RGBA")
        except (OSError, ValueError, SyntaxError):
            return False
        small.thumbnail((SIZE, SIZE), Image.LANCZOS)
        os.makedirs(self.folder, exist_ok=True)
        tmp = self._path(url) + ".tmp"
        small.save(tmp, "PNG")
        os.replace(tmp, self._path(url))
        return True
