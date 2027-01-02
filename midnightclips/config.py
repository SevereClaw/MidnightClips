"""Настройки: хранятся в %APPDATA%/MidnightClips/settings.json, рядом — запасная копия settings.backup.json."""
import os
import sys
import threading
import time

from . import APP_NAME, safefile

OK = "ok"
RESTORED = "restored"   # основной файл пропал или испорчен, настройки взяты из запасного
LOST = "lost"           # испорчены оба — настройки стандартные, повреждённый файл отложен в сторону
LOCKED = "locked"       # файл есть, но не читается (занят) — поверх не пишем, пока не прочитаем


def data_dir():
    base = os.environ.get("APPDATA") or os.path.join(os.path.expanduser("~"), ".config")
    path = os.path.join(base, APP_NAME)
    os.makedirs(path, exist_ok=True)
    return path


def cache_dir():
    base = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), ".cache")
    path = os.path.join(base, APP_NAME)
    os.makedirs(path, exist_ok=True)
    return path


def resource_dir():
    """Папка с ui/, assets/ и ffmpeg.exe (и в сборке PyInstaller, и из исходников)."""
    if getattr(sys, "frozen", False):
        return getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def default_clips_dir():
    return os.path.join(os.path.expanduser("~"), "Videos", APP_NAME)


# Общее приложение «MidnightClips» в Discord: номер не секретный, людям не нужно создавать своё.
SHARED_DISCORD_APP = "1537384932320608336"

DEFAULTS = {
    "clips_dir": "",            # пусто = Видео/MidnightClips
    "buffer_enabled": True,     # постоянная запись в буфер повтора
    "buffer_seconds": 60,       # сколько секунд сохраняет клип
    "buffer_storage": "auto",   # где держать буфер: auto / memory / disk
    "fps": 60,
    "height": 0,                # 0 = как на экране, иначе 1080 / 720
    "bitrate_mbps": 12,
    "monitor": 0,
    "capture_target": "monitor",  # что записывать: monitor — весь монитор, window — окно программы
    "audio_mode": "all",        # all — все программы; apps — только отмеченные в списке
    "mic_on": True,             # записывать микрофон (галочка в списке)
    "separate_tracks": True,    # кроме общей дорожки — отдельные: микрофон, игра, отмеченные программы
    "game_include": "",         # через запятую: exe, которые всегда считать играми
    "game_exclude": "",         # ... и которые никогда
    "window_exe": "",           # имя exe программы, чьё окно записывать
    "color_path": "engine",     # engine — цвет переводит движок (BT.709); encoder — кодировщик видеокарты, как раньше
    "codec": "h264",            # h264 — играет везде; hevc — файлы меньше, но не везде открывается
    "encoder": "auto",          # auto / h264_nvenc / h264_amf / h264_qsv / libx264
    "capture": "auto",          # auto / dda / gdi
    "audio": True,              # звук системы
    "mic": "",                  # имя микрофона (dshow), пусто = выключен
    "rec_volume_system": 100,   # громкость звука компьютера в записи, 0–200 %
    "rec_volume_mic": 100,      # громкость микрофона в записи, 0–200 %
    "app_volumes": "",          # своя громкость программ в записи: JSON {"discord.exe": 30}
    "audio_offset_ms": 0,       # сдвиг звука, если он отстаёт или спешит
    "hotkey_clip": "Alt+F10",
    "hotkey_record": "Alt+F9",
    "hotkey_clip_a": "Alt+F8",  # короткий клип: последние clip_a_seconds секунд
    "clip_a_seconds": 30,
    "hotkey_clip_b": "Alt+F7",  # ещё короче
    "clip_b_seconds": 15,
    "hotkey_clip_after": "Alt+F11",  # клип с продолжением: весь буфер и ещё clip_after_seconds секунд после нажатия
    "clip_after_seconds": 15,
    "hotkey_overlay": "Alt+Z",  # меню поверх игры
    "hotkey_marker": "Alt+F6",
    "syv_preset_record": "",
    "syv_hidden_presets": "",   # пресеты Steal Your Voice, спрятанные из меню поверх игры (JSON-список)    # пресет Steal Your Voice на время записи; пусто — не трогать  # отметка «вот тут было круто» — видна на шкале клипа
    "folder_per_game": True,
    "sound": True,
    "toast": True,
    "autostart": False,
    "auto_update": True,
    "sound_volume": 100,        # громкость сигналов, 0–200 %
    "sound_saved": "",          # свои файлы сигналов; пусто = стандартный
    "sound_rec_on": "",
    "sound_rec_off": "",
    "sound_error": "",
    "sound_marker": "",
    "cursor": True,             # показывать курсор мыши в записи
    "indicator": True,          # красная точка поверх экрана, пока идёт запись
    "indicator_corner": "tl",   # tl / tr / bl / br
    "preset_record": "",        # набор, который сам включается на время записи; пусто = не менять
    "clip_restore": "",         # настройки клипов, отложенные на время записи (служебное)
    "cleanup_days": 0,          # удалять клипы старше N дней; 0 = не удалять
    "cleanup_gb": 0,            # держать папку клипов в пределах N ГБ; 0 = без предела
    "trash_days": 30,           # сколько дней удалённый клип лежит в корзине программы; 0 — сразу в корзину Windows
    "discord_webhook": "",      # ссылка вебхука первого канала (из старых версий — единственного)
    "discord_channels": "",     # каналы для отправки: JSON [{"name": "клипы", "url": "https://discord.com/api/webhooks/…"}]
    "discord_channel": "",      # ссылка канала, выбранного в прошлый раз
    "discord_bot_token": "",    # токен своего бота Discord: показать серверы и каналы, вебхуки делаются сами
    "discord_limit_mb": 10,     # предел размера файла при сжатии и отправке
    "discord_presence": True,   # статус в Discord: «Играет в MidnightClips — Клипаю Dying Light 2»
    "intro": True,              # мини-заставка в начале клипа: аватарка, имя, игра (а на Shinri Trial — персонаж)
    "shinri_id": "",            # UID на Shinri Trial; пусто — из настроек Shinri Tracker
    "discord_app_id": "",       # свой Application ID для статуса; пусто — общее приложение SHARED_DISCORD_APP
    "cloud_mode": "big",        # ссылка вместо файла: off — никогда, big — если файл больше предела, always — всегда
    "cloud_service": "",        # куда загружать: catbox — catbox.moe без настройки, own — своё хранилище; пусто — не выбрано
    "cloud_endpoint": "",       # адрес хранилища S3 (у R2: https://<id аккаунта>.r2.cloudflarestorage.com)
    "cloud_bucket": "",         # корзина
    "cloud_key_id": "",         # Access Key ID
    "cloud_secret": "",         # Secret Access Key
    "cloud_region": "",         # регион (пусто — auto, как у R2)
    "cloud_public_url": "",     # публичный адрес корзины: https://pub-….r2.dev или свой домен
    "clean_voice": True,        # микрофон с шины Voicemeeter + эффекты Steal Your Voice: писать и голос без эффекта
    "syv_mic_device": "",       # какое устройство у Steal Your Voice микрофон (узнаётся у него само)
}

