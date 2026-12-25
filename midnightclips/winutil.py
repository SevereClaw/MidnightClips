"""Мелкие обращения к Windows через ctypes. На других системах — безопасные заглушки."""
import ctypes
import os
import time
import subprocess
import sys
import threading

from . import APP_NAME

WIN = sys.platform == "win32"
NO_WINDOW = 0x08000000 if WIN else 0

if WIN:
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    shell32 = ctypes.WinDLL("shell32", use_last_error=True)

_mutex = None


def set_dpi_aware():
    """Чтобы размеры мониторов были в настоящих пикселях."""
    if not WIN:
        return
    try:
        ctypes.WinDLL("shcore").SetProcessDpiAwareness(2)
    except Exception:
        try:
            user32.SetProcessDPIAware()
        except Exception:
            pass


def precise_timers():
    """Точные таймеры в нашем процессе (иначе шаг таймера в Windows — около 15 мс)."""
    if WIN:
        try:
            ctypes.WinDLL("winmm").timeBeginPeriod(1)
        except Exception:
            pass


def single_instance():
    """False, если программа уже запущена."""
    global _mutex
    if not WIN:
        return True
    kernel32.CreateMutexW.restype = wintypes.HANDLE
    _mutex = kernel32.CreateMutexW(None, False, "Local\\%s_single_instance" % APP_NAME)
    return ctypes.get_last_error() != 183  # ERROR_ALREADY_EXISTS


# ---------------------------------------------------------------- выключение компьютера

_session_end = threading.Event()


def quiet_errors():
    """Системные окна «Ошибка при запуске приложения (0xc0000142)» не нужны ни нам, ни ffmpeg с движком:
    режим наследуют запущенные программы, а об ошибке программа узнаёт по коду выхода."""
    if WIN:
        kernel32.SetErrorMode(kernel32.GetErrorMode() | 0x0001 | 0x0002)   # FAILCRITICALERRORS, NOGPFAULTERRORBOX


def session_ending():
    """Windows выключается, перезагружается или пользователь выходит из системы."""
    return _session_end.is_set() or (WIN and bool(user32.GetSystemMetrics(0x2000)))   # SM_SHUTTINGDOWN


def mark_session_ending():
    _session_end.set()


class SessionWatch(threading.Thread):
    """Невидимое окно, которое узнаёт о выключении компьютера раньше, чем Windows закроет ffmpeg и движок.

    on_ask() — Windows спрашивает, можно ли выключаться (здесь сохраняется идущая запись),
    on_end() — выключение началось, on_cancel() — его отменили.
    """

    def __init__(self, on_ask, on_end, on_cancel):
        super().__init__(daemon=True, name="session-watch")
        self.on_ask, self.on_end, self.on_cancel = on_ask, on_end, on_cancel
        self.hwnd = None
        self.ready = threading.Event()

    def _call(self, func):
        try:
            func()
        except Exception:
            pass   # выключению компьютера ничего не должно мешать

    def _message(self, hwnd, msg, wparam, lparam):
        if msg == 0x0011:     # WM_QUERYENDSESSION
            _session_end.set()
            user32.ShutdownBlockReasonCreate(hwnd, "Сохраняю запись")   # видно, только если это затянулось
            self._call(self.on_ask)
            user32.ShutdownBlockReasonDestroy(hwnd)
            return 1
        if msg == 0x0016:     # WM_ENDSESSION
            if wparam:
                self._call(self.on_end)
            else:
                _session_end.clear()
                self._call(self.on_cancel)
            return 0
        return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    def run(self):
        if not WIN:
            return
        proc_type = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)

        class WNDCLASS(ctypes.Structure):
            _fields_ = [("style", wintypes.UINT), ("lpfnWndProc", proc_type), ("cbClsExtra", ctypes.c_int),
                        ("cbWndExtra", ctypes.c_int), ("hInstance", wintypes.HINSTANCE), ("hIcon", wintypes.HANDLE),
                        ("hCursor", wintypes.HANDLE), ("hbrBackground", wintypes.HANDLE),
                        ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR)]

        user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        user32.DefWindowProcW.restype = ctypes.c_ssize_t
        user32.ShutdownBlockReasonCreate.argtypes = [wintypes.HWND, wintypes.LPCWSTR]
        user32.ShutdownBlockReasonDestroy.argtypes = [wintypes.HWND]
        user32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD] + \
            [ctypes.c_int] * 4 + [wintypes.HWND, wintypes.HANDLE, wintypes.HINSTANCE, ctypes.c_void_p]
        user32.CreateWindowExW.restype = wintypes.HWND
        self._proc = proc_type(self._message)   # ссылка нужна, пока живо окно
        cls = WNDCLASS()
        cls.lpfnWndProc = self._proc
        cls.lpszClassName = APP_NAME + "SessionWatch"
        user32.RegisterClassW(ctypes.byref(cls))
        # Обычное (не message-only) окно: иначе сообщения о выключении не приходят.
        self.hwnd = user32.CreateWindowExW(0x80, cls.lpszClassName, "", 0x80000000, 0, 0, 0, 0, None, None, None, None)
        # Программу Windows спрашивает раньше обычных (0x280), в том числе раньше ffmpeg и движка.
        kernel32.SetProcessShutdownParameters(0x3FF, 0)
        self.ready.set()
        msg = wintypes.MSG()
        while self.hwnd and user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.DispatchMessageW(ctypes.byref(msg))


