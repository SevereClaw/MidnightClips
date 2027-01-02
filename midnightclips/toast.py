"""Окна поверх экрана: уведомление, точка «идёт запись» и «метроном» захвата.

Всё живёт в одном потоке tkinter и не забирает фокус у игры.

Метроном — окно в один пиксель в углу записываемого монитора, которое чуть меняет
цвет много раз в секунду. Оно нужно точному режиму захвата: тот выдаёт кадр только
когда экран обновился, и без метронома на неподвижной картинке запись бы замирала.
"""
import ctypes
import os
import queue
import sys
import threading
import time
from types import SimpleNamespace

from .hotkeys import KeyGrab, MouseGrab

YELLOW, BLACK, WHITE, RED = "#FFE100", "#0A0A0A", "#FFFFFF", "#E4002B"
KEY = "#010203"   # этот цвет становится прозрачным у окна-точки
WIN = sys.platform == "win32"


def _apply_style(hwnd):
    """Применить новые стили окна сразу. Windows держит часть данных окна в кэше: без этого вызова
    смена стилей у уже показанного полупрозрачного окна могла «заморозить» его на экране
    (меню Alt+Z застывало в начале анимации — чаще всего при первом открытии после запуска)."""
    try:
        # NOSIZE | NOMOVE | NOZORDER | NOACTIVATE | FRAMECHANGED
        ctypes.windll.user32.SetWindowPos(ctypes.c_void_p(hwnd), None, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0004 | 0x0010 | 0x0020)
    except Exception:
        pass


def _style(win, click_through=False, hide_from_capture=False):
    """Не активировать окно, не показывать в Alt+Tab; по желанию — пропускать клики и не попадать в запись."""
    if not WIN:
        return
    try:
        user32 = ctypes.windll.user32
        win.update_idletasks()
        hwnd = user32.GetParent(win.winfo_id()) or win.winfo_id()
        style = user32.GetWindowLongW(hwnd, -20)
        style |= 0x08000000 | 0x00000080            # NOACTIVATE | TOOLWINDOW
        if click_through:
            style |= 0x00080000 | 0x00000020        # LAYERED | TRANSPARENT
        user32.SetWindowLongW(hwnd, -20, style)
        _apply_style(hwnd)
        if hide_from_capture:
            user32.SetWindowDisplayAffinity(hwnd, 0x11)   # WDA_EXCLUDEFROMCAPTURE (Windows 10 2004+)
    except Exception:
        pass


def _hwnd(win):
    win.update_idletasks()
    user32 = ctypes.windll.user32
    return user32.GetParent(win.winfo_id()) or win.winfo_id()


def _show_quiet(win):
    """Показать окно поверх всех, НЕ делая его активным. Tk при показе окна (и при «-topmost»)
    делает его активным — полноэкранная игра от этого сворачивается и вылезает панель задач."""
    if not WIN:
        win.deiconify()
        win.lift()
        return
    user32 = ctypes.windll.user32
    hwnd = ctypes.c_void_p(_hwnd(win))
    user32.ShowWindow(hwnd, 4)   # SW_SHOWNOACTIVATE
    # HWND_TOPMOST; NOSIZE | NOMOVE | NOACTIVATE
    user32.SetWindowPos(hwnd, ctypes.c_void_p(-1), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)


def _hide_quiet(win):
    if not WIN:
        win.withdraw()
        return
    ctypes.windll.user32.ShowWindow(ctypes.c_void_p(_hwnd(win)), 0)   # SW_HIDE