# Изменение этих ключей требует перезапуска захвата.
CAPTURE_KEYS = {
    "buffer_enabled", "buffer_seconds", "fps", "height", "bitrate_mbps", "monitor",
    "encoder", "capture", "audio", "mic", "audio_offset_ms", "rec_volume_system", "rec_volume_mic", "buffer_storage", "app_volumes", "capture_target", "window_exe", "cursor", "audio_mode", "mic_on", "separate_tracks", "codec", "color_path", "clean_voice", "syv_mic_device"}


class Config:
    def __init__(self, path=None):
        self.path = path or os.path.join(data_dir(), "settings.json")
        self._lock = threading.Lock()
        self.data = dict(DEFAULTS)
        self.clips_dir_missing = ""
        self._unsaved = set()       # что изменили, пока файл был занят
        self.backup = os.path.splitext(self.path)[0] + ".backup.json"
        for attempt in range(5):    # при запуске файл может на мгновение занять антивирус
            saved, self.state = self._read()
            if self.state != LOCKED:
                break
            if attempt < 4:
                time.sleep(0.2)
        self._take(saved)

    def _take(self, saved):
        for key, value in saved.items():
            if key in DEFAULTS and key not in self._unsaved and isinstance(value, type(DEFAULTS[key])):
                self.data[key] = value

    def _read(self):
        """(сохранённые настройки, OK / RESTORED / LOST / LOCKED)."""
        saved, trouble = safefile.load(self.path)
        if not trouble:
            if not os.path.exists(self.backup):   # настройки от старой версии программы — копии ещё нет
                safefile.put(self.backup, saved, 2)
            return saved, OK
        if trouble == "locked":
            return {}, LOCKED
        spare, spare_trouble = safefile.load(self.backup)
        if not spare_trouble:
            safefile.put(self.path, spare, 2)
            return spare, RESTORED
        if spare_trouble == "locked":
            return {}, LOCKED
        if trouble == "missing" and spare_trouble == "missing":   # первый запуск
            return {}, OK
        stamp = time.strftime("%Y%m%d-%H%M%S")
        for path in (self.path, self.backup):   # не затирать: вдруг из файла ещё можно что-то достать
            try:
                os.replace(path, "%s.broken-%s.json" % (os.path.splitext(path)[0], stamp))
            except OSError:
                pass
        return {}, LOST

    def _save(self, changed):
        if self.state == LOCKED:   # что в файле — неизвестно: сначала прочитать, иначе сотрём остальные настройки
            self._unsaved |= changed
            saved, state = self._read()
            if state == LOCKED:
                return
            self._take(saved)
            self._unsaved.clear()
            self.state = state
        if not safefile.put(self.path, self.data, 2):
            raise OSError("не удалось записать " + self.path)
        safefile.put(self.backup, self.data, 2)

    def __getitem__(self, key):
        return self.data[key]

    def discord_app(self):
        """От имени какого приложения статус в Discord: своего, если номер вписан, иначе — общего."""
        return str(self.data["discord_app_id"] or "").strip() or SHARED_DISCORD_APP

    def clips_dir(self):
        """Папка клипов. Если выбранная недоступна (флешку или диск отключили) — клипы временно
        идут в стандартную папку, чтобы не пропасть; clips_dir_missing — какая папка недоступна."""
        path = self.data["clips_dir"] or default_clips_dir()
        try:
            os.makedirs(path, exist_ok=True)
            self.clips_dir_missing = ""
            return path
        except OSError:
            if not self.data["clips_dir"]:
                raise
            self.clips_dir_missing = path
            fallback = default_clips_dir()
            os.makedirs(fallback, exist_ok=True)
            return fallback

    def update(self, values):
        """Возвращает множество реально изменившихся ключей."""
        changed = set()
        with self._lock:
            for key, value in values.items():
                if key not in DEFAULTS:
                    continue
                default = DEFAULTS[key]
                try:
                    if isinstance(default, bool):
                        value = bool(value)
                    elif isinstance(default, int):
                        value = int(value)
                    else:
                        value = str(value)
                except (TypeError, ValueError):
                    continue
                if self.data[key] != value:
                    self.data[key] = value
                    changed.add(key)
            if changed:
                self._save(changed)
        return changed