def message_box(text, title=APP_NAME):
    if WIN:
        user32.MessageBoxW(None, text, title, 0x40)
    else:
        print(title + ": " + text)


def monitors():
    """Список мониторов: [{x, y, w, h, primary}]."""
    if not WIN:
        return [{"x": 0, "y": 0, "w": 1920, "h": 1080, "primary": True}]

    class MONITORINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                    ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]

    result = []
    proc_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HANDLE, wintypes.HDC,
                                   ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)

    def callback(handle, hdc, rect, lparam):
        info = MONITORINFO()
        info.cbSize = ctypes.sizeof(MONITORINFO)
        if user32.GetMonitorInfoW(wintypes.HANDLE(handle), ctypes.byref(info)):
            r = info.rcMonitor
            result.append({"x": r.left, "y": r.top, "w": r.right - r.left,
                           "h": r.bottom - r.top, "primary": bool(info.dwFlags & 1)})
        return True

    try:
        user32.EnumDisplayMonitors(None, None, proc_type(callback), 0)
    except Exception:
        pass
    return result


def list_windows():
    """Обычные окна программ сверху вниз (как они лежат на экране):
    [{hwnd, title, exe, path, area, rect, minimized, framed, overlay}] — для выбора окна записи и подписи на превью."""
    if not WIN:
        return []
    result = []
    own = os.getpid()
    proc_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    kernel32.OpenProcess.restype = wintypes.HANDLE
    user32.GetWindow.restype = wintypes.HWND

    def callback(hwnd, lparam):
        try:
            if not user32.IsWindowVisible(hwnd) or user32.GetWindow(hwnd, 4):   # 4 = GW_OWNER: диалоги пропускаем
                return True
            ex_style = user32.GetWindowLongW(hwnd, -20)
            if ex_style & 0x00000080:                                           # WS_EX_TOOLWINDOW
                return True
            length = user32.GetWindowTextLengthW(hwnd)
            if length <= 0:
                return True
            cloaked = wintypes.DWORD()
            try:   # скрытые окна магазинных приложений
                ctypes.WinDLL("dwmapi").DwmGetWindowAttribute(hwnd, 14, ctypes.byref(cloaked), 4)
            except Exception:
                pass
            if cloaked.value:
                return True
            title = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, title, length + 1)
            pid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if pid.value == own:
                return True
            exe = path = ""
            handle = kernel32.OpenProcess(0x1000, False, pid.value)
            if handle:
                size = wintypes.DWORD(1024)
                buf = ctypes.create_unicode_buffer(size.value)
                if kernel32.QueryFullProcessImageNameW(wintypes.HANDLE(handle), 0, buf, ctypes.byref(size)):
                    path = buf.value
                    exe = os.path.basename(path).lower()
                kernel32.CloseHandle(wintypes.HANDLE(handle))
            rect = wintypes.RECT()
            user32.GetWindowRect(hwnd, ctypes.byref(rect))
            area = max(0, rect.right - rect.left) * max(0, rect.bottom - rect.top)
            if exe and area > 0:
                result.append({"hwnd": int(hwnd), "title": title.value, "exe": exe, "path": path, "area": area,
                               "rect": (rect.left, rect.top, rect.right, rect.bottom),
                               "minimized": bool(user32.IsIconic(hwnd)),
                               # обычное окно с заголовком; видео во весь экран браузер показывает без него
                               "framed": (user32.GetWindowLongW(hwnd, -16) & 0x00C00000) == 0x00C00000,
                               # прозрачное для мыши окно поверх всего (оверлей видеокарты и т.п.) — не загораживает
                               "overlay": bool(ex_style & 0x00000020 or ex_style & 0x08000000)})
        except Exception:
            pass
        return True

    try:
        user32.EnumWindows(proc_type(callback), 0)
    except Exception:
        pass
    return result


