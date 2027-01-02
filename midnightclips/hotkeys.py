"""Глобальные горячие клавиши через RegisterHotKey (работают и поверх игр)."""
import ctypes
import queue
import sys
import threading
import time

WIN = sys.platform == "win32"
MODS = {"alt": 0x1, "ctrl": 0x2, "shift": 0x4, "win": 0x8}
WM_HOTKEY, WM_APP, WM_QUIT = 0x0312, 0x8000, 0x0012

VK = {
    "space": 0x20, "enter": 0x0D, "tab": 0x09, "backspace": 0x08, "insert": 0x2D, "delete": 0x2E,
    "home": 0x24, "end": 0x23, "pageup": 0x21, "pagedown": 0x22, "up": 0x26, "down": 0x28,
    "left": 0x25, "right": 0x27, "pause": 0x13, "scrolllock": 0x91, "printscreen": 0x2C,
    "`": 0xC0, "-": 0xBD, "=": 0xBB, "[": 0xDB, "]": 0xDD, "\\": 0xDC, ";": 0xBA, "'": 0xDE,
    ",": 0xBC, ".": 0xBE, "/": 0xBF,
}
VK.update({"f%d" % i: 0x6F + i for i in range(1, 25)})
VK.update({chr(c): c - 32 for c in range(ord("a"), ord("z") + 1)})
VK.update({str(d): 0x30 + d for d in range(10)})
VK.update({"num%d" % d: 0x60 + d for d in range(10)})


def parse(combo):
    """'Alt+F10' -> (модификаторы, код клавиши) или None."""
    mods, key = 0, None
    for part in [p.strip().lower() for p in combo.split("+") if p.strip()]:
        if part in MODS:
            mods |= MODS[part]
        elif part in VK and key is None:
            key = VK[part]
        else:
            return None
    return (mods, key) if key is not None else None


class Hotkeys(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True, name="hotkeys")
        self._pending = queue.Queue()
        self._ready = threading.Event()
        self._tid = 0
        self._ids = {}         # имя -> id
        self._callbacks = {}   # id -> функция
        self.status = {}       # имя -> True/False (удалось ли занять сочетание)

    def bind(self, name, combo, callback):
        """Назначить (или переназначить) сочетание. Пустая строка — снять."""
        self._pending.put((name, combo, callback))
        if WIN and self._ready.wait(3):
            ctypes.windll.user32.PostThreadMessageW(self._tid, WM_APP, 0, 0)

    def shutdown(self):
        if WIN and self._ready.is_set():
            ctypes.windll.user32.PostThreadMessageW(self._tid, WM_QUIT, 0, 0)

    def _apply(self):
        user32 = ctypes.windll.user32
        while True:
            try:
                name, combo, callback = self._pending.get_nowait()
            except queue.Empty:
                return
            ident = self._ids.setdefault(name, len(self._ids) + 1)
            user32.UnregisterHotKey(None, ident)
            self._callbacks.pop(ident, None)
            if not combo:
                self.status[name] = True
                continue
            parsed = parse(combo)
            ok = bool(parsed and user32.RegisterHotKey(None, ident, parsed[0] | 0x4000, parsed[1]))
            self.status[name] = ok
            if ok:
                self._callbacks[ident] = callback

    def run(self):
        if not WIN:
            return
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        msg = wintypes.MSG()
        user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)  # создать очередь сообщений
        self._tid = ctypes.windll.kernel32.GetCurrentThreadId()
        self._ready.set()
        self._apply()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == WM_HOTKEY:
                callback = self._callbacks.get(msg.wParam)
                if callback:
                    threading.Thread(target=callback, daemon=True).start()
            elif msg.message == WM_APP:
                self._apply()
        for ident in self._ids.values():
            user32.UnregisterHotKey(None, ident)


# Клавиши, которыми управляют меню поверх игры: код клавиши -> (keysym как в tkinter, символ)
MENU_KEYS = {0x1B: ("Escape", ""), 0x08: ("BackSpace", ""), 0x0D: ("Return", ""), 0x20: ("space", " "),
             0x25: ("Left", ""), 0x26: ("Up", ""), 0x27: ("Right", ""), 0x28: ("Down", "")}
MENU_KEYS.update({0x30 + d: (str(d), str(d)) for d in range(1, 10)})
MENU_KEYS.update({0x60 + d: ("KP_%d" % d, str(d)) for d in range(1, 10)})
REPEATABLE = {"Left", "Right", "Up", "Down"}   # стрелки при удержании идут дальше, остальное — одно нажатие


def leaves_menu(vk, alt, ctrl, shift):
    """Клавиши, которые уводят из игры в другое окно: Alt+Tab, Alt+Esc, Ctrl+Esc и Win.
    Ctrl+Shift+Esc (диспетчер задач) не трогаем: это выход на крайний случай."""
    return vk in (0x5B, 0x5C) or (vk == 0x09 and alt) or (vk == 0x1B and (alt or (ctrl and not shift)))


