"""Статус в Discord: «Играет в MidnightClips — Клипаю Dying Light 2».

Связь — с Discord, запущенным на этом же компьютере, через его локальный канал discord-ipc-N
(на Windows — именованный канал \\\\.\\pipe\\discord-ipc-0). В интернет отсюда ничего не уходит.
Название «MidnightClips» и значок берутся из приложения в Discord Developer Portal, чей номер (Application ID)
вшит в программу (config.SHARED_DISCORD_APP); свой можно вписать в настройке discord_app_id. Когда программа закрывается, Discord сам убирает статус."""
import json
import os
import socket
import struct
import sys
import threading
import time
import uuid

OP_HANDSHAKE, OP_FRAME, OP_CLOSE, OP_PING, OP_PONG = 0, 1, 2, 3, 4
MIN_GAP = 5.0        # у Discord предел — 5 смен статуса за 20 секунд
RETRY = 20.0         # Discord не запущен — пробовать снова через столько секунд
BAD_ID_RETRY = 600   # Discord не знает такого приложения
REFRESH = 60.0       # тот же статус раз в минуту ещё раз — так видно, что Discord перезапустили, и статус вернётся
TIMEOUT = 5.0        # Discord не ответил за столько секунд — этот канал не тот или Discord завис
HUNG_RETRY = 10.0


class Silent(OSError):
    """Канал открылся, а Discord молчит."""


def _pipe_waiting(handle):
    """Сколько байт ждут в именованном канале Windows (чтение без ожидания)."""
    import ctypes
    from ctypes import wintypes
    avail = wintypes.DWORD(0)
    ok = ctypes.windll.kernel32.PeekNamedPipe(wintypes.HANDLE(handle), None, 0, None, ctypes.byref(avail), None)
    if not ok:
        raise OSError("Discord закрыл связь")
    return avail.value


class Ipc:
    """Один разговор с Discord: рукопожатие, затем команды и ответы по очереди."""

    def __init__(self, client_id, folder=None):
        self.client_id = str(client_id)
        self.folder = folder
        self._pipe = None
        self._sock = None

    def _candidates(self):
        if self.folder is None and sys.platform == "win32":
            return [r"\\.\pipe\discord-ipc-%d" % i for i in range(10)]
        folders = [self.folder] if self.folder else \
            [os.environ.get(k) for k in ("XDG_RUNTIME_DIR", "TMPDIR", "TMP", "TEMP")] + ["/tmp"]
        out = []
        for base in filter(None, folders):
            for sub in ("", "app/com.discordapp.Discord", "snap.discord"):
                out += [os.path.join(base, sub, "discord-ipc-%d" % i) for i in range(10)]
        return out

    def _open(self, path):
        if path.startswith("\\\\"):
            self._pipe = open(path, "r+b", buffering=0)
        else:
            sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            sock.settimeout(TIMEOUT)
            sock.connect(path)
            self._sock = sock

    def connect(self):
        """Найти Discord и поздороваться. Возвращает ответ READY; Silent — канал есть, но Discord молчит;
        OSError — Discord не запущен; ValueError — Discord не принял номер приложения.
        Каналов discord-ipc-N может быть несколько (Discord, PTB, Canary, Development) — пробуются все по очереди."""
        silent = None
        for path in self._candidates():
            if not path.startswith("\\\\") and not os.path.exists(path):
                continue
            try:
                self._open(path)
            except OSError:
                self.close()
                continue
            try:
                self.send(OP_HANDSHAKE, {"v": 1, "client_id": self.client_id})
                op, data = self.recv()
            except OSError as e:   # молчит или закрыл — следующий канал
                self.close()
                silent = Silent("канал %s не отвечает (%s)" % (path.rsplit("\\", 1)[-1].rsplit("/", 1)[-1], e))
                continue
            if op == OP_CLOSE or data.get("evt") != "READY":
                self.close()
                raise ValueError(data.get("message") or "Discord не принял приложение %s" % self.client_id)
            return data
        raise silent or OSError("Discord не запущен")

    def _write(self, raw):
        if self._pipe is not None:
            self._pipe.write(raw)
            self._pipe.flush()
        elif self._sock is not None:
            self._sock.sendall(raw)
        else:
            raise OSError("нет связи с Discord")

    def _read(self, n):
        out = b""
        end = time.time() + TIMEOUT
        while len(out) < n:
            if self._pipe is not None:
                # чтение из канала Windows ждёт без конца — сначала посмотреть, пришло ли что-нибудь
                handle = __import__("msvcrt").get_osfhandle(self._pipe.fileno())
                while not _pipe_waiting(handle):
                    if time.time() > end:
                        raise Silent("Discord не ответил за %d с" % TIMEOUT)
                    time.sleep(0.02)
                part = self._pipe.read(n - len(out))
            elif self._sock is not None:
                try:
                    part = self._sock.recv(n - len(out))
                except socket.timeout:
                    raise Silent("Discord не ответил за %d с" % TIMEOUT)
            else:
                raise OSError("нет связи с Discord")
            if not part:
                raise OSError("Discord закрыл связь")
            out += part
        return out

    def send(self, op, data):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self._write(struct.pack("<II", op, len(body)) + body)

    def recv(self):
        op, size = struct.unpack("<II", self._read(8))
        if size > 1 << 20:
            raise OSError("слишком длинный ответ Discord")
        data = json.loads(self._read(size).decode("utf-8") or "{}")
        return op, data

    def command(self, cmd, args):
        """Команда и ответ на неё (на пинг по дороге — понг)."""
        nonce = uuid.uuid4().hex
        self.send(OP_FRAME, {"cmd": cmd, "args": args, "nonce": nonce})
        while True:
            op, data = self.recv()
            if op == OP_PING:
                self.send(OP_PONG, data)
                continue
            if op == OP_CLOSE:
                self.close()
                raise OSError(data.get("message") or "Discord закрыл связь")
            if data.get("nonce") in (nonce, None):
                return data

    def close(self):
        for thing in (self._pipe, self._sock):
            if thing is not None:
                try:
                    thing.close()
                except OSError:
                    pass
        self._pipe = self._sock = None