def find_window(exe):
    """Главное окно программы (самое большое, не свёрнутое) или None."""
    exe = (exe or "").lower()
    if not exe:
        return None
    found = [w for w in list_windows() if w["exe"] == exe and not w["minimized"]]
    return max(found, key=lambda w: w["area"])["hwnd"] if found else None


def exe_path(exe):
    """Полный путь к программе, у которой сейчас открыто окно (по имени exe), или ""."""
    exe = (exe or "").lower()
    for w in list_windows() if exe else []:
        if w["exe"] == exe and w.get("path"):
            return w["path"]
    return ""


def media_window(monitor, apps, exe=None):
    """Окно браузера или плеера, которое видно на мониторе записи: (exe, заголовок, во весь монитор) или None.
    monitor — {x, y, w, h}; apps — имена exe браузеров и плееров. exe — пишется окно этой программы:
    берём его, что бы ни лежало сверху."""
    wins = [w for w in list_windows() if not w["minimized"]]
    if exe:
        own = [w for w in wins if w["exe"] == exe.lower()]
        if not own or exe.lower() not in apps:
            return None
        w = max(own, key=lambda w: w["area"])
        return w["exe"], w["title"], False
    if not monitor:
        return None
    mx, my, mw, mh = monitor["x"], monitor["y"], monitor["w"], monitor["h"]
    screen = max(1, mw * mh)
    for w in wins:   # сверху вниз
        if w["overlay"]:
            continue
        left, top, right, bottom = w["rect"]
        shared = max(0, min(right, mx + mw) - max(left, mx)) * max(0, min(bottom, my + mh) - max(top, my))
        if shared < 0.15 * screen:   # маленькое окно или на другом мониторе — видео не закрывает
            continue
        if w["exe"] in apps:
            full = left <= mx and top <= my and right >= mx + mw and bottom >= my + mh and not w["framed"]
            return w["exe"], w["title"], full
        if shared >= 0.6 * screen:   # сверху большое окно другой программы — видео не видно
            return None
    return None


# ---- автоопределение игры

# Папки, куда игры ставят магазины и лаунчеры (и просто «Games» / «Игры»).
GAME_DIRS = ("\\steamapps\\common\\", "\\epic games\\", "\\gog galaxy\\games\\", "\\gog games\\",
             "\\riot games\\", "\\ubisoft game launcher\\games\\", "\\origin games\\", "\\ea games\\",
             "\\xboxgames\\", "\\rockstar games\\", "\\games\\", "\\игры\\")
