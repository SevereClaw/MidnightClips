"""Статус в Discord без Discord: поддельный Discord слушает локальный сокет discord-ipc-0, как настоящий,
и запоминает, что ему прислали."""
import json
import os
import socket
import struct
import sys
import tempfile
import threading
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from midnightclips import presence  # noqa: E402

presence.RETRY = 1.0
presence.BAD_ID_RETRY = 1.0
presence.MIN_GAP = 0.6
presence.REFRESH = 2.0
presence.TIMEOUT = 1.0
presence.HUNG_RETRY = 1.0


WINDOWS = sys.platform == "win32"


class FakeDiscord:
    r"""На Windows — именованный канал \\.\pipe\discord-ipc-0, как у настоящего Discord; иначе — сокет в папке."""

    def __init__(self, folder):
        self.path = r"\\.\pipe\discord-ipc-0" if WINDOWS else os.path.join(folder, "discord-ipc-0")
        self.got = []          # (client_id, cmd, args)
        self.hello = []
        self.listener = None
        self.conns = []
        self.stopped = False
        self.silent = False    # канал открыт, а Discord молчит (завис)

    def start(self):
        if WINDOWS:
            from multiprocessing.connection import Listener
            self.listener = Listener(self.path, family="AF_PIPE")
        else:
            self.listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            self.listener.bind(self.path)
            self.listener.listen(4)
        threading.Thread(target=self._serve, daemon=True).start()

    def stop(self):
        self.stopped = True
        try:
            self.listener.close()
        except OSError:
            pass
        if WINDOWS:
            # Listener.close() не закрывает экземпляр канала, который сейчас ждёт клиента, — разбудить его
            # своим подключением, и поток приёма закроет его сам. Тогда канала discord-ipc-0 больше нет.
            try:
                open(self.path, "r+b", buffering=0).close()
            except OSError:
                pass
            time.sleep(0.3)
        elif os.path.exists(self.path):
            os.remove(self.path)
        for c in list(self.conns):
            try:
                if not WINDOWS:
                    c.shutdown(socket.SHUT_RDWR)
                c.close()
            except OSError:
                pass

    def _serve(self):
        while True:
            try:
                conn = self.listener.accept() if WINDOWS else self.listener.accept()[0]
            except (OSError, EOFError):
                return
            if self.stopped:
                conn.close()
                return
            self.conns.append(conn)
            threading.Thread(target=self._talk, args=(conn,), daemon=True).start()

    @staticmethod
    def _recv(conn):
        if WINDOWS:   # в канале-сообщениях заголовок и тело приходят одним куском
            raw = conn.recv_bytes()
            op, size = struct.unpack("<II", raw[:8])
            return op, json.loads(raw[8:8 + size])
        def read(n):
            out = b""
            while len(out) < n:
                part = conn.recv(n - len(out))
                if not part:
                    raise OSError("closed")
                out += part
            return out
        op, size = struct.unpack("<II", read(8))
        return op, json.loads(read(size))

    @staticmethod
    def _send(conn, op, data):
        body = json.dumps(data).encode()
        frame = struct.pack("<II", op, len(body)) + body
        if WINDOWS:
            conn.send_bytes(frame)
        else:
            conn.sendall(frame)

    def _talk(self, conn):
        client = None
        try:
            while True:
                op, data = self._recv(conn)
                if op == 0 and self.silent:
                    continue
                if op == 0:
                    client = data["client_id"]
                    self.hello.append(client)
                    if client == "bad":
                        self._send(conn, 2, {"code": 4000, "message": "Invalid Client ID"})
                        conn.close()
                        return
                    self._send(conn, 1, {"cmd": "DISPATCH", "evt": "READY", "data": {"v": 1}})
                elif op == 1:
                    self.got.append((client, data["cmd"], data["args"]))
                    act = data["args"].get("activity")
                    if act and act.get("details") == "сломай":
                        self._send(conn, 1, {"cmd": data["cmd"], "nonce": data["nonce"], "evt": "ERROR",
                                             "data": {"code": 4000, "message": "child \"activity\" fails"}})
                    else:
                        self._send(conn, 1, {"cmd": data["cmd"], "nonce": data["nonce"], "evt": None, "data": act})
        except (OSError, ValueError, EOFError):
            pass


def wait(cond, limit=6.0):
    end = time.time() + limit
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.05)
    return False


