"""Файл пометок (избранное, теги, подписи…) в папке клипов и его запасная копия.

Рядом с .midnightclips.json всегда лежит .midnightclips.backup.json с тем же содержимым. Не прочитался
основной — берётся запасной; не прочитались оба — испорченный файл откладывается в сторону, а не
затирается пустым.
"""
import json
import os
import time

MARKS_FILE = ".midnightclips.json"
BACKUP_FILE = ".midnightclips.backup.json"

OK = "ok"
RESTORED = "restored"   # основной файл пропал или испорчен, пометки взяты из запасного
LOST = "lost"           # испорчены оба; повреждённый файл отложен как .midnightclips.broken-….json
LOCKED = "locked"       # файл есть, но сейчас не читается (занят, диск не отвечает) — писать поверх нельзя


def _load(path):
    """(пометки, что не так): "" — прочитан, missing — файла нет, bad — испорчен, locked — не открылся."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        return None, "missing"
    except OSError:
        return None, "locked"
    except (ValueError, RecursionError):
        return None, "bad"
    if not isinstance(data, dict):
        return None, "bad"
    return {k: v for k, v in data.items() if isinstance(v, dict)}, ""


def _put(path, data):
    tmp = path + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
            f.flush()
            os.fsync(f.fileno())   # иначе после отключения света на месте файла могут оказаться нули
        os.replace(tmp, path)
        return True
    except OSError:
        return False


def write(root, data):
    """Записать пометки и запасную копию. False — основной файл не записался (старый при этом цел)."""
    if not _put(os.path.join(root, MARKS_FILE), data):
        return False
    _put(os.path.join(root, BACKUP_FILE), data)
    return True


def read(root):
    """Прочитать пометки папки: (словарь, OK / RESTORED / LOST / LOCKED)."""
    main, backup = os.path.join(root, MARKS_FILE), os.path.join(root, BACKUP_FILE)
    data, trouble = _load(main)
    if not trouble:
        if data and not os.path.exists(backup):   # клипы из старой версии программы — копии ещё нет
            _put(backup, data)
        return data, OK
    if trouble == "locked":
        return {}, LOCKED
    spare, spare_trouble = _load(backup)
    if not spare_trouble:
        _put(main, spare)
        return spare, RESTORED
    if spare_trouble == "locked":
        return {}, LOCKED
    if trouble == "missing" and spare_trouble == "missing":
        return {}, OK
    stamp = time.strftime("%Y%m%d-%H%M%S")
    try:
        for path, name in ((main, "broken"), (backup, "broken-backup")):
            if os.path.exists(path):
                os.replace(path, os.path.join(root, ".midnightclips.%s-%s.json" % (name, stamp)))
    except OSError:
        return {}, LOCKED
    return {}, LOST


def remove(root):
    """Пометок в папке больше нет — убрать оба файла (сначала запасной, чтобы он не «воскрес»)."""
    for name in (BACKUP_FILE, MARKS_FILE):
        try:
            os.remove(os.path.join(root, name))
        except FileNotFoundError:
            pass
