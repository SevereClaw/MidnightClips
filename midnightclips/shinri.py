"""Кем играли на Shinri Trial (сервер по Danganronpa в Garry's Mod) — для заставки клипа.

Память игры не читается. Историю матчей собирает Shinri Tracker и открыто показывает на shinrireviews.com:
там есть время матча и персонаж каждого игрока. Нужен только номер игрока (UID) — он берётся из настроек
Shinri Tracker на этом же компьютере или вписывается в настройках программы вручную.
Если игрок скрыл историю на сайте или матч туда не попал, персонажа в заставке просто не будет."""
import json
import os
import re
import urllib.parse
import urllib.request

from . import APP_NAME, __version__

SITE = "https://shinrireviews.com/rapi"
GLOBAL_SITE = "https://global.shinrireviews.com/rapi"
PORTRAIT = "https://storage.shinri.red/user_visuals/avatars/%s.png"
TRACKER = "com.shinri.tracker"
OPEN_MATCH = 4 * 3600       # матч без времени конца дольше этого не идёт
GMOD = re.compile(r"gmod|garry'?s mod", re.I)

# персонаж → имя его портрета
FACES = {"character%d_%d" % (act, i + 1): slug + "_1" for act, names in {
    1: "makoto byakuya kiyotaka mondo chihiro kyoko sayaka celestia junko toko aoi sakura hifumi leon yasuhiro mukuro junko",
    2: "hajime nagito gundham fuyuhiko ibuki sonia chiaki mikan peko mahiru akane hiyoko byakuya nekomaru teruteru kazuichi",
    3: "shuichi kokichi kibo kaito rantaro korekiyo gonta kaede maki tenko miu himiko kirumi tsumugi angie ryoma",
    4: "komaru jataro masaru nagisa kotoko monaca",
    5: "ryoko",
    10: "monokuma",
}.items() for i, slug in enumerate(names.split())}
FACES.update({"character1_9": "junko_2", "character2_13": "byakuya_2",
              "skin_1_2_2": "kaguya_1", "skin2_4_1": "fuyuhiko_3", "skin2_9_1": "peko_2"})


def is_gmod(name):
    return bool(GMOD.search(str(name or "")))


def _uid(value):
    text = str(value if value is not None else "").strip().lstrip("#")
    return text if text.isdigit() and 0 < int(text) < 10 ** 12 else ""


def tracker_uid():
    """(UID, адрес сайта) из настроек Shinri Tracker или ("", "")."""
    for base in (os.environ.get("APPDATA"), os.environ.get("LOCALAPPDATA")):
        if not base:
            continue
        try:
            with open(os.path.join(base, TRACKER, "settings.json"), encoding="utf-8-sig") as f:
                data = json.load(f)
        except (OSError, ValueError):
            continue
        if not isinstance(data, dict):
            continue
        here, world = _uid(data.get("selfUid")), _uid(data.get("selfUidGlobal"))
        if world and ("global" in str(data.get("lastSite") or "").lower() or not here):
            return world, GLOBAL_SITE
        if here:
            return here, SITE
    return "", ""


def _get(url, timeout, limit):
    req = urllib.request.Request(url, headers={"User-Agent": "%s/%s" % (APP_NAME, __version__)})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read(limit)


def pick(items, uid, since, until):
    """Персонаж игрока в матче, который шёл во время клипа (секунды Unix): (имя, id) или None."""
    best = None
    for match in items or []:
        if not isinstance(match, dict) or match.get("state") == "cancelled" or not match.get("startedAt"):
            continue
        start = match["startedAt"] / 1000.0
        end = match["endedAt"] / 1000.0 if match.get("endedAt") else start + OPEN_MATCH
        overlap = min(end, until) - max(start, since)
        if overlap <= 0 or (best and overlap <= best[0]):
            continue
        me = next((p for p in match.get("players") or [] if str(p.get("playerId")) == str(uid)), None)
        if me and me.get("character"):
            best = (overlap, str(me["character"]), str(me.get("characterId") or ""))
    return best[1:] if best else None


def character(uid, site, since, until, timeout=6):
    """Кем играли за время клипа: {"name", "id"} или None. OSError, ValueError — сайт не ответил."""
    url = "%s/tracker/players/%s/matches?limit=5" % (site or SITE, urllib.parse.quote(uid))
    data = json.loads(_get(url, timeout, 4 * 1024 * 1024).decode("utf-8"))
    found = pick(data.get("items") if isinstance(data, dict) else None, uid, since, until)
    return {"name": found[0], "id": found[1]} if found else None


def portrait(ident, cache_dir, timeout=6):
    """Файл с портретом персонажа (скачивается один раз) или ""."""
    face = FACES.get(ident)
    if not face:
        return ""
    path = os.path.join(cache_dir, "shinri", face + ".png")
    if os.path.isfile(path):
        return path
    try:
        data = _get(PORTRAIT % face, timeout, 8 * 1024 * 1024)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path + ".tmp", "wb") as f:
            f.write(data)
        os.replace(path + ".tmp", path)
        return path
    except (OSError, ValueError):
        return ""