def main():
    # 1) тексты статуса
    a = presence.activity_for("Dying Light 2", since=1000.0, clips=0, buffer_seconds=60,
                              icon_url="https://x/icon.png", download_url="https://x/latest",
                              game_icon="https://x/dl2.png")
    assert a["details"] == "🎬 Клипаю Dying Light 2", a
    assert a["state"] == "Ловлю моменты · буфер 1 мин", a
    assert a["timestamps"] == {"start": 1000000} and a["assets"]["large_image"] == "https://x/icon.png", a
    assert a["assets"]["small_image"] == "https://x/dl2.png" and a["assets"]["small_text"] == "Dying Light 2", a
    assert a["buttons"] == [{"label": "Скачать MidnightClips", "url": "https://x/latest"}], a
    assert "small_image" not in presence.activity_for("P3R", since=1.0)["assets"], "без значка — без маленькой картинки"
    assert presence.activity_for("P3R", since=5.0, clips=3, buffer_seconds=90)["state"] == "Сохранено 3 клипа · буфер 1 мин 30 с"
    assert presence.activity_for("P3R", clips=11)["state"] == "Сохранено 11 клипов"
    assert presence.activity_for("P3R", clips=21)["state"] == "Сохранено 21 клип"
    rec = presence.activity_for("", recording_since=2000.0, buffer_seconds=60)
    assert rec["details"] == "🔴 Записываю экран" and rec["state"] == "Идёт запись", rec
    assert rec["timestamps"]["start"] == 2000000, rec
    assert presence.activity_for("P3R", recording_since=3.0)["details"] == "🔴 Записываю P3R"
    assert presence.activity_for("", since=1.0) is None, "без игры и записи показывать нечего"
    assert presence.activity_for("P3R", buffer_on=False) is None, "буфер выключен и записи нет — не клипаю"
    print("тексты: ok")

    folder = tempfile.mkdtemp(prefix="mc_ipc_")
    log = []
    p = presence.Presence(log=log.append, folder=None if WINDOWS else folder)
    p.start()

    # 2) Discord не запущен — статус ждёт, программа не падает
    p.set("123", {"details": "Клипаю P3R"})
    assert wait(lambda: p.note == "Discord не запущен"), p.note
    print("Discord не запущен: ok")

    # 3) Discord запустили — статус появляется сам
    d = FakeDiscord(folder)
    d.start()
    assert wait(lambda: d.got), "статус не дошёл"
    client, cmd, args = d.got[-1]
    assert client == "123" and cmd == "SET_ACTIVITY" and args["activity"]["details"] == "Клипаю P3R", d.got
    assert args["pid"] == os.getpid()
    assert wait(lambda: p.note == "показывается"), p.note   # ответ Discord приходит чуть позже, чем он записал команду
    print("подключение и статус: ok")

    # 4) частые смены — не чаще MIN_GAP, но последняя доходит
    n = len(d.got)
    for i in range(6):
        p.set("123", {"details": "Клипаю P3R", "state": "Сохранено: %d" % i})
        time.sleep(0.1)
    assert wait(lambda: d.got[-1][2].get("activity", {}).get("state") == "Сохранено: 5"), d.got[-1]
    sent = len(d.got) - n
    assert sent <= 3, "слишком часто: %d" % sent
    print("частые смены: отправлено %d из 6, последняя дошла" % sent)

    # 5) тот же статус ещё раз — не отправляется
    n = len(d.got)
    p.set("123", {"details": "Клипаю P3R", "state": "Сохранено: 5"})
    time.sleep(1.5)
    assert len(d.got) == n
    # 6) Discord не принял статус — не повторяет его по кругу
    p.set("123", {"details": "сломай"})
    assert wait(lambda: p.note.startswith("Discord не принял статус")), p.note
    n = len(d.got)
    time.sleep(1.5)
    assert len(d.got) == n
    print("ошибка статуса: ok — " + p.note)

    # 7) убрать статус: пустая активность и отключение
    p.set("123", None)
    assert wait(lambda: d.got[-1][2] == {"pid": os.getpid()}), d.got[-1]
    assert wait(lambda: p._ipc is None)
    print("статус убран: ok")

    # 8) неверный номер приложения — пишет в журнал один раз
    p.set("bad", {"details": "Клипаю P3R"})
    assert wait(lambda: "не знает приложения" in p.note), p.note
    time.sleep(2.5)
    assert len([x for x in log if "не знает" in x]) == 1, log
    print("неверный номер приложения: ok — " + p.note)

    # 9) Discord закрыли и открыли снова — статус возвращается
    p.set("123", {"details": "Клипаю Dying Light 2"})
    assert wait(lambda: d.got[-1][2].get("activity", {}).get("details") == "Клипаю Dying Light 2")
    d.stop()
    d2 = FakeDiscord(folder)
    p.set("123", {"details": "Клипаю Dying Light 2", "state": "Сохранено: 1 клип"})
    assert wait(lambda: p.note == "Discord не запущен"), p.note
    d2.start()
    assert wait(lambda: d2.got and d2.got[-1][2]["activity"].get("state") == "Сохранено: 1 клип", 8), d2.got
    print("Discord перезапустили: ok")
    # 9б) канал Discord есть, а он молчит — статус не виснет, пишет «не отвечает», потом подключается сам
    d2.stop()
    dz = FakeDiscord(folder)
    dz.silent = True
    p.set("123", {"details": "Клипаю Dying Light 2", "state": "Сохранено: 2 клипа"})
    dz.start()
    assert wait(lambda: p.note.startswith("Discord не отвечает"), 10), p.note
    assert [x for x in log if "не отвечает" in x or "не ответил" in x], log
    dz.silent = False
    assert wait(lambda: dz.got and dz.got[-1][2]["activity"].get("state") == "Сохранено: 2 клипа", 10), dz.got
    assert wait(lambda: p.note == "показывается"), p.note
    print("Discord молчит: ok — потом подключился сам")
    d2 = dz
    # 10) Discord перезапустили, а статус тот же — вернётся сам при повторной отправке
    d2.stop()
    d3 = FakeDiscord(folder)
    d3.start()
    assert wait(lambda: d3.got and d3.got[-1][2]["activity"].get("state") == "Сохранено: 2 клипа", 8), d3.got
    print("Discord перезапустили, статус не менялся: ok")
    d2 = d3
    p.stop()
    d2.stop()
    print("журнал:", log)
    print("ВСЁ ПРОШЛО")


if __name__ == "__main__":
    main()
