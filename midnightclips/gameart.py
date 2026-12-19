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
import urllib.parse
import urllib.request

from . import APP_NAME, __version__

DETECTABLE_URL = "https://discord.com/api/v9/applications/detectable"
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
    return app.get("icon_hash") or app.get("icon")


def index_detectable(apps):
    """{имя exe: [(хвост пути, id, значок), …]} и {"steam:<appid>": …} — только приложения со значком.
    В списке Discord «>hl2.exe» значит «ровно это имя», «win64/gmod.exe» — конец пути к программе."""
    out = {}
    for app in apps or []:
        icon, app_id = _icon_of(app), app.get("id")
        if not icon or not app_id:
            continue
        for ex in app.get("executables") or []:
            if ex.get("os") not in (None, "win32"):
                continue
            name = _norm(str(ex.get("name") or "").lstrip(">"))
            if name:
                out.setdefault(name.rsplit("/", 1)[-1], []).append((name, str(app_id), str(icon)))
        for sku in app.get("third_party_skus") or []:
            if sku.get("distributor") == "steam" and sku.get("id"):
                out.setdefault("steam:%s" % sku["id"], []).append(("", str(app_id), str(icon)))
    return out


def discord_icon_steam(index, appid):
    found = index.get("steam:%s" % appid) if appid else None
    return DISCORD_ICON % found[0][1:] if found else ""


def discord_icon(index, exe, path=""):
    """Значок из списка Discord. Имя программы у разных игр бывает одинаковым (hl2.exe, game.exe) —
    тогда нужна игра, у которой в списке записан такой же хвост пути; иначе — только если игра одна."""
    found = index.get(_norm(exe)) or []
    full = _norm(path)
    tails = [f for f in found if "/" in f[0] and full.endswith("/" + f[0])]
    pick = tails or ([found[0]] if len({f[1] for f in found}) == 1 else [])
    if not pick:
        return ""
    _, app_id, icon = max(pick, key=lambda f: len(f[0]))
    return DISCORD_ICON % (app_id, icon)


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
        except (OSError, ValueError):
            pass
        if apps is None:
            try:
                apps = json.loads(_get(DETECTABLE_URL, timeout=30).decode("utf-8"))
                small = [{"id": a.get("id"), "icon": _icon_of(a), "executables": a.get("executables"),
                          "third_party_skus": a.get("third_party_skus")} for a in apps if _icon_of(a)]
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

    def find(self, exe, path=""):
        """Значок Discord (по программе, потом по номеру Steam) — большой и квадратный; если нет — значок Steam."""
        index = self.detectable()
        appid = steam_appid(path)
        url = discord_icon(index, exe, path) or discord_icon_steam(index, appid)
        if url:
            return url
        if appid:
            icon = steam_icon_hash(appid, steam_dirs(path))
            if not icon:
                try:
                    icon = steam_icon_online(appid)
                except Exception as e:
                    self._log("значок Steam %s не узнать: %s" % (appid, e))
            if icon:
                return STEAM_ICON % (appid, icon)
        return ""
