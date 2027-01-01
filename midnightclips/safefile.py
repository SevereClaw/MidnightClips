"""Файлы JSON, которые нельзя потерять: запись целиком или никак, чтение с объяснением, что не так."""
import json
import os
import time


def load(path):
    """(данные, что не так): "" — прочитан, missing — файла нет, bad — испорчен, locked — не открылся."""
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
    return data, ""


def put(path, data, indent=1):
    """Записать через временный файл. False — не записалось (прежний файл при этом цел)."""
    tmp = path + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=indent)
            f.flush()
            os.fsync(f.fileno())   # иначе после отключения света на месте файла могут оказаться нули
    except OSError:
        return False
    for attempt in range(4):
        try:
            os.replace(tmp, path)
            return True
        except OSError:            # файл на мгновение занял антивирус — подождать и повторить
            if attempt < 3:
                time.sleep(0.05)
    return False
