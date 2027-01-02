"""Проверка окон поверх экрана на настоящей Windows (запускается при сборке):
уведомление, точка записи и «метроном» точного захвата не должны падать."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from midnightclips import winutil  # noqa: E402
from midnightclips.toast import Toast  # noqa: E402

if __name__ == "__main__":
    if sys.platform != "win32":
        print("только для Windows — пропуск")
        sys.exit(0)
    winutil.set_dpi_aware()
    winutil.precise_timers()
    rect = (winutil.monitors() or [{"x": 0, "y": 0, "w": 1024, "h": 768}])[0]
    print("монитор:", rect)
    os.environ["MC_MENU_IN_CAPTURE"] = "1"
    toast = Toast()
    toast.start()
    assert toast.ready.wait(15), "поток окон не запустился: %s" % toast.errors
    # уведомление, точка и метроном не должны забирать активное окно: иначе полноэкранная игра сворачивается
    import ctypes
    import subprocess
    user32 = ctypes.windll.user32
    user32.GetForegroundWindow.restype = ctypes.c_void_p
    other = subprocess.Popen(["notepad.exe"])
    front = None
    for _ in range(50):
        time.sleep(0.1)
        hwnd = user32.GetForegroundWindow()
        buf = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(ctypes.c_void_p(hwnd), buf, 64)
        if buf.value == "Notepad":
            front = hwnd
            break
    if front is None:
        print("активное окно: блокнот не вышел на передний план — проверка фокуса пропущена")
    else:
        stolen = []
        for i in range(3):
            toast.show("Клип сохранён", "Проверка %d.mp4" % i)
            toast.set_indicator(True, rect, "tr")
            toast.set_tickle(True, rect, 8)
            for _ in range(10):
                time.sleep(0.05)
                now = user32.GetForegroundWindow()
                if now != front:
                    stolen.append(now)
            toast.set_tickle(False)
            toast.set_indicator(False)
        assert not stolen, "уведомление забрало активное окно у игры: %s %s" % (stolen[:3], toast.errors)
        print("активное окно: уведомление, точка и метроном фокус не забирают")
    other.kill()
    toast.show("Клип сохранён", "Проверка.mp4")
    for corner in ("tl", "tr", "bl", "br"):
        toast.set_indicator(True, rect, corner)
        time.sleep(0.4)
    toast.set_tickle(True, rect, 8)
    time.sleep(0.5)
    start = toast.ticks
    time.sleep(2.0)
    rate = (toast.ticks - start) / 2.0
    print("метроном: %.0f тиков в секунду при шаге 8 мс" % rate)
    toast.set_tickle(False)
    toast.set_indicator(False)
    time.sleep(0.6)
    stopped = toast.ticks
    time.sleep(0.5)
    # меню поверх игры (Alt+Z): открывается, плитки нажимаются, закрывается
    pressed = []
    flags = {"rec": False, "discord": True, "page": "main", "hidden": []}
    root_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    thumb = os.path.join(root_dir, "assets", "icon.png")   # картинка для плиток галереи

    def gallery():
        return {"page": "gallery", "back": True, "status": "Галерея", "recording": False, "chips": [], "last": "",
                "hint": "Esc — назад",
                "tiles": [{"id": "gal:%d" % i, "title": "Клип %d" % i, "sub": "%d мин назад  ·  0:30  ·  40 МБ" % i,
                           "image": thumb, "active": i == 0, "key": "★" if i == 1 else ""} for i in range(6)],
                "rows": [{"label": "ВЫБРАН: КЛИП 0", "items": [{"id": "gact:copy", "name": "Скопировать"}, {"id": "gact:open", "name": "Открыть в программе"}]},
                         {"label": "СТРАНИЦА 1 ИЗ 2", "items": [{"id": "gal:prev", "name": "◀  Новее"}, {"id": "gal:next", "name": "Старее  ▶"},
                                                                {"id": "page:main", "name": "← Назад   Esc"}]}]}

    def model():
        if flags["page"] == "gallery":
            return gallery()
        return {"status": "Идёт запись  00:12" if flags["rec"] else "Клипы включены — в буфере последние 60 с",
                "recording": flags["rec"], "hint": "Цифры 1–9, стрелки с Enter или мышь — выбрать.   Alt+Z или Esc — закрыть",
                "last": "Проверка 2026-11-16  ·  3 мин назад  ·  48 МБ",
                "chips": [{"text": "game.exe", "accent": True}, {"text": "NVIDIA NVENC"}, {"text": "60 кадров/с"},
                          {"text": "Свободно 212 ГБ"}],
                "tiles": [{"id": "clip", "title": "Сохранить клип", "sub": "Последние 60 с", "active": True, "key": "Alt+F10", "icon": "clip"},
                          {"id": "clip_a", "title": "Клип: 30 с", "sub": "Последние 30 с", "active": True, "key": "Alt+F8", "icon": "short"},
                          {"id": "clip_b", "title": "Клип: 15 с", "sub": "Последние 15 с", "active": True, "key": "Alt+F7", "icon": "short"},
                          {"id": "record", "title": "Остановить запись" if flags["rec"] else "Начать запись", "sub": "Alt+F9",
                           "active": True, "alert": flags["rec"], "key": "Alt+F9", "icon": "stop" if flags["rec"] else "rec"},
                          {"id": "buffer", "title": "Клипы", "sub": "Буфер повтора работает, клавиши клипов заняты", "active": True, "switch": True},
                          {"id": "mic", "title": "Микрофон", "sub": "Не записывается", "active": False, "switch": False},
                          {"id": "copy", "title": "Скопировать", "sub": "Последний клип — и Ctrl+V в Discord", "active": True, "icon": "copy"},
                          {"id": "clips", "title": "Галерея", "sub": "Сегодня клипов: 4", "active": True, "icon": "grid"},
                          {"id": "settings", "title": "Настройки", "sub": "Открыть настройки программы", "active": True, "icon": "gear"}],
                "rows": [{"label": "ЗВУК В ЗАПИСИ", "items": [
                            {"id": "snd:@game", "name": "Игра", "on": True},
                            {"id": "snd:discord.exe", "name": "Discord", "on": flags["discord"]},
                            {"id": "snd:mp3player.exe", "name": "Mp3player", "on": False}]},
                         {"label": "STEAL YOUR VOICE", "items": [
                            {"id": "syv:mute", "name": "Микрофон везде", "on": True},
                            {"id": "syv:fx", "name": "Голос: Демон", "on": False},
                            {"id": "syv:preset:ЧИСТЫЙ", "name": "Чистый", "active": True},
                            {"id": "syv:preset:СТРИМ", "name": "Стрим", "active": False},
                            {"id": "syv:preset:Гирсешен", "name": "Гирсешен", "active": False}]}]}

    def action(ident):
        pressed.append(ident)
        if ident == "record":
            flags["rec"] = not flags["rec"]
        if ident == "snd:discord.exe":
            flags["discord"] = not flags["discord"]
        if ident == "clips":
            flags["page"] = "gallery"
        if ident == "page:main":
            flags["page"] = "main"
        if ident.startswith("ctx:"):
            flags["hidden"].append(ident[4:])
        return ident == "clip"

    toast.toggle_menu(rect, model, action)
    time.sleep(1.0)
    assert toast.menu_open, "меню не открылось: %s" % toast.errors
    import subprocess
    root_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    subprocess.run([os.path.join(root_dir, "ffmpeg.exe"), "-hide_banner", "-loglevel", "error", "-y", "-f", "gdigrab",
                    "-i", "desktop", "-frames:v", "1", os.path.join(root_dir, "overlay_menu.png")])   # снимок — посмотреть глазами
    import base64
    small = os.path.join(root_dir, "overlay_menu.jpg")
    subprocess.run([os.path.join(root_dir, "ffmpeg.exe"), "-hide_banner", "-loglevel", "error", "-y", "-i",
                    os.path.join(root_dir, "overlay_menu.png"), "-q:v", "6", small])
    if os.path.isfile(small):
        data = base64.b64encode(open(small, "rb").read()).decode()
        for i in range(0, len(data), 3000):
            print("SHOT:" + data[i:i + 3000], flush=True)
    toast.menu_press("snd:discord.exe")
    time.sleep(0.6)
    assert toast.menu_open and not flags["discord"], "выключатель звука программы должен сработать, меню — остаться"
    toast.menu_press("clips")   # галерея прямо в меню: плитки с картинками
    time.sleep(0.9)
    assert toast.menu_open and flags["page"] == "gallery", "галерея меню не открылась"
    subprocess.run([os.path.join(root_dir, "ffmpeg.exe"), "-hide_banner", "-loglevel", "error", "-y", "-f", "gdigrab",
                    "-i", "desktop", "-frames:v", "1", "-q:v", "6", os.path.join(root_dir, "overlay_gallery.jpg")])
    if os.path.isfile(os.path.join(root_dir, "overlay_gallery.jpg")):
        data = base64.b64encode(open(os.path.join(root_dir, "overlay_gallery.jpg"), "rb").read()).decode()
        for i in range(0, len(data), 3000):
            print("SHOT2:" + data[i:i + 3000], flush=True)
    toast.menu_press("ctx:gal:1")   # правая кнопка
    time.sleep(0.4)
    toast.menu_press("page:main")
    time.sleep(0.6)
    polls = toast.polls
    time.sleep(0.2)
    if toast.polls == polls:   # поток окон стоит — показать, где именно
        import faulthandler
        print("ПОТОК ОКОН ЗАВИС — стеки всех потоков:", flush=True)
        faulthandler.dump_traceback(all_threads=True)
    assert flags["page"] == "main" and flags["hidden"] == ["gal:1"], (flags, pressed, toast.menu_open, toast.errors, toast.mouse_log,
                                                                       "очередь окон: %d → %d" % (polls, toast.polls))
    toast.menu_press("record")
    time.sleep(1.0)
    assert toast.menu_open and flags["rec"], "после «записи» меню должно остаться открытым"
    toast.menu_press("clip")
    time.sleep(1.0)
    assert not toast.menu_open, "после «сохранить клип» меню должно закрыться"
    toast.toggle_menu(rect, model, action)
    time.sleep(0.7)
    toast.toggle_menu(rect, model, action)   # повторное нажатие Alt+Z закрывает
    time.sleep(0.7)
    assert not toast.menu_open and pressed == ["snd:discord.exe", "clips", "ctx:gal:1", "page:main", "record", "clip"], (toast.menu_open, pressed)

    # меню не забирает фокус у игры (иначе полноэкранная игра сворачивается), а клавиши всё равно работают
    import ctypes
    user32 = ctypes.windll.user32
    user32.GetForegroundWindow.restype = ctypes.c_void_p
    before = user32.GetForegroundWindow()
    pressed.clear()
    toast.toggle_menu(rect, model, action)
    time.sleep(1.0)
    assert toast.menu_open and toast.menu_grab, "клавиши меню не перехватываются: %s" % toast.errors
    assert not toast.menu_stole_focus, "меню стало активным окном"
    if before:
        assert user32.GetForegroundWindow() == before, "меню отняло фокус у активного окна"
    # Alt+Tab, Win и Ctrl+Esc при открытом меню не уводят из игры, а меню остаётся открытым
    for mod, vk in ((0x12, 0x09), (0, 0x5B), (0x11, 0x1B)):
        if mod:
            user32.keybd_event(mod, 0, 0, 0)
        user32.keybd_event(vk, 0, 0, 0)
        user32.keybd_event(vk, 0, 2, 0)
        if mod:
            user32.keybd_event(mod, 0, 2, 0)
        time.sleep(0.5)
    assert toast.menu_keys.blocked == [0x09, 0x5B, 0x1B], ("переключение окон прошло мимо меню", toast.menu_keys.blocked)
    assert toast.menu_open and not pressed, ("меню закрылось или нажалось само", pressed)
    if before:
        assert user32.GetForegroundWindow() == before, "из меню переключились на другое окно"
    from midnightclips.hotkeys import leaves_menu
    assert not leaves_menu(0x1B, False, True, True), "Ctrl+Shift+Esc должен открывать диспетчер задач"
    assert not leaves_menu(0x09, False, False, False) and not leaves_menu(0x5A, True, False, False)
    print("меню: Alt+Tab, Win и Ctrl+Esc из игры не уводят", flush=True)
    for vk in (0x34, 0x1B):   # «4» — четвёртая плитка (запись), Esc — закрыть
        user32.keybd_event(vk, 0, 0, 0)
        user32.keybd_event(vk, 0, 2, 0)
        time.sleep(0.6)
    assert pressed == ["record"] and not toast.menu_open, ("клавиши в меню без фокуса", pressed, toast.menu_open)
    print("меню без фокуса: клавиши дошли, активное окно не сменилось", flush=True)

    # мышь в меню: игре не достаётся ничего — системный курсор стоит, меню ведёт свой курсор и нажимается мышью
    from ctypes import wintypes

    def cursor():
        pt = wintypes.POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        return pt.x, pt.y

    MOVE, LDOWN, LUP, WHEEL = 0x0001, 0x0002, 0x0004, 0x0800
    user32.SetCursorPos(rect["x"] + rect["w"] // 2, rect["y"] + rect["h"] // 2)
    pressed.clear()
    toast.toggle_menu(rect, model, action)
    time.sleep(1.0)
    assert toast.menu_open and toast.menu_mouse, "мышь меню не перехватывается: %s" % toast.errors
    system = cursor()
    start_at = toast.menu_cursor
    assert start_at is not None, "курсор меню не нарисован"
    for _ in range(5):
        user32.mouse_event(MOVE, 30, 12, 0, 0)
        time.sleep(0.03)
    time.sleep(0.2)
    assert cursor() == system, "системный курсор сдвинулся — движение мыши дошло бы до игры: %s → %s" % (system, cursor())
    assert toast.menu_cursor[0] > start_at[0] and toast.menu_cursor[1] > start_at[1], \
        "курсор меню не поехал: %s → %s" % (start_at, toast.menu_cursor)
    print("мышь в меню: системный курсор стоит, курсор меню %s → %s" % (start_at, toast.menu_cursor), flush=True)
    box = next(b for b in toast.menu_boxes if b[4] == "record")
    target = ((box[0] + box[2]) // 2, (box[1] + box[3]) // 2)
    for _ in range(60):   # подвести курсор меню к плитке «запись» (у мыши есть ускорение — шагами)
        x, y = toast.menu_cursor
        if box[0] + 6 <= x <= box[2] - 6 and box[1] + 6 <= y <= box[3] - 6:
            break
        user32.mouse_event(MOVE, max(-40, min(40, target[0] - x)), max(-40, min(40, target[1] - y)), 0, 0)
        time.sleep(0.04)
    user32.mouse_event(LDOWN, 0, 0, 0, 0)
    user32.mouse_event(LUP, 0, 0, 0, 0)
    time.sleep(0.6)
    assert pressed == ["record"], ("нажатие мышью в меню не дошло", pressed, toast.menu_cursor, box)
    assert cursor() == system, "системный курсор сдвинулся"
    user32.keybd_event(0x1B, 0, 0, 0)
    user32.keybd_event(0x1B, 0, 2, 0)
    time.sleep(0.6)
    assert not toast.menu_open and not toast.menu_mouse, "меню закрылось, а мышь не отпущена"
    user32.mouse_event(MOVE, 25, 0, 0, 0)
    time.sleep(0.2)
    assert cursor() != system, "после меню мышь не вернулась к системе"
    print("мышь в меню: нажатие дошло до плитки, после закрытия мышь снова у системы", flush=True)
    print("меню поверх игры: открытие, нажатия и закрытие — ok", flush=True)

    # анимация: меню появляется и исчезает плавно — много кадров, а не десяток
    del os.environ["MC_MENU_IN_CAPTURE"]
    toast.toggle_menu(rect, model, action)
    time.sleep(1.0)
    assert toast.menu_open, toast.errors
    opened = toast.menu_frames[0]
    toast.toggle_menu(rect, model, action)
    time.sleep(0.05)
    assert not toast.menu_open and toast.menu_alive, "меню должно закрываться с анимацией, а не пропадать сразу"
    time.sleep(0.6)
    assert not toast.menu_alive, "меню не закрылось"
    closed = toast.menu_frames[1]
    print("анимация меню: %d кадров за появление (%.0f в секунду), %d за исчезновение (%.0f в секунду)" % (
        opened, opened / 0.30, closed, closed / 0.17), flush=True)
    assert opened >= 12 and closed >= 6, "анимация меню идёт рывками: %s" % toast.menu_frames
    os.environ["MC_MENU_IN_CAPTURE"] = "1"
    print("ошибки:", toast.errors)
    assert not toast.errors, toast.errors
    assert rate >= 55, "метроном слишком редкий: %.0f/с" % rate
    assert toast.ticks == stopped, "метроном не остановился"
    assert toast.is_alive()
    print("ОКНА ПОВЕРХ ЭКРАНА: OK")
