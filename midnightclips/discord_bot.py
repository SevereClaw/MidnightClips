"""Бот Discord: показать серверы и каналы, где он есть, и сделать вебхук канала одним нажатием.

Зачем: вебхук для каждого канала раньше создавался руками в Discord. С ботом программа сама
видит серверы и каналы и берёт вебхук канала — уже существующий (тот же, что у друга) или
создаёт новый «MidnightClips». Боту на сервере нужно право «Управлять вебхуками».
"""
import json
import urllib.error
import urllib.parse
import urllib.request

from . import __version__

API = "https://discord.com/api/v10"
WEBHOOK_NAME = "MidnightClips"
# Просмотр каналов (1 << 10) и управление вебхуками (1 << 29) — всё, что нужно боту.
PERMISSIONS = (1 << 10) | (1 << 29)
TEXT_TYPES = (0, 5)   # текстовый канал и канал объявлений


class BotError(Exception):
    """Ошибка с понятным пользователю текстом. code — ответ Discord (0 — нет связи)."""

    def __init__(self, text, code=0):
        super().__init__(text)
        self.code = code


def _call(token, method, path, body=None, timeout=10):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    request = urllib.request.Request(API + path, data=data, method=method, headers={
        "Authorization": "Bot " + token.strip(),
        "User-Agent": "DiscordBot (https://github.com/SevereClaw/MidnightClips, %s)" % __version__,
        "Content-Type": "application/json",
    })
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8", "replace") or "null")
    except urllib.error.HTTPError as exc:
        if exc.code == 401:
            raise BotError("Discord не принял токен бота — проверьте его.", exc.code)
        if exc.code == 403:
            raise BotError("У бота нет права «Управлять вебхуками» в этом канале.", exc.code)
        if exc.code == 429:
            raise BotError("Discord просит подождать — попробуйте через минуту.", exc.code)
        raise BotError("Discord ответил ошибкой %d." % exc.code, exc.code)
    except (urllib.error.URLError, OSError, ValueError) as exc:
        raise BotError("Нет связи с Discord: %s" % getattr(exc, "reason", exc))


def webhook_url(hook):
    return "https://discord.com/api/webhooks/%s/%s" % (hook["id"], hook["token"])


def _usable(hooks):
    """Вебхуки, в которые можно слать (входящие, с токеном). Сначала — свои, «MidnightClips»."""
    good = [h for h in hooks or [] if h.get("type") == 1 and h.get("token") and h.get("channel_id")]
    good.sort(key=lambda h: h.get("name") != WEBHOOK_NAME)
    return good


def overview(token):
    """Бот, его серверы и текстовые каналы с уже готовыми вебхуками:
    {"name", "invite", "servers": [{"id", "name", "error", "channels": [{"id", "name", "url"}]}]}.
    url — ссылка готового вебхука канала или "" (вебхук будет создан при добавлении)."""
    if not (token or "").strip():
        raise BotError("Вставьте токен бота.")
    me = _call(token, "GET", "/users/@me")
    app_id = str(me.get("id", ""))   # у бота номер пользователя = номер его приложения: годится для статуса
    invite = ("https://discord.com/oauth2/authorize?client_id=%s&scope=bot&permissions=%d"
              % (me.get("id", ""), PERMISSIONS))
    servers = []
    for guild in _call(token, "GET", "/users/@me/guilds") or []:
        server = {"id": str(guild["id"]), "name": guild.get("name", ""), "error": "", "channels": []}
        try:
            channels = _call(token, "GET", "/guilds/%s/channels" % guild["id"]) or []
        except BotError as exc:
            server["error"] = str(exc)
            servers.append(server)
            continue
        hooks = {}
        try:
            for hook in _usable(_call(token, "GET", "/guilds/%s/webhooks" % guild["id"])):
                hooks.setdefault(str(hook["channel_id"]), webhook_url(hook))
        except BotError:
            server["error"] = "У бота нет права «Управлять вебхуками» на этом сервере — каналы видно, но добавить их не выйдет."
        channels = [c for c in channels if c.get("type") in TEXT_TYPES]
        channels.sort(key=lambda c: (c.get("position", 0), c.get("name", "")))
        server["channels"] = [{"id": str(c["id"]), "name": c.get("name", ""), "url": hooks.get(str(c["id"]), "")}
                              for c in channels]
        servers.append(server)
    return {"name": me.get("username", ""), "id": app_id, "invite": invite, "servers": servers}


def app_id(token):
    """Номер приложения бота (для статуса «Играет в …» в Discord) или ""."""
    if not (token or "").strip():
        return ""
    return str(_call(token, "GET", "/users/@me").get("id", ""))


def user(token, ident):
    """Пользователь Discord по номеру: {"id", "avatar", …}. Бот видит любого, даже не со своих серверов."""
    return _call(token, "GET", "/users/%d" % int(ident)) or {}


def find_member(token, name):
    """Участник серверов бота, которого зовут точно так (ник на сервере, имя или логин), или None.
    Если так зовут двоих разных — тоже None: лучше без аватарки, чем с чужой."""
    want, found = name.strip().lower(), {}
    for guild in _call(token, "GET", "/users/@me/guilds") or []:
        try:
            members = _call(token, "GET", "/guilds/%s/members/search?%s" % (
                guild["id"], urllib.parse.urlencode({"query": name, "limit": 20}))) or []
        except BotError as exc:
            if exc.code in (0, 401, 429):
                raise
            continue                       # на этом сервере боту искать нельзя
        for m in members:
            who = m.get("user") or {}
            if who.get("id") and want in {str(x).strip().lower() for x in (
                    m.get("nick"), who.get("global_name"), who.get("username")) if x}:
                found[str(who["id"])] = who
    return next(iter(found.values())) if len(found) == 1 else None


def channel_webhook(token, channel_id):
    """Ссылка вебхука канала: готовый (свой или чужой входящий) или новый «MidnightClips»."""
    channel_id = str(channel_id)
    if not channel_id.isdigit():
        raise BotError("Неверный канал.")
    found = _usable(_call(token, "GET", "/channels/%s/webhooks" % channel_id))
    if found:
        return webhook_url(found[0])
    return webhook_url(_call(token, "POST", "/channels/%s/webhooks" % channel_id, {"name": WEBHOOK_NAME}))