# Что игрой не считается никогда: лаунчеры, браузеры, плееры, мессенджеры, системные окна.
NOT_GAMES = {
    "explorer.exe", "applicationframehost.exe", "searchhost.exe", "shellexperiencehost.exe", "startmenuexperiencehost.exe",
    "lockapp.exe", "taskmgr.exe", "dwm.exe", "textinputhost.exe",
    "firefox.exe", "chrome.exe", "msedge.exe", "opera.exe", "opera_gx.exe", "brave.exe", "browser.exe", "vivaldi.exe",
    "msedgewebview2.exe",
    "vlc.exe", "mpc-hc.exe", "mpc-hc64.exe", "mpc-be.exe", "mpc-be64.exe", "mpv.exe", "potplayer.exe", "potplayer64.exe",
    "potplayermini64.exe", "wmplayer.exe", "kmplayer.exe",
    "discord.exe", "telegram.exe", "zoom.exe", "teams.exe", "skype.exe",
    "steam.exe", "steamwebhelper.exe", "epicgameslauncher.exe", "galaxyclient.exe", "battle.net.exe", "launcher.exe",
    "riotclientux.exe", "riotclientservices.exe", "eadesktop.exe", "ubisoftconnect.exe", "upc.exe",
    "wallpaper32.exe", "wallpaper64.exe", "ui32.exe",
    "obs64.exe", "obs32.exe", "medal.exe", "sharex.exe", "midnightclips.exe",
    "powerpnt.exe", "winword.exe", "excel.exe", "code.exe", "devenv.exe", "notepad.exe",
    "python.exe", "pythonw.exe",
}
_known_games = {"at": 0.0, "paths": set()}


def known_games():
    """Программы, которые сама Windows считает играми (список игровой панели). Полные пути, в нижнем регистре."""
    if not WIN:
        return set()
    if time.time() - _known_games["at"] < 120:
        return _known_games["paths"]
    paths = set()
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"System\GameConfigStore\Children") as root:
            for i in range(winreg.QueryInfoKey(root)[0]):
                try:
                    with winreg.OpenKey(root, winreg.EnumKey(root, i)) as child:
                        paths.add(str(winreg.QueryValueEx(child, "MatchedExeFullPath")[0]).lower())
                except OSError:
                    pass
    except OSError:
        pass
    _known_games["at"], _known_games["paths"] = time.time(), paths
    return paths


def looks_like_engine_game(exe, path):
    """Игра на Unreal Engine или Unity — по устройству папки, где бы она ни стояла (например, C:\\Strinova).
    Такие игры часто стоят вне папок Steam и «Games», и в оконном режиме иначе не распознаются."""
    if exe.endswith("-shipping.exe") or "\\binaries\\win64\\" in path:   # Unreal Engine
        return exe not in ("unrealeditor.exe", "ue4editor.exe", "crashreportclient.exe")
    folder = os.path.dirname(path)
    stem = os.path.splitext(exe)[0]
    try:   # Unity: рядом UnityPlayer.dll или папка «<имя>_Data»
        return os.path.isfile(os.path.join(folder, "unityplayer.dll")) or os.path.isdir(os.path.join(folder, stem + "_data"))
    except (OSError, ValueError):
        return False


def is_game(exe, path, fullscreen, include=(), exclude=()):
    """Похоже ли окно на игру. exe — имя файла, path — полный путь (оба в нижнем регистре),
    fullscreen — окно без рамки во весь монитор."""
    if not exe or exe in exclude:
        return False
    if exe in include:
        return True
    if exe in NOT_GAMES or "\\launcher\\" in path or "\\windows\\system32\\" in path:
        return False
    if any(mark in path for mark in GAME_DIRS) or path in known_games():
        return True
    if looks_like_engine_game(exe, path):
        return True
    return bool(fullscreen)