class KeyGrab(threading.Thread):
    """Перехват клавиш меню, пока оно открыто поверх игры.

    Меню не забирает фокус: игра в полноэкранном режиме, потеряв фокус, сворачивается и
    выкидывает на рабочий стол. Поэтому клавиши берём низкоуровневым перехватчиком
    (WH_KEYBOARD_LL): нажатия цифр, стрелок, Enter, Esc и Backspace уходят в меню, а игра
    их не получает. Остальные клавиши и сочетания с Alt и Ctrl проходят как обычно —
    в том числе Alt+Z, чтобы им же меню и закрывалось. Переключение окон (Alt+Tab, Win) не проходит:
    иначе меню оставалось бы висеть поверх другого окна и держало мышь.

    Страховка — как у мыши: меню перестало отвечать (heartbeat старше секунды) — переключать окна снова можно.
    """

    STALE = 1.0

    def __init__(self, on_key):
        super().__init__(daemon=True, name="menu-keys")
        self.on_key = on_key       # on_key(keysym, char) — вызывается из потока перехвата, должна быть быстрой
        self.ok = False            # перехватчик поставлен
        self.beat = 0.0            # окно меню живо: время последней вести (time.monotonic)
        self.blocked = []          # для проверки: какие переключения окон не пропустили
        self._ready = threading.Event()
        self._tid = 0
        self._held = set()

    def alive(self):
        self.beat = time.monotonic()

    def begin(self, timeout=2.0):
        """Запустить и дождаться: True, если клавиши перехватываются."""
        if not WIN:
            return False
        self.alive()
        self.start()
        self._ready.wait(timeout)
        return self.ok

    def stop(self):
        if self._tid:
            ctypes.windll.user32.PostThreadMessageW(self._tid, WM_QUIT, 0, 0)

    def run(self):
        from ctypes import wintypes
        user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
        LRESULT = ctypes.c_ssize_t

        class KBD(ctypes.Structure):
            _fields_ = [("vkCode", wintypes.DWORD), ("scanCode", wintypes.DWORD), ("flags", wintypes.DWORD),
                        ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]

        HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
        user32.SetWindowsHookExW.argtypes = (ctypes.c_int, HOOKPROC, wintypes.HINSTANCE, wintypes.DWORD)
        user32.SetWindowsHookExW.restype = ctypes.c_void_p
        user32.CallNextHookEx.argtypes = (ctypes.c_void_p, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
        user32.CallNextHookEx.restype = LRESULT
        user32.UnhookWindowsHookEx.argtypes = (ctypes.c_void_p,)
        user32.GetAsyncKeyState.restype = ctypes.c_short
        kernel32.GetModuleHandleW.restype = wintypes.HMODULE
        hook = [None]

        def proc(code, wparam, lparam):
            try:
                if code == 0:
                    info = ctypes.cast(lparam, ctypes.POINTER(KBD)).contents
                    vk = info.vkCode
                    if wparam in (0x101, 0x105):          # отпускание: проглотить, если нажатие было наше
                        if vk in self._held:
                            self._held.discard(vk)
                            return 1
                    elif time.monotonic() - self.beat < self.STALE and leaves_menu(
                            vk, bool(info.flags & 0x20), user32.GetAsyncKeyState(0x11) & 0x8000,
                            user32.GetAsyncKeyState(0x10) & 0x8000):
                        self._held.add(vk)
                        self.blocked = (self.blocked + [vk])[-20:]
                        return 1
                    elif vk in MENU_KEYS and not (info.flags & 0x20) and not any(   # 0x20 — зажат Alt
                            user32.GetAsyncKeyState(mod) & 0x8000 for mod in (0x11, 0x5B, 0x5C)):   # Ctrl, Win
                        keysym, char = MENU_KEYS[vk]
                        if vk not in self._held or keysym in REPEATABLE:
                            self.on_key(keysym, char)
                        self._held.add(vk)
                        return 1
            except Exception:
                pass
            return user32.CallNextHookEx(hook[0], code, wparam, lparam)

        callback = HOOKPROC(proc)   # держать ссылку, пока перехватчик стоит
        msg = wintypes.MSG()
        user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)   # создать очередь сообщений
        self._tid = kernel32.GetCurrentThreadId()
        hook[0] = user32.SetWindowsHookExW(13, callback, kernel32.GetModuleHandleW(None), 0)   # WH_KEYBOARD_LL
        self.ok = bool(hook[0])
        self._ready.set()
        if not self.ok:
            return
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            pass
        user32.UnhookWindowsHookEx(hook[0])
        self.ok = False


