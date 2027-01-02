"""Значок игры для статуса в Discord — маленькая картинка в правом нижнем углу большой.

Откуда берётся, по очереди:
1. Список игр, которые знает сам Discord (discord.com/api/applications/detectable): там у каждой игры есть имена её
   программ и квадратный значок. Список скачивается раз в неделю и лежит в кэше.
2. Steam: номер игры (appid) — из appmanifest библиотеки, хэш значка — из кэша самого Steam
   (appcache/librarycache/<appid>/<хэш>.jpg) или из открытого ICommunityService/GetApps.
Ищется в фоне: статус сначала уходит без значка, значок добавится, как только найдётся."""
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from . import APP_NAME, __version__

DETECTABLE_URL = "https://discord.com/api/v9/applications/detectable"
APP_URL = "https://discord.com/api/v9/applications/%s/rpc"
STEAM_APPS_URL = "https://api.steampowered.com/ICommunityService/GetApps/v1/?"
DISCORD_ICON = "https://cdn.discordapp.com/app-icons/%s/%s.png?size=256"
STEAM_ICON = "https://shared.fastly.steamstatic.com/community_assets/images/apps/%s/%s.jpg"
LIST_AGE = 7 * 24 * 3600
HEX40 = re.compile(r"^[0-9a-f]{40}$")