def detect_game(include=(), exclude=()):
    """Игра в активном окне: (имя exe, окно) или None."""
    if not WIN:
        return None
    try:
        user32.GetForegroundWindow.restype = wintypes.HWND
        user32.MonitorFromWindow.restype = wintypes.HANDLE
        kernel32.OpenProcess.restype = wintypes.HANDLE
        hwnd = user32.GetForegroundWindow()
        if not hwnd or not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd):
            return None
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value == os.getpid():
            return None
        path = ""
        handle = kernel32.OpenProcess(0x1000, False, pid.value)
        if handle:
            size = wintypes.DWORD(1024)
            buf = ctypes.create_unicode_buffer(size.value)
            if kernel32.QueryFullProcessImageNameW(wintypes.HANDLE(handle), 0, buf, ctypes.byref(size)):
                path = buf.value.lower()
            kernel32.CloseHandle(wintypes.HANDLE(handle))
        if not path:
            return None

        class MONITORINFO(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                        ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]

        rect, info = wintypes.RECT(), MONITORINFO()
        info.cbSize = ctypes.sizeof(MONITORINFO)
        user32.GetWindowRect(hwnd, ctypes.byref(rect))
        fullscreen = False
        monitor = user32.MonitorFromWindow(hwnd, 2)
        if monitor and user32.GetMonitorInfoW(wintypes.HANDLE(monitor), ctypes.byref(info)):
            m = info.rcMonitor
            covers = rect.left <= m.left and rect.top <= m.top and rect.right >= m.right and rect.bottom >= m.bottom
            caption = (user32.GetWindowLongW(hwnd, -16) & 0x00C00000) == 0x00C00000   # обычное окно с заголовком
            fullscreen = covers and not caption
        exe = os.path.basename(path)
        if is_game(exe, path, fullscreen, include, exclude):
            return exe, int(hwnd)
    except Exception:
        pass
    return None


def foreground_app():
    """Имя программы в активном окне (для названия клипа), например «P3R»."""
    if not WIN:
        return ""
    try:
        user32.GetForegroundWindow.restype = wintypes.HWND
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return ""
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value == os.getpid():
            return ""
        kernel32.OpenProcess.restype = wintypes.HANDLE
        handle = kernel32.OpenProcess(0x1000, False, pid.value)  # QUERY_LIMITED_INFORMATION
        if not handle:
            return ""
        try:
            size = wintypes.DWORD(1024)
            buf = ctypes.create_unicode_buffer(size.value)
            if not kernel32.QueryFullProcessImageNameW(wintypes.HANDLE(handle), 0, buf, ctypes.byref(size)):
                return ""
            name = os.path.splitext(os.path.basename(buf.value))[0]
        finally:
            kernel32.CloseHandle(wintypes.HANDLE(handle))
        if name.lower() in ("explorer", "searchhost", "shellexperiencehost", "startmenuexperiencehost",
                            "applicationframehost", "lockapp", "dwm"):
            return "Рабочий стол"
        return name
    except Exception:
        return ""