def who(client_id, folder=None):
    """Кто сейчас в Discord на этом компьютере (поле user из READY) — без показа статуса. None — не узнать."""
    ipc = Ipc(client_id, folder)
    try:
        return (ipc.connect().get("data") or {}).get("user")
    except (OSError, ValueError):
        return None
    finally:
        ipc.close()


class Presence:
    """Держит в Discord тот статус, который сейчас нужен. set() — что показывать (None — ничего),
    отправляет фоновый поток: не чаще раза в MIN_GAP секунд, сам переподключается к Discord."""

    def __init__(self, log=None, folder=None, on_user=None):
        self._log = log or (lambda text: None)
        self._on_user = on_user or (lambda user: None)   # Discord назвал пользователя (ответ READY)
        self.folder = folder
        self._want = None          # (номер приложения, статус) или None
        self._shown = None         # что сейчас показано
        self._ipc = None
        self._next_try = 0.0
        self._last_send = 0.0
        self._wake = threading.Event()
        self._stop = False
        self._said = set()         # о каких бедах уже написано в журнал
        self.note = ""             # для настроек: подключено ли
        self._thread = None

    def start(self):
        self._thread = threading.Thread(target=self._loop, daemon=True, name="discord-presence")
        self._thread.start()

    @property
    def waiting(self):
        """Показывать пока нечего (нет игры и записи)."""
        return self._want is None

    def set(self, client_id, activity):
        want = (str(client_id), activity) if client_id and activity else None
        if want != self._want:
            self._want = want
            self._wake.set()

    def stop(self):
        self._stop = True
        self._wake.set()

    def _say(self, key, text):
        if key not in self._said:
            self._said.add(key)
            self._log(text)

    def _loop(self):
        while not self._stop:
            self._wake.wait(1.0)
            self._wake.clear()
            try:
                self._step()
            except Exception as e:   # статус — мелочь, программа из-за него не падает
                self._say("err:%s" % type(e).__name__, "статус Discord: %s" % e)
                self._drop()
                self._next_try = time.time() + RETRY
        if self._ipc is not None:
            self._drop()

    def _drop(self):
        if self._ipc is not None:
            self._ipc.close()
        self._ipc = None
        self._shown = None

    def _step(self):
        want = self._want
        now = time.time()
        if want == self._shown and not (want and self._ipc is not None and now - self._last_send > REFRESH):
            return
        if want is None:   # показывать нечего — убрать статус и отключиться
            if self._ipc is not None:
                try:
                    self._ipc.command("SET_ACTIVITY", {"pid": os.getpid()})
                except OSError:
                    pass
                self._drop()
            self.note = ""
            self._shown = None
            return
        client_id, activity = want
        if self._ipc is not None and self._ipc.client_id != client_id:
            self._drop()
        if self._ipc is None:
            if now < self._next_try:
                return
            ipc = Ipc(client_id, self.folder)
            try:
                ready = ipc.connect()
            except ValueError as e:
                self.note = "Discord не знает приложения %s" % client_id
                self._say("id:" + client_id, "статус Discord: %s (%s)" % (self.note, e))
                self._next_try = now + BAD_ID_RETRY
                return
            except Silent as e:
                self.note = "Discord не отвечает — перезапустите Discord"
                self._say("silent", "статус Discord: %s" % e)
                self._next_try = now + HUNG_RETRY
                return
            except OSError:
                self.note = "Discord не запущен"
                self._next_try = now + RETRY
                return
            self._ipc = ipc
            self._say("ok:" + client_id, "статус Discord: подключено")
            threading.Thread(target=self._on_user, args=((ready.get("data") or {}).get("user"),), daemon=True).start()
        if now - self._last_send < MIN_GAP:
            return   # следующая попытка — на следующем круге (раз в секунду)
        self._last_send = now
        try:
            reply = self._ipc.command("SET_ACTIVITY", {"pid": os.getpid(), "activity": activity})
        except OSError as e:
            self._drop()
            self.note = "Discord не отвечает — перезапустите Discord" if isinstance(e, Silent) else "Discord не запущен"
            self._say("lost:%s" % type(e).__name__, "статус Discord: связь пропала: %s" % e)
            self._next_try = now + (HUNG_RETRY if isinstance(e, Silent) else RETRY)
            return
        if reply.get("evt") == "ERROR":
            message = (reply.get("data") or {}).get("message") or "ошибка"
            self.note = "Discord не принял статус: %s" % message
            self._say("bad:" + message, "статус Discord: " + self.note)
            self._shown = want   # тот же статус снова не слать
            return
        self._shown = want
        self.note = "показывается"