def _get(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": "%s/%s" % (APP_NAME, __version__)})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def _norm(path):
    return str(path or "").replace("\\", "/").lower().strip("/")


# ---------------------------------------------------------------- список игр Discord

def _icon_of(app):
    return app.get("icon_hash") or app.get("icon") or ""


def name_key(title):
    """«Garry's Mod» → «garrysmod»: названия сравниваются без пробелов, знаков и регистра."""
    return "".join(c for c in str(title or "").lower() if c.isalnum())


def index_detectable(apps):
    """Из списка Discord: {"exe": {имя exe: [(хвост пути, id, значок), …]}, "steam": {id: номер в Steam},
    "icon_by_steam": {номер в Steam: (id, значок)}, "name": {название без пробелов и знаков: (id, значок)}}.
    В списке Discord «>hl2.exe» значит «ровно это имя», «win64/gmod.exe» — конец пути к программе."""
    by_exe, steam, by_steam, by_name = {}, {}, {}, {}
    for app in apps or []:
        app_id, icon = str(app.get("id") or ""), str(_icon_of(app))
        if not app_id:
            continue
        for title in [app.get("name")] + list(app.get("aliases") or []):
            if name_key(title):
                by_name.setdefault(name_key(title), (app_id, icon))
        for ex in app.get("executables") or []:
            if ex.get("os") not in (None, "win32"):
                continue
            name = _norm(str(ex.get("name") or "").lstrip(">"))
            if name:
                by_exe.setdefault(name.rsplit("/", 1)[-1], []).append((name, app_id, icon))
        for sku in app.get("third_party_skus") or []:
            if sku.get("distributor") == "steam" and str(sku.get("id") or "").isdigit():
                steam.setdefault(app_id, str(sku["id"]))
                if icon:
                    by_steam.setdefault(str(sku["id"]), (app_id, icon))
    return {"exe": by_exe, "steam": steam, "icon_by_steam": by_steam, "name": by_name}


def _pick(index, exe, path):
    """Какая игра из списка Discord запущена: (хвост пути, id, значок) или None. Имя программы у разных игр
    бывает одинаковым (hl2.exe, game.exe) — тогда нужна игра с таким же концом пути; иначе — только если игра одна."""
    found = index["exe"].get(_norm(exe)) or []
    full = _norm(path)
    tails = [f for f in found if "/" in f[0] and full.endswith("/" + f[0])]
    pick = tails or ([found[0]] if len({f[1] for f in found}) == 1 else [])
    return max(pick, key=lambda f: len(f[0])) if pick else None


def discord_icon(index, exe, path=""):
    """Значок игры из списка Discord или ""."""
    got = _pick(index, exe, path)
    return DISCORD_ICON % (got[1], got[2]) if got and got[2] else ""


def steam_of(index, exe, path=""):
    """Номер игры в Steam по списку Discord (у игр там записаны их номера в магазинах) или ""."""
    got = _pick(index, exe, path)
    return index["steam"].get(got[1], "") if got else ""


def discord_icon_steam(index, appid):
    got = index["icon_by_steam"].get(str(appid)) if appid else None
    return DISCORD_ICON % got if got else ""


# ---------------------------------------------------------------- Steam

def steam_appid(path):
    """Номер игры Steam по пути к её программе (…/steamapps/common/<папка>/…) или ""."""
    m = re.search(r"[\\/]steamapps[\\/]common[\\/]([^\\/]+)", str(path or ""), re.I)
    if not m:
        return ""
    apps_dir = path[:m.start() + 1] + "steamapps"
    want = m.group(1).lower()
    try:
        names = os.listdir(apps_dir)
    except OSError:
        return ""
    for name in names:
        low = name.lower()
        if not (low.startswith("appmanifest_") and low.endswith(".acf")):
            continue
        try:
            with open(os.path.join(apps_dir, name), encoding="utf-8", errors="replace") as f:
                text = f.read(65536)
        except OSError:
            continue
        inst = re.search(r'"installdir"\s+"([^"]*)"', text, re.I)
        if inst and inst.group(1).lower() == want:
            appid = re.search(r'"appid"\s+"(\d+)"', text, re.I)
            return appid.group(1) if appid else low[12:-4]
    return ""


def steam_dirs(path=""):
    """Где может быть сам Steam (там appcache): из реестра, по пути игры, обычные места."""
    dirs = []
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
            dirs.append(str(winreg.QueryValueEx(key, "SteamPath")[0]))
    except Exception:
        pass
    m = re.search(r"[\\/]steamapps[\\/]", str(path or ""), re.I)
    if m:
        dirs.append(path[:m.start()])
    dirs += [r"C:\Program Files (x86)\Steam", r"C:\Program Files\Steam"]
    seen, out = set(), []
    for d in dirs:
        key = _norm(d)
        if d and key not in seen:
            seen.add(key)
            out.append(d)
    return out


def steam_icon_hash(appid, dirs):
    """Хэш значка из кэша Steam: appcache/librarycache/<appid>/<40 знаков>.jpg."""
    for d in dirs:
        folder = os.path.join(d, "appcache", "librarycache", str(appid))
        try:
            names = os.listdir(folder)
        except OSError:
            continue
        for name in names:
            stem, ext = os.path.splitext(name.lower())
            if ext == ".jpg" and HEX40.match(stem):
                return stem
    return ""


def app_icon_online(app_id):
    """Значок из карточки приложения Discord: у части игр (Roblox) в общем списке его нет."""
    try:
        icon = str(json.loads(_get(APP_URL % app_id, timeout=10).decode("utf-8")).get("icon") or "")
    except urllib.error.HTTPError as e:
        if e.code == 429:
            raise
        return ""
    return DISCORD_ICON % (app_id, icon) if re.fullmatch(r"(?:a_)?[0-9a-f]{32}", icon) else ""


def steam_icon_online(appid):
    q = urllib.parse.urlencode({"appids[0]": appid})
    data = json.loads(_get(STEAM_APPS_URL + q, timeout=10).decode("utf-8"))
    for app in (data.get("response") or {}).get("apps") or []:
        icon = str(app.get("icon") or "")
        if HEX40.match(icon):
            return icon
    return ""


# ---------------------------------------------------------------- поиск в фоне

class GameArt:
    """url(exe, path) — значок, если уже известен, иначе "" и поиск в фоне; когда найдётся — on_found()."""

    def __init__(self, cache_dir, log=None, on_found=None):
        self.cache_dir = cache_dir
        self._log = log or (lambda text: None)
        self.on_found = on_found
        self._known = {}          # exe → url ("" — не нашли)
        self._busy = set()
        self._index = None
        self._lock = threading.Lock()
        self._load()

    def _file(self):
        return os.path.join(self.cache_dir, "game_icons.json")

    def _load(self):
        try:
            with open(self._file(), encoding="utf-8") as f:
                data = json.load(f)
            self._known = {k: v for k, v in data.items() if v}   # не найденное — искать заново при запуске
        except (OSError, ValueError):
            pass

    def _save(self):
        try:
            with open(self._file(), "w", encoding="utf-8") as f:
                json.dump({k: v for k, v in self._known.items() if v}, f, ensure_ascii=False)
        except OSError:
            pass

    def url(self, exe, path=""):
        exe = (exe or "").lower()
        if not exe:
            return ""
        with self._lock:
            if exe in self._known:
                return self._known[exe]
            if exe in self._busy:
                return ""
            self._busy.add(exe)
        threading.Thread(target=self._find_bg, args=(exe, path), daemon=True, name="game-icon").start()
        return ""

    def _find_bg(self, exe, path):
        try:
            url = self.find(exe, path)
        except Exception as e:
            self._log("значок игры %s: %s" % (exe, e))
            url = ""
        with self._lock:
            self._known[exe] = url
            self._busy.discard(exe)
            if url:
                self._save()
        if url:
            self._log("значок игры %s найден" % exe)
            if self.on_found:
                self.on_found()

    def detectable(self):
        """Список игр Discord: из кэша, если ему меньше недели, иначе скачать заново."""
        if self._index is not None:
            return self._index
        file = os.path.join(self.cache_dir, "discord_games.json")
        apps = None
        try:
            if time.time() - os.path.getmtime(file) < LIST_AGE:
                with open(file, encoding="utf-8") as f:
                    apps = json.load(f)
                if apps and not any("name" in a for a in apps):
                    apps = None            # кэш прежней версии программы — без названий
        except (OSError, ValueError):
            pass
        if apps is None:
            try:
                apps = json.loads(_get(DETECTABLE_URL, timeout=30).decode("utf-8"))
                small = [{"id": a.get("id"), "icon": _icon_of(a), "name": a.get("name"),
                          "aliases": a.get("aliases"), "executables": a.get("executables"),
                          "third_party_skus": a.get("third_party_skus")} for a in apps
                         if a.get("executables") or a.get("third_party_skus")]
                with open(file, "w", encoding="utf-8") as f:
                    json.dump(small, f)
                apps = small
            except Exception as e:
                self._log("список игр Discord не скачать: %s" % e)
                try:   # старый кэш лучше, чем ничего
                    with open(file, encoding="utf-8") as f:
                        apps = json.load(f)
                except (OSError, ValueError):
                    apps = []
        self._index = index_detectable(apps)
        return self._index

    def find_title(self, title, folder=""):
        """Значок по названию игры из галереи: сама игра может быть уже удалена с компьютера. folder — папка клипов:
        в ней прежнее название или имя программы («Roblox Player Beta» → RobloxPlayerBeta.exe)."""
        index = self.detectable()
        for text in (title, folder):
            got = index["name"].get(name_key(text))
            if not got and text:
                got = (_pick(index, str(text).replace(" ", "") + ".exe", "") or (0, 0, 0))[1:]
            if not got or not got[0]:
                continue
            if got[1]:
                return DISCORD_ICON % tuple(got)
            url = app_icon_online(got[0])
            if url:
                return url
            appid = index["steam"].get(got[0])
            icon = steam_icon_online(appid) if appid else ""
            if icon:
                return STEAM_ICON % (appid, icon)
        return ""

    def find(self, exe, path=""):
        """Номер игры в Steam — из её папки или из списка Discord; по нему значок Steam (он точно открывается
        снаружи). Игре не из Steam — значок из списка Discord."""
        index = self.detectable()
        appid = steam_appid(path) or steam_of(index, exe, path)
        if appid:
            icon = steam_icon_hash(appid, steam_dirs(path))
            if not icon:
                try:
                    icon = steam_icon_online(appid)
                except Exception as e:
                    self._log("значок Steam %s не узнать: %s" % (appid, e))
            if icon:
                return STEAM_ICON % (appid, icon)
        return discord_icon(index, exe, path)
