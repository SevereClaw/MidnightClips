"""Запасная копия избранного и остановка записи, когда кончается место.

Запуск:  python tests/test_marks_space.py   (тестовая картинка, работает и на Linux)
"""
import json
import os
import sys
import tempfile
import time

os.environ["MC_TEST_SOURCE"] = "1"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from midnightclips import marks, storage  # noqa: E402
from midnightclips import recorder as rec  # noqa: E402
from midnightclips.config import Config  # noqa: E402
from midnightclips.library import Library  # noqa: E402

GB = 1024 ** 3


def wait(check, seconds, what):
    end = time.time() + seconds
    while time.time() < end:
        if check():
            return
        time.sleep(0.05)
    raise AssertionError("не дождались: " + what)


def spoil(root, *names):
    for name in names:
        with open(os.path.join(root, name), "wb") as f:
            f.write(b"\0" * 200)   # так выглядит файл после отключения света


def favorites():
    tmp = tempfile.mkdtemp(prefix="mc_marks_")
    root = os.path.join(tmp, "clips")
    os.makedirs(root)
    old = time.time() - 90 * 86400
    clips = [os.path.join(root, n) for n in ("a.mp4", "b.mp4")]
    for path in clips:
        with open(path, "wb") as f:
            f.write(b"x" * 1000)
        os.utime(path, (old, old))
    cfg = Config(os.path.join(tmp, "settings.json"))
    cfg.update({"clips_dir": root, "cleanup_days": 30})
    said = []

    def fresh():
        lib = Library(cfg, "ffmpeg", os.path.join(tmp, "cache"))
        lib.on_marks_trouble = said.append
        return lib

    # файл от старой версии, без копии: копия появляется при первом чтении
    with open(os.path.join(root, marks.MARKS_FILE), "w", encoding="utf-8") as f:
        json.dump({"a.mp4": {"fav": True, "tags": ["эйс"]}}, f)
    assert fresh().marks_of(clips[0])["fav"]
    assert os.path.isfile(os.path.join(root, marks.BACKUP_FILE))
    assert not said

    # испорчен основной — пометки из копии, автоочистка избранное не трогает
    spoil(root, marks.MARKS_FILE)
    lib = fresh()
    assert [c["path"] for c in lib.cleanup_plan(30, 0)] == [clips[1]]
    assert lib.marks_of(clips[0])["tags"] == ["эйс"]
    wait(lambda: said == [marks.RESTORED], 3, "сообщение о восстановлении")
    assert marks.read(root) == ({"a.mp4": {"fav": True, "tags": ["эйс"]}}, marks.OK)

    # файл есть, но не открывается (вместо него папка): ничего не затираем и не удаляем
    main_file = os.path.join(root, marks.MARKS_FILE)
    os.rename(main_file, main_file + ".away")
    os.mkdir(main_file)
    lib, deleted = fresh(), []
    assert marks.read(root)[1] == marks.LOCKED
    assert lib.set_favorite(clips[1], True) is False
    assert lib.cleanup(lambda p: deleted.append(p) or True) == (0, 0) and not deleted
    os.rmdir(main_file)
    os.rename(main_file + ".away", main_file)
    assert lib.marks_of(clips[0])["fav"], "после снятия блокировки пометки должны вернуться сами"
    assert lib.set_favorite(clips[1], True)

    # испорчены оба — автоочистка выключается, испорченные файлы отложены
    spoil(root, marks.MARKS_FILE, marks.BACKUP_FILE)
    lib = fresh()
    assert lib.cleanup(lambda p: deleted.append(p) or True) == (0, 0) and not deleted
    assert cfg["cleanup_days"] == 0
    assert len([n for n in os.listdir(root) if ".broken" in n]) == 2
    wait(lambda: said[-1] == marks.LOST, 3, "сообщение о потере")
    assert lib.set_favorite(clips[0], True) and fresh().marks_of(clips[0])["fav"]

    # перенос на новое место: пометки едут следом, старая копия не «воскресает»
    new = os.path.join(tmp, "new")
    os.makedirs(new)
    done = []
    storage.Mover(lambda k, p: done.append(p) if k == "move_done" else None).start(root, new)
    wait(lambda: done, 10, "перенос")
    assert done[0]["ok"], done
    assert marks.read(new)[0]["a.mp4"]["fav"]
    assert marks.read(root) == ({}, marks.OK)
    print("избранное: копия, восстановление, блокировка, перенос — в порядке", flush=True)


def space():
    tmp = tempfile.mkdtemp(prefix="mc_space_")
    cfg = Config(os.path.join(tmp, "settings.json"))
    cfg.update({"clips_dir": os.path.join(tmp, "clips"), "buffer_seconds": 30, "fps": 30, "buffer_storage": "disk"})
    events, free = [], [100 * GB]
    real, storage.free_space = storage.free_space, lambda _path: free[0]
    r = rec.Recorder(cfg, rec.find_ffmpeg(ROOT), os.path.join(tmp, "buf"), os.path.join(tmp, "ffmpeg.log"),
                     lambda k, p: events.append((k, dict(p))))

    def level():
        got = [None]

        def ask():
            got[0] = r.check_space()
            return got[0]["level"] != "busy"
        wait(ask, 5, "проверка места")
        return got[0]["level"]

    import main as program

    class App:   # только то, что нужно слежению за местом
        cfg = {"toast": False}
        recorder = r
        said = []
        trash_note = staticmethod(lambda: "")
        watch_space = program.App.watch_space

        def warn_space(self, title, _text):
            self.said.append(title)

    app = App()

    def watch(warned):
        level()   # дождаться, пока буфер не занят
        return app.watch_space(warned)

    try:
        r.start()
        wait(lambda: r.state == "on" and r._segments(), 40, "захват")
        assert level() == "ok"
        free[0] = int(1.5 * GB)
        warned = watch(None)
        assert warned == "idle" and watch(warned) == "idle" and len(app.said) == 1, app.said

        free[0] = GB // 2
        assert r.start_recording("Игра") is False and r.recording_since is None
        assert "Мало места" in events[-1][1]["text"], events[-1]

        free[0] = 100 * GB
        assert watch("idle") is None
        assert r.start_recording("Игра")
        time.sleep(6)
        segments = [p for p in r._segments() if os.path.basename(p) >= r._rec_first]
        work, clips = r._space_need(segments)
        assert work == clips > 0
        free[0] = rec.SPACE_STOP + (work + clips) * 20
        assert level() == "low"
        warned = watch(None)
        assert warned == r.recording_since and len(app.said) == 2, app.said
        free[0] = rec.SPACE_STOP + work   # свободно больше предела, но на сборку mp4 нужно вдвое больше
        assert level() == "stop"
        watch(warned)
        wait(lambda: any(k == "saved" for k, _p in events), 20, "запись сохранена")
        assert r.recording_since is None and "остановлена" in app.said[-1]
        path = [p for k, p in events if k == "saved"][0]["path"]
        assert os.path.getsize(path) > 0

        free[0] = 1024
        assert "Не хватило места" in r._save_error([], "не получилось сохранить клип")
        free[0] = 100 * GB
        assert r._save_error([], "не получилось сохранить клип").startswith("Не получилось сохранить клип.")
    finally:
        r.stop()
        storage.free_space = real
    print("место: предупреждение, отказ начать, остановка с сохранением — в порядке", flush=True)


if __name__ == "__main__":
    favorites()
    space()
    print("ГОТОВО")
