"""Выключение компьютера: Windows закрывает ffmpeg и движок — заново их запускать нельзя (иначе окно
«Ошибка при запуске приложения (0xc0000142)»), а идущая запись должна сохраниться.

Запуск:  python tests/test_shutdown.py   (запись — на тестовой картинке, работает и на Linux;
на Windows дополнительно проверяются настоящие окна программы)
"""
import ctypes
import glob
import os
import re
import subprocess
import sys
import tempfile
import threading
import time

os.environ["MC_TEST_SOURCE"] = "1"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from midnightclips import recorder as rec, winutil  # noqa: E402
from midnightclips.config import Config  # noqa: E402


def wait(check, seconds, what):
    end = time.time() + seconds
    while time.time() < end:
        if check():
            return
        time.sleep(0.1)
    raise AssertionError("не дождались: " + what)


def recording(storage):
    print("=== запись, буфер: %s" % storage, flush=True)
    tmp = tempfile.mkdtemp(prefix="mc_off_")
    cfg = Config(os.path.join(tmp, "settings.json"))
    cfg.update({"clips_dir": os.path.join(tmp, "clips"), "buffer_seconds": 30, "fps": 30, "buffer_storage": storage})
    events, started, ending = [], [], threading.Event()
    ffmpeg = rec.find_ffmpeg(ROOT)
    log = os.path.join(tmp, "ffmpeg.log")
    r = rec.Recorder(cfg, ffmpeg, os.path.join(tmp, "buf"), log, lambda k, p: events.append((k, dict(p))))
    r.session_ending = ending.is_set
    real = subprocess.Popen

    class Spy(real):
        def __init__(self, *args, **kwargs):
            started.append(args)
            super().__init__(*args, **kwargs)

    subprocess.Popen = Spy
    try:
        r.start()
        wait(lambda: r.state == "on", 40, "захват")
        assert r.start_recording("Игра")
        time.sleep(6)

        started.clear()
        ending.set()
        path = r.save_before_shutdown()       # Windows спрашивает, можно ли выключаться
        assert path and os.path.getsize(path) > 10000, path
        r._proc.kill()                        # … и закрывает ffmpeg
        time.sleep(5)
        assert not started, "во время выключения запущены программы: %s" % started
        assert not [1 for k, _ in events if k == "error"], events
        assert r.is_running() and r.recording_since is None

        ending.clear()                        # выключение отменили
        wait(lambda: started and r.state == "on" and r._proc is not None and r._proc.poll() is None, 40, "захват после отмены")

        events.clear()                        # следующий запуск программы
        r.finish_unsaved()
        saved = [p for k, p in events if k == "saved"]
        assert len(saved) == 1 and saved[0]["path"].endswith(".mp4"), events
        assert not glob.glob(os.path.join(tmp, "clips", "**", "*unfinished*"), recursive=True)
        info = subprocess.run([ffmpeg, "-hide_banner", "-i", saved[0]["path"]], capture_output=True, text=True,
                              encoding="utf-8", errors="replace").stderr
        h, m, s = re.search(r"Duration: (\d+):(\d+):([\d.]+)", info).groups()
        length = int(h) * 3600 + int(m) * 60 + float(s)
        print("запись: %.1f c, звук: %s" % (length, "Audio:" in info), flush=True)
        assert length >= 5 and "Video:" in info and "Audio:" in info, info
    finally:
        subprocess.Popen = real
        r.stop()


def windows():
    """Настоящие окна: Windows рассылает им те же сообщения, что и при выключении."""
    import webview
    import main as program
    user32 = ctypes.windll.user32
    send = user32.SendMessageW
    send.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t]
    send.restype = ctypes.c_ssize_t
    log, errors = [], []

    class Rec:
        recording_since = None

        def _log(self, text):
            log.append(text)

    app = program.App.__new__(program.App)     # только то, что нужно окну: без записи, трея и настроек
    app.quitting, app.tray, app.recorder, app.visible = False, object(), Rec(), True
    app.window = webview.create_window("mc-shutdown", html="<h1>MC</h1>", width=400, height=300)
    app.window.events.closing += app.on_closing

    def check():
        try:
            wait(lambda: app.window.native is not None, 60, "окно")
            time.sleep(3)
            hwnd = int(app.window.native.Handle.ToInt64())
            before = send(hwnd, 0x0011, 0, 0)
            app.allow_shutdown()
            after = send(hwnd, 0x0011, 0, 0)
            print("окно разрешает выключиться: было %s, стало %s" % (before, after), flush=True)
            assert before == 0 and after == 1 and winutil.session_ending(), log
            winutil._session_end.clear()

            calls = []
            watch = winutil.SessionWatch(lambda: calls.append("ask"), lambda: calls.append("end"), lambda: calls.append("cancel"))
            watch.start()
            assert watch.ready.wait(10) and watch.hwnd
            assert send(watch.hwnd, 0x0011, 0, 0) == 1 and calls == ["ask"] and winutil.session_ending()
            send(watch.hwnd, 0x0016, 0, 0)
            assert calls == ["ask", "cancel"] and not winutil.session_ending(), calls
            send(watch.hwnd, 0x0011, 0, 0)
            send(watch.hwnd, 0x0016, 1, 0)
            assert calls == ["ask", "cancel", "ask", "end"] and winutil.session_ending(), calls
            level, flags = ctypes.c_uint(), ctypes.c_uint()
            ctypes.windll.kernel32.GetProcessShutdownParameters(ctypes.byref(level), ctypes.byref(flags))
            assert level.value == 0x3FF, hex(level.value)

            winutil.quiet_errors()                # режим без системных окон об ошибках наследуют ffmpeg и движок
            child = subprocess.run([sys.executable, "-c", "import ctypes; print(ctypes.windll.kernel32.GetErrorMode())"],
                                   capture_output=True, text=True).stdout
            assert int(child) & 1, child
            print("сообщения о выключении: OK", flush=True)
        except BaseException as exc:
            errors.append(repr(exc))
        finally:
            for line in errors:
                print("ОШИБКА:", line, flush=True)
            os._exit(1 if errors else 0)

    webview.start(check)


if __name__ == "__main__":
    recording("memory")
    recording("disk")
    print("ЗАПИСЬ ПРИ ВЫКЛЮЧЕНИИ: OK", flush=True)
    if sys.platform == "win32":
        windows()