def recycle(path):
    """Удалить файл в корзину (если не вышло — насовсем)."""
    if WIN:
        try:
            class SHFILEOPSTRUCTW(ctypes.Structure):
                _fields_ = [("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT),
                            ("pFrom", wintypes.LPCWSTR), ("pTo", wintypes.LPCWSTR),
                            ("fFlags", wintypes.WORD), ("fAnyOperationsAborted", wintypes.BOOL),
                            ("hNameMappings", wintypes.LPVOID), ("lpszProgressTitle", wintypes.LPCWSTR)]

            buf = ctypes.create_unicode_buffer(os.path.abspath(path) + "\0\0")
            op = SHFILEOPSTRUCTW()
            op.wFunc = 3  # FO_DELETE
            op.pFrom = ctypes.cast(buf, wintypes.LPCWSTR)
            op.fFlags = 0x0040 | 0x0010 | 0x0004 | 0x0400  # ALLOWUNDO | NOCONFIRMATION | SILENT | NOERRORUI
            if shell32.SHFileOperationW(ctypes.byref(op)) == 0 and not os.path.exists(path):
                return True
        except Exception:
            pass
    try:
        os.remove(path)
        return True
    except OSError:
        return False


# ------------------------------------------------------ окно без рамки Windows
# Своя полоса заголовка рисуется в интерфейсе; перетаскивание и растягивание отдаются самой Windows
# (WM_NCLBUTTONDOWN) — двигается плавно, как обычное окно. Развёрнутое окно занимает рабочую область
# монитора, а не весь экран: окно без рамки иначе закрывало бы панель задач.

_HIT = {"move": 2, "l": 10, "r": 11, "t": 12, "tl": 13, "tr": 14, "b": 15, "bl": 16, "br": 17}
_normal_rect = {}   # hwnd -> (x, y, w, h) до разворачивания


def app_window(title):
    """Главное окно программы (WinForms) по заголовку — только среди окон этого процесса."""
    if not WIN:
        return None
    found = []
    pid = os.getpid()
    proc_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def callback(hwnd, _):
        owner = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value != pid:
            return True
        cls = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(hwnd, cls, 256)
        text = ctypes.create_unicode_buffer(256)
        user32.GetWindowTextW(hwnd, text, 256)
        if cls.value.startswith("WindowsForms") and text.value == title:
            found.append(hwnd)
            return False
        return True

    try:
        user32.EnumWindows(proc_type(callback), 0)
    except Exception:
        pass
    return found[0] if found else None


def float_window(hwnd, x, y, w, h, hide_from_capture=True):
    """Окно поверх всех (и поверх игры) в заданном месте экрана, в пикселях монитора, и с фокусом клавиатуры.
    hide_from_capture — само окно не попадёт в запись и клипы."""
    if not WIN or not hwnd:
        return False
    try:
        if user32.IsIconic(hwnd):
            user32.ShowWindow(hwnd, 9)   # SW_RESTORE
        want = (int(x), int(y), int(w), int(h))
        for _ in range(15):   # окно, которое только что показали, ещё может само сдвинуться — ставим, пока не встанет
            # HWND_TOPMOST (-1) — указатель: целым числом в 64-битной Windows он передаётся неверно и вызов не срабатывает
            user32.SetWindowPos(wintypes.HWND(hwnd), wintypes.HWND(-1), want[0], want[1], want[2], want[3], 0x0040)
            time.sleep(0.08)
            if _rect(hwnd) == want:
                break
        if hide_from_capture:
            user32.SetWindowDisplayAffinity(hwnd, 0x11)   # WDA_EXCLUDEFROMCAPTURE (Windows 10 2004+)
        # фокус: окно игры его держит — на миг подключаемся к её потоку ввода, иначе Windows не отдаст
        fg = user32.GetForegroundWindow()
        mine = ctypes.windll.kernel32.GetCurrentThreadId()
        theirs = user32.GetWindowThreadProcessId(fg, None) if fg else 0
        attached = bool(theirs and theirs != mine and user32.AttachThreadInput(mine, theirs, True))
        try:
            user32.BringWindowToTop(hwnd)
            user32.SetForegroundWindow(hwnd)
        finally:
            if attached:
                user32.AttachThreadInput(mine, theirs, False)
        return True
    except Exception:
        return False


def prepare_frameless(hwnd):
    """Окну без рамки — кнопка на панели задач сворачивает и разворачивает его, как обычное (WS_MINIMIZEBOX | WS_SYSMENU),
    и острые углы в Windows 11 (жёлто-чёрный стиль — без скруглений)."""
    if not WIN or not hwnd:
        return
    try:
        style = user32.GetWindowLongW(hwnd, -16)
        user32.SetWindowLongW(hwnd, -16, style | 0x00020000 | 0x00080000)
        corner = ctypes.c_int(1)   # DWMWCP_DONOTROUND
        ctypes.windll.dwmapi.DwmSetWindowAttribute(wintypes.HWND(hwnd), 33, ctypes.byref(corner), ctypes.sizeof(corner))
    except Exception:
        pass


def _rect(hwnd):
    r = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    return r.left, r.top, r.right - r.left, r.bottom - r.top


def _work_area(hwnd):
    class MONITORINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                    ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]
    user32.MonitorFromWindow.restype = wintypes.HANDLE
    mon = user32.MonitorFromWindow(hwnd, 2)   # MONITOR_DEFAULTTONEAREST
    info = MONITORINFO()
    info.cbSize = ctypes.sizeof(MONITORINFO)
    user32.GetMonitorInfoW(wintypes.HANDLE(mon), ctypes.byref(info))
    w = info.rcWork
    return w.left, w.top, w.right - w.left, w.bottom - w.top


