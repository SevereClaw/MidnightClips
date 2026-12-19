"""Бот Discord без сети: серверы и каналы, готовый вебхук берётся, новый создаётся, ошибки понятны."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from midnightclips import discord_bot  # noqa: E402

calls = []


def fake(token, method, path, body=None, timeout=10):
    calls.append((method, path))
    if token != "good":
        raise discord_bot.BotError("Discord не принял токен бота — проверьте его.")
    table = {
        "/users/@me": {"id": "42", "username": "MidnightBot"},
        "/users/@me/guilds": [{"id": "1", "name": "Наш"}, {"id": "2", "name": "Чужой"}],
        "/guilds/1/channels": [{"id": "12", "name": "мемы", "type": 0, "position": 2},
                               {"id": "11", "name": "клипы", "type": 0, "position": 1},
                               {"id": "13", "name": "Голосовой", "type": 2, "position": 0}],
        "/guilds/1/webhooks": [{"id": "900", "token": "t", "type": 1, "channel_id": "11", "name": "друг"},
                               {"id": "901", "token": "", "type": 2, "channel_id": "12"}],
        "/guilds/2/channels": [{"id": "21", "name": "general", "type": 0}],
        "/channels/11/webhooks": [{"id": "900", "token": "t", "type": 1, "channel_id": "11", "name": "друг"},
                                  {"id": "902", "token": "m", "type": 1, "channel_id": "11", "name": "MidnightClips"}],
        "/channels/12/webhooks": [],
    }
    if method == "POST" and path == "/channels/12/webhooks":
        assert body == {"name": "MidnightClips"}
        return {"id": "903", "token": "new", "type": 1, "channel_id": "12"}
    if path == "/guilds/2/webhooks":
        raise discord_bot.BotError("У бота нет права «Управлять вебхуками» в этом канале.")
    return table[path]


discord_bot._call = fake
info = discord_bot.overview("good")
assert info["id"] == "42" and discord_bot.app_id("good") == "42" and discord_bot.app_id("") == "", info  # номер для статуса в Discord
assert info["name"] == "MidnightBot" and "client_id=42" in info["invite"] and "permissions=536871936" in info["invite"], info
own, other = info["servers"]
assert [c["name"] for c in own["channels"]] == ["клипы", "мемы"], own   # голосовые не показываем, порядок как в Discord
assert own["channels"][0]["url"] == "https://discord.com/api/webhooks/900/t" and own["channels"][1]["url"] == "", own
assert not own["error"] and "Управлять вебхуками" in other["error"] and other["channels"], other
assert discord_bot.channel_webhook("good", "11") == "https://discord.com/api/webhooks/902/m"   # свой «MidnightClips» первым
assert discord_bot.channel_webhook("good", "12") == "https://discord.com/api/webhooks/903/new"
assert ("POST", "/channels/12/webhooks") in calls and ("POST", "/channels/11/webhooks") not in calls
for bad in (lambda: discord_bot.overview(""), lambda: discord_bot.overview("bad"), lambda: discord_bot.channel_webhook("good", "x/../1")):
    try:
        bad()
        raise SystemExit("ожидалась ошибка")
    except discord_bot.BotError as exc:
        assert str(exc)
print("БОТ DISCORD: OK")