def duration_text(seconds):
    seconds = int(seconds)
    if seconds < 60:
        return "%d с" % seconds
    if seconds % 60 == 0:
        return "%d мин" % (seconds // 60)
    return "%d мин %d с" % divmod(seconds, 60)


def clips_text(n):
    d, h = n % 10, n % 100
    word = "клип" if d == 1 and h != 11 else "клипа" if 2 <= d <= 4 and not 12 <= h <= 14 else "клипов"
    return "%d %s" % (n, word)


def activity_for(game, recording_since=None, since=None, clips=0, buffer_seconds=0, buffer_on=True,
                 icon_url="", download_url="", game_icon=""):
    """Что написать в Discord. game — название игры («» — не игра); recording_since — идёт запись;
    game_icon — значок игры: маленькая картинка в правом нижнем углу большой.
    None — показывать нечего (нет игры и нет записи)."""
    buffer = "буфер " + duration_text(buffer_seconds) if buffer_on and buffer_seconds else ""
    if recording_since is not None:
        details = "🔴 Записываю " + game if game else "🔴 Записываю экран"
        start = recording_since
        parts = ["Сохранено " + clips_text(clips) if clips else "Идёт запись"]
    elif game and buffer_on:
        details = "🎬 Клипаю " + game
        start = since
        parts = ["Сохранено " + clips_text(clips) if clips else "Ловлю моменты", buffer]
    else:
        return None
    state = " · ".join(p for p in parts if p)
    act = {"type": 0, "details": details[:128], "state": state[:128]}
    if start:
        act["timestamps"] = {"start": int(start * 1000)}
    assets = {"large_text": "MidnightClips — клипы из игр"}
    if icon_url:
        assets["large_image"] = icon_url
    if game_icon and game:
        assets["small_image"] = game_icon
        assets["small_text"] = game[:128]
    act["assets"] = assets
    if download_url:
        act["buttons"] = [{"label": "Скачать MidnightClips", "url": download_url}]
    return act