def is_maximized(hwnd):
    if not WIN or not hwnd or hwnd not in _normal_rect:
        return False
    return _rect(hwnd) == _work_area(hwnd)


def toggle_maximize(hwnd):
    """Развернуть на рабочую область монитора или вернуть прежний размер. Возвращает новое состояние."""
    if not WIN or not hwnd:
        return False
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 9)   # SW_RESTORE
    if is_maximized(hwnd):
        x, y, w, h = _normal_rect.pop(hwnd)
        user32.SetWindowPos(hwnd, None, x, y, w, h, 0x0004 | 0x0010)   # NOZORDER | NOACTIVATE
        return False
    _normal_rect[hwnd] = _rect(hwnd)
    x, y, w, h = _work_area(hwnd)
    user32.SetWindowPos(hwnd, None, x, y, w, h, 0x0004 | 0x0010)
    return True


def begin_drag(hwnd, edge="move", min_size=(400, 300), ready=None):
    """Перетаскивание (edge="move") или растягивание за край (l, r, t, b, tl, tr, bl, br): пока зажата левая
    кнопка мыши, окно идёт за курсором. Вызывается из потока js_api и возвращается, когда кнопку отпустили.
    (Системный способ — WM_NCLBUTTONDOWN — из чужого потока для окна с WebView2 не срабатывает.)"""
    if not WIN or not hwnd or edge not in _HIT:
        return False
    down = lambda: bool(user32.GetAsyncKeyState(0x01) & 0x8000)
    if not down():   # кнопку уже отпустили — не начинать «липкое» перетаскивание
        return False
    pt = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(pt))
    if is_maximized(hwnd):
        if edge != "move":
            return False
        # тащат развёрнутое окно — вернуть прежний размер под курсором, как делает Windows
        wx, wy, ww, _wh = _rect(hwnd)
        _nx, _ny, nw, nh = _normal_rect.pop(hwnd)
        share = (pt.x - wx) / max(1, ww)
        user32.SetWindowPos(hwnd, None, int(pt.x - nw * share), wy, nw, nh, 0x0004)
    try:
        dpi = user32.GetDpiForWindow(hwnd) or 96
    except Exception:
        dpi = 96
    min_w, min_h = int(min_size[0] * dpi / 96), int(min_size[1] * dpi / 96)
    x0, y0, w0, h0 = _rect(hwnd)
    user32.GetCursorPos(ctypes.byref(pt))
    sx, sy = pt.x, pt.y
    if ready:
        ready()   # точка отсчёта взята (для проверок: двигать мышь можно с этого момента)
    last = None
    while down():
        user32.GetCursorPos(ctypes.byref(pt))
        dx, dy = pt.x - sx, pt.y - sy
        x, y, w, h = x0, y0, w0, h0
        if edge == "move":
            x, y = x0 + dx, y0 + dy
        else:
            if "l" in edge:
                w = max(min_w, w0 - dx)
                x = x0 + w0 - w
            if "r" in edge:
                w = max(min_w, w0 + dx)
            if "t" in edge:
                h = max(min_h, h0 - dy)
                y = y0 + h0 - h
            if "b" in edge:
                h = max(min_h, h0 + dy)
        if (x, y, w, h) != last:
            last = (x, y, w, h)
            flags = 0x0004 | 0x0010 | (0x0001 if edge == "move" else 0)   # NOZORDER | NOACTIVATE (| NOSIZE)
            user32.SetWindowPos(hwnd, None, x, y, w, h, flags)
        time.sleep(0.006)
    if edge == "move":
        # отпустили у верхнего края экрана — развернуть, как обычное окно Windows
        user32.GetCursorPos(ctypes.byref(pt))
        _wx, wy, _ww, _wh = _work_area(hwnd)
        if pt.y <= wy + 1 and (dx or dy):
            _normal_rect[hwnd] = (x0 + dx, max(wy, y0 + dy), w0, h0)
            x, y, w, h = _work_area(hwnd)
            user32.SetWindowPos(hwnd, None, x, y, w, h, 0x0004 | 0x0010)
    return True