class MouseGrab(threading.Thread):
    """Мышь — только меню, пока оно открыто поверх игры.

    Меню не забирает фокус (иначе полноэкранная игра сворачивается), поэтому без перехвата мышь
    продолжает работать на игру: движения крутят камеру, нажатия стреляют. Низкоуровневый перехватчик
    (WH_MOUSE_LL) забирает все события мыши раньше игры — до неё не доходят ни движения (в том числе
    «сырой» ввод, на котором держится камера), ни нажатия, ни колесо. Системный курсор стоит на месте,
    а меню рисует свой курсор: где он, считается здесь по движениям мыши. Закрылось меню — мышь снова у игры,
    прицел там же, где был.

    Страховка: если окно меню перестало отвечать (heartbeat не обновлялся дольше секунды), мышь
    сразу возвращается системе — зависшее меню не оставит компьютер без мыши.
    """

    STALE = 1.0   # секунд без вестей от окна меню — и мышь отпускается

    def __init__(self, rect, on_event):
        super().__init__(daemon=True, name="menu-mouse")
        self.rect = dict(rect)       # монитор меню {x, y, w, h} в экранных точках
        self.on_event = on_event     # on_event(kind, x, y, delta): kind — click / context / wheel; из потока перехвата
        self.x = self.rect["w"] // 2  # где курсор меню — от левого верхнего угла меню
        self.y = self.rect["h"] // 2
        self.moves = 0               # счётчик движений: окно меню перерисовывает курсор, когда он меняется
        self.ok = False
        self.beat = 0.0              # окно меню живо: время последней вести (time.monotonic)
        self._ready = threading.Event()
        self._tid = 0

    def alive(self):
        import time
        self.beat = time.monotonic()

    def begin(self, timeout=2.0):
        """Запустить и дождаться: True, если мышь перехватывается."""
        if not WIN:
            return False
        self.alive()
        self.start()
        self._ready.wait(timeout)
        return self.ok

    def stop(self):
        if self._tid:
            ctypes.windll.user32.PostThreadMessageW(self._tid, WM_QUIT, 0, 0)

    def move(self, dx, dy):
        self.x = max(0, min(self.rect["w"] - 1, self.x + dx))
        self.y = max(0, min(self.rect["h"] - 1, self.y + dy))
        self.moves += 1

    def run(self):
        import time
        from ctypes import wintypes
        user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
        LRESULT = ctypes.c_ssize_t

        class MSLL(ctypes.Structure):
            _fields_ = [("pt", wintypes.POINT), ("mouseData", wintypes.DWORD), ("flags", wintypes.DWORD),
                        ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]

        HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
        user32.SetWindowsHookExW.argtypes = (ctypes.c_int, HOOKPROC, wintypes.HINSTANCE, wintypes.DWORD)
        user32.SetWindowsHookExW.restype = ctypes.c_void_p
        user32.CallNextHookEx.argtypes = (ctypes.c_void_p, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
        user32.CallNextHookEx.restype = LRESULT
        user32.UnhookWindowsHookEx.argtypes = (ctypes.c_void_p,)
        user32.GetCursorPos.argtypes = (ctypes.POINTER(wintypes.POINT),)
        user32.ClipCursor.argtypes = (ctypes.c_void_p,)
        kernel32.GetModuleHandleW.restype = wintypes.HMODULE
        hook = [None]
        cur = wintypes.POINT()

        # курсор меню начинается там, где был системный (если он на мониторе меню), иначе — по центру
        if user32.GetCursorPos(ctypes.byref(cur)):
            rx, ry = cur.x - self.rect["x"], cur.y - self.rect["y"]
            if 0 <= rx < self.rect["w"] and 0 <= ry < self.rect["h"]:
                self.x, self.y = rx, ry
        user32.ClipCursor(None)   # игра могла запереть курсор в точке — тогда движения не было бы видно

        def proc(code, wparam, lparam):
            try:
                if code == 0 and time.monotonic() - self.beat < self.STALE:
                    info = ctypes.cast(lparam, ctypes.POINTER(MSLL)).contents
                    if wparam == 0x0200:                              # движение: сдвиг относительно стоящего курсора
                        if user32.GetCursorPos(ctypes.byref(cur)):
                            dx, dy = info.pt.x - cur.x, info.pt.y - cur.y
                            if dx or dy:
                                self.move(dx, dy)
                    elif wparam == 0x0201:                            # левая кнопка
                        self.on_event("click", self.x, self.y, 0)
                    elif wparam == 0x0204:                            # правая кнопка
                        self.on_event("context", self.x, self.y, 0)
                    elif wparam == 0x020A:                            # колесо: вверх — плюс
                        delta = ctypes.c_short(info.mouseData >> 16).value
                        self.on_event("wheel", self.x, self.y, delta)
                    return 1   # всё остальное (отпускания, средняя и боковые кнопки) — тоже не игре
            except Exception:
                pass
            return user32.CallNextHookEx(hook[0], code, wparam, lparam)

        callback = HOOKPROC(proc)   # держать ссылку, пока перехватчик стоит
        msg = wintypes.MSG()
        user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)   # создать очередь сообщений
        self._tid = kernel32.GetCurrentThreadId()
        hook[0] = user32.SetWindowsHookExW(14, callback, kernel32.GetModuleHandleW(None), 0)   # WH_MOUSE_LL
        self.ok = bool(hook[0])
        self._ready.set()
        if not self.ok:
            return
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            pass
        user32.UnhookWindowsHookEx(hook[0])
        self.ok = False
