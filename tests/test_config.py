"""Запасная копия настроек: испорченный, занятый и пропавший settings.json.

Запуск:  python tests/test_config.py
"""
import builtins
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from midnightclips import config, safefile  # noqa: E402
from midnightclips.config import Config  # noqa: E402

BAD = (b"\0" * 500, b"", b"null", b"[1, 2]", b'{"fps": 120, "disc', b"\xff\xfe\xfa")


def fresh():
    path = os.path.join(tempfile.mkdtemp(prefix="mc_cfg_"), "settings.json")
    cfg = Config(path)
    assert cfg.state == config.OK and not os.path.exists(path), "первый запуск — не поломка"
    cfg.update({"discord_bot_token": "abc", "fps": 120})
    return path, cfg.backup


def saved(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def spoil(path, data):
    with open(path, "wb") as f:
        f.write(data)


def shared_app():
    cfg = Config(os.path.join(tempfile.mkdtemp(prefix="mc_cfg_"), "settings.json"))
    assert cfg.discord_app() == config.SHARED_DISCORD_APP and config.SHARED_DISCORD_APP.isdigit()
    cfg.update({"discord_app_id": " 1234567890123456789 "})
    assert cfg.discord_app() == "1234567890123456789", "свой номер важнее общего"
    cfg.update({"discord_app_id": ""})
    assert cfg.discord_app() == config.SHARED_DISCORD_APP


def restored():
    for data in BAD + (None,):
        path, backup = fresh()
        if data is None:
            os.remove(path)
        else:
            spoil(path, data)
        cfg = Config(path)
        assert cfg.state == config.RESTORED, (data, cfg.state)
        assert cfg["discord_bot_token"] == "abc" and cfg["fps"] == 120
        cfg.update({"toast": False})
        for name in (path, backup):
            assert saved(name)["discord_bot_token"] == "abc" and saved(name)["toast"] is False
        assert Config(path).state == config.OK


def lost():
    for data in BAD:
        path, backup = fresh()
        spoil(path, data)
        spoil(backup, data)
        cfg = Config(path)
        assert cfg.state == config.LOST and cfg["fps"] == 60
        kept = [n for n in os.listdir(os.path.dirname(path)) if ".broken-" in n]
        assert len(kept) == 2, kept
        cfg.update({"fps": 30})
        assert Config(path)["fps"] == 30 and Config(path).state == config.OK


def spoiled_backup():
    path, backup = fresh()
    spoil(backup, b"\0" * 20)
    cfg = Config(path)
    assert cfg.state == config.OK and cfg["fps"] == 120
    cfg.update({"fps": 144})
    assert saved(backup)["fps"] == 144


def old_version():
    """Настройки от версии без запасной копии: копия появляется сразу при запуске."""
    path, backup = fresh()
    os.remove(backup)
    assert Config(path)["fps"] == 120 and saved(backup)["fps"] == 120


def locked():
    """Файл занят: стандартные настройки не должны лечь поверх настоящих."""
    path, _backup = fresh()
    original = builtins.open

    def busy(name, mode="r", *args, **kwargs):
        if name == path and "r" in mode:
            raise PermissionError(13, "занят", name)
        return original(name, mode, *args, **kwargs)

    safefile.open = busy
    try:
        cfg = Config(path)
        assert cfg.state == config.LOCKED and cfg["fps"] == 60
        cfg.update({"toast": False})
        assert cfg["toast"] is False
        assert saved(path)["discord_bot_token"] == "abc" and saved(path)["toast"] is True, "затёрто, пока было занято"
    finally:
        del safefile.open
    cfg.update({"bitrate_mbps": 20})
    assert cfg.state == config.OK
    now = saved(path)
    assert (now["discord_bot_token"], now["fps"], now["toast"], now["bitrate_mbps"]) == ("abc", 120, False, 20), now


def failed_write():
    """Запись не удалась — прежний файл цел, и об этом известно."""
    path, _backup = fresh()
    cfg = Config(path)
    original, safefile.os.fsync = safefile.os.fsync, lambda _fd: (_ for _ in ()).throw(OSError(28, "нет места"))
    try:
        cfg.update({"fps": 30})
    except OSError:
        pass
    else:
        raise AssertionError("ошибка записи потерялась")
    finally:
        safefile.os.fsync = original
    assert saved(path)["fps"] == 120


if __name__ == "__main__":
    for check in (shared_app, restored, lost, spoiled_backup, old_version, locked, failed_write):
        check()
        print(check.__name__, "ok", flush=True)
    print("ВСЁ ПРОШЛО")
