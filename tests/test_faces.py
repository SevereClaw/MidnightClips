"""Аватарки друзей и значки игр для фильтров галереи — без сети: бот, список игр и картинки поддельные."""
import io
import os
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PIL import Image  # noqa: E402
from midnightclips import discord_bot, faces, gameart  # noqa: E402

faces.PAUSE = 0
asked = []
PASS = {"id": "111", "username": "pusya", "global_name": "Пуся", "avatar": "a" * 32}
TWIN = [{"user": {"id": str(i), "username": "x%d" % i, "global_name": "Двойник"}} for i in (5, 6)]


def call(token, method, path, body=None, timeout=10):
    asked.append(path)
    if path == "/users/111":
        return PASS
    if path == "/users/404":
        raise discord_bot.BotError("нет", 404)
    if path == "/users/@me/guilds":
        return [{"id": "1"}, {"id": "2"}]
    if path.startswith("/guilds/2/"):
        raise discord_bot.BotError("нельзя", 403)
    if path.startswith("/guilds/1/members/search"):
        return [{"nick": "Пуся", "user": PASS}, {"user": {"id": "9", "username": "Пуся2"}}] + TWIN
    raise AssertionError(path)


def get(url, timeout=0):
    asked.append(url)
    if url == gameart.APP_URL % "71":      # в списке значка нет — он в карточке приложения
        return b'{"icon": "%s"}' % (b"c" * 32)
    buf = io.BytesIO()
    Image.new("RGB", (256, 256), "red").save(buf, "PNG")
    return buf.getvalue()


def main():
    discord_bot._call, gameart._get = call, get
    root = tempfile.mkdtemp()
    art = gameart.GameArt(root)
    art._index = gameart.index_detectable([
        {"id": "70", "name": "Garry's Mod", "icon_hash": "gm"},
        {"id": "71", "name": "Roblox", "icon_hash": "", "executables": [{"name": "robloxplayerbeta.exe", "os": "win32"}]}])
    found, token = [], ["t"]
    f = faces.Faces(root, root, art, lambda: token[0], on_found=lambda: found.append(1))

    def look(names, games=None):
        """Спросить, дождаться поиска и спросить ещё раз."""
        f.look(names, games or {})
        end = time.time() + 10
        while f._running and time.time() < end:
            time.sleep(0.01)
        assert not f._running
        return f.look(names, games or {})

    f.learn("Старое имя", "111")       # номер прислал Steal Your Voice
    f.learn("Друг", "5")
    f.learn("Пропал", "404")
    got = look(["Старое имя", "Пуся", "Двойник", "Никто", "Пропал"])["people"]
    assert got["Старое имя"]["image"].startswith("data:image/png;base64,") and got["Старое имя"]["id"] == "111"
    assert got["Пуся"] == got["Старое имя"], "один человек под двумя именами — одна аватарка"
    assert not got["Двойник"]["image"] and not got["Двойник"]["id"], "двое с одним именем — не угадываем"
    assert not got["Никто"]["image"] and not got["Пропал"]["image"] and "Друг" not in f.people
    assert found, "о новых картинках не сообщили"

    got = look([], {"Garry's Mod": "Garry's Mod", "Roblox Player Beta": "Roblox Player Beta", "ГМОД": "gmod", "firefox": "firefox",
                    "Мой гмод": "Garry's Mod"})["games"]
    assert got["Garry's Mod"] and got["Roblox Player Beta"] and got["Мой гмод"]
    assert not got["firefox"] and not got["ГМОД"]

    asked.clear()                      # всё уже известно — новых запросов нет, и после перезапуска тоже
    look(["Пуся", "Никто"], {"Garry's Mod": "", "firefox": ""})
    f = faces.Faces(root, root, art, lambda: token[0])
    assert look(["Пуся"], {"Garry's Mod": ""})["people"]["Пуся"]["image"] and not asked, asked

    token[0] = ""                      # без бота не ищем, но найденное показываем
    assert look(["Новый", "Пуся"])["people"]["Пуся"]["image"] and not asked
    print("ВСЁ ПРОШЛО")


if __name__ == "__main__":
    main()