def minimize(hwnd):
    if WIN and hwnd:
        user32.ShowWindow(hwnd, 6)   # SW_MINIMIZE


def drives():
    """Диски, на которые можно сохранять клипы: [{root, label, free, total, removable, network}].
    Пустые картридеры и дисководы пропускаются."""
    if not WIN:
        return []
    import shutil
    import string
    out = []
    mask = kernel32.GetLogicalDrives()
    for i, letter in enumerate(string.ascii_uppercase):
        if not mask & (1 << i):
            continue
        root = letter + ":\\"
        kind = kernel32.GetDriveTypeW(ctypes.c_wchar_p(root))   # 2 — съёмный, 3 — обычный, 4 — сетевой, 6 — RAM-диск
        if kind not in (2, 3, 4, 6):
            continue
        try:
            usage = shutil.disk_usage(root)
        except OSError:
            continue
        name = ctypes.create_unicode_buffer(261)
        try:
            kernel32.GetVolumeInformationW(ctypes.c_wchar_p(root), name, 261, None, None, None, None, 0)
        except Exception:
            pass
        out.append({"root": root, "label": name.value, "free": usage.free, "total": usage.total,
                    "removable": kind == 2, "network": kind == 4})
    return out


def open_path(path):
    if WIN:
        os.startfile(path)  # noqa: S606
    else:
        subprocess.Popen(["xdg-open", path])


def reveal(path):
    if WIN:
        subprocess.Popen('explorer /select,"%s"' % os.path.normpath(path))
    else:
        open_path(os.path.dirname(path))


def copy_file_to_clipboard(path):
    """Положить файл в буфер обмена — чтобы вставить клип в Discord через Ctrl+V."""
    if not WIN:
        return False
    quoted = path.replace("'", "''")
    try:
        return subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command",
             "Set-Clipboard -LiteralPath '%s'" % quoted],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            timeout=20, creationflags=NO_WINDOW).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def copy_text_to_clipboard(text):
    """Положить текст в буфер обмена (ссылку на клип)."""
    if not WIN or not text:
        return False
    CF_UNICODETEXT, GMEM_MOVEABLE = 13, 0x0002
    kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
    kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalFree.argtypes = [wintypes.HGLOBAL]
    user32.SetClipboardData.restype = wintypes.HANDLE
    user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
    user32.OpenClipboard.argtypes = [wintypes.HWND]
    data = (text + "\0").encode("utf-16-le")
    for _attempt in range(10):   # буфер обмена может быть ненадолго занят другой программой
        if user32.OpenClipboard(None):
            break
        time.sleep(0.05)
    else:
        return False
    try:
        user32.EmptyClipboard()
        handle = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(data))
        if not handle:
            return False
        pointer = kernel32.GlobalLock(handle)
        if not pointer:
            kernel32.GlobalFree(handle)
            return False
        ctypes.memmove(pointer, data, len(data))
        kernel32.GlobalUnlock(handle)
        if not user32.SetClipboardData(CF_UNICODETEXT, handle):
            kernel32.GlobalFree(handle)   # не взял — память наша
            return False
        return True
    finally:
        user32.CloseClipboard()


def play_sound(path):
    if not WIN or not os.path.isfile(path):
        return
    try:
        import winsound
        winsound.PlaySound(path, winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
    except Exception:
        pass


def set_autostart(enabled):
    """Запуск вместе с Windows (свёрнутым в трей)."""
    if not WIN:
        return False
    import winreg
    if getattr(sys, "frozen", False):
        command = '"%s" --minimized' % sys.executable
    else:
        exe = sys.executable.replace("python.exe", "pythonw.exe")
        script = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "main.py")
        command = '"%s" "%s" --minimized' % (exe, script)
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                             r"Software\Microsoft\Windows\CurrentVersion\Run", 0, winreg.KEY_SET_VALUE)
        with key:
            if enabled:
                winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, command)
            else:
                try:
                    winreg.DeleteValue(key, APP_NAME)
                except FileNotFoundError:
                    pass
        return True
    except OSError:
        return False
