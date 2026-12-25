"""Как называть игры и то, что смотрели.

Игры: вместо имени программы — настоящее название. Главное — название, которое вписал сам пользователь
(«Все клипы этой игры» в подписи на превью). Дальше свой список (gmod_win64 → Garry's Mod), названия, которые
программа узнала сама из папки игры (Steam пишет название в appmanifest), и только потом — имя программы,
приведённое в порядок: «DyingLightGame_x64_rwdi» → «Dying Light».

Браузер и видеоплееры: из заголовка окна — что смотрели, без «— Mozilla Firefox», «смотреть онлайн»
и номера серии: «Смотреть ДжоДжо 3 серия онлайн — AnimeGO — Mozilla Firefox» → «ДжоДжо».
"""
import json
import os
import re
import threading
import time

# (что ищем в имени программы или клипа, как назвать)
NAMES = [
    (re.compile(r"gmod", re.I), "Garry's Mod"),
]

_learned = {}            # что узнала программа: имя программы или папки клипов (в нижнем регистре) → название
_own = {}                # что вписал пользователь: прежнее название (в нижнем регистре) → своё; главнее узнанного
_file = None             # где они хранятся: %APPDATA%\MidnightClips\games.json
_lock = threading.Lock()


def load(folder):
    """Прочитать названия, которые программа уже узнала."""
    global _file
    _file = os.path.join(folder, "games.json")
    try:
        with open(_file, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    auto, own = data, {}
    if isinstance(data.get("auto"), dict):   # {"auto": {...}, "own": {...}}; в 0.1.120 был просто {...}
        auto, own = data["auto"], data.get("own") if isinstance(data.get("own"), dict) else {}
    with _lock:
        _learned.clear()
        _learned.update({str(k).lower(): str(v) for k, v in auto.items() if v and isinstance(v, str)})
        _own.clear()
        _own.update({str(k).lower(): str(v) for k, v in own.items() if v and isinstance(v, str)})


def _save():
    with _lock:
        data = {"auto": dict(_learned), "own": dict(_own)}
    if not _file:
        return
    try:
        os.makedirs(os.path.dirname(_file), exist_ok=True)
        tmp = _file + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
        os.replace(tmp, _file)
    except OSError:
        pass


def _stem(name):
    return re.sub(r"\.exe$", "", str(name or "").strip(), flags=re.I)


def _folder_key(title):
    """Как название выглядит в имени папки клипов (Windows не пускает в имена «:» и «?»)."""
    return "".join(c for c in title if c not in '<>:"/\\|?*' and ord(c) >= 32).strip(" .").lower()


def learn(exe, title):
    """Запомнить, как называется игра этой программы. True — узнали что-то новое."""
    stem, title = _stem(exe).lower(), clean_title(title)
    if not stem or not title:
        return False
    keys = {stem, _folder_key(title)}   # и по папке «Dying Light The Beast» — то же «Dying Light: The Beast»
    with _lock:
        if all(_learned.get(k) == title for k in keys):
            return False
        for k in keys:
            _learned[k] = title
    _save()
    return True


def rename(name, title):
    """Своё название игры: все клипы, которые сейчас подписаны name, и новые — title.
    Пустой title — снова как определила программа."""
    key, title = _stem(name).lower(), clean_title(title)
    if not key:
        return False
    with _lock:
        if title:
            _own[key] = title
            _own[_folder_key(title)] = title   # новые клипы лягут в папку с этим названием
        else:
            for k in [k for k, v in _own.items() if k == key or v.lower() == key]:
                del _own[k]
    _save()
    return True


def clean_title(title):
    text = re.sub(r"[™®©]", "", str(title or ""))
    return re.sub(r"\s+", " ", text).strip()[:60]


# хвосты имени программы, которые к названию игры не относятся: _x64, -Win64-Shipping, _rwdi, _dx12…
_JUNK = re.compile(r"^(?:x64|x86|x32|amd64|win64|win32|wingdk|64|32|64bit|32bit|shipping|rwdi|dx11|dx12|d3d11|d3d12"
                   r"|vk|vulkan|opengl|be|eac|steam|epic|egs|gog|retail|release|final)$", re.I)


def tidy(name):
    """Имя программы по-человечески: «DyingLightGame_x64_rwdi» → «Dying Light»,
    «HogwartsLegacy» → «Hogwarts Legacy». Уже человеческое название (с пробелами) не трогает."""
    text = str(name or "").strip()
    if not text or " " in text:
        return text
    tokens = [t for t in re.split(r"[_.\-]+", text) if t]
    while len(tokens) > 1 and _JUNK.match(tokens[-1]):
        tokens.pop()
    if not tokens:
        return text
    # «DyingLightGame» — «Game» в конце дописывает движок; «TslGame» не трогаем: без «Game» не останется слов
    for i, token in enumerate(tokens):
        words = re.sub(r"(?<=[a-z]{2})(?=[A-Z])", " ", token).split(" ")
        if len(words) > 2 and words[-1] == "Game":
            tokens[i] = "".join(words[:-1])
    nice = " ".join(tokens)
    nice = re.sub(r"(?<=[a-z]{2})(?=[A-Z])", " ", nice)     # DyingLight → Dying Light (P3R, McDonalds — как есть)
    nice = re.sub(r"(?<=[a-z]{3})(?=\d)", " ", nice)        # Cyberpunk2077 → Cyberpunk 2077 (bg3 — как есть)
    return nice.strip() or text


def nice_game(name):
    """Название игры по имени программы или папки: «gmod_win64» → «Garry's Mod»,
    «DyingLightGame_x64_rwdi» → «Dying Light 2» (если узнали из Steam) или «Dying Light»."""
    stem = _stem(name)
    with _lock:
        own, known = _own.get(stem.lower()), _learned.get(stem.lower())
    if own:
        return own
    base = next((nice for pattern, nice in NAMES if pattern.search(stem)), None) or known or tidy(stem)
    with _lock:   # своё название и для всего, что раньше так называлось: «Dying Light 2» → «DL2»
        return _own.get(base.lower(), base)


# имя, которое программа даёт клипу сама: «<программа> [запись ]2026-12-17 08-11-46»
_AUTO_NAME = re.compile(r"^(.*?)\s*((?:запись )?\d{4}-\d\d-\d\d[ _]\d\d-\d\d-\d\d(?: \([^()]*\))*)$")


def nice_clip_name(name):
    """Имя клипа для показа: имя программы заменяется названием игры
    («gmod_win64 2026-12-17 08-11-46» → «Garry's Mod 2026-12-17 08-11-46»). Сам файл не переименовывается."""
    text = str(name or "")
    m = _AUTO_NAME.match(text)
    if m and m.group(1) and m.group(1).lower() not in ("клип", "запись"):
        return "%s %s" % (nice_game(m.group(1)), m.group(2))
    for pattern, nice in NAMES:   # клип переименован вручную, но в нём осталось имя программы
        text = re.sub(r"\S*(?:%s)\S*" % pattern.pattern, lambda m: nice, text, flags=re.I)
    return text


_STAMP = re.compile(r"\s*\d{4}-\d\d-\d\d[ _]\d\d-\d\d-\d\d(?: \(\d+\))?(?=\s*(?:\(|$))")


def short_clip_name(name):
    """Имя для показа без даты из имени файла — там, где время написано рядом
    («hl2 запись 2026-12-17 08-11-46» → «hl2 — запись», «… (вертикально)» остаётся). Так же, как bareName в ui/app.js."""
    text = nice_clip_name(name)
    if not _STAMP.search(text):
        return text
    text = re.sub(r"(\S)\s+запись(?=\s+\d{4}-)", r"\1 — запись", text, flags=re.I)
    return _STAMP.sub("", text).strip() or "Клип"


MONTHS = ("января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября", "октября", "ноября", "декабря")


def date_text(ts):
    """«23 декабря, 21:24»; у прошлогодних — с годом."""
    t = time.localtime(ts)
    year = "" if t.tm_year == time.localtime().tm_year else " %d" % t.tm_year
    return "%d %s%s, %02d:%02d" % (t.tm_mday, MONTHS[t.tm_mon - 1], year, t.tm_hour, t.tm_min)


# ---------------------------------------------------------------- название игры по её папке

# папки магазинов и просто «Games»: следующая за ними папка — игра
_STORE_DIR = re.compile(r"[\\/](?:epic games|gog galaxy[\\/]games|gog games|riot games|ubisoft game launcher[\\/]games"
                        r"|origin games|ea games|xboxgames|rockstar games|games|игры)(?=[\\/]([^\\/]+)[\\/])", re.I)
_NOT_GAME_DIRS = {"bin", "binaries", "common", "content", "game", "games", "launcher", "steam", "steamlibrary",
                  "steamapps", "epic games", "gog galaxy", "gog games", "riot games", "ubisoft game launcher",
                  "origin games", "ea games", "xboxgames", "rockstar games", "игры"}


def steam_name(apps_dir, installdir):
    """Название игры из appmanifest_*.acf библиотеки Steam (папка steamapps) по папке игры."""
    want = installdir.lower()
    try:
        files = os.listdir(apps_dir)
    except OSError:
        return ""
    for name in files:
        low = name.lower()
        if not (low.startswith("appmanifest_") and low.endswith(".acf")):
            continue
        try:
            with open(os.path.join(apps_dir, name), encoding="utf-8", errors="replace") as f:
                text = f.read(65536)
        except OSError:
            continue
        found = re.search(r'"installdir"\s+"([^"]*)"', text, re.I)
        if found and found.group(1).lower() == want:
            title = re.search(r'"name"\s+"([^"]*)"', text, re.I)
            if title:
                return title.group(1)
    return ""


def title_from_path(path):
    """Название игры по пути к её программе: у Steam — из appmanifest («Dying Light 2»),
    у других магазинов и в папке «Games» — по имени папки игры. "" — непонятно."""
    path = str(path or "")
    m = re.search(r"[\\/]steamapps[\\/]common[\\/]([^\\/]+)[\\/]", path, re.I)
    if m:
        folder = m.group(1)
        name = steam_name(path[:m.start() + 1] + "steamapps", folder)
        return clean_title(name or tidy(folder))
    for m in _STORE_DIR.finditer(path):
        folder = m.group(1)
        if folder.lower() not in _NOT_GAME_DIRS:
            return clean_title(tidy(folder))
    return ""


# ---------------------------------------------------------------- что смотрели в браузере или плеере

BROWSERS = {"firefox.exe", "chrome.exe", "msedge.exe", "opera.exe", "opera_gx.exe", "brave.exe", "browser.exe",
            "vivaldi.exe", "yandex.exe", "arc.exe", "floorp.exe", "librewolf.exe", "waterfox.exe", "zen.exe",
            "chromium.exe", "thorium.exe"}
PLAYERS = {"vlc.exe", "mpc-hc.exe", "mpc-hc64.exe", "mpc-be.exe", "mpc-be64.exe", "mpv.exe", "mpc-qt.exe",
           "potplayer.exe", "potplayer64.exe", "potplayermini.exe", "potplayermini64.exe", "wmplayer.exe",
           "kmplayer.exe", "kmplayer64x.exe", "smplayer.exe", "gom.exe", "video.ui.exe", "microsoft.media.player.exe"}

# куски заголовка, разделённые « — », « - », « | » и т.п.
_SEP = re.compile(r"\s+(?:[—–|•·]|-{1,2}|::|/)\s+")
_BROWSER_NAME = re.compile(
    r"^(?:(?:приватный просмотр|private browsing|инкогнито|incognito)\s+)?"
    r"(?:mozilla firefox|firefox|google chrome|chrome|chromium|microsoft\u200b?\s*edge|opera(?: gx)?|brave|vivaldi"
    r"|яндекс[ .]?браузер|yandex(?: browser)?|floorp|librewolf|waterfox|zen browser|thorium)"
    r"(?:\s+(?:private browsing|приватный просмотр|инкогнито|incognito))?$", re.I)
_EDGE_PROFILE = re.compile(r"^(?:личный|personal|рабочий|work|профиль \d+|profile \d+)$", re.I)
_MORE_TABS = re.compile(r"\s+(?:and \d+ more pages?|и ещё \d+ (?:стр\w*\.?|вклад\w*))", re.I)
_SEARCH = re.compile(r"^(?:поиск в google|google search|google поиск|поиск|search|bing|duckduckgo|яндекс(?::.*)?)$", re.I)
_PLAYER_SUFFIX = re.compile(
    r"\s*[—–\-]\s*(?:vlc media player|медиапроигрыватель vlc|mpv|mpc-hc|mpc-be|mpc-qt|media player classic.*|potplayer"
    r"|kmplayer|smplayer|gom player|windows media player|проигрыватель windows media|медиаплеер|media player"
    r"|кино и тв|films & tv|movies & tv)\s*$", re.I)
# сайты с видео: кусок заголовка, где кроме имени сайта ничего нет, отбрасывается, а сам заголовок — точно видео
_SITE = (r"(?:youtube|twitch|crunchyroll|netflix|animego|anime ?go|anilibria(?:\.tv)?|aniliberty|jut\.?su|animevost"
         r"|anime365|smotret-anime|yummy ?anime|animejoy|anidub|animedia|animelib|shikimori|rutube|vk ?видео|vk ?video"
         r"|вконтакте|кинопоиск|kinopoisk|okko|amediateka|hd ?rezka|rezka|kodik|aniwave|9anime|hianime|gogoanime"
         r"|animepahe|bilibili|niconico|dailymotion|vimeo|jellyfin|disney\+|prime video|hidive|funimation)")
_SITES = re.compile(r"\b" + _SITE + r"\b", re.I)
_ON_SITE = re.compile(r"\s+(?:на|on|at)\s+" + _SITE + r"\b", re.I)   # «ДжоДжо на AnimeGO»
_DOMAIN = re.compile(r"\b[\w-]+\.(?:ru|com|tv|su|me|org|net|io|to|cc|co|online|club|pro|xyz|site|live|app|one|top"
                     r"|biz|info|in|ws|lol|moe|wtf|fun|video|movie)\b", re.I)
# слова «тут смотрят видео», которые в само название не входят
_WATCH_WORDS = [
    r"^\s*\(\d+\)\s*",                                                  # (3) — непрочитанное на YouTube
    r"\bсмотреть(?:\s+(?:аниме|сериал|фильм|мультфильм|мультсериал|видео))?\b",
    r"\b(?:онлайн|online)\b", r"\bбесплатно\b", r"\bfree\b", r"\bв (?:хорошем|отличном) качестве\b",
    r"\bв hd(?: качестве)?\b", r"\b(?:2160|1440|1080|720|480)p\b", r"\bна русском(?: языке)?\b",
    r"\bв (?:русской )?озвучке(?:\s+[\w.-]+)?\b", r"\bрусская озвучка\b", r"\bс (?:русскими )?субтитрами\b",
    r"\b(?:english|eng)\s+(?:sub|dub)(?:bed)?\b", r"\bвсе серии\b", r"\ball episodes\b", r"\bwatch(?: on)?\b",
    r"\b(?:серия|эпизод|episode|ep\.?|эп\.?)\s*\d+\b", r"\b\d+(?:-?я)?\s*(?:серия|эпизод|episode)\b",
    r"\b(?:s\d{1,2}\s*)?e\d{1,3}\b", r"^\s*(?:аниме|anime|сериал|фильм)\s+", r"\s+(?:аниме|anime)\s*$",
]
_WATCH = [re.compile(p, re.I) for p in _WATCH_WORDS]
# так браузер называет пустые вкладки
_BLANK = {"новая вкладка", "new tab", "домашняя страница", "home", "start page", "стартовая страница", "загрузка…",
          "loading…", "без названия", "untitled", "no file"}


def _strip_watch_words(text):
    found = False
    for rx in _WATCH:
        text, n = rx.subn(" ", text)
        found = found or bool(n)
    return re.sub(r"\s+", " ", text).strip(" \t-—–|:,.·•«»\"'"), found


def _has_letters(text):
    return bool(re.search(r"[^\W\d_]", text))


def _file_title(text):
    """Имя видеофайла по-человечески: «[SubsPlease] JoJo no Kimyou na Bouken - 03 (1080p) [ABCD1234].mkv»
    → «JoJo no Kimyou na Bouken»."""
    text = re.sub(r"\.(?:mkv|mp4|avi|webm|mov|m4v|ts|flv|wmv|mpg|mpeg)$", "", text, flags=re.I)
    text = re.sub(r"\[[^\]]*\]|\{[^}]*\}", " ", text)
    text = re.sub(r"\((?:[^)]*\d{3,4}p[^)]*|[^)]*(?:x26[45]|hevc|av1|aac|flac|bd|web)[^)]*)\)", " ", text, flags=re.I)
    if " " not in text.strip() and re.search(r"[._]", text):
        text = re.sub(r"[._]+", " ", text)
    text = re.sub(r"\b(?:x26[45]|h\.?26[45]|hevc|av1|aac\d?(?:\.\d)?|flac|opus|web-?dl|web-?rip|bd-?rip|blu-?ray|hdtv"
                  r"|10-?bit|8-?bit|dual[ .-]audio|multi-?subs?|4k|uhd)\b", " ", text, flags=re.I)
    text = re.sub(r"\s+-\s+\d{1,3}(?:v\d)?\b.*$", "", text)          # « - 03» и всё, что после
    text = re.sub(r"\s+\d{1,3}(?:v\d)?\s*$", "", text)               # «… 03» в конце
    return re.sub(r"\s+", " ", text).strip()


def show_title(exe, title, fullscreen=False):
    """Что смотрели: из заголовка окна браузера или плеера. "" — это не видео (или непонятно что).
    fullscreen — окно браузера во весь монитор: значит, смотрят видео, даже если сайт незнакомый."""
    exe = os.path.basename(str(exe or "")).lower()
    title = re.sub(r"\s+", " ", str(title or "")).strip()
    player = exe in PLAYERS
    if not title or not (player or exe in BROWSERS):
        return ""
    if player:
        title = _PLAYER_SUFFIX.sub("", title)
        if title.lower() in ("mpv", "vlc media player", "potplayer", "media player", "медиаплеер"):
            return ""
        title = _file_title(title)
    title = _MORE_TABS.sub("", title)
    parts = [p.strip() for p in _SEP.split(title) if p.strip()]
    if parts and _BROWSER_NAME.match(parts[-1]):                       # « — Mozilla Firefox»
        parts.pop()
        while exe == "msedge.exe" and parts and _EDGE_PROFILE.match(parts[-1]):   # « - Личный - Microsoft Edge»
            parts.pop()
    if parts and _SEARCH.match(parts[-1]):                             # поиск в Google — не просмотр
        return ""
    video = player or fullscreen
    kept = []
    for part in parts:
        if _SITES.search(part) or _DOMAIN.search(part):
            video = True
            rest, _ = _strip_watch_words(_DOMAIN.sub(" ", _SITES.sub(" ", part)))
            if not _has_letters(rest):                                 # кусок — только имя сайта
                continue
        clean, watch = _strip_watch_words(_ON_SITE.sub(" ", _DOMAIN.sub(" ", part)))
        video = video or watch
        clean = re.sub(r"\s+(?:на|on|at|в)$", "", clean, flags=re.I).strip()
        if len(clean) >= 2 and _has_letters(clean) and clean.lower() not in _BLANK:
            kept.append(clean)
    if not video or not kept:
        return ""
    return clean_title(kept[0])