class Toast(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True, name="toast")
        self._queue = queue.Queue()
        self.errors = []      # для проверки: что пошло не так
        self.polls = 0        # для проверки: поток окон жив и разбирает очередь
        self.ticks = 0        # сколько раз «тикнул» метроном
        self.tickle_on = False
        self.ready = threading.Event()
        self.menu_open = False   # открыто ли меню поверх игры
        self.menu_frames = [0, 0]   # для проверки: кадров за появление и за исчезновение меню
        self.menu_alive = False  # окно меню ещё на экране (в том числе пока закрывается)
        self.menu_grab = False   # клавиши меню берутся перехватом, а фокус остаётся у игры
        self.menu_keys = None    # для проверки: перехват клавиш последнего меню
        self.menu_stole_focus = False   # для проверки: меню стало активным окном (так быть не должно)
        self.menu_mouse = False  # мышь у меню (игра её не получает), курсор меню рисуется сам
        self.menu_cursor = None  # для проверки: где курсор меню (x, y) от угла меню
        self.menu_boxes = []     # для проверки: плитки меню (x1, y1, x2, y2, id)
        self.mouse_log = []      # для проверки: последние события мыши в меню
        self.menu_serial = 0     # номер открытия меню (для сторожа)
        self.menu_revived = 0    # сколько раз сторож открывал застывшее меню заново
        self.menu_settled = False   # анимация появления дошла до конца
        self.on_log = None       # куда писать в журнал программы

    # ------------------------------------------------- вызывается из любых потоков

    def show(self, title, text=""):
        self._queue.put(("toast", title, text))

    def set_indicator(self, on, rect=None, corner="tl"):
        """Точка в углу монитора rect={x,y,w,h}, пока идёт запись."""
        self._queue.put(("dot", bool(on), rect, corner))

    def set_tickle(self, on, rect=None, interval_ms=16):
        self._queue.put(("tickle", bool(on), rect, max(5, int(interval_ms))))

    def toggle_menu(self, rect, get_model, on_action):
        """Меню поверх игры (как Alt+Z в ShadowPlay): открыть или закрыть.
        get_model() -> {"status", "recording", "chips": [{"text", "accent"}], "last", "hint",
        "tiles": [{"id", "title", "sub", "active", "alert", "key", "icon", "switch"}]};
        on_action(id) -> True, если после действия меню нужно закрыть."""
        self._queue.put(("menu", rect, get_model, on_action))

    def _menu_watch(self, serial):
        """Через полторы секунды после открытия: анимация должна была пройти (кадров — десятки)."""
        if serial != self.menu_serial or not self.menu_open or self.menu_settled or self.menu_revived >= 2:
            return
        self.menu_revived += 1
        note = "меню Alt+Z застыло (кадров анимации: %d) — открываю заново" % self.menu_frames[0]
        self.errors.append(note)
        if self.on_log:
            try:
                self.on_log(note)
            except Exception:
                pass
        self._queue.put(("menu_revive", serial))

    def close_menu(self):
        self._queue.put(("menu_close",))

    def menu_press(self, ident):
        """Нажать плитку меню (для проверок)."""
        self._queue.put(("menu_press", ident))

    # ------------------------------------------------------------------ поток окон

    def run(self):
        try:
            import tkinter as tk
            root = tk.Tk()
            root.withdraw()
        except Exception as exc:
            self.errors.append("tk: %s" % exc)
            return
        state = {"toast": None, "toast_gen": 0, "toast_timer": None, "dot": None, "dot_key": None,
                 "tick": None, "tick_key": None, "tick_ms": 16, "tick_on": False, "flip": False}

        def guard(fn):
            def wrapped(*args):
                try:
                    fn(*args)
                except Exception as exc:
                    self.errors.append("%s: %s" % (fn.__name__, exc))
            return wrapped

        def quiet_window(click_through=False, hide_from_capture=False, key_color=None):
            """Окно-подложка, которое создаётся один раз — при запуске программы, когда игра ещё не на экране.
            Дальше оно только показывается и прячется без активации (_show_quiet), поэтому не сворачивает игру."""
            win = tk.Toplevel(root)
            win.overrideredirect(True)
            if key_color:
                win.configure(bg=key_color)
                if WIN:
                    win.attributes("-transparentcolor", key_color)
            win.attributes("-alpha", 0.0)
            win.geometry("1x1+-32000+-32000")
            _style(win, click_through, hide_from_capture)   # до показа — стили для окна-обёртки
            win.update()
            _style(win, click_through, hide_from_capture)   # и после: обёртка Tk появляется при первом показе
            _hide_quiet(win)
            win.attributes("-alpha", 1.0)
            return win

        quiet = {}

        def close(name):
            if name in quiet:
                if state[name] is not None:
                    try:
                        _hide_quiet(state[name])
                    except Exception:
                        pass
                    state[name] = None
                return
            if state[name] is not None:
                try:
                    state[name].destroy()
                except Exception:
                    pass
                state[name] = None

        # Уведомление: спокойный графитовый фон, тонкая рамка и узкая косая полоска цвета события
        # (жёлтая — готово, красная — идёт запись, оранжевая — не получилось). Плавно появляется и гаснет.
        CARD, EDGE, TITLE, TEXT = "#1C1C1F", "#34343A", "#F2F2F2", "#A9A9B0"
        TOAST_ALPHA = 0.95

        def popup_kind(title):
            low = title.lower()
            if low.startswith(("не ", "нет ")) or "ошиб" in low:
                return "#FF8A3D"
            if low.startswith("запись идёт"):
                return "#FF4D5E"
            return YELLOW

        def popup_fade(win, start, target, steps, done=None, step=0, gen=None):
            """Плавно: прозрачность от start к target за steps кадров по ~16 мс. Окно одно на все уведомления:
            gen — номер уведомления, чтобы старое затухание не трогало новое."""
            gen = state["toast_gen"] if gen is None else gen
            if state["toast"] is not win or state["toast_gen"] != gen:
                return
            try:
                t = (step + 1) / float(steps)
                win.attributes("-alpha", start + (target - start) * (1 - (1 - t) ** 2))
            except Exception:
                return
            if step + 1 < steps:
                root.after(16, popup_fade, win, start, target, steps, done, step + 1, gen)
            elif done:
                done()

        @guard
        def popup(title, text):
            close("toast")
            state["toast_gen"] += 1
            gen = state["toast_gen"]
            if state["toast_timer"]:
                root.after_cancel(state["toast_timer"])
            win, canvas = quiet["toast"]
            win.attributes("-alpha", 0.0)   # сначала невидимое, потом плавно проявится
            w = 340
            canvas.delete("all")
            canvas.create_text(28, 13, text=title, anchor="nw", fill=TITLE, font=("Segoe UI Semibold", 12), width=w - 40)
            title_box = canvas.bbox("all") or (0, 0, 0, 36)
            body = canvas.create_text(28, title_box[3] + 3, text=text, anchor="nw", fill=TEXT, font=("Segoe UI", 10), width=w - 40)
            h = max(70, (canvas.bbox(body) or title_box)[3] + 14)   # высота — по тексту: длинный переносится, а не наезжает
            canvas.configure(height=h)
            # узкая косая полоска цвета события
            canvas.create_polygon(10, 12, 16, 12, 12, h - 12, 6, h - 12, fill=popup_kind(title), outline="")
            win.geometry("%dx%d+%d+%d" % (w + 2, h + 2, win.winfo_screenwidth() - w - 26, 24))
            state["toast"] = win
            _show_quiet(win)
            popup_fade(win, 0.0, TOAST_ALPHA, 10)

            def hide():
                if state["toast"] is win and state["toast_gen"] == gen:
                    popup_fade(win, TOAST_ALPHA, 0.0, 12, lambda: close("toast") if state["toast_gen"] == gen else None)
            state["toast_timer"] = root.after(3000, hide)

        @guard
        def dot(on, rect, corner):
            key = (on, tuple(sorted((rect or {}).items())), corner)
            if key == state["dot_key"]:
                return
            state["dot_key"] = key
            close("dot")
            if not on:
                return
            rect = rect or {"x": 0, "y": 0, "w": root.winfo_screenwidth(), "h": root.winfo_screenheight()}
            size, margin = 18, 16
            x = rect["x"] + (margin if "l" in corner else rect["w"] - size - margin)
            y = rect["y"] + (margin if "t" in corner else rect["h"] - size - margin)
            win = quiet["dot"]   # в самой записи точки нет: окно скрыто от захвата
            win.geometry("%dx%d+%d+%d" % (size, size, x, y))
            state["dot"] = win
            _show_quiet(win)

        @guard
        def tickle(on, rect, interval):
            key = (on, tuple(sorted((rect or {}).items())))
            state["tick_ms"] = interval
            if key == state["tick_key"]:
                return
            state["tick_key"] = key
            close("tick")
            state["tick_on"] = on
            self.tickle_on = on
            if not on:
                return
            rect = rect or {"x": 0, "y": 0}
            win = quiet["tick"]
            win.geometry("2x2+%d+%d" % (rect["x"], rect["y"]))
            win.configure(bg="#000000")
            state["tick"] = win
            _show_quiet(win)

        menu = {"win": None, "canvas": None, "model": None, "get": None, "act": None, "boxes": [], "hover": None,
                "timer": None, "anim": None, "size": (0, 0), "t0": 0.0, "intro": 1.0, "march": 0.0,
                "flash": (None, 0.0), "clock": "", "blink": None, "bands": [], "pose": {}, "tiles": 0,
                "closing": False, "from": 0.0, "last": 0.0, "timing": False,
                "grab": None, "key": None, "prev": None, "mgrab": None, "mseen": -1, "mtick": None}
        GREY, DIM, SOFT = "#2A2A2A", "#161616", "#BDBDBD"
        DAYS = ["понедельник", "вторник", "среда", "четверг", "пятница", "суббота", "воскресенье"]
        MONTHS = ["января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября",
                  "октября", "ноября", "декабря"]
        ALPHA = 0.92
        OPEN_TIME, CLOSE_TIME = 0.30, 0.17   # секунды: появление и исчезновение меню

        class Tagged:
            """Холст, который помечает всё нарисованное текущей группой — группы потом двигаются целиком, без перерисовки."""

            def __init__(self, canvas):
                self.canvas, self.group = canvas, None

            def __getattr__(self, name):
                target = getattr(self.canvas, name)
                if not name.startswith("create_"):
                    return target

                def create(*args, **kw):
                    tags = kw.pop("tags", ())
                    tags = (tags,) if isinstance(tags, str) else tuple(tags)
                    if self.group:
                        tags += (self.group,)
                    item = target(*args, tags=tags, **kw)
                    font = kw.get("font")
                    if name == "create_text" and isinstance(font, tuple) and "italic" in font[2:]:
                        # Наклонные буквы вылезают за рамку, которую Tk считает для текста. Когда такой
                        # текст двигается или меняется, хвосты букв за рамкой не перерисовываются и
                        # остаются на экране «следами» (сильнее всего — у крупных часов). Невидимый
                        # прямоугольник с запасом расширяет область перерисовки на эти хвосты.
                        box = self.canvas.bbox(item)
                        if box:
                            pad = abs(int(font[1])) // 2 + 6
                            self.canvas.create_rectangle(box[0] - pad, box[1] - pad // 2, box[2] + pad, box[3] + pad // 2,
                                                         fill="", outline="", tags=tuple(t for t in tags if t != "clock"))
                    return item
                return create

        def timer_precision(on):
            """Точный системный таймер на время, пока меню открыто: без него кадры идут раз в 15–30 мс и анимация дёргается."""
            if WIN and on != menu["timing"]:
                try:
                    winmm = ctypes.windll.winmm
                    (winmm.timeBeginPeriod if on else winmm.timeEndPeriod)(1)
                    menu["timing"] = on
                except Exception:
                    pass

        def mouse_release():
            """Отдать мышь обратно (игре): перехват снять, свой курсор убрать."""
            if menu["mtick"]:
                try:
                    root.after_cancel(menu["mtick"])
                except Exception:
                    pass
                menu["mtick"] = None
            if menu["mgrab"] is not None:
                menu["mgrab"].stop()
                menu["mgrab"] = None
                if menu["canvas"] is not None:
                    try:
                        menu["canvas"].delete("vcursor")
                    except Exception:
                        pass
            self.menu_mouse = False

        def cursor_draw():
            """Курсор меню: системный стоит на месте (мышь перехвачена), а этот ездит за мышью."""
            canvas, mg = menu["canvas"], menu["mgrab"]
            if canvas is None or mg is None:
                return
            w, h = menu["size"]
            k = max(0.8, min(2.0, h / 1080.0, w / 1400.0)) * 1.25
            x, y = mg.x, mg.y
            arrow = [(0, 0), (0, 17), (4.5, 13), (7.5, 20), (10.5, 18.8), (7.6, 12), (13, 12)]
            canvas.delete("vcursor")
            canvas.create_polygon(*[c for px, py in arrow for c in (x + px * k, y + py * k)],
                                  fill=YELLOW, outline=BLACK, width=max(2, int(1.6 * k)), joinstyle="miter", tags="vcursor")
            canvas.tag_raise("vcursor")
            self.menu_cursor = (x, y)

        def mouse_tick():
            """Часто: окно меню живо (перехват не отпустит мышь), курсор и подсветка плитки — за мышью."""
            menu["mtick"] = None
            mg = menu["mgrab"]
            if mg is None or menu["win"] is None:
                return
            mg.alive()
            if mg.moves != menu["mseen"]:
                menu["mseen"] = mg.moves
                if not menu["closing"]:
                    ident = menu_at(mg.x, mg.y)
                    if ident != menu["hover"]:
                        menu["hover"] = ident
                        menu_draw()   # рисует и курсор
                    else:
                        cursor_draw()
            menu["mtick"] = root.after(8, mouse_tick)

        def mouse_event(kind, x, y, delta):
            self.mouse_log = (self.mouse_log + [(kind, x, y, delta)])[-20:]   # для проверок
            if menu["win"] is None or menu["closing"]:
                return
            ident = menu_at(x, y)
            if kind == "click":
                menu_act(ident)
            elif kind == "context" and ident:
                menu_act("ctx:" + ident)
            elif kind == "wheel" and delta:
                menu_step(0, -1 if delta > 0 else 1)

        def menu_destroy():
            for name in ("timer", "anim"):
                if menu[name]:
                    try:
                        root.after_cancel(menu[name])
                    except Exception:
                        pass
                    menu[name] = None
            if menu["win"] is not None:
                try:
                    menu["win"].destroy()
                except Exception:
                    pass
            menu["win"] = menu["canvas"] = None
            menu["bands"] = []
            menu["closing"] = False
            menu["key"] = None
            mouse_release()
            if menu["grab"] is not None:
                menu["grab"].stop()
                menu["grab"] = None
            elif menu["prev"] and WIN:
                # меню брало фокус (перехват не встал) — вернуть его туда, где он был, а не на рабочий стол
                try:
                    ctypes.windll.user32.SetForegroundWindow(ctypes.c_void_p(menu["prev"]))
                except Exception:
                    pass
            menu["prev"] = None
            timer_precision(False)
            self.menu_open = self.menu_alive = self.menu_grab = False

        def menu_close():
            """Закрыть с анимацией: плитки уезжают, окно гаснет. Нажатия с этого момента уже не принимаются."""
            if menu["win"] is None or menu["closing"]:
                return
            if os.environ.get("MC_MENU_IN_CAPTURE"):
                menu_destroy()
                return
            menu["closing"] = True
            mouse_release()   # меню гаснет — мышь сразу снова у игры
            menu["from"] = menu["intro"]
            menu["t0"] = time.perf_counter()
            self.menu_open = False
            if menu["timer"]:
                try:
                    root.after_cancel(menu["timer"])
                except Exception:
                    pass
                menu["timer"] = None

        def ease(t):
            t = max(0.0, min(1.0, t))
            return 1 - (1 - t) ** 3

        def menu_icon(canvas, kind, cx, cy, r, ink, fill):
            """Значок плитки — из простых фигур, цветом текста плитки."""
            if kind == "clip":        # кадр плёнки со стрелкой «играть»
                canvas.create_rectangle(cx - r, cy - int(r * 0.72), cx + r, cy + int(r * 0.72), fill=ink, outline="")
                canvas.create_polygon(cx - int(r * 0.3), cy - int(r * 0.42), cx + int(r * 0.48), cy,
                                      cx - int(r * 0.3), cy + int(r * 0.42), fill=fill, outline="")
            elif kind == "short":     # часы: клип покороче
                width = max(2, r // 5)
                canvas.create_oval(cx - r, cy - r, cx + r, cy + r, outline=ink, width=width)
                canvas.create_line(cx, cy, cx, cy - int(r * 0.6), fill=ink, width=width)
                canvas.create_line(cx, cy, cx + int(r * 0.45), cy + int(r * 0.2), fill=ink, width=width)
            elif kind == "rec":       # кружок записи
                canvas.create_oval(cx - r, cy - r, cx + r, cy + r, outline=ink, width=max(2, r // 5))
                canvas.create_oval(cx - r // 2, cy - r // 2, cx + r // 2, cy + r // 2, fill=ink, outline="")
            elif kind == "stop":      # квадрат «стоп»
                canvas.create_oval(cx - r, cy - r, cx + r, cy + r, outline=ink, width=max(2, r // 5))
                canvas.create_rectangle(cx - r // 2, cy - r // 2, cx + r // 2, cy + r // 2, fill=ink, outline="", tags="pulse_b")
            elif kind == "copy":      # два листа
                d = int(r * 0.35)
                canvas.create_rectangle(cx - r + d, cy - r, cx + r, cy + r - d, outline=ink, width=max(2, r // 5))
                canvas.create_rectangle(cx - r, cy - r + d, cx + r - d, cy + r, fill=ink, outline="")
            elif kind == "grid":      # галерея
                g = max(2, r // 7)
                for left, right in ((cx - r, cx - g), (cx + g, cx + r)):
                    for top, bottom in ((cy - r, cy - g), (cy + g, cy + r)):
                        canvas.create_rectangle(left, top, right, bottom, fill=ink, outline="")
            elif kind == "gear":      # настройки: три ползунка
                width = max(2, r // 5)
                for n, pos in enumerate((-0.4, 0.5, -0.1)):
                    y = cy + (n - 1) * int(r * 0.75)
                    canvas.create_line(cx - r, y, cx + r, y, fill=ink, width=width)
                    kx = cx + int(r * pos)
                    canvas.create_oval(kx - width * 2, y - width * 2, kx + width * 2, y + width * 2, fill=ink, outline="")

        def tile_image(path, w, h):
            """Кадр клипа для плитки галереи (JPEG из кэша превью) — один раз на размер."""
            key = (path, w, h)
            images = menu.setdefault("images", {})
            if key not in images:
                try:
                    from PIL import Image, ImageTk
                    with Image.open(path) as im:
                        im = im.convert("RGB")
                        im.thumbnail((w, h))
                        framed = Image.new("RGB", (w, h), (0, 0, 0))
                        framed.paste(im, ((w - im.width) // 2, (h - im.height) // 2))
                    images[key] = ImageTk.PhotoImage(framed, master=root)
                except Exception:
                    images[key] = None
                if len(images) > 60:   # не копить картинки бесконечно
                    for old in list(images)[:20]:
                        images.pop(old, None)
            return images.get(key)

        @guard
        def menu_draw():
            real, model = menu["canvas"], menu["model"] or {}
            if real is None:
                return
            canvas = Tagged(real)
            w, h = menu["size"]
            k = max(0.5, min(2.0, h / 1080.0, w / 1400.0))

            def S(v):
                return int(v * k)

            e = 1.0   # рисуем готовый вид; въезд и выезд делает menu_pose, сдвигая группы
            canvas.delete("all")

            # фон: тёмная косая полоса и «ленты» по краям, которые едут
            canvas.create_polygon(int(w * 0.60), 0, int(w * 0.84), 0, int(w * 0.54), h, int(w * 0.30), h, fill=DIM, outline="")
            canvas.create_polygon(int(w * 0.86), 0, int(w * 0.89), 0, int(w * 0.59), h, int(w * 0.56), h, fill=DIM, outline="")
            canvas.group = "g_head"
            # шапка: косая жёлтая полоса с названием выезжает слева
            hx = -int((1 - e) * S(820))
            canvas.create_polygon(hx, S(206), hx + S(712), S(206), hx + S(706), S(196), hx, S(196), fill=WHITE, outline="")
            canvas.create_polygon(hx, S(70), hx + S(770), S(70), hx + S(706), S(196), hx, S(196), fill=YELLOW, outline="")
            canvas.create_text(hx + S(60), S(112), text="MIDNIGHT CLIPS", anchor="w", fill=BLACK,
                               font=("Arial Black", S(30), "italic"))
            sx = hx + S(62)
            if model.get("recording"):
                canvas.create_oval(sx, S(151), sx + S(18), S(169), fill=RED, outline=BLACK, width=2, tags="pulse_a")
                sx += S(28)
            canvas.create_text(sx, S(160), text=model.get("status", ""), anchor="w", fill=BLACK,
                               font=("Segoe UI", S(13), "bold"))

            # часы и дата справа
            canvas.group = "g_clock"
            now = time.localtime()
            cx = w - S(60) + int((1 - e) * S(420))
            menu["clock"] = time.strftime("%H:%M", now)
            canvas.create_text(cx, S(108), text=menu["clock"], anchor="e", fill=YELLOW,
                               font=("Arial Black", S(52), "italic"), tags="clock")
            canvas.create_text(cx - S(4), S(164), anchor="e", fill=WHITE, font=("Segoe UI", S(14), "bold"),
                               text="%s, %d %s" % (DAYS[now.tm_wday], now.tm_mday, MONTHS[now.tm_mon - 1]))

            # строка сведений: что и чем записывается
            canvas.group = "g_chips"
            x, y = S(60), S(246) + int((1 - e) * S(30))
            for chip in model.get("chips", []):
                accent = bool(chip.get("accent"))
                item = canvas.create_text(x + S(18), y, text=chip.get("text", ""), anchor="w",
                                          fill=BLACK if accent else WHITE, font=("Segoe UI", S(11), "bold"))
                x2 = canvas.bbox(item)[2]
                canvas.create_polygon(x + S(8), y - S(15), x2 + S(24), y - S(15), x2 + S(16), y + S(15), x, y + S(15),
                                      fill=YELLOW if accent else GREY, outline="")
                canvas.tag_raise(item)
                x = x2 + S(34)
                if x > w - S(420):
                    break

            # плитки: въезжают справа по очереди
            tiles = model.get("tiles", [])
            cols = 3
            tw, th, gap, skew = S(400), S(160), S(30), S(32)
            rows = (len(tiles) + cols - 1) // cols
            x0 = (w - (cols * tw + (cols - 1) * gap)) // 2
            y0 = max(S(290), (h - (rows * th + (rows - 1) * gap)) // 2 + S(36))
            flash_id = menu["flash"][0] if time.monotonic() < menu["flash"][1] else None
            menu["boxes"] = []
            for i, tile in enumerate(tiles):
                bx = x0 + (i % cols) * (tw + gap)
                by = y0 + (i // cols) * (th + gap)
                menu["boxes"].append((bx, by, bx + tw, by + th, tile["id"]))
                canvas.group = "g_t%d" % i
                hover = menu["hover"] == tile["id"]
                x = bx - (S(6) if hover else 0)
                y = by - (S(6) if hover else 0)
                active = bool(tile.get("active"))
                fill = RED if tile.get("alert") else (YELLOW if active else GREY)
                ink = WHITE if tile.get("alert") else (BLACK if active else SOFT)
                if tile["id"] == flash_id:
                    fill, ink = WHITE, BLACK
                if hover:   # «тень» — плитка приподнимается
                    d = S(12)
                    canvas.create_polygon(x + skew + d, y + d, x + tw + d, y + d, x + tw - skew + d, y + th + d, x + d, y + th + d,
                                          fill=WHITE, outline="")
                canvas.create_polygon(x + skew, y, x + tw, y, x + tw - skew, y + th, x, y + th, fill=fill, outline="")
                # номер — в чёрном «ярлыке»
                nx, ny = x + skew + S(8), y + S(12)
                canvas.create_polygon(nx, ny, nx + S(44), ny, nx + S(37), ny + S(34), nx - S(7), ny + S(34), fill=ink, outline="")
                canvas.create_text(nx + S(18), ny + S(16), text=str(i + 1), fill=fill, font=("Arial Black", S(14), "italic"))
                if tile.get("key"):
                    canvas.create_text(x + tw - S(22), y + S(28), text=tile["key"], anchor="e", fill=ink,
                                       font=("Segoe UI", S(11), "bold"))
                photo = tile_image(tile.get("image"), S(170), S(96)) if tile.get("image") else None
                if tile.get("image"):   # клип в галерее: кадр слева, название и подробности справа
                    ix, iy = x + skew + S(2), y + S(52)
                    canvas.create_rectangle(ix - S(3), iy - S(3), ix + S(173), iy + S(99), fill=ink, outline="")
                    if photo is not None:
                        canvas.create_image(ix, iy, image=photo, anchor="nw")
                    tx, room = ix + S(186), tw - skew - S(204)
                    canvas.create_text(tx, y + S(76), text=tile.get("title", ""), anchor="w", fill=ink,
                                       font=("Segoe UI", S(12), "bold"), width=room)
                    canvas.create_text(tx, y + S(124), text=tile.get("sub", ""), anchor="w", fill=ink,
                                       font=("Segoe UI", S(11)), width=room)
                else:
                    room = tw - S(170)
                    canvas.create_text(x + S(44), y + S(82), text=tile.get("title", ""), anchor="w", fill=ink,
                                       font=("Arial Black", S(18), "italic"), width=room + S(20))
                    canvas.create_text(x + S(30), y + S(128), text=tile.get("sub", ""), anchor="w", fill=ink,
                                       font=("Segoe UI", S(12)), width=room)
                if tile.get("value"):   # настройка со значением: значение — в чёрном ярлыке справа
                    vx, vy = x + tw - skew - S(26), y + th - S(40)
                    item = canvas.create_text(vx, vy, text=tile["value"], anchor="e", fill=fill, font=("Arial Black", S(13), "italic"))
                    bx = canvas.bbox(item)
                    canvas.create_polygon(bx[0] - S(12), vy - S(16), bx[2] + S(8), vy - S(16), bx[2], vy + S(16), bx[0] - S(20), vy + S(16),
                                          fill=ink, outline="")
                    canvas.tag_raise(item)
                if "switch" in tile:   # выключатель
                    on = bool(tile["switch"])
                    pw, ph = S(66), S(32)
                    px, py = x + tw - skew - S(96), y + th - S(54)
                    track = BLACK if on else "#555555"
                    canvas.create_oval(px, py, px + ph, py + ph, fill=track, outline="")
                    canvas.create_oval(px + pw - ph, py, px + pw, py + ph, fill=track, outline="")
                    canvas.create_rectangle(px + ph // 2, py, px + pw - ph // 2, py + ph, fill=track, outline="")
                    kx = px + pw - ph if on else px
                    m = S(5)
                    canvas.create_oval(kx + m, py + m, kx + ph - m, py + ph - m, fill=YELLOW if on else SOFT, outline="")
                    canvas.create_text(px + pw // 2, py - S(14), text="ВКЛ" if on else "ВЫКЛ", fill=ink,
                                       font=("Arial Black", S(10), "italic"))
                elif tile.get("icon") and not tile.get("value") and not tile.get("image"):
                    menu_icon(canvas, tile["icon"], x + tw - skew - S(62), y + th // 2 + S(14), S(24), ink, fill)

            # строки выключателей под плитками: звук программ в записи, Steal Your Voice
            rows_model = model.get("rows") or ([{"label": "ЗВУК В ЗАПИСИ", "items": model["sounds"]}] if model.get("sounds") else [])
            canvas.group = "g_snd"
            rows_end = y0 + rows * (th + gap) - gap
            if tiles:
                sy = rows_end + S(46)
                right = x0 + cols * tw + (cols - 1) * gap
                for row in rows_model:
                    items = row.get("items") or []
                    if not items or sy + S(18) > h - S(110):
                        continue
                    item = canvas.create_text(x0 + S(22), sy, text=row.get("label", ""), anchor="w", fill=BLACK,
                                              font=("Arial Black", S(11), "italic"))
                    x2 = canvas.bbox(item)[2]
                    canvas.create_polygon(x0 + S(10), sy - S(16), x2 + S(26), sy - S(16), x2 + S(16), sy + S(16), x0, sy + S(16),
                                          fill=YELLOW, outline="")
                    canvas.tag_raise(item)
                    px = x2 + S(40)
                    for snd in items:
                        switch = "on" in snd               # выключатель; без него — кнопка (пресет), включённая подсвечена
                        on = bool(snd.get("on")) if switch else bool(snd.get("active"))
                        hover = menu["hover"] == snd["id"]
                        flash = snd["id"] == flash_id
                        fill = WHITE if flash else (YELLOW if on else GREY)
                        ink = BLACK if (on or flash) else SOFT
                        lx = px + (S(58) if switch else S(18))
                        label = canvas.create_text(lx, sy, text=snd.get("name", ""), anchor="w", fill=ink,
                                                   font=("Segoe UI", S(12), "bold"))
                        lx2 = canvas.bbox(label)[2]
                        pw = lx2 - px + S(22)
                        if px + pw > right and px > x2 + S(40):   # не влезает — остальные не показываем
                            canvas.delete(label)
                            break
                        top, bottom = sy - S(19), sy + S(19)
                        if hover:
                            d = S(6)
                            canvas.create_polygon(px + S(10) + d, top + d, px + pw + d, top + d, px + pw - S(10) + d, bottom + d,
                                                  px + d, bottom + d, fill=WHITE, outline="")
                        canvas.create_polygon(px + S(10), top, px + pw, top, px + pw - S(10), bottom, px, bottom,
                                              fill=fill, outline="")
                        if switch:   # маленький выключатель
                            sw, sh = S(36), S(20)
                            kx0, ky0 = px + S(14), sy - sh // 2
                            track = BLACK if on else "#555555"
                            canvas.create_oval(kx0, ky0, kx0 + sh, ky0 + sh, fill=track, outline="")
                            canvas.create_oval(kx0 + sw - sh, ky0, kx0 + sw, ky0 + sh, fill=track, outline="")
                            canvas.create_rectangle(kx0 + sh // 2, ky0, kx0 + sw - sh // 2, ky0 + sh, fill=track, outline="")
                            knob = kx0 + sw - sh if on else kx0
                            m = S(3)
                            canvas.create_oval(knob + m, ky0 + m, knob + sh - m, ky0 + sh - m, fill=YELLOW if on else SOFT, outline="")
                            if not on:   # выключено — имя зачёркнуто
                                canvas.create_line(lx, sy, lx2, sy, fill=ink, width=max(2, S(2)))
                        canvas.tag_raise(label)
                        menu["boxes"].append((px, top, px + pw, bottom, snd["id"]))
                        px += pw + S(14)
                    rows_end = sy + S(19)
                    sy += S(50)

            # последний клип и подсказка
            canvas.group = "g_last"
            ly = max(h - S(128), rows_end + S(34)) + int((1 - e) * S(60))   # строки выключателей могли занять место
            last = model.get("last", "")
            if last:
                item = canvas.create_text(x0 + S(22), ly, text="ПОСЛЕДНИЙ КЛИП", anchor="w", fill=BLACK,
                                          font=("Arial Black", S(11), "italic"))
                x2 = canvas.bbox(item)[2]
                canvas.create_polygon(x0 + S(10), ly - S(16), x2 + S(26), ly - S(16), x2 + S(16), ly + S(16), x0, ly + S(16),
                                      fill=YELLOW, outline="")
                canvas.tag_raise(item)
                canvas.create_text(x2 + S(40), ly, text=last, anchor="w", fill=WHITE, font=("Segoe UI", S(13), "bold"))
            canvas.create_text(w // 2, max(h - S(66), ly + S(52)), text=model.get("hint", ""), fill=SOFT, font=("Segoe UI", S(12)))
            menu["blink"] = None
            menu["tiles"] = len(tiles)
            menu["pose"] = {}
            menu_pose()
            self.menu_boxes = list(menu["boxes"])   # для проверок: где какая плитка
            cursor_draw()

        def menu_pose():
            """Расставить группы по текущему шагу анимации (0 — меню ещё нет, 1 — всё на местах). Только сдвиги — дёшево."""
            canvas = menu["canvas"]
            w, h = menu["size"]
            k = max(0.5, min(2.0, h / 1080.0, w / 1400.0))
            t = menu["intro"]
            e = 1 - ease(t)
            want = {"g_head": (-int(e * 820 * k), 0, True), "g_clock": (int(e * 420 * k), 0, True),
                    "g_chips": (0, int(e * 30 * k), True), "g_last": (0, int(e * 60 * k), True),
                    "g_snd": (0, int(e * 60 * k), True)}
            for i in range(menu["tiles"]):
                ti = ease(t * 1.7 - i * 0.075)
                want["g_t%d" % i] = (int((1 - ti) * 220 * k), 0, ti > 0)
            pose = menu["pose"]
            for tag, (dx, dy, shown) in want.items():
                ox, oy, was = pose.get(tag, (0, 0, True))
                if (dx, dy) != (ox, oy):
                    canvas.move(tag, dx - ox, dy - oy)
                if shown != was:
                    canvas.itemconfigure(tag, state="normal" if shown else "hidden")
                pose[tag] = (dx, dy, shown)

        def bands_draw():
            """Ленты по верхнему и нижнему краю — на своих узких холстах: их движение не заставляет перерисовывать весь экран."""
            w, h = menu["size"]
            k = max(0.5, min(2.0, h / 1080.0, w / 1400.0))
            band, period = int(20 * k), max(2, int(48 * k))
            for strip, lean in zip(menu["bands"], (1, -1)):
                strip.delete("all")
                x = -2 * period
                while x < w + 2 * period:
                    strip.create_polygon(x, band, x + period // 2, band, x + period // 2 + lean * band, 0, x + lean * band, 0,
                                         fill=YELLOW, outline="", tags="march")
                    x += period
            menu["march"] = 0.0

        def menu_reload(force=False):
            """Перечитать состояние и перерисовать — только если что-то поменялось. Полная перерисовка
            два раза в секунду без нужды давала мелькание и следы на экране."""
            if menu["win"] is None or menu["closing"]:
                return
            try:
                model = menu["get"]()
            except Exception as exc:
                self.errors.append("menu model: %s" % exc)
                return
            if force or model != menu["model"]:
                if menu["model"] is not None and model.get("page") != menu["model"].get("page"):
                    # другой раздел меню (настройки, галерея) — плитки въезжают заново
                    menu["hover"] = None
                    menu["intro"] = 0.45
                    menu["t0"] = time.perf_counter() - 0.45 * OPEN_TIME
                menu["model"] = model
                menu_draw()

        def menu_refresh():
            if menu["win"] is None or menu["closing"]:
                return
            menu_reload(force=menu["model"] is None)
            menu["timer"] = root.after(500, menu_refresh)

        @guard
        def menu_anim_step():
            canvas, win = menu["canvas"], menu["win"]
            now = time.perf_counter()
            w, h = menu["size"]
            k = max(0.5, min(2.0, h / 1080.0, w / 1400.0))
            if menu["closing"]:
                menu["intro"] = menu["from"] * max(0.0, 1 - (now - menu["t0"]) / CLOSE_TIME)
                if menu["intro"] <= 0:
                    menu_destroy()
                    return
                win.attributes("-alpha", ALPHA * min(1.0, menu["intro"] * 1.4))
                menu_pose()
                self.menu_frames[1] += 1
            elif menu["intro"] < 1.0:
                menu["intro"] = min(1.0, (now - menu["t0"]) / OPEN_TIME)
                self.menu_settled = menu["intro"] >= 1.0
                win.attributes("-alpha", ALPHA * min(1.0, menu["intro"] * 2.2))
                menu_pose()
                self.menu_frames[0] += 1
            elif menu["flash"][0] and time.monotonic() >= menu["flash"][1]:
                menu["flash"] = (None, 0.0)
                menu_draw()
            # ленты едут с постоянной скоростью, сколько бы ни занял кадр
            period = max(2, int(48 * k))
            before = int(menu["march"])
            menu["march"] = (menu["march"] + (now - menu["last"]) * 70 * k) % period
            menu["last"] = now
            shift = int(menu["march"]) - before
            if shift:
                for strip in menu["bands"]:
                    strip.move("march", shift, 0)
            blink = int(now * 2) % 2 == 0
            if blink != menu["blink"]:
                menu["blink"] = blink
                canvas.itemconfigure("pulse_a", fill=RED if blink else "#6E0014")
                canvas.itemconfigure("pulse_b", state="normal" if blink else "hidden")
            if time.strftime("%H:%M") != menu["clock"] and not menu["closing"]:
                menu_draw()   # новая минута — перерисовать целиком: при замене текста на месте оставались следы цифр
            win.update_idletasks()   # показать кадр сейчас, а не «когда-нибудь»

        def menu_anim():
            if menu["win"] is None:
                return
            started = time.perf_counter()
            menu_anim_step()
            if menu["win"] is None:
                return
            moving = menu["closing"] or menu["intro"] < 1.0
            spent = (time.perf_counter() - started) * 1000
            # пока меню едет — до 120 кадров в секунду, дальше хватает 60 (едут только ленты)
            menu["anim"] = root.after(max(1, int((8 if moving else 16) - spent)), menu_anim)

        def menu_act(ident):
            if menu["win"] is None or not ident or menu["closing"]:
                return
            act = menu["act"]
            menu["flash"] = (ident, time.monotonic() + 0.16)   # плитка вспыхивает при нажатии
            menu_draw()

            def work():   # действие может идти долго — не в потоке окон
                try:
                    if act(ident):
                        self._queue.put(("menu_close",))
                    else:
                        self._queue.put(("menu_reload",))   # выключатель — сразу показать новое положение
                except Exception as exc:
                    self.errors.append("menu action: %s" % exc)
            threading.Thread(target=work, daemon=True).start()

        def menu_at(x, y):
            for x1, y1, x2, y2, ident in menu["boxes"]:
                if x1 <= x <= x2 and y1 <= y <= y2:
                    return ident
            return None

        def menu_step(dx, dy):
            """Стрелки на клавиатуре: перейти к соседней плитке."""
            ids = [box[4] for box in menu["boxes"]]
            if not ids:
                return
            if menu["hover"] not in ids:
                menu["hover"] = ids[0]
            else:
                i = ids.index(menu["hover"])
                col, row = i % 3 + dx, i // 3 + dy
                rows = (len(ids) + 2) // 3
                j = (row % rows) * 3 + col % 3
                menu["hover"] = ids[min(j, len(ids) - 1)]
            menu_draw()

        @guard
        def menu_toggle(rect, get_model, on_action):
            if menu["win"] is not None and not menu["closing"]:
                menu_close()
                return
            menu_destroy()   # если прошлое меню ещё закрывается — убрать сразу и открыть заново
            prev = None
            if WIN:   # кто был активен до меню (обычно игра): ему фокус и оставляем
                try:
                    user32 = ctypes.windll.user32
                    user32.GetForegroundWindow.restype = ctypes.c_void_p
                    prev = user32.GetForegroundWindow()
                except Exception:
                    pass
            rect = rect or {"x": 0, "y": 0, "w": root.winfo_screenwidth(), "h": root.winfo_screenheight()}
            win = tk.Toplevel(root)
            win.overrideredirect(True)
            win.attributes("-topmost", True)
            instant = bool(os.environ.get("MC_MENU_IN_CAPTURE"))   # для проверок — сразу готовый вид
            win.attributes("-alpha", ALPHA if instant else 0.0)
            win.geometry("%dx%d+%d+%d" % (rect["w"], rect["h"], rect["x"], rect["y"]))
            win.configure(bg=BLACK)
            canvas = tk.Canvas(win, width=rect["w"], height=rect["h"], bg=BLACK, highlightthickness=0, cursor="hand2")
            canvas.pack()
            scale = max(0.5, min(2.0, rect["h"] / 1080.0, rect["w"] / 1400.0))
            bands = []
            for top in (True, False):
                strip = tk.Canvas(win, width=rect["w"], height=int(20 * scale), bg=BLACK, highlightthickness=0)
                strip.place(x=0, y=0 if top else rect["h"] - int(20 * scale))
                bands.append(strip)
            menu.update(win=win, canvas=canvas, get=get_model, act=on_action, hover=None, model=None, size=(rect["w"], rect["h"]),
                        t0=time.perf_counter(), last=time.perf_counter(), intro=1.0 if instant else 0.0, flash=(None, 0.0),
                        blink=None, bands=bands, closing=False, pose={})
            bands_draw()
            timer_precision(True)
            self.menu_frames = [0, 0]
            self.menu_alive = True

            def motion(event):
                if menu["closing"]:
                    return
                ident = menu_at(event.x, event.y)
                if ident != menu["hover"]:
                    menu["hover"] = ident
                    menu_draw()

            def key(event):
                moves = {"Left": (-1, 0), "Right": (1, 0), "Up": (0, -1), "Down": (0, 1)}
                if menu["closing"]:
                    return
                if event.keysym in ("Escape", "BackSpace") and (menu["model"] or {}).get("back"):
                    menu_act("page:main")   # из настроек или галереи меню — назад, а не закрыть
                elif event.keysym == "Escape":
                    menu_close()
                elif event.keysym in moves:
                    menu_step(*moves[event.keysym])
                elif event.keysym in ("Return", "KP_Enter", "space"):
                    menu_act(menu["hover"])
                elif event.char and event.char.isdigit():
                    tiles = (menu["model"] or {}).get("tiles", [])
                    index = int(event.char) - 1
                    if 0 <= index < len(tiles):
                        menu_act(tiles[index]["id"])

            canvas.bind("<Motion>", motion)
            canvas.bind("<Button-1>", lambda e: menu_act(menu_at(e.x, e.y)))

            def context(event):   # правая кнопка — дополнительное действие (спрятать пресет, в избранное…)
                ident = menu_at(event.x, event.y)
                if ident:
                    menu_act("ctx:" + ident)
            canvas.bind("<Button-3>", context)
            win.bind("<Key>", key)
            menu["key"], menu["prev"] = key, prev
            grab = None
            if WIN and not os.environ.get("MC_MENU_TAKE_FOCUS"):
                # Фокус у игры не отнимаем: полноэкранная игра, потеряв его, сворачивается и
                # выкидывает на рабочий стол. Клавиши меню берём перехватом — игра их не получит.
                grab = KeyGrab(lambda keysym, char: self._queue.put(("menu_key", keysym, char)))
                if grab.begin():
                    menu["grab"] = self.menu_keys = grab
                else:
                    self.errors.append("перехват клавиш меню не встал — меню возьмёт фокус")
                    grab = None
            self.menu_grab = grab is not None
            if grab is not None and not os.environ.get("MC_MENU_FREE_MOUSE"):
                # мышь — тоже только меню: иначе игра (фокус-то у неё) крутит камеру и стреляет
                mgrab = MouseGrab(rect, lambda kind, x, y, d: self._queue.put(("menu_mouse", kind, x, y, d)))
                if mgrab.begin():
                    menu["mgrab"], menu["mseen"] = mgrab, -1
                    self.menu_mouse = True
                    for c in [canvas] + bands:
                        c.configure(cursor="none")   # системный курсор стоит — не показывать его над меню
                    menu["mtick"] = root.after(8, mouse_tick)
                else:
                    self.errors.append("перехват мыши меню не встал — мышь работает как раньше")
            if WIN:   # в запись меню не попадает
                try:
                    user32 = ctypes.windll.user32
                    win.update_idletasks()
                    hwnd = user32.GetParent(win.winfo_id()) or win.winfo_id()
                    style = user32.GetWindowLongW(hwnd, -20) | 0x00000080          # TOOLWINDOW
                    if grab is not None:
                        style |= 0x08000000                                         # NOACTIVATE: клик мышью не крадёт фокус
                    user32.SetWindowLongW(hwnd, -20, style)
                    _apply_style(hwnd)
                    if not os.environ.get("MC_MENU_IN_CAPTURE"):   # (для проверок меню оставляют видимым в снимке)
                        user32.SetWindowDisplayAffinity(hwnd, 0x11)
                    user32.GetForegroundWindow.restype = ctypes.c_void_p
                    if grab is None:
                        user32.SetForegroundWindow(hwnd)   # перехвата нет — по-старому: фокус меню, чтобы работали клавиши
                    elif prev and user32.GetForegroundWindow() != prev:
                        self.menu_stole_focus = True
                        user32.SetForegroundWindow(ctypes.c_void_p(prev))   # Tk всё же активировал окно — сразу вернуть игре
                except Exception:
                    pass
            if grab is None:
                try:
                    win.focus_force()
                except Exception:
                    pass
            self.menu_open = True
            menu_refresh()
            menu["t0"] = menu["last"] = time.perf_counter()   # анимация — с этого момента: подготовка могла занять время
            menu["rect"] = rect
            self.menu_serial += 1
            serial = self.menu_serial
            self.menu_settled = menu["intro"] >= 1.0   # для проверок меню открывается сразу готовым
            # сторож: меню должно ожить. Не ожило (застыло в начале анимации) — открыть заново,
            # как сделал бы второй Alt+Z, и записать в журнал, что было
            threading.Timer(1.5, self._menu_watch, args=(serial,)).start()
            menu_anim()

        def tick():
            if state["tick_on"] and state["tick"] is not None:
                try:
                    state["flip"] = not state["flip"]
                    state["tick"].configure(bg="#0C0C0C" if state["flip"] else "#000000")
                    state["tick"].update_idletasks()   # перерисовать сразу, а не «когда-нибудь»
                    self.ticks += 1
                except Exception as exc:
                    self.errors.append("tick: %s" % exc)
                    state["tick_on"] = False
            root.after(state["tick_ms"], tick)

        def poll():
            self.polls += 1
            if menu["grab"] is not None:
                menu["grab"].alive()   # меню отвечает — переключение окон остаётся закрытым
            try:
                poll_items()
            finally:   # что бы ни случилось с одним пунктом, очередь разбирается дальше
                root.after(15, poll)   # часто: от нажатия клавиши до появления меню не должно быть заметной паузы

        def poll_items():
            for _ in range(20):
                try:
                    item = self._queue.get_nowait()
                except queue.Empty:
                    break
                try:
                    poll_one(item)
                except Exception as exc:
                    self.errors.append("%s: %s" % (item[0], exc))

        def poll_one(item):
            if True:
                if item[0] == "toast":
                    popup(item[1], item[2])
                elif item[0] == "dot":
                    dot(item[1], item[2], item[3])
                elif item[0] == "tickle":
                    tickle(item[1], item[2], item[3])
                elif item[0] == "menu":
                    menu_toggle(item[1], item[2], item[3])
                elif item[0] == "menu_close":
                    menu_close()
                elif item[0] == "menu_press":
                    menu_act(item[1])
                elif item[0] == "menu_reload":
                    menu_reload()
                elif item[0] == "menu_revive":
                    if item[1] == self.menu_serial and menu["win"] is not None and not menu["closing"] and menu["intro"] < 1.0:
                        again = (menu.get("rect"), menu["get"], menu["act"])
                        menu_destroy()
                        guard(menu_toggle)(*again)
                elif item[0] == "menu_mouse":
                    guard(mouse_event)(*item[1:])
                elif item[0] == "menu_key" and menu["key"] is not None:
                    guard(menu["key"])(SimpleNamespace(keysym=item[1], char=item[2]))

        # окна уведомления, точки записи и метронома — один раз, сразу при запуске (см. quiet_window)
        try:
            tw = quiet_window()
            tc = tk.Canvas(tw, width=340, height=70, bg=CARD, highlightthickness=1, highlightbackground=EDGE)
            tc.pack()
            quiet["toast"] = (tw, tc)
            size = 18
            dw = quiet_window(click_through=True, hide_from_capture=True, key_color=KEY)
            dc = tk.Canvas(dw, width=size, height=size, bg=KEY, highlightthickness=0)
            dc.pack()
            dc.create_oval(1, 1, size - 2, size - 2, fill=RED, outline=BLACK, width=2)
            quiet["dot"] = dw
            quiet["tick"] = quiet_window()
        except Exception as exc:
            self.errors.append("окна уведомлений: %s" % exc)
        root.after(50, poll)
        root.after(50, tick)
        self.ready.set()
        try:
            root.mainloop()
        except Exception as exc:
            self.errors.append("mainloop: %s" % exc)
