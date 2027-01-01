"""Корзина программы: удалить, вернуть с пометками, срок хранения, теснота на диске, перенос папки.

Запуск:  python tests/test_trash.py
"""
import os
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from midnightclips import storage  # noqa: E402
from midnightclips.config import Config  # noqa: E402
from midnightclips.library import Library  # noqa: E402
from midnightclips.trash import Trash  # noqa: E402

DAY = 86400
GB = 1024 ** 3


def setup(**values):
    tmp = tempfile.mkdtemp(prefix="mc_trash_")
    cfg = Config(os.path.join(tmp, "settings.json"))
    cfg.update(dict({"clips_dir": os.path.join(tmp, "clips")}, **values))
    lib = Library(cfg, None, os.path.join(tmp, "cache"))
    windows = []
    return lib, Trash(lib, lambda p: (windows.append(p), os.remove(p)) and True), windows


def make(lib, rel, size=1000, age=0):
    path = os.path.join(lib.cfg.clips_dir(), *rel.split("/"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(b"x" * size)
    os.utime(path, (time.time() - age, time.time() - age))
    return path


def there_and_back():
    lib, trash, windows = setup()
    path = make(lib, "Игра/клип.mp4")
    lib.set_favorite(path, True)
    lib.set_tags(path, ["эйс", "босс"])
    lib.set_markers(path, [3.5, 10])
    lib.set_label(path, "Своя")
    lib.set_voices(path, [{"name": "Вася", "s": 1, "e": 2}])
    before, mtime = lib.marks_of(path), os.path.getmtime(path)
    assert trash.put(path) and not os.path.exists(path) and not windows
    assert not os.path.exists(os.path.dirname(path)), "пустая папка игры осталась"
    assert lib.list() == [] and lib.marks_of(path) == {}
    assert storage.clip_files(lib.cfg.clips_dir()) == [], "корзина попала в размер папки"
    item, = trash.list()
    assert item["favorite"] and item["tags"] == ["эйс", "босс"] and item["markers"] == 2 and item["left"] == 30
    assert item["game_title"] == "Игра" and trash.summary() == {"count": 1, "bytes": 1000}
    assert trash.restore(item["id"]) == path
    after = lib.marks_of(path)
    assert after.pop("restored") and after == before, (after, before)
    assert os.path.getmtime(path) == mtime, "дата клипа поменялась"
    assert trash.list() == [] and os.listdir(trash._root()) == []


def same_name():
    lib, trash, _ = setup()
    path = make(lib, "клип.mp4", 10)
    lib.set_favorite(path, True)
    trash.put(path)
    make(lib, "клип.mp4", 20)
    new = trash.restore(trash.list()[0]["id"])
    assert new != path and os.path.getsize(path) == 20 and os.path.getsize(new) == 10
    assert lib.marks_of(new)["fav"] and not lib.marks_of(path)


def strangers():
    lib, trash, windows = setup()
    outside = os.path.join(os.path.dirname(lib.cfg.clips_dir()), "чужой.mp4")
    open(outside, "wb").close()
    assert not trash.put(outside) and os.path.exists(outside) and not windows
    for bad in ("..", "../../чужой", "", "a" * 32, None):
        assert trash.restore(bad) is None
    assert trash.empty(["..", "a" * 32]) == (0, 0)


def broken_card():
    for data in (b"\0" * 50, b'{"rel": "../../../evil.mp4", "deleted": "x"}', b'{"rel": 5, "mark": 7}', None):
        lib, trash, _ = setup()
        path = make(lib, "Игра/клип.mp4")
        trash.put(path)
        card = os.path.join(trash._root(), trash.list()[0]["id"], "info.json")
        os.remove(card)
        if data:
            with open(card, "wb") as f:
                f.write(data)
        rows = trash._entries()
        if data and b'"x"' in data:
            assert rows, "клип с неверной датой пропал из корзины"
        new = trash.restore(rows[0][0])
        assert new == os.path.join(lib.cfg.clips_dir(), "клип.mp4") and os.path.isfile(new), (data, new)


def switched_off():
    lib, trash, windows = setup(trash_days=0)
    path = make(lib, "клип.mp4")
    lib.set_favorite(path, True)
    assert trash.put(path) and windows == [path] and not trash.list() and not lib.marks_of(path)


def terms():
    lib, trash, _ = setup()
    for name in ("старый.mp4", "новый.mp4"):
        trash.put(make(lib, name))
    now, plenty = time.time(), lambda _p: 500 * GB
    assert trash.expire(now + 29 * DAY, plenty) == (0, 0)
    assert trash.expire(now + 31 * DAY, plenty)[0] == 2 and not trash.list()
    # корзину выключили, но то, что в ней было, не исчезает сразу
    trash.put(make(lib, "клип.mp4"))
    lib.cfg.update({"trash_days": 0})
    assert trash.expire(now + 5 * DAY, plenty) == (0, 0) and trash.list()[0]["left"] == 30


def tight_disk():
    lib, trash, _ = setup()
    now = time.time()
    for i in range(3):
        trash.put(make(lib, "%d.mp4" % i))
        time.sleep(0.02)
    free = lambda _p: 9.5 * GB + (3 - len(trash.list())) * 0.6 * GB   # noqa: E731  каждый убранный клип добавляет места
    assert trash.expire(now + 3600, free) == (0, 0), "удалённое только что исчезло"
    assert trash.expire(now + 2 * DAY, free)[0] == 1
    assert sorted(i["name"] for i in trash.list()) == ["1", "2"], "убран не самый старый"


def cleanup():
    """Автоочистка кладёт в корзину; вернувшийся клип она не забирает тут же обратно."""
    lib, trash, windows = setup(cleanup_days=30)
    path = make(lib, "Игра/клип.mp4", age=60 * DAY)
    lib.set_tags(path, ["тег"])
    assert lib.cleanup(trash.put) == (1, 1000) and not windows and not os.path.exists(os.path.dirname(path))
    trash.restore(trash.list()[0]["id"])
    assert lib.cleanup(trash.put) == (0, 0) and lib.marks_of(path)["tags"] == ["тег"]
    assert len(lib.cleanup_plan(30, 0, time.time() + 31 * DAY)) == 1


def moved_folder():
    lib, trash, _ = setup()
    old = lib.cfg.clips_dir()
    path = make(lib, "Игра/клип.mp4")
    lib.set_favorite(path, True)
    trash.put(path)
    make(lib, "Игра/другой.mp4")
    new = old + " новая"
    lib.cfg.update({"clips_dir": new})
    lib.cfg.clips_dir()
    events = []
    mover = storage.Mover(lambda kind, data: events.append((kind, data)))
    mover._run(old, new)
    assert events[-1][1]["ok"] and events[-1][1]["moved"] == 1, events[-1]
    back = trash.restore(trash.list()[0]["id"])
    assert back == os.path.join(new, "Игра", "клип.mp4") and lib.marks_of(back)["fav"]
    assert not os.path.exists(os.path.join(old, storage.TRASH_DIR)), "в старой папке осталась корзина"


def busy_file():
    """Клип занят: ничего не удалилось, пометки целы, в корзине пусто."""
    lib, trash, _ = setup()
    trash.recycle = lambda _p: False
    path = make(lib, "клип.mp4")
    lib.set_favorite(path, True)
    original, os.rename = os.rename, lambda *_a: (_ for _ in ()).throw(PermissionError(13, "занят"))
    try:
        assert not trash.put(path)
    finally:
        os.rename = original
    assert os.path.exists(path) and lib.marks_of(path)["fav"] and not trash.list() and not os.listdir(trash._root())


if __name__ == "__main__":
    for check in (there_and_back, same_name, strangers, broken_card, switched_off, terms, tight_disk, cleanup, moved_folder, busy_file):
        check()
        print(check.__name__, "ok", flush=True)
    print("ВСЁ ПРОШЛО")
