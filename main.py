"""MidnightClips — запись клипов с экрана (буфер повтора) для Windows."""
import json
import os
import shutil
import sys
import subprocess
import tempfile
import threading
import time

from midnightclips import APP_NAME, __version__, cloud, winutil
from midnightclips.config import CAPTURE_KEYS, Config, cache_dir, data_dir, default_clips_dir, resource_dir
from midnightclips.hotkeys import Hotkeys
from midnightclips.library import Library
from midnightclips.recorder import Recorder, find_engine, find_ffmpeg
from midnightclips.media import MediaServer
from midnightclips.presets import KEYS as PRESET_KEYS, VIDEO_KEYS, Presets
from midnightclips.sounds import EVENTS as SOUND_EVENTS, SoundBank
from midnightclips.toast import Toast
from midnightclips.trash import Trash
from midnightclips import activity, config, marks, moments, storage
from midnightclips import syv
from midnightclips import discord_bot
from midnightclips import tools as clip_tools
from midnightclips import games
from midnightclips import presence
from midnightclips import gameart
from midnightclips import faces, intro, shinri
from midnightclips.games import date_text, nice_game, short_clip_name
from midnightclips.tools import ClipTools
from midnightclips.updater import REPO, Updater


PLAYER_TITLE = "MidnightClips — просмотр"


class PlayerApi:
    """Что умеет окно быстрого просмотра (плеер поверх игры из галереи Alt+Z)."""

    def __init__(self, app):
        self._app = app

    def current(self):
        return self._app.player_state()

    def step(self, delta):
        return self._app.player_step(int(delta))

    def close(self):
        self._app.player_close(back_to_gallery=True)

    def fullscreen(self, on):
        """На весь монитор или обратно в окно (запоминается до закрытия программы)."""
        self._app.player_full = bool(on)
        threading.Thread(target=self._app.player_place, kwargs={"load": False}, daemon=True).start()
        return self._app.player_full

    def act(self, what):
        """copy, fav, open, send:<номер канала>"""
        return self._app.player_act(str(what))


class App:
    def __init__(self):
        self.cfg = Config()
        self.res = resource_dir()
        self.ffmpeg = find_ffmpeg(self.res)
        self.log_path = os.path.join(data_dir(), "ffmpeg.log")
        try:  # журнал не должен расти бесконечно
            if os.path.getsize(self.log_path) > 2 * 1024 * 1024:
                os.remove(self.log_path)
        except OSError:
            pass
        self.presets = Presets(data_dir())
        self._record_switch = threading.Lock()
        if self.cfg["clip_restore"]:   # прошлый раз программу закрыли посреди записи — вернуть настройки клипов
            try:
                self.cfg.update(dict(json.loads(self.cfg["clip_restore"]), clip_restore=""))
            except (ValueError, TypeError):
                self.cfg.update({"clip_restore": ""})
        self.window = None
        self.tray = None
        self.quitting = False
        self.api = None
        self.visible = True
        self._overlay_jobs = set()   # отправки, начатые из меню поверх игры: их итог — уведомлением
        self.updater = Updater(data_dir(), lambda kind, data: self.push(kind, data))
        self.hotkeys = Hotkeys()
        self.toast = Toast()
        self.toast.on_log = lambda text: self.recorder._log(text) if getattr(self, "recorder", None) else None
        self.library = Library(self.cfg, self.ffmpeg, cache_dir())
        self.library.on_marks_trouble = self.on_marks_trouble
        self.trash = Trash(self.library, winutil.recycle)   # удалённые клипы: можно вернуть с пометками
        self.sounds = SoundBank(self.cfg, self.ffmpeg, os.path.join(self.res, "assets"), cache_dir())
        # видео не из папки клипов, которые пользователь сам перетащил или выбрал для монтажа
        self.external = set()
        self.montage_path = os.path.join(data_dir(), "montage.json")
        saved = self.load_montage()
        self.music = {saved["opts"]["music"]} - {""}   # музыка, которую пользователь выбрал для монтажа
        for piece in saved["pieces"]:
            if not self.library.inside(piece["path"]):
                self.external.add(os.path.normcase(os.path.abspath(piece["path"])))
        self.media = MediaServer(self.allowed)
        self.mover = storage.Mover(self.on_move_event)
        self.activity = activity.Activity()   # игра или рабочий стол на экране — для подписи на превью
        self._exe_names = {}
        games.load(data_dir())                # названия игр, которые программа уже узнала (из Steam и т.п.)
        self._games_asked = set()             # чьё название уже искали
        self.presence = presence.Presence(log=lambda text: self.recorder._log(text))   # «Клипаю …» в Discord
        self.profile = intro.Profile(cache_dir(), log=lambda text: self.recorder._log(text))   # имя и аватарка для заставки
        self.presence._on_user = self.profile.remember
        self._play = None                     # какая игра сейчас идёт: с каких пор и сколько клипов из неё
        self._front_exe = ""                  # exe игры, которую последней видели на экране
        self.art = gameart.GameArt(cache_dir(), log=lambda text: self.recorder._log(text),
                                   on_found=lambda: self.update_presence())   # значок игры в статусе Discord
        self.faces = faces.Faces(data_dir(), cache_dir(), self.art, lambda: str(self.cfg["discord_bot_token"] or "").strip(),
                                 log=lambda text: self.recorder._log(text),
                                 on_found=lambda: self.push("faces", {}))   # аватарки и значки в фильтрах галереи
        self.syv = syv.Link()   # Steal Your Voice: мьют, эффект голоса и пресеты — в меню поверх игры
        self.tools = ClipTools(self.cfg, self.ffmpeg, os.path.join(cache_dir(), "tools"), self.on_tool_event,
                               self.log_path)
        self.recorder_encoders = lambda: getattr(self.recorder, "_encoders", None) or []
        self.recorder = Recorder(
            self.cfg, self.ffmpeg, os.path.join(cache_dir(), "buffer"), self.log_path,
            self.on_event, winutil.monitors, self.overlay_diag, find_engine(self.res), winutil.find_window,
            winutil.detect_game)
        self.recorder.decorate = self.add_intro   # мини-заставка в начале клипа
        self.recorder.session_ending = winutil.session_ending
        self.session = winutil.SessionWatch(self.on_session_ask, self.on_session_end, self.on_session_kept)
        self._cut_recording = None   # запись, сохранённая перед выключением компьютера
        self.tools.encoders = self.recorder_encoders   # склейка кодирует той же видеокартой, что и запись

    # ---------------------------------------------------------------- запуск

    VIDEO_EXT = (".mp4", ".mkv", ".mov", ".webm", ".avi", ".m4v", ".ts", ".flv", ".wmv", ".mpg", ".mpeg")

    def allowed(self, path):
        """Файл можно показывать и монтировать: он в папке клипов или его добавили в монтаж сами."""
        try:
            return self.library.inside(path) or os.path.normcase(os.path.abspath(path)) in self.external
        except (TypeError, ValueError):
            return False

    def add_external(self, paths):
        """Видео с компьютера — в монтаж (без копирования). Возвращает [{path, name}] того, что подошло."""
        out = []
        for path in paths or []:
            if not path or not os.path.isfile(path) or not path.lower().endswith(self.VIDEO_EXT):
                continue
            path = os.path.abspath(path)
            if not self.library.inside(path):
                self.external.add(os.path.normcase(path))
            out.append({"path": path, "name": os.path.splitext(os.path.basename(path))[0]})
        return out

    @staticmethod
    def clean_montage(data, allowed=lambda _path: True):
        """Монтаж из файла или из интерфейса: {"pieces": [...], "opts": {...}}. Раньше хранился просто список кусков."""
        if not isinstance(data, dict):
            data = {"pieces": data}
        pieces = []
        for p in (data.get("pieces") if isinstance(data.get("pieces"), list) else [])[:200]:
            try:
                path = str(p["path"])
                if not allowed(path):
                    continue
                piece = {"path": path, "name": str(p.get("name") or ""), "a": round(float(p.get("a") or 0), 3),
                         "b": round(float(p["b"]), 3) if p.get("b") is not None else None,
                         "tracks": clip_tools.clean_tracks(p.get("tracks"))}
                piece.update(clip_tools.clean_piece_fx(p))
                pieces.append(piece)
            except (KeyError, TypeError, ValueError):
                continue
        return {"pieces": pieces, "opts": clip_tools.clean_montage_opts(data.get("opts"))}

    def load_montage(self):
        try:
            with open(self.montage_path, "r", encoding="utf-8") as f:
                return self.clean_montage(json.load(f))
        except (OSError, ValueError):
            return self.clean_montage([])

    def montage_opts(self, opts):
        """Переходы и музыка из интерфейса. Музыкой может быть только файл, который пользователь выбрал сам."""
        opts = clip_tools.clean_montage_opts(opts)
        if opts["music"] and opts["music"] not in self.music:
            opts.update(music="", music_name="")
        return opts

    def bind_file_drop(self):
        """Видео, перетащенные из Проводника в окно, — в монтаж. Полный путь к файлу даёт pywebview."""
        try:
            from webview.dom import DOMEventHandler
        except ImportError:
            return

        def on_drop(event):
            try:
                files = (event.get("dataTransfer") or {}).get("files") or []
                paths = [f.get("pywebviewFullPath") for f in files if isinstance(f, dict)]
            except AttributeError:
                return
            paths = [p for p in paths if p]
            if not paths:
                return   # перетаскивание внутри окна (клип на дорожку) — его ведёт интерфейс
            items = self.add_external(paths)
            if items:
                self.push("files_dropped", {"items": items})
            else:
                self.push("warning", {"text": "Это не видео — в монтаж можно добавить mp4, mkv, mov, webm и похожие файлы."})

        try:
            self.window.events.loaded.wait(30)   # обработчик вешается на уже загруженную страницу
            self.window.dom.document.events.drop += DOMEventHandler(on_drop, True, True)
        except Exception as exc:
            self.recorder._log("перетаскивание файлов недоступно: %s" % exc)

    def hwnd(self):
        """Окно программы для Windows (своя полоса заголовка двигает и растягивает его через систему)."""
        if not getattr(self, "_hwnd", None):
            self._hwnd = winutil.app_window("MidnightClips")
            winutil.prepare_frameless(self._hwnd)
        return self._hwnd

    def on_start(self):
        """Вызывается, когда окно готово."""
        self.session.start()
        threading.Thread(target=self.allow_shutdown, daemon=True).start()
        threading.Thread(target=self.hwnd, daemon=True).start()
        threading.Thread(target=self.bind_file_drop, daemon=True).start()
        self.hotkeys.start()
        self.bind_hotkeys()
        self.toast.start()
        self.start_tray()
        self.updater.confirm_started()
        if not self.ffmpeg:
            self.recorder.state = "error"
            self.recorder.message = "Не найден ffmpeg.exe — положите его рядом с программой."
        else:
            self.recorder.start()
            threading.Thread(target=self.recorder.finish_unsaved, daemon=True, name="unsaved").start()
        threading.Thread(target=self.update_loop, daemon=True, name="updater").start()
        threading.Thread(target=self.cleanup_loop, daemon=True, name="cleanup").start()
        threading.Thread(target=self.space_loop, daemon=True, name="space").start()
        threading.Thread(target=self.syv_mic_loop, daemon=True, name="syv-mic").start()
        threading.Thread(target=self.activity_loop, daemon=True, name="activity").start()
        self.presence.start()
        threading.Thread(target=self.profile_loop, daemon=True, name="profile").start()
        if self.cfg.state != config.OK:
            threading.Thread(target=self.on_settings_trouble, args=(self.cfg.state,), daemon=True).start()
        threading.Thread(target=self.presence_app_from_bot, daemon=True, name="presence-app").start()

    def presence_app_from_bot(self):
        """Статусу в Discord нужен номер приложения. Если бот уже подключён, а номера нет — берём номер бота."""
        if str(self.cfg["discord_app_id"] or "").strip() or not str(self.cfg["discord_bot_token"] or "").strip():
            return
        try:
            found = discord_bot.app_id(self.cfg["discord_bot_token"])
        except Exception as exc:
            self.recorder._log("статус Discord: номер приложения у бота не узнать: %s" % exc)
            return
        if found and not str(self.cfg["discord_app_id"] or "").strip():
            self.cfg.update({"discord_app_id": found})
            self.update_presence()

    def profile_loop(self):
        """Имя и аватарка для заставки. Если статус в Discord показывается, он и так знакомится с Discord;
        иначе (статус выключен или на экране не игра) — спросить самим, пока не ответит."""
        time.sleep(15)
        while not self.quitting:
            app_id = str(self.cfg["discord_app_id"] or "").strip()
            if self.cfg["intro"] and app_id and not self.profile.fresh and self.presence.waiting:
                try:
                    self.profile.remember(presence.who(app_id))
                except Exception as exc:
                    self.recorder._log("заставка: Discord: %s" % exc)
            time.sleep(60)

    def add_intro(self, path, title, span, track_titles):
        """Мини-заставка на готовый клип: аватарка и имя из Discord, игра, а на Shinri Trial — персонаж.
        Рисуется только в файле, поверх игры её не видно."""
        if not self.cfg["intro"]:
            return
        summary = self.activity.summary(*span) or {}
        game = summary.get("game") or ("" if summary.get("desk") else nice_game(os.path.splitext(title or "")[0]))
        caption = game or summary.get("show") or "Запись экрана"
        person, face = "", ""
        if shinri.is_gmod(game) or shinri.is_gmod(title):
            uid, site = shinri._uid(self.cfg["shinri_id"]), shinri.SITE
            if not uid:
                uid, site = shinri.tracker_uid()
            if uid:
                try:
                    found = shinri.character(uid, site, *span)
                    if found:
                        person, face = found["name"], shinri.portrait(found["id"], cache_dir())
                        caption = "Shinri Trial · " + (game or "Garry's Mod")
                except (OSError, ValueError) as exc:
                    self.recorder._log("заставка: персонаж на Shinri Trial не узнать: %s" % exc)
        fd, card = tempfile.mkstemp(suffix=".png", prefix="mc_intro_")
        os.close(fd)
        try:
            info = clip_tools.media_info(self.ffmpeg, path)
            intro.draw_card(card, info["h"], self.profile.name, self.profile.avatar, caption, person, face,
                            os.path.join(self.res, "assets", "icon.png"), info["w"])
            intro.add(self.ffmpeg, path, card, info, track_titles)
        finally:
            try:
                os.remove(card)
            except OSError:
                pass

    def intro_note(self):
        """Строка под выключателем заставки: чьё имя и чей персонаж в ней будут."""
        if not self.cfg["intro"]:
            return ""
        if self.cfg["codec"] == "hevc":
            return "с форматом HEVC заставка не делается — выберите H.264 ниже, в «Дополнительно»"
        if self.profile.name:
            text = "в заставке — " + self.profile.name
        elif str(self.cfg["discord_app_id"] or "").strip():
            text = "имя и аватарка появятся, когда откроете Discord"
        else:
            text = "для имени и аватарки подключите бота или впишите Application ID в разделе «Discord»"
        uid = shinri._uid(self.cfg["shinri_id"]) or shinri.tracker_uid()[0]
        return text + ("; UID на Shinri Trial — %s" % uid if uid else "")

    def presence_note(self):
        """Строка под выключателем статуса: что сейчас с ним."""
        cfg = self.cfg
        if not cfg["discord_presence"]:
            return ""
        if not str(cfg["discord_app_id"] or "").strip():
            return "нужен бот — подключите его ниже (его имя будет в статусе: «Играет в …»), или впишите Application ID"
        if self.recorder.state != "on":
            return "покажется, когда идёт захват"
        if self.presence.waiting:
            return ("покажется, когда на экране игра или идёт запись" if self.cfg["buffer_enabled"]
                    else "покажется, когда идёт запись")
        note = self.presence.note
        if note == "показывается":
            return ("показывается. Не видно в профиле — в Discord включите: Настройки → Конфиденциальность активности → "
                    "«Показывать текущую активность»")
        return note or "подключаюсь к Discord…"

    def activity_loop(self):
        """Раз в пару секунд — что сейчас попадает в запись: игра или рабочий стол / Discord, а если на экране
        браузер или плеер — что в нём смотрят. По этому на превью клипа пишется название игры
        или «запись · ДжоДжо»."""
        while not self.quitting:
            game = ""
            try:
                if self.recorder.state == "on":
                    game = self.game_on_screen()
                    self.activity.add(time.time(), game, "" if game else self.show_on_screen())
            except Exception:
                pass
            try:
                self.track_play(game, time.time())
                self.update_presence()
            except Exception:
                pass
            time.sleep(activity.INTERVAL)

    PLAY_GRACE = 120   # ушли из игры в Discord или браузер ненадолго — это та же игра, статус не сбрасывается

    def track_play(self, game, now):
        """Какая игра сейчас идёт и с каких пор — для статуса в Discord."""
        play = self._play
        if game:
            if not play or play["game"] != game:
                exe = self._front_exe
                self._play = play = {"game": game, "since": now, "seen": now, "clips": 0,
                                     "exe": exe, "path": winutil.exe_path(exe) if exe else ""}
            play["seen"] = now
        elif play and now - play["seen"] > self.PLAY_GRACE:
            self._play = None

    def update_presence(self):
        """Статус в Discord: «Клипаю Dying Light 2», пока идёт игра, «Записываю …», пока идёт запись."""
        cfg, rec, play = self.cfg, self.recorder, self._play
        app_id = str(cfg["discord_app_id"] or "").strip()
        act = None
        if cfg["discord_presence"] and app_id and rec.state == "on":
            act = presence.activity_for(
                play["game"] if play else "", rec.recording_since, play["since"] if play else None,
                play["clips"] if play else 0, int(cfg["buffer_seconds"]), bool(cfg["buffer_enabled"]),
                icon_url="https://raw.githubusercontent.com/%s/main/assets/icon.png" % REPO,
                download_url="https://github.com/%s/releases/latest" % REPO,
                game_icon=self.art.url(play["exe"], play["path"]) if play and play.get("exe") else "")
        self.presence.set(app_id, act)

    def show_on_screen(self):
        """Что смотрят в браузере или плеере, который сейчас в записи, или ""."""
        rec = self.recorder
        exe = None
        if rec.window_active:   # пишется окно программы
            exe = ((rec._game_exe if self.cfg["capture_target"] == "game" else self.cfg["window_exe"]) or "").lower()
        found = winutil.media_window(self.monitor_rect(), games.BROWSERS | games.PLAYERS, exe)
        return games.show_title(*found) if found else ""

    def learn_game(self, exe):
        """Узнать настоящее название игры по её папке (у Steam — из appmanifest) — один раз на программу."""
        key = (exe or "").lower()
        if not key or key in self._games_asked:
            return
        self._games_asked.add(key)
        title = games.title_from_path(winutil.exe_path(key))
        if title and games.learn(key, title):
            self.recorder._log("название игры: %s → %s" % (key, title))

    def game_on_screen(self):
        """Имя игры, которая сейчас в записи, или "" — на экране не игра."""
        names = lambda key: {n.strip().lower() for n in str(self.cfg[key] or "").replace(";", ",").split(",") if n.strip()}
        include, exclude = names("game_include"), names("game_exclude")
        front = winutil.foreground_app()
        if front:   # как пишется имя программы (P3R, а не p3r) — берём из активного окна
            self._exe_names[front.lower()] = front
        rec = self.recorder
        exe = ""
        if rec.window_active:   # пишется окно программы — на видео оно, что бы ни было в фокусе
            exe = ((rec._game_exe if self.cfg["capture_target"] == "game" else self.cfg["window_exe"]) or "").lower()
            if exe in exclude or (exe in winutil.NOT_GAMES and exe not in include):
                exe = ""
        else:
            found = winutil.detect_game(include, exclude)
            exe = found[0] if found else ""
        stem = os.path.splitext(exe)[0]
        self._front_exe = exe
        if stem:
            self.learn_game(exe)
        return nice_game(self._exe_names.get(stem, stem)) if stem else ""

    def syv_mic_loop(self):
        """Какое устройство у Steal Your Voice микрофон: с него пишется дорожка «Голос без эффекта».
        Запоминаем его в настройках — тогда дорожка есть и пока панель закрыта."""
        time.sleep(5)
        while not self.quitting:
            mic = (self.cfg["mic"] or "").lower()
            if self.cfg["clean_voice"] and "voicemeeter" in mic:
                reply = syv.call("state", timeout=3.0)
                device = str((reply or {}).get("micDevice") or "").strip()
                if reply and reply.get("ok"):
                    self.syv.state, self.syv.checked = reply, time.time()
                # во время записи набор дорожек не меняем — поменяется после неё
                if device and device != self.cfg["syv_mic_device"] and self.recorder.recording_since is None:
                    self.recorder._log("Steal Your Voice: микрофон — «%s», пишу с него и голос без эффекта" % device)
                    if self.api is not None:
                        self.apply_settings({"syv_mic_device": device})
                    else:
                        self.cfg.update({"syv_mic_device": device})
            time.sleep(15)

    def cleanup_loop(self):
        """Автоочистка: вскоре после запуска и дальше раз в полчаса."""
        time.sleep(20)
        while not self.quitting:
            self.run_cleanup()
            time.sleep(1800)

    def run_cleanup(self):
        try:
            count, freed = self.library.cleanup(self.trash.put)
        except Exception:
            return
        finally:
            self.expire_trash()
        if count:
            self.push("cleaned", {"count": count, "bytes": freed})

    def expire_trash(self):
        """Убрать из корзины программы то, что пролежало свой срок (или раньше, если на диске тесно)."""
        try:
            count, _freed = self.trash.expire()
        except Exception:
            return
        if count:
            self.push("trash", {})

    def on_settings_trouble(self, state):
        """Файл настроек при запуске не прочитался — сказать, что с ними стало."""
        if state == config.RESTORED:
            title, text = "Настройки восстановлены", "Файл настроек был повреждён — всё взято из запасной копии."
        elif state == config.LOST:
            title = "Настройки сброшены"
            text = "Файл настроек и его копия повреждены. Проверьте папку клипов, клавиши и каналы Discord."
        else:
            title = "Настройки сейчас недоступны"
            text = "Файл настроек занят другой программой, пока работают стандартные. Перезапустите MidnightClips."
        self.recorder._log("настройки: %s. %s" % (title, text))
        if self.cfg["toast"]:
            self.toast.show(title, text)
        time.sleep(3)   # окно только открылось — дать ему загрузиться
        self.push("warning", {"text": title + ". " + text})

    def on_marks_trouble(self, state):
        """Файл с избранным и тегами не прочитался — сказать, что с ним стало."""
        if state == marks.RESTORED:
            title, text = "Избранное восстановлено", "Файл пометок был повреждён — избранное, теги и подписи взяты из запасной копии."
        elif state == marks.LOST:
            title = "Избранное не прочиталось"
            text = ("Файл пометок повреждён, запасной копии нет. Автоочистка выключена, чтобы не удалить избранное: "
                    "отметьте его заново и включите её в настройках «Файлы».")
            self.push("settings", {})
        else:
            title = "Избранное сейчас недоступно"
            text = "Файл пометок занят или диск не отвечает. Новые пометки пока не сохраняются, автоочистка ждёт."
        if self.cfg["toast"]:
            self.toast.show(title, text)
        self.push("warning", {"text": title + ". " + text})

    def space_loop(self):
        """Следить за местом: предупредить заранее, а запись остановить, пока её ещё есть куда сохранить."""
        warned = None   # о чём уже сказали: "idle" или время начала записи
        while not self.quitting:
            time.sleep(5)
            try:
                warned = self.watch_space(warned)
            except Exception:
                pass

    def watch_space(self, warned):
        started = self.recorder.recording_since
        space = self.recorder.check_space()
        if space["level"] == "busy":
            return warned
        if space["recording"] and space["level"] == "stop":
            self.recorder.stop_recording()
            self.warn_space("Запись остановлена: мало места",
                            "На диске %s кончается место. Сохраняю то, что записано." % space["disk"])
            return "idle"
        if space["level"] == "ok":   # снова предупреждать — только когда места стало заметно больше
            return None if space["left"] is None or space["left"] > 6 * 1024 ** 3 else warned
        about = started if space["recording"] else "idle"
        if warned == about:
            return warned
        if space["recording"]:
            self.warn_space("Мало места на диске %s" % space["disk"],
                            "Когда оно закончится, запись остановится и сохранится сама.")
        else:
            self.warn_space("Мало места на диске %s" % space["disk"],
                            "Осталось %.1f ГБ — новые клипы скоро некуда будет сохранять.%s" % (
                                max(0, space["left"] / 1024 ** 3), self.trash_note()))
        return about

    def trash_note(self):
        """Подсказка к «мало места»: удалённые клипы тоже его занимают."""
        try:
            size = self.trash.summary()["bytes"] / 1024 ** 3
        except Exception:
            return ""
        return " В корзине программы %.1f ГБ — её можно очистить." % size if size >= 0.5 else ""

    def warn_space(self, title, text):
        self.sound("error")
        if self.cfg["toast"]:
            self.toast.show(title, text)
        self.push("warning", {"text": title + ". " + text})

    def update_loop(self):
        """При запуске — проверить и сразу обновиться; дальше проверять каждый час. Новая версия, вышедшая
        пока программа открыта, ставится, когда программа свободна (не идёт запись, окно клипа закрыто,
        нет игры на экране), или кнопкой «Обновить»."""
        first = True
        failed = self.updater.failed_before()
        if failed:
            self.updater.message = "Прошлое обновление до %s не установилось%s — пробую ещё раз" % (
                failed[0], (": " + failed[1]) if failed[1] else "")
            self.recorder._log("обновление: " + self.updater.message)
        told = ""
        while not self.quitting:
            if self.cfg["auto_update"]:
                ready = self.updater.check()
                if ready and not self.updater.already_tried() and self.recorder.recording_since is None \
                        and (first or self.update_idle()):
                    self.apply_update()
                    return
                if ready and told != self.updater.latest and self.cfg["toast"]:
                    told = self.updater.latest
                    self.toast.show("Готово обновление %s" % told, "Поставлю, когда закончите играть, или нажмите «Обновить» в программе")
            first = False
            for _ in range(60):   # час, но выход из программы не ждёт; готовое обновление — как только программа свободна
                if self.quitting:
                    return
                time.sleep(60)
                if (self.cfg["auto_update"] and self.updater.status == "ready" and not self.updater.already_tried()
                        and self.update_idle()):
                    self.apply_update()
                    return

    def update_idle(self):
        """Можно перезапуститься незаметно: не идёт запись, не открыто окно программы и на экране нет игры."""
        try:
            return (self.recorder.recording_since is None and not self.visible
                    and not winutil.detect_game(set(), set()))
        except Exception:
            return False

    def apply_update(self):
        if self.recorder.recording_since is not None:
            self.push("error", {"text": "Сначала остановите запись — потом обновлюсь."})
            return False
        if not self.updater.apply("" if self.visible else "--minimized"):
            return False
        if self.cfg["toast"]:
            self.toast.show("Обновляюсь", "MidnightClips " + self.updater.latest)
            time.sleep(1.2)
        self.quit()
        return True

    def bind_hotkeys(self):
        # Клипы выключены (буфер повтора) — их клавиши освобождаются: не срабатывают и достаются другим программам.
        clips = bool(self.cfg["buffer_enabled"])
        self.hotkeys.bind("clip", self.cfg["hotkey_clip"] if clips else "", self.save_clip)
        self.hotkeys.bind("record", self.cfg["hotkey_record"], self.toggle_record)
        self.hotkeys.bind("overlay", self.cfg["hotkey_overlay"], self.toggle_overlay)
        self.hotkeys.bind("clip_a", self.cfg["hotkey_clip_a"] if clips else "",
                          lambda: self.save_clip(int(self.cfg["clip_a_seconds"])))
        self.hotkeys.bind("clip_b", self.cfg["hotkey_clip_b"] if clips else "",
                          lambda: self.save_clip(int(self.cfg["clip_b_seconds"])))
        self.hotkeys.bind("clip_after", self.cfg["hotkey_clip_after"] if clips else "", self.save_clip_after)
        self.hotkeys.bind("marker", self.cfg["hotkey_marker"], self.add_marker)
        time.sleep(0.15)  # дать потоку клавиш применить изменения
        self.push("hotkeys", dict(self.hotkeys.status))

    def start_tray(self):
        try:
            import pystray
            from PIL import Image
            image = Image.open(os.path.join(self.res, "assets", "icon.png"))
            menu = pystray.Menu(
                pystray.MenuItem("Открыть MidnightClips", lambda: self.show_window(), default=True),
                pystray.MenuItem("Сохранить клип", lambda: self.save_clip()),
                pystray.MenuItem("Начать / остановить запись", lambda: self.toggle_record()),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("Выход", lambda: self.quit()),
            )
            self.tray = pystray.Icon(APP_NAME, image, APP_NAME, menu)
            self.tray.run_detached()
        except Exception:
            self.tray = None  # без трея окно просто закрывает программу

    # ---------------------------------------------------------------- окно

    def show_window(self):
        try:
            self.window.show()
            self.window.restore()
            self.visible = True
        except Exception:
            pass

    def allow_shutdown(self):
        """Крестик прячет окно в трей, но выключению компьютера окно мешать не должно."""
        def closing(_sender, args):
            if args.CloseReason.ToString() == "WindowsShutDown":
                winutil.mark_session_ending()
                args.Cancel = False
        try:
            for _ in range(600):   # окно создаётся в другом потоке
                if self.window.native is not None:
                    break
                time.sleep(0.1)
            self.window.native.FormClosing += closing
        except Exception as exc:
            self.recorder._log("окно не сообщит о выключении компьютера: %s" % exc)

    def on_session_ask(self):
        try:
            self._cut_recording = self.recorder.save_before_shutdown() or self._cut_recording
        except Exception as exc:
            self.recorder._log("запись перед выключением не сохранилась: %s" % exc)

    def on_session_end(self):
        """Компьютер выключается: выйти сразу — запись уже сохранена, а буфер повтора больше не нужен."""
        self.quitting = True
        os._exit(0)

    def on_session_kept(self):
        """Выключение отменили — работаем дальше (захват рекордер поднимет сам)."""
        self.recorder._log("выключение компьютера отменено")
        if self._cut_recording:
            self._cut_recording = None
            self.on_event("recording", {"on": False})
            threading.Thread(target=self.recorder.finish_unsaved, daemon=True, name="unsaved").start()

    def on_closing(self):
        if winutil.session_ending():
            return True
        if self.quitting or self.tray is None:
            self.shutdown()
            return True
        try:
            self.window.hide()
            self.visible = False
        except Exception:
            return True
        return False  # не закрывать: программа остаётся в трее

    def quit(self):
        self.quitting = True
        self.shutdown()
        try:
            self.window.destroy()
        except Exception:
            os._exit(0)

    def shutdown(self):
        self.quitting = True
        try:
            self.hotkeys.shutdown()
            self.recorder.stop()
            if self.tray:
                self.tray.stop()
        except Exception:
            pass

    # ------------------------------------------------------------- действия

    def add_marker(self):
        """Отметка во время игры: клип не сохраняется, а в будущем клипе или записи это место будет видно на шкале."""
        if self.recorder.add_marker():
            self.sound("marker")
            if self.cfg["toast"]:
                self.toast.show("Отметка поставлена", "Она будет на шкале клипа или записи")
        else:
            self.sound("error")
            if self.cfg["toast"]:
                self.toast.show("Отметку не поставить", "Захват не идёт или клипы выключены")

    def attach_voices(self, path, span):
        """Фразы друзей из Discord за время клипа — в клип (под шкалой видно, кто где говорил)."""
        start, end = span
        reply = syv.call("voices", timeout=3.0, since=start, until=end)
        voices = (reply or {}).get("voices") or []
        # кто сидел со мной в канале (новые Steal Your Voice присылают всех, старые — только тех, кто говорил)
        people = [str(n) for n in (reply or {}).get("members") or [] if str(n).strip()]
        out = []
        for v in voices:
            if isinstance(v, dict):
                self.faces.learn(v.get("name"), v.get("id"))   # по номеру найдётся аватарка
            try:
                s, e = max(0.0, float(v["s"]) - start), min(end - start, float(v["e"]) - start)
            except (KeyError, TypeError, ValueError):
                continue
            if e - s >= 0.05:
                out.append({"name": v.get("name") or "Друг", "s": s, "e": e})
        for v in out:
            if v["name"] not in people:
                people.append(v["name"])
        if out:
            self.library.set_voices(path, out)
        if people:
            self.library.set_people(path, people)
        if out or people:
            self.push("clip_meta", {"path": path})

    def gate_for(self, path):
        """Громкость звука Discord по фразам друзей: выключенный друг — тишина, у остальных своя громкость.
        {номер дорожки Discord: [(с, по, громкость)]} — фразы всех друзей (где говорят двое, звучит тише из двух)."""
        mark = self.library.marks_of(path)
        off = set(mark.get("voices_off") or [])
        vols = mark.get("voices_vol") or {}

        def level(name):
            try:
                return 0.0 if name in off else max(0.0, min(2.0, float(vols.get(name, 1))))
            except (TypeError, ValueError):
                return 1.0
        voices = mark.get("voices") or []
        spans = [(v["s"], v["e"], level(v.get("name"))) for v in voices]
        if not any(abs(sp[2] - 1) >= 0.001 for sp in spans) or not self.ffmpeg:
            return None
        names = [n.lower() for n in clip_tools.audio_tracks(self.ffmpeg, path)]
        if "discord" not in names[1:]:
            return None
        return {names.index("discord", 1): spans}

    def save_clip(self, seconds=None):
        """Сохранить клип: весь буфер или только последние seconds секунд."""
        self.recorder.save_clip(winutil.foreground_app(), seconds)

    def save_clip_after(self):
        """Клип с продолжением: весь буфер и ещё clip_after_seconds секунд после нажатия."""
        self.recorder.save_clip_after(winutil.foreground_app(), int(self.cfg["clip_after_seconds"]))

    def toggle_record(self, title=None):
        """Начать или остановить запись. Если для записи выбран свой набор настроек,
        он включается на время записи, а после неё возвращаются настройки клипов."""
        if title is None:
            title = winutil.foreground_app()
        rec = self.recorder
        if rec.recording_since is not None:
            rec.stop_recording()
            return
        preset = self.presets.get(self.cfg["preset_record"]) if self.cfg["preset_record"] else None
        wanted = {k: preset[k] for k in VIDEO_KEYS} if preset else {}
        if not wanted or all(self.cfg[k] == v for k, v in wanted.items()) or not self.ffmpeg:
            rec.start_recording(title)
            return
        if not self._record_switch.acquire(False):
            return   # переключение уже идёт
        try:
            current = {k: self.cfg[k] for k in VIDEO_KEYS}
            self.cfg.update(dict(wanted, clip_restore=json.dumps(current)))
            self.push("settings", {})
            if self.cfg["toast"]:
                self.toast.show("Включаю набор «%s»" % preset["name"], "Запись начнётся через пару секунд")
            session = rec._session
            rec.restart()
            deadline = time.time() + 25
            while time.time() < deadline and not (rec.state == "on" and rec._session != session):
                time.sleep(0.1)
            if rec.state != "on" or not rec.start_recording(title):
                self.restore_clip_settings()   # не вышло — вернуть как было
        finally:
            self._record_switch.release()

    def restore_clip_settings(self):
        """После записи со своим набором вернуть настройки клипов."""
        saved = self.cfg["clip_restore"]
        if not saved:
            return
        try:
            values = json.loads(saved)
        except (ValueError, TypeError):
            values = {}
        changed = self.cfg.update(dict(values, clip_restore=""))
        self.push("settings", {})
        if changed & set(VIDEO_KEYS) and self.ffmpeg:
            self.recorder.restart()

    def sound(self, name):
        self.sounds.play(name)

    def overlay_diag(self):
        """Строка для журнала: работал ли «метроном» точного захвата."""
        toast = self.toast
        return "Метроном: %s, тиков %d, поток окон %s, ошибки %s" % (
            "включён" if toast.tickle_on else "выключен", toast.ticks,
            "жив" if toast.is_alive() else "не работает", toast.errors[-3:] or "нет")

    def monitor_rect(self):
        mons = winutil.monitors()
        idx = self.cfg["monitor"]
        return mons[idx] if 0 <= idx < len(mons) else (mons[0] if mons else None)

    # ------------------------------------------------ меню поверх игры (Alt+Z)

    # ---- быстрый просмотр: клип из галереи Alt+Z играет прямо поверх игры, без окна программы

    def player_clips(self):
        return self.overlay_facts().get("clips") or []

    def player_state(self):
        clips = self.player_clips()
        path = getattr(self, "player_path", None)
        idx = next((i for i, c in enumerate(clips) if c["path"] == path), -1)
        if idx < 0 or not os.path.isfile(path or ""):
            return None
        clip = clips[idx]
        ago = max(0, int(time.time() - clip["mtime"]))
        when = "только что" if ago < 60 else "%d мин назад" % (ago // 60) if ago < 3600 else \
            "%d ч назад" % (ago // 3600) if ago < 86400 else date_text(clip["mtime"])
        return {"url": self.media.url(path), "path": path, "name": short_clip_name(clip["name"]), "when": when,
                "size_mb": round(clip["size"] / 1048576), "favorite": bool(clip.get("favorite")),
                "index": idx, "total": len(clips), "markers": clip.get("markers") or [],
                "channels": [ch["name"] for ch in clip_tools.channels(self.cfg)],
                "close_key": self.cfg["hotkey_overlay"] or "Esc", "full": bool(getattr(self, "player_full", False))}

    def player_step(self, delta):
        clips = self.player_clips()
        path = getattr(self, "player_path", None)
        idx = next((i for i, c in enumerate(clips) if c["path"] == path), 0)
        idx = max(0, min(len(clips) - 1, idx + delta))
        if clips:
            self.player_path = self.overlay_sel = clips[idx]["path"]
            self.overlay_gpage = idx // 6   # галерея потом откроется на той же странице
        return self.player_state()

    def player_open(self, path):
        """Показать клип в окне поверх игры. Окно одно: создаётся при первом просмотре, потом прячется и показывается."""
        if not path or not os.path.isfile(path):
            return False
        self.player_path = path
        win = getattr(self, "player_window", None)
        if win is None:
            try:
                import webview   # как и в остальной программе: подключается там, где нужен
                win = self.player_window = webview.create_window(
                    PLAYER_TITLE, os.path.join(self.res, "ui", "player.html"), js_api=PlayerApi(self),
                    width=1280, height=720, frameless=True, easy_drag=False, on_top=True, focus=True,
                    background_color="#000000", hidden=True)
                win.events.loaded += lambda: self.player_place(load=False)
            except Exception as exc:
                self.recorder._log("быстрый просмотр не открылся: %s" % exc)
                self.player_window = None
                return False
            self.player_visible = True
            threading.Timer(1.5, self.player_place, kwargs={"load": False}).start()
            return True
        self.player_visible = True
        try:
            win.evaluate_js("window.playerLoad && window.playerLoad()")
        except Exception:
            pass
        self.player_place(load=False)
        # меню, закрываясь, возвращает фокус игре — забираем его обратно, когда меню погаснет
        threading.Timer(0.7, self.player_place, kwargs={"load": False}).start()
        return True

    def player_place(self, load=True):
        """На монитор с игрой: 82% экрана по центру (или весь монитор), поверх всего, с фокусом."""
        win = getattr(self, "player_window", None)
        if win is None or not getattr(self, "player_visible", False):
            return
        try:
            win.show()
        except Exception:
            pass
        mon = self.monitor_rect() or {"x": 0, "y": 0, "w": 1920, "h": 1080}
        share = 1.0 if getattr(self, "player_full", False) else 0.82
        w, h = int(mon["w"] * share), int(mon["h"] * share)
        hwnd = None
        for _ in range(20):   # окно WinForms появляется не сразу
            hwnd = winutil.app_window(PLAYER_TITLE)
            if hwnd:
                break
            time.sleep(0.05)
        if hwnd:
            winutil.prepare_frameless(hwnd)
            winutil.float_window(hwnd, mon["x"] + (mon["w"] - w) // 2, mon["y"] + (mon["h"] - h) // 2, w, h)
        if load:
            try:
                win.evaluate_js("window.playerLoad && window.playerLoad()")
            except Exception:
                pass

    def player_close(self, back_to_gallery=False):
        """Спрятать плеер. back_to_gallery — снова открыть галерею меню на том же клипе (Esc в плеере)."""
        win = getattr(self, "player_window", None)
        if win is None or not getattr(self, "player_visible", False):
            return False
        self.player_visible = False
        try:
            win.evaluate_js("window.playerStop && window.playerStop()")
            win.hide()
        except Exception:
            pass
        if back_to_gallery and not self.toast.menu_open:
            self.overlay_page = "gallery"
            self.toast.toggle_menu(self.monitor_rect(), self.overlay_model, self.overlay_action)
        return True

    def player_act(self, what):
        path = getattr(self, "player_path", None)
        if not path or not os.path.isfile(path):
            return None
        self.overlay_sel = path
        if what == "open":
            self.player_close()
            self.show_window()
            self.push("open_clip", {"path": path})
            return None
        if what.startswith("send"):
            ok = self.overlay_gallery_action(what if ":" in what else "send")
            return {"text": "Отправляется в Discord — придёт уведомление" if ok else "Не получилось: проверьте канал в настройках"}
        if what == "copy":
            ok = self.overlay_gallery_action("copy")
            return {"text": "Скопирован — Ctrl+V в Discord" if ok else "Не получилось скопировать"}
        if what == "fav":
            self.overlay_gallery_action("fav")
            return self.player_state()
        return None

    def toggle_overlay(self):
        if self.player_close():   # открыт просмотр — та же клавиша его закрывает и возвращает в игру
            return
        if not self.toast.menu_open:   # какие программы сейчас звучат — для переключателей звука в меню
            self.overlay_page, self.overlay_gpage, self.overlay_sel = "main", 0, None
            threading.Thread(target=self.refresh_heard_apps, daemon=True, name="heard-apps").start()
            self.syv.refresh()
        self.toast.toggle_menu(self.monitor_rect(), self.overlay_model, self.overlay_action)

    def refresh_heard_apps(self):
        try:
            self._heard_apps = self.recorder.list_audio_apps()
        except Exception:
            pass

    def overlay_sounds(self):
        """Выключатели звука программ в меню: игра, программы из списка в настройках и те, что звучат сейчас."""
        cfg, rec = self.cfg, self.recorder
        if not cfg["audio"]:
            return []
        rows = rec.audio_rows()
        specific = cfg["audio_mode"] == "apps"
        own = os.path.basename(sys.executable).lower()
        out = []
        if cfg["capture_target"] in ("game", "window"):
            out.append({"id": "snd:@game", "name": "Игра", "on": rows.get("@game", (True, 100))[0]})
        listed = sorted(k for k in rows if not k.startswith("@"))
        heard = [exe for exe in sorted(getattr(self, "_heard_apps", None) or []) if exe not in rows and exe != own]
        for exe in (listed + heard)[:8]:
            on = rows[exe][0] if exe in rows else not specific   # в режиме «только отмеченные» неотмеченные не пишутся
            name = exe[:-4] if exe.endswith(".exe") else exe
            out.append({"id": "snd:" + exe, "name": name[:1].upper() + name[1:], "on": on})
        return out

    def toggle_app_sound(self, key):
        """Включить или выключить звук программы в записи (без перезапуска захвата, буфер не теряется)."""
        try:
            data = json.loads(self.cfg["app_volumes"] or "{}")
            if not isinstance(data, dict):
                data = {}
        except (ValueError, TypeError):
            data = {}
        rows = self.recorder.audio_rows()
        if key in rows:
            on, vol = rows[key]
            entry = data.get(key) if isinstance(data.get(key), dict) else {}
            entry = dict(entry, on=not on, vol=vol)
        elif key == "@game":   # игра по умолчанию пишется — выключаем
            entry = {"on": False, "vol": 100}
        else:   # программы ещё нет в списке: выключаем (а в режиме «только отмеченные» она не пишется — включаем)
            entry = {"on": self.cfg["audio_mode"] == "apps", "vol": 100}
            if self.cfg["separate_tracks"]:
                entry["menu"] = True   # без своей дорожки — набор дорожек не меняется, буфер сохраняется
        data[key] = entry
        self.apply_settings({"app_volumes": json.dumps(data, ensure_ascii=False)})

    def overlay_facts(self):
        """Последний клип, клипы за сегодня и свободное место — для меню. Папку перечитываем не чаще раза в 4 секунды."""
        now = time.time()
        cached = getattr(self, "_overlay_facts", None)
        if cached and now - cached[0] < 4:
            return cached[1]
        facts = {"last": None, "today": 0, "free_gb": None}
        try:
            clips = self.library.list()
            midnight = time.mktime(time.localtime(now)[:3] + (0, 0, 0, 0, 0, -1))
            facts["today"] = sum(1 for c in clips if c["mtime"] >= midnight)
            facts["last"] = clips[0] if clips else None
            facts["clips"] = clips
        except Exception:
            pass
        try:
            facts["free_gb"] = shutil.disk_usage(self.cfg.clips_dir()).free / 1024 ** 3
        except OSError:
            pass
        self._overlay_facts = (now, facts)
        return facts

    def overlay_model(self):
        cfg, rec = self.cfg, self.recorder
        recording = rec.recording_since is not None
        clips_on = bool(cfg["buffer_enabled"])
        ready = rec.state == "on"
        seconds = int(cfg["buffer_seconds"])

        def span(value):
            return "%d мин" % (value // 60) if value >= 60 and value % 60 == 0 else "%d с" % value

        length = span(seconds)
        if recording:
            passed = int(time.time() - rec.recording_since)
            status = "Идёт запись  %02d:%02d" % (passed // 60, passed % 60)
        elif ready:
            status = ("Клипы включены — в буфере последние %s" % length) if clips_on else "Клипы выключены — работает только запись"
        else:
            status = rec.message or "Захват запускается…"
        mic_on = bool(cfg["mic"]) and bool(cfg["mic_on"])
        facts = self.overlay_facts()
        last = facts["last"]

        def clip_tile(ident, want, key):
            if not clips_on:
                sub = "Клипы выключены"
            elif want > seconds:
                sub = "Буфер короче — сохранится %s" % length
            else:
                sub = "Последние %s" % span(want)
            return {"id": ident, "title": "Сохранить клип" if ident == "clip" else "Клип: %s" % span(want),
                    "active": clips_on and ready, "sub": sub, "key": (key or "без клавиши") if clips_on else "",
                    "icon": "clip" if ident == "clip" else "short"}

        tiles = [
            clip_tile("clip", seconds, cfg["hotkey_clip"]),
            clip_tile("clip_a", int(cfg["clip_a_seconds"]), cfg["hotkey_clip_a"]),
            clip_tile("clip_b", int(cfg["clip_b_seconds"]), cfg["hotkey_clip_b"]),
            {"id": "record", "title": "Остановить запись" if recording else "Начать запись", "active": True, "alert": recording,
             "sub": "Идёт %02d:%02d" % divmod(int(time.time() - rec.recording_since), 60) if recording else "Пишет, пока не остановите",
             "key": cfg["hotkey_record"] or "без клавиши", "icon": "stop" if recording else "rec"},
            {"id": "buffer", "title": "Клипы", "active": clips_on, "switch": clips_on,
             "sub": "Буфер повтора работает, клавиши клипов заняты" if clips_on else "Буфер повтора остановлен, клавиши клипов свободны"},
            {"id": "mic", "title": "Микрофон", "active": mic_on, "switch": mic_on,
             "sub": "Попадает в клипы и записи" if mic_on else ("Не записывается" if cfg["mic"] else "Устройство не выбрано в настройках")},
            {"id": "copy", "title": "Скопировать", "active": bool(last), "icon": "copy",
             "sub": "Последний клип — и Ctrl+V в Discord" if last else "Клипов пока нет"},
            {"id": "clips", "title": "Галерея", "active": True, "icon": "grid",
             "sub": "Сегодня клипов: %d" % facts["today"] if facts["today"] else "Все клипы и записи"},
            {"id": "settings", "title": "Настройки", "active": True, "sub": "Быстрые настройки прямо здесь", "icon": "gear"},
        ]

        snap = rec.snapshot()
        chips = []
        if snap.get("window_name") and cfg["capture_target"] in ("game", "window"):
            chips.append({"text": nice_game(os.path.splitext(snap["window_name"])[0]), "accent": True})
        if ready:
            if snap.get("encoder"):
                chips.append({"text": str(snap["encoder"])})
            fps = snap.get("fps_real") or snap.get("fps_target") or int(cfg["fps"])
            height = int(cfg["height"])
            chips.append({"text": "%s%d кадров/с" % ("%dp · " % height if height else "", round(fps))})
            if clips_on:
                chips.append({"text": "Буфер ~%d МБ %s" % (snap.get("buffer_mb") or 0, "в памяти" if snap.get("buffer_in_memory") else "на диске")})
        if facts["free_gb"] is not None:
            chips.append({"text": "Свободно %d ГБ" % facts["free_gb"], "accent": facts["free_gb"] < 5})

        last_text = ""
        if last:
            ago = max(0, int(time.time() - last["mtime"]))
            when = "только что" if ago < 60 else "%d мин назад" % (ago // 60) if ago < 3600 else \
                "%d ч назад" % (ago // 3600) if ago < 86400 else "%d дн назад" % (ago // 86400)
            last_text = "%s  ·  %s  ·  %.0f МБ" % (short_clip_name(last["name"])[:48], when, last["size"] / 1048576)
        hint = "Цифры 1–9, стрелки с Enter или мышь — выбрать.   %s или Esc — закрыть" % (cfg["hotkey_overlay"] or "Esc")
        rows = []
        sounds = self.overlay_sounds()
        if sounds:
            rows.append({"label": "ЗВУК В ЗАПИСИ", "items": sounds})
        voice = self.overlay_voice()
        if voice:
            rows.append({"label": "STEAL YOUR VOICE", "items": voice})
            hint += "   ·   ПКМ по пресету — спрятать"
            mic = self.overlay_mic_chain()
            if mic:
                rows.append({"label": "ОБРАБОТКА МИКРОФОНА", "items": mic})
        model = {"status": status, "recording": recording, "tiles": tiles, "chips": chips, "last": last_text, "hint": hint,
                 "rows": rows, "page": "main"}
        page = getattr(self, "overlay_page", "main")
        if page == "settings":
            model.update(self.overlay_settings_page(), page="settings", back=True)
        elif page == "gallery":
            model.update(self.overlay_gallery_page(facts.get("clips") or []), page="gallery", back=True)
        return model

    # ---- свои разделы меню поверх игры: настройки и галерея прямо поверх игры, без окна программы

    def syv_hidden(self):
        try:
            data = json.loads(self.cfg["syv_hidden_presets"] or "[]")
            return [str(x) for x in data] if isinstance(data, list) else []
        except (ValueError, TypeError):
            return []

    def overlay_settings_page(self):
        cfg = self.cfg

        def span(v):
            return "%d мин" % (v // 60) if v >= 60 and v % 60 == 0 else "%d с" % v

        def switch(key, title, on_sub, off_sub, extra=None):
            on = bool(cfg[key])
            tile = {"id": "set:" + key, "title": title, "active": on, "switch": on, "sub": on_sub if on else off_sub}
            tile.update(extra or {})
            return tile
        tiles = [
            {"id": "set:buffer_seconds", "title": "Длина клипа", "active": True, "value": span(int(cfg["buffer_seconds"])),
             "sub": "Сколько последних секунд сохраняет клип. Нажмите — дальше"},
            {"id": "set:fps", "title": "Кадров в секунду", "active": True, "value": str(int(cfg["fps"])),
             "sub": "30 / 60 / 120. Перезапустит захват — буфер начнётся заново"},
            switch("audio", "Звук компьютера", "Игра и программы попадают в запись", "Запись без звука компьютера"),
            switch("mic_on", "Микрофон в записи", "Голос попадает в клипы", "Голос не записывается")
            if cfg["mic"] else {"id": "set:none", "title": "Микрофон в записи", "active": False, "sub": "Устройство не выбрано в настройках программы"},
            switch("cursor", "Курсор в записи", "Курсор мыши виден в клипах", "Курсор не записывается"),
            switch("indicator", "Точка записи", "Красная точка в углу, пока идёт запись", "Без точки"),
            switch("toast", "Уведомления", "Сообщение в углу при сохранении", "Без сообщений"),
            switch("sound", "Звуковые сигналы", "Сигнал при сохранении и записи", "Без звуков"),
        ]
        state = self.syv.state
        presets = [p for p in ((state or {}).get("presets") or [])]
        if presets:
            current = cfg["syv_preset_record"]
            tiles.append({"id": "set:syv_preset_record", "title": "Голос на запись", "active": bool(current),
                          "value": current or "не менять",
                          "sub": "Пресет Steal Your Voice на время записи. Нажмите — следующий"})
        else:
            tiles.append(switch("separate_tracks", "Отдельные дорожки", "Микрофон, Discord, игра — отдельно в клипе",
                                "Всё одним звуком"))
        rows = []
        hidden = self.syv_hidden()
        if hidden:
            rows.append({"label": "СПРЯТАННЫЕ ПРЕСЕТЫ", "items": [{"id": "unhide:" + n, "name": "↺ " + n} for n in hidden[:8]]})
        rows.append({"label": "ЕЩЁ", "items": [{"id": "open:settings", "name": "Все настройки — в программе"},
                                                {"id": "page:main", "name": "← Назад   Esc"}]})
        return {"tiles": tiles, "rows": rows,
                "hint": "Нажатие — переключить или следующее значение.   Esc — назад, %s — закрыть" % (self.cfg["hotkey_overlay"] or "Esc")}

    def overlay_gallery_page(self, clips):
        per = 6
        pages = max(1, (len(clips) + per - 1) // per)
        self.overlay_gpage = max(0, min(getattr(self, "overlay_gpage", 0), pages - 1))
        chunk = clips[self.overlay_gpage * per:(self.overlay_gpage + 1) * per]
        if not getattr(self, "overlay_sel", None) or not any(c["path"] == self.overlay_sel for c in clips):
            self.overlay_sel = chunk[0]["path"] if chunk else None
        tiles = []
        missing = []
        for clip in chunk:
            ago = max(0, int(time.time() - clip["mtime"]))
            when = "только что" if ago < 60 else "%d мин назад" % (ago // 60) if ago < 3600 else \
                "%d ч назад" % (ago // 3600) if ago < 86400 else "%d дн назад" % (ago // 86400)
            dur = clip.get("duration")
            length = "%d:%02d" % (int(dur) // 60, int(dur) % 60) if dur else ""
            jpg = self.library.thumb_file(clip["path"])
            if not jpg:
                missing.append(clip["path"])
            tiles.append({"id": "gal:" + clip["path"], "title": short_clip_name(clip["name"])[:60], "image": jpg or "",
                          "sub": "  ·  ".join(x for x in (when, length, "%.0f МБ" % (clip["size"] / 1048576)) if x),
                          "active": clip["path"] == self.overlay_sel, "key": "★" if clip.get("favorite") else ""})
        if missing and not getattr(self, "_thumbs_busy", False):   # превью делаются в фоне, меню не ждёт
            self._thumbs_busy = True

            def make(paths):
                try:
                    for path in paths:
                        self.library.thumb(path)
                finally:
                    self._thumbs_busy = False
            threading.Thread(target=make, args=(missing,), daemon=True).start()
        sel = next((c for c in clips if c["path"] == self.overlay_sel), None)
        rows = []
        if sel:
            items = [{"id": "gact:play", "name": "▶  Смотреть"}, {"id": "gact:copy", "name": "Скопировать — Ctrl+V в Discord"}]
            chans = clip_tools.channels(self.cfg)
            if len(chans) == 1:
                items.append({"id": "gact:send:0", "name": "Отправить в Discord"})
            for i, ch in enumerate(chans if len(chans) > 1 else []):   # несколько каналов — по пункту на канал
                items.append({"id": "gact:send:%d" % i, "name": "В Discord → " + ch["name"][:24]})
            items.append({"id": "gact:fav", "name": "★ Убрать из избранного" if sel.get("favorite") else "★ В избранное"})
            items.append({"id": "gact:open", "name": "Открыть в программе"})
            rows.append({"label": "ВЫБРАН: " + short_clip_name(sel["name"])[:28].upper(), "items": items})
        rows.append({"label": "СТРАНИЦА %d ИЗ %d" % (self.overlay_gpage + 1, pages),
                     "items": [{"id": "gal:prev", "name": "◀  Новее"}, {"id": "gal:next", "name": "Старее  ▶"},
                               {"id": "page:main", "name": "← Назад   Esc"}]})
        return {"tiles": tiles, "rows": rows,
                "hint": "Нажатие — выбрать, второе нажатие — смотреть.   ПКМ по клипу — в избранное.   Esc — назад" if clips
                else "Клипов пока нет.   Esc — назад"}

    def overlay_setting(self, key):
        """Переключить настройку из меню поверх игры (переключатель или следующее значение)."""
        cfg = self.cfg

        def after(values, current):
            values = list(values)
            return values[(values.index(current) + 1) % len(values)] if current in values else values[0]
        if key == "buffer_seconds":
            self.apply_settings({key: after([15, 30, 60, 120, 300, 600], int(cfg[key]))})
        elif key == "fps":
            self.apply_settings({key: after([30, 60, 120], int(cfg[key]))})
        elif key == "syv_preset_record":
            names = [""] + [p for p in ((self.syv.state or {}).get("presets") or [])]
            self.apply_settings({key: after(names, cfg[key])})
        elif key in ("audio", "mic_on", "cursor", "indicator", "toast", "sound", "separate_tracks"):
            if key == "mic_on" and not cfg["mic"]:
                return
            self.apply_settings({key: not cfg[key]})

    def overlay_gallery_action(self, what):
        path = getattr(self, "overlay_sel", None)
        if not path or not os.path.isfile(path):
            return False
        name = short_clip_name(os.path.splitext(os.path.basename(path))[0])
        if what == "copy":
            if winutil.copy_file_to_clipboard(path):
                self.toast.show("Клип скопирован", "Вставьте в Discord: Ctrl+V")
                return True
        elif what == "send" or what.startswith("send:"):
            chans = clip_tools.channels(self.cfg)
            try:
                ch = chans[int(what.split(":", 1)[1])] if ":" in what else clip_tools.pick_channel(self.cfg)
            except (ValueError, IndexError):
                ch = None
            if not ch:
                self.toast.show("Нет канала", "Добавьте канал: Настройки → Discord")
                return False
            job = self.tools.start(path, "send", channel=ch["url"])
            if job:
                self._overlay_jobs.add(job)   # результат — уведомлением, меню можно закрыть
                self.toast.show("Отправляю в «%s»" % ch["name"], name)
                return True
        elif what == "fav":
            clip = next((c for c in (self.overlay_facts().get("clips") or []) if c["path"] == path), None)
            self.library.set_favorite(path, not (clip or {}).get("favorite"))
            self._overlay_facts = None   # перечитать — звёздочка сразу на месте
            self.push("clip_meta", {"path": path})
        elif what == "open":
            self.show_window()
            self.push("open_clip", {"path": path})
            return True
        elif what == "play":   # смотреть прямо поверх игры
            return self.player_open(path)
        return False

    def overlay_voice(self):
        """Строка Steal Your Voice в меню: мьют микрофона, эффект голоса и пресеты (если панель запущена)."""
        if time.time() - self.syv.checked > 2:
            self.syv.refresh()   # в фоне: меню берёт последнее известное состояние и не ждёт
        state = self.syv.state
        if not state or not state.get("connected"):
            return []
        voice = str(state.get("fxVoice") or "").strip()
        items = [{"id": "syv:mute", "name": "Микрофон везде", "on": not state.get("muted")},
                 {"id": "syv:fx", "name": "Голос: " + (voice.capitalize() if voice else "эффект"), "on": bool(state.get("fx"))}]
        active = str(state.get("active") or "")
        hidden = {h.lower() for h in self.syv_hidden()}
        for name in [p for p in (state.get("presets") or []) if p.lower() not in hidden][:8]:
            items.append({"id": "syv:preset:" + name, "name": name.capitalize() if name.isupper() else name,
                          "active": name.lower() == active.lower()})
        return items

    def overlay_mic_chain(self):
        """ИИ-шумодав, шумодав и тембр Steal Your Voice — выключатели (если его версия это умеет)."""
        state = self.syv.state or {}
        items = []
        for key, name in (("denoise", "ИИ-шумодав"), ("gate", "Шумодав"), ("tone", "Тембр")):
            if isinstance(state.get(key), bool):
                items.append({"id": "syv:" + key, "name": name, "on": state[key]})
        return items

    def overlay_action(self, ident):
        """Нажатие плитки. True — меню после этого закрыть."""
        if ident == "clip":
            if self.cfg["buffer_enabled"]:
                self.save_clip()
                return True
            return False
        if ident in ("clip_a", "clip_b"):
            if self.cfg["buffer_enabled"]:
                self.save_clip(int(self.cfg["%s_seconds" % ident]))
                return True
            return False
        if ident == "record":
            self.toggle_record()
            return False
        if ident == "buffer":
            self.apply_settings({"buffer_enabled": not self.cfg["buffer_enabled"]})
            return False
        if ident == "mic":
            if self.cfg["mic"]:
                self.apply_settings({"mic_on": not self.cfg["mic_on"]})
            return False
        if ident.startswith("snd:"):
            self.toggle_app_sound(ident[4:])
            return False
        if ident == "syv:mute":
            self.syv.send("mute")
            return False
        if ident == "syv:fx":
            self.syv.send("fx")
            return False
        if ident in ("syv:denoise", "syv:gate", "syv:tone"):
            self.syv.send(ident[4:])
            return False
        if ident.startswith("syv:preset:"):
            self.syv.send("preset", name=ident[len("syv:preset:"):])
            return False
        if ident.startswith("ctx:"):   # правая кнопка
            target = ident[4:]
            if target.startswith("syv:preset:"):   # спрятать пресет из меню (вернуть — в «Настройках» меню)
                name = target[len("syv:preset:"):]
                hidden = self.syv_hidden()
                if name not in hidden:
                    self.apply_settings({"syv_hidden_presets": json.dumps(hidden + [name], ensure_ascii=False)})
            elif target.startswith("gal:") and len(target) > 4 and target[4:] not in ("prev", "next"):
                self.overlay_sel = target[4:]
                self.overlay_gallery_action("fav")
            return False
        if ident.startswith("page:"):
            self.overlay_page = ident[5:]
            if self.overlay_page == "gallery":
                self._overlay_facts = None   # свежий список клипов
            return False
        if ident.startswith("set:"):
            self.overlay_setting(ident[4:])
            return False
        if ident.startswith("unhide:"):
            self.apply_settings({"syv_hidden_presets": json.dumps([h for h in self.syv_hidden() if h != ident[7:]],
                                                                  ensure_ascii=False)})
            return False
        if ident == "open:settings":
            self.show_window()
            self.push("open", {"view": "settings"})
            return True
        if ident in ("gal:prev", "gal:next"):
            self.overlay_gpage = max(0, getattr(self, "overlay_gpage", 0) + (1 if ident == "gal:next" else -1))
            self.overlay_sel = None
            return False
        if ident.startswith("gal:"):
            if self.overlay_sel == ident[4:]:   # второе нажатие по выбранному клипу — смотреть
                return self.player_open(ident[4:])
            self.overlay_sel = ident[4:]
            return False
        if ident.startswith("gact:"):
            return self.overlay_gallery_action(ident[5:])
        if ident == "copy":
            last = self.overlay_facts()["last"]
            if last and os.path.isfile(last["path"]) and winutil.copy_file_to_clipboard(last["path"]):
                self.toast.show("Клип скопирован", "Вставьте в Discord: Ctrl+V")
                return True
            return False
        if ident in ("clips", "settings"):   # свои разделы меню — прямо поверх игры
            self.overlay_page = "gallery" if ident == "clips" else "settings"
            if ident == "clips":
                self._overlay_facts = None
            return False
        return False

    def apply_settings(self, values):
        """Поменять настройки не из окна программы (меню поверх игры) и обновить окно."""
        if self.api is not None:
            self.api.set_settings(values)
            self.push("settings", {})

    def sync_overlays(self):
        """Точка записи и «метроном» точного захвата — по текущему состоянию."""
        rec = self.recorder
        rect = self.monitor_rect()
        self.toast.set_indicator(rec.recording_since is not None and self.cfg["indicator"],
                                 rect, self.cfg["indicator_corner"])
        wants = rec.state in ("starting", "on") and self.cfg["capture"] in ("auto", "dda") \
            and not rec._avoid_precise and not (rec.state == "on" and rec.capture != "dda")
        self.toast.set_tickle(wants, rect, 1000 / max(30, min(120, int(self.cfg["fps"]))))

    def on_event(self, kind, payload):
        if kind in ("state", "recording"):
            self.sync_overlays()
        if kind == "saved" and payload.get("kind") == "clip" and self._play:
            self._play["clips"] += 1   # «Сохранено: 3 клипа» в статусе Discord
            threading.Thread(target=self.update_presence, daemon=True).start()
        if kind == "saved":
            if payload.get("markers"):
                self.library.set_markers(payload["path"], payload["markers"])
            now = time.time()
            since, until = payload.get("span") or (now - float(payload.get("seconds") or 0), now)
            summary = self.activity.summary(since, until)
            if summary:   # что было на экране: игра — её имя на превью, рабочий стол / Discord — «запись»
                self.library.set_activity(payload["path"], summary)
            if payload.get("span"):   # кто говорил в Discord за время клипа — у Steal Your Voice
                threading.Thread(target=self.attach_voices, args=(payload["path"], payload["span"]), daemon=True).start()
            threading.Thread(target=self.run_cleanup, daemon=True).start()
            self.sound("saved")
            if self.cfg["toast"]:
                title = "Клип сохранён" if payload.get("kind") == "clip" else "Запись сохранена"
                self.toast.show(title, os.path.basename(payload.get("path", "")))
            if self.cfg.clips_dir_missing:   # выбранный диск отключён — клип ушёл в запасную папку
                self.push("warning", {"text": "Папка %s недоступна (диск отключён?) — клип сохранён в %s" % (
                    self.cfg.clips_dir_missing, os.path.dirname(payload.get("path", "")))})
        elif kind == "recording":
            if not payload.get("on") and self.cfg["clip_restore"]:
                threading.Thread(target=self.restore_clip_settings, daemon=True).start()
            if self.cfg["syv_preset_record"]:   # пресет Steal Your Voice на время записи и обратно
                if payload.get("on"):
                    threading.Thread(target=self.syv.send, args=("preset",), kwargs={"name": self.cfg["syv_preset_record"], "temp": True},
                                     daemon=True).start()
                else:
                    threading.Thread(target=self.syv.send, args=("restore",), daemon=True).start()
            self.sound("rec_on" if payload.get("on") else "rec_off")
            if payload.get("on") and self.cfg["toast"]:
                self.toast.show("Запись идёт", "Остановить: " + (self.cfg["hotkey_record"] or "кнопкой в окне"))
        elif kind == "error":
            self.sound("error")
            if self.cfg["toast"]:
                self.toast.show("Не получилось", payload.get("text", ""))
        elif kind == "clip_wait" and self.cfg["toast"]:
            self.toast.show("Пишу ещё %d с" % payload["seconds"] if payload.get("more") else
                            "Клип сохранится через %d с" % payload["seconds"],
                            "Нажмите ещё раз — допишу дольше")
        self.push(kind, payload)

    def on_move_event(self, kind, payload):
        if kind == "move_done":
            with self.library._lock:
                self.library._marks_dir = None   # избранное и теги переехали — перечитать
            self.sound("saved" if payload.get("ok") else "error")
        self.push(kind, payload)

    def on_tool_event(self, kind, payload):
        # Итог отправки — уведомлением, если её начали из меню поверх игры или окно программы спрятано в трей.
        if kind == "job_done" and (payload.get("id") in self._overlay_jobs
                                   or (payload.get("action") == "send" and not self.visible)):
            self._overlay_jobs.discard(payload.get("id"))
            self.toast.show(("Discord" if payload.get("ok") else "Не отправилось") + ": " + payload.get("name", "")[:40],
                            payload.get("text", ""))
        if kind == "job_done" and payload.get("ok") and payload.get("action") == "gif" and payload.get("path"):
            if winutil.copy_file_to_clipboard(payload["path"]):   # сразу вставить в чат через Ctrl+V
                payload["text"] += " и скопирован — вставьте в чат (Ctrl+V)"
        if kind == "job_done" and payload.get("ok") and payload.get("action") == "link" and payload.get("link"):
            if not winutil.copy_text_to_clipboard(payload["link"]):
                payload["text"] = "Ссылка готова — скопируйте её кнопкой ниже"
        if kind == "job_done":
            self.sound("saved" if payload.get("ok") else "error")
        self.push(kind, payload)

    def push(self, kind, payload):
        """Отправить событие в интерфейс."""
        if self.window is None or self.quitting:
            return
        try:
            self.window.evaluate_js("window.onBackendEvent && window.onBackendEvent(%s, %s)" % (
                json.dumps(kind), json.dumps(payload, ensure_ascii=False)))
        except Exception:
            pass


class Api:
    """Методы, которые вызывает интерфейс (window.pywebview.api.*)."""

    def __init__(self, app):
        self._app = app

    def get_state(self):
        app = self._app
        state = app.recorder.snapshot()
        state["hotkeys"] = dict(app.hotkeys.status)
        state["version"] = __version__
        state["update"] = app.updater.snapshot()
        return state

    def get_settings(self):
        data = dict(self._app.cfg.data)
        data["clips_dir_resolved"] = self._app.cfg.clips_dir()
        data["clips_dir_missing"] = self._app.cfg.clips_dir_missing
        data["clips_dir_default"] = default_clips_dir()
        data["clips_free"] = storage.free_space(data["clips_dir_resolved"])
        data["moving"] = self._app.mover.busy
        data["presence_note"] = self._app.presence_note()
        data["intro_note"] = self._app.intro_note()
        return data

    def presence_status(self):
        return self._app.presence_note()

    def set_settings(self, values):
        app = self._app
        changed = app.cfg.update(values or {})
        if changed & {"hotkey_clip", "hotkey_record", "hotkey_overlay", "hotkey_clip_a", "hotkey_clip_b", "hotkey_clip_after",
                      "hotkey_marker", "buffer_enabled"}:
            app.bind_hotkeys()
        if changed & {"cleanup_days", "cleanup_gb", "clips_dir"}:
            threading.Thread(target=app.run_cleanup, daemon=True).start()
        if changed & {"indicator", "indicator_corner", "monitor", "capture", "fps"}:
            app.sync_overlays()
        if "autostart" in changed:
            winutil.set_autostart(app.cfg["autostart"])
        if changed & CAPTURE_KEYS and app.ffmpeg:
            capture_changed = (changed & CAPTURE_KEYS) - {"buffer_seconds", "buffer_enabled"}   # длина буфера меняется на лету
            if app.recorder.is_running() and app.recorder._use_memory() != app.recorder.in_memory \
                    and app.recorder.recording_since is None:
                capture_changed.add("buffer_storage")   # буфер переезжает из памяти на диск или обратно
            if capture_changed:
                # громкость в записи применяется без потери буфера и идущей записи
                volume_only = capture_changed <= {"rec_volume_system", "rec_volume_mic", "app_volumes", "audio_mode", "mic_on"}
                # громкость меняется на ходу; если так нельзя (меняется набор дорожек) — мягкий перезапуск без потери буфера
                if not (volume_only and app.recorder.update_audio()):
                    app.recorder.restart(soft=volume_only)
        return self.get_settings()

    def get_options(self):
        mons = winutil.monitors()
        return {
            "monitors": ["Монитор %d — %d×%d%s" % (i + 1, m["w"], m["h"], " (основной)" if m["primary"] else "")
                         for i, m in enumerate(mons)] or ["Монитор 1"],
            "mics": self._app.library.list_mics() if self._app.ffmpeg else [],
        }

    def save_clip(self):
        self._app.recorder.save_clip("")
        return True

    def toggle_record(self):
        threading.Thread(target=self._app.toggle_record, args=("",), daemon=True).start()
        return True

    def list_windows(self):
        """Открытые окна программ — для выбора, чьё окно записывать."""
        seen, out = set(), []
        for w in sorted(winutil.list_windows(), key=lambda w: -w["area"]):
            if w["exe"] not in seen:
                seen.add(w["exe"])
                out.append({"exe": w["exe"], "title": w["title"][:60]})
        return sorted(out, key=lambda w: w["exe"])

    def list_audio_apps(self):
        return self._app.recorder.list_audio_apps()

    def get_presets(self):
        return self._app.presets.all()

    def save_preset(self, name):
        """Сохранить текущие настройки как свой набор. Возвращает текст ошибки или пустую строку."""
        values = {k: self._app.cfg[k] for k in PRESET_KEYS}
        if self._app.cfg["clip_restore"]:   # идёт запись со своим набором — берём настройки клипов
            try:
                values.update(json.loads(self._app.cfg["clip_restore"]))
            except (ValueError, TypeError):
                pass
        return self._app.presets.save(name or "", values)

    def delete_preset(self, name):
        ok = self._app.presets.delete(name)
        if ok and self._app.cfg["preset_record"] == name:
            self._app.cfg.update({"preset_record": ""})
        return ok

    def check_update(self):
        threading.Thread(target=self._app.updater.check, daemon=True).start()
        return True

    def apply_update(self):
        return self._app.apply_update()

    def restart_capture(self):
        if self._app.ffmpeg:
            self._app.recorder.restart()
        return True

    def list_clips(self):
        return self._app.library.list()

    def gallery_art(self, names, games):
        """Картинки для фильтров: аватарки друзей и значки игр. Чего ещё нет — найдётся в фоне (событие faces)."""
        return self._app.faces.look([str(n) for n in (names or [])[:200]],
                                    {str(k): str(v or "") for k, v in list((games or {}).items())[:200]})

    def get_thumb(self, path):
        return self._app.library.thumb(path, force=self._app.allowed(path))

    def media_url(self, path):
        """Адрес клипа для встроенного плеера."""
        if self._app.allowed(path) and os.path.isfile(path):
            return self._app.media.url(path)
        return ""

    def clip_info(self, path):
        """Длительность и размер кадра — для дорожки монтажа."""
        if not (self._app.allowed(path) and os.path.isfile(path) and self._app.ffmpeg):
            return None
        try:
            info = clip_tools.media_info(self._app.ffmpeg, path)
        except clip_tools.Fail:
            return None
        info["name"] = os.path.splitext(os.path.basename(path))[0]
        return info

    def get_montage(self):
        return self._app.load_montage()

    def best_moments(self, paths=None):
        """Черновик монтажа из лучших моментов: из выбранных клипов или, если paths нет, из последнего вечера.
        Возвращает {"pieces": [{path, name, a, b}], "clips": сколько просмотрено, "from": начало вечера}."""
        app = self._app
        if not app.ffmpeg:
            return {"pieces": [], "clips": 0, "from": 0}
        clips = app.library.list()
        if paths is None:
            clips = moments.evening(clips)
        else:
            wanted = {str(p) for p in paths}
            clips = sorted((c for c in clips if c["path"] in wanted), key=lambda c: c["mtime"])

        def duration(path):
            return (self.clip_info(path) or {}).get("duration") or 0

        def wave(path, count):
            found = clip_tools.wave_peaks(app.ffmpeg, path, os.path.join(cache_dir(), "waves"), count)
            return found["peaks"] if found else None

        pieces = moments.collect(clips, duration, wave,
                                 lambda done, total: app.push("moments", {"done": done, "total": total}))
        return {"pieces": pieces, "clips": len(clips), "from": clips[0]["mtime"] if clips else 0}

    def save_montage(self, data):
        """Монтаж сохраняется между запусками программы: {"pieces", "opts"}."""
        clean = self._app.clean_montage(data, self._app.allowed)
        clean["opts"] = self._app.montage_opts(clean["opts"])
        try:
            tmp = self._app.montage_path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(clean, f, ensure_ascii=False)
            os.replace(tmp, self._app.montage_path)
        except OSError:
            return False
        return True

    def pick_music(self):
        """Выбрать музыку для монтажа: {"path", "name"}, {"error"} или None, если передумали."""
        import webview
        types = ("Музыка (%s)" % ";".join("*" + e for e in clip_tools.MUSIC_EXT), "Все файлы (*.*)")
        try:
            result = self._app.window.create_file_dialog(webview.OPEN_DIALOG, file_types=types)
        except Exception:
            try:
                result = self._app.window.create_file_dialog(webview.OPEN_DIALOG)
            except Exception:
                result = None
        if not result:
            return None
        path = os.path.abspath(result[0] if isinstance(result, (list, tuple)) else result)
        if not self._app.ffmpeg or not clip_tools.audio_tracks(self._app.ffmpeg, path):
            return {"error": "В этом файле нет звука — выберите mp3, wav, m4a, ogg или flac."}
        self._app.music.add(path)
        return {"path": path, "name": os.path.splitext(os.path.basename(path))[0]}

    def music_url(self, path):
        """Адрес музыки для просмотра монтажа (пусто — файла нет)."""
        return self._app.media.allow(path) if path in self._app.music and os.path.isfile(path) else ""

    def add_videos(self):
        """«Добавить видео…»: выбрать файлы на компьютере (их можно и просто перетащить в окно)."""
        import webview
        types = ("Видео (*.mp4;*.mkv;*.mov;*.webm;*.avi;*.m4v;*.ts;*.flv;*.wmv)", "Все файлы (*.*)")
        try:
            result = self._app.window.create_file_dialog(webview.OPEN_DIALOG, allow_multiple=True, file_types=types)
        except Exception:
            try:
                result = self._app.window.create_file_dialog(webview.OPEN_DIALOG, allow_multiple=True)
            except Exception:
                result = None
        return self._app.add_external(list(result or []))

    def clip_tracks(self, path):
        """Звуковые дорожки клипа — для галочек в окне клипа."""
        if not (self._app.library.inside(path) and os.path.isfile(path) and self._app.ffmpeg):
            return []
        return clip_tools.audio_tracks(self._app.ffmpeg, path)

    # ---- своя полоса заголовка
    def win_state(self):
        return {"maximized": winutil.is_maximized(self._app.hwnd())}

    def win_drag(self, edge="move"):
        return winutil.begin_drag(self._app.hwnd(), edge, min_size=(940, 620))

    def win_minimize(self):
        winutil.minimize(self._app.hwnd())
        return True

    def win_maximize(self):
        return {"maximized": winutil.toggle_maximize(self._app.hwnd())}

    def win_close(self):
        """Крестик: как у обычного окна — в трей (если он есть), иначе выход."""
        app = self._app
        if app.tray is not None and not app.quitting:
            try:
                app.window.hide()
                app.visible = False
                return True
            except Exception:
                pass
        threading.Thread(target=app.quit, daemon=True).start()
        return True

    def set_fullscreen(self, on):
        """Плеер в окне клипа развернули на весь экран (или свернули) — окно программы следует за ним."""
        on = bool(on)
        if on != getattr(self, "_fullscreen", False) and self._app.window is not None:
            self._fullscreen = on
            self._app.window.toggle_fullscreen()
        return on

    def clip_track_urls(self, path):
        """Адреса отдельных звуковых дорожек (без общей) — чтобы в окне клипа было слышно только включённые."""
        if not (self._app.library.inside(path) and os.path.isfile(path) and self._app.ffmpeg):
            return []
        files = clip_tools.split_tracks(self._app.ffmpeg, path, os.path.join(cache_dir(), "tracks"))
        return [self._app.media.allow(f) for f in files]

    def clip_track_fx(self, path, track, fx):
        """Адрес дорожки голоса с эффектами (ИИ-шумодав, компрессор, тембр) — послушать в окне клипа до сохранения.
        Пустая строка — не получилось; без эффектов — исходная дорожка."""
        if not (self._app.library.inside(path) and os.path.isfile(path) and self._app.ffmpeg):
            return ""
        folder = os.path.join(cache_dir(), "tracks")
        files = clip_tools.split_tracks(self._app.ffmpeg, path, folder)
        try:
            src = files[int(track) - 1]
            return self._app.media.allow(clip_tools.fx_track(self._app.ffmpeg, src, folder, fx))
        except (IndexError, TypeError, ValueError, OSError, subprocess.SubprocessError, clip_tools.Fail) as exc:
            self._app.recorder._log("эффекты голоса для просмотра: %s" % exc)
            return ""

    def clip_action(self, path, action, start=None, end=None, tracks=None, segments=None, channel=None, crop=None):
        """action: trim — сохранить обрезку, compress — сжать под лимит, send — отправить в Discord,
        vertical — вертикальное видео 9:16 (crop — где полоса: 0 слева … 1 справа), gif — GIF из отрезка,
        link — загрузить в своё хранилище и скопировать ссылку.
        segments — оставленные куски [[начало, конец], ...]; если их несколько, они склеиваются.
        channel — ссылка вебхука канала (из настроек). Возвращает номер работы в очереди или 0."""
        if not (self._app.library.inside(path) and os.path.isfile(path)):
            return 0
        if action == "send" and channel and channel != self._app.cfg["discord_channel"]:
            self._app.cfg.update({"discord_channel": str(channel)})   # в следующий раз — тот же канал
        try:
            segments = [[float(a), float(b)] for a, b in (segments or [])][:80]
        except (TypeError, ValueError):
            segments = []
        return self._app.tools.start(path, action, start, end, clip_tools.clean_tracks(tracks), segments, self._app.gate_for(path), channel, crop)

    def send_clips(self, paths, channel=None):
        """Отправить несколько клипов целиком в один канал — каждый встаёт в очередь. [{id, path}]."""
        jobs = []
        for path in list(paths or [])[:50]:
            job = self.clip_action(str(path), "send", channel=channel)
            if job:
                jobs.append({"id": job, "path": str(path)})
        return jobs

    def clip_jobs(self):
        """Идущие и ждущие работы (для панели отправок после перезагрузки окна)."""
        return self._app.tools.jobs()

    def webhook_name(self, url):
        """Имя вебхука — подсказка для названия канала в настройках."""
        return clip_tools.webhook_name(str(url or ""))

    def discord_bot(self, token=None):
        """Серверы и каналы бота Discord. token — новый токен (запоминается); None — сохранённый.
        {"name", "invite", "servers": [...]} или {"error": текст}."""
        if token is not None:
            token = str(token).strip()
            if token != self._app.cfg["discord_bot_token"]:
                self._app.cfg.update({"discord_bot_token": token})
        try:
            info = discord_bot.overview(self._app.cfg["discord_bot_token"])
        except discord_bot.BotError as exc:
            return {"error": str(exc)}
        if info.get("id") and not str(self._app.cfg["discord_app_id"] or "").strip():
            # статус «Играет в …» — от имени этого же бота: отдельное приложение заводить не нужно
            self._app.cfg.update({"discord_app_id": info["id"]})
            threading.Thread(target=self._app.update_presence, daemon=True).start()
        return info

    def discord_bot_add(self, channel_id, name=""):
        """Добавить канал сервера в список каналов отправки (вебхук берётся готовый или создаётся).
        {"url", "name", "channels"} или {"error": текст}."""
        try:
            url = discord_bot.channel_webhook(self._app.cfg["discord_bot_token"], channel_id)
        except discord_bot.BotError as exc:
            return {"error": str(exc)}
        current = clip_tools.channels(self._app.cfg)
        name = str(name or "").strip() or "Канал %d" % (len(current) + 1)
        if not any(c["url"] == url for c in current):
            current.append({"name": name, "url": url})
        self._app.cfg.update({"discord_channels": json.dumps(current, ensure_ascii=False), "discord_webhook": current[0]["url"]})
        return {"url": url, "name": name, "channels": self._app.cfg["discord_channels"]}

    def clip_strip(self, path):
        """Полоса кадров для шкалы в окне клипа и для кусков на дорожке монтажа."""
        if not (self._app.allowed(path) and os.path.isfile(path) and self._app.ffmpeg):
            return None
        return clip_tools.film_strip(self._app.ffmpeg, path, os.path.join(cache_dir(), "strips"))

    def clip_wave(self, path):
        """Звуковая волна для шкалы в окне клипа: громкость по времени, 0..1."""
        if not (self._app.allowed(path) and os.path.isfile(path) and self._app.ffmpeg):
            return None
        return clip_tools.wave_peaks(self._app.ffmpeg, path, os.path.join(cache_dir(), "waves"))

    def montage(self, pieces, opts=None):
        """Склеить куски разных клипов в один ролик. pieces = [{path, start, end, tracks, speed, zoom, cx, cy}]. Ролик ложится
        в папку первого клипа под именем «Монтаж <дата>»."""
        clean = []
        for p in list(pieces or [])[:80]:
            try:
                path = str(p["path"])
                if not (self._app.allowed(path) and os.path.isfile(path)):
                    return False
                tracks = p.get("tracks")
                piece = {"path": path, "start": float(p["start"]), "end": float(p["end"]),
                         "tracks": clip_tools.clean_tracks(tracks),
                         "gate": self._app.gate_for(path) if self._app.library.inside(path) else None}
                piece.update(clip_tools.clean_piece_fx(p))
                clean.append(piece)
            except (KeyError, TypeError, ValueError):
                return False
        if not clean:
            return False
        # ролик — рядом с первым клипом; если первый кусок — видео с компьютера, то в папку клипов
        first = clean[0]["path"]
        folder = os.path.dirname(first) if self._app.library.inside(first) else self._app.cfg.clips_dir()
        out = os.path.join(folder, "Монтаж %s.mp4" % time.strftime("%Y-%m-%d %H-%M-%S"))
        return self._app.tools.montage(clean, clip_tools.unique(out), self._app.montage_opts(opts))

    def cancel_job(self, job_id=None):
        return self._app.tools.cancel(int(job_id) if job_id else None)

    def open_clip(self, path):
        if self._app.library.inside(path) and os.path.isfile(path):
            winutil.open_path(path)
            return True
        return False

    def reveal_clip(self, path):
        if self._app.library.inside(path) and os.path.isfile(path):
            winutil.reveal(path)
            return True
        return False

    def copy_text(self, text):
        """Положить текст (ссылку на клип) в буфер обмена."""
        return winutil.copy_text_to_clipboard(str(text or "")[:2000])

    def cloud_check(self):
        """Проверить, куда загружаются ссылки (catbox.moe или своё хранилище): {"ok": True, "link"} или {"ok": False, "error"}."""
        s = cloud.target(self._app.cfg)
        if not s:
            own = self._app.cfg["cloud_service"] == "own"
            return {"ok": False, "error": "Заполните все поля выше." if own else "Выберите, куда загружать клипы."}
        try:
            return {"ok": True, "link": cloud.check(s, os.path.join(cache_dir(), "tmp"))}
        except cloud.CloudError as exc:
            return {"ok": False, "error": str(exc)}

    def copy_clip(self, path):
        if self._app.library.inside(path) and os.path.isfile(path):
            return winutil.copy_file_to_clipboard(path)
        return False

    def delete_clip(self, path):
        return self._app.trash.put(path)

    def list_trash(self):
        """Удалённые клипы, которые ещё можно вернуть."""
        return self._app.trash.list()

    def trash_summary(self):
        return self._app.trash.summary()

    def restore_clips(self, idents):
        """Вернуть клипы из корзины на прежнее место. Возвращает, сколько вернулось."""
        return sum(1 for ident in list(idents or [])[:5000] if self._app.trash.restore(ident))

    def empty_trash(self, idents=None):
        """Удалить насовсем: выбранное или всё (None)."""
        count, freed = self._app.trash.empty(None if idents is None else list(idents)[:5000])
        return {"count": count, "bytes": freed}

    def set_favorite(self, path, value):
        return self._app.library.set_favorite(path, value)

    def set_tags(self, path, tags):
        return self._app.library.set_tags(path, tags)

    def set_label(self, path, text):
        """Своя подпись на превью одного клипа."""
        return self._app.library.set_label(path, text)

    def rename_game(self, name, title):
        """Своё название игры для всех её клипов и новых тоже; пустое — как определила программа."""
        return games.rename(str(name or "")[:80], str(title or ""))

    def cleanup_preview(self, days, gigabytes):
        """Сколько клипов уйдёт в корзину при таких настройках автоочистки."""
        try:
            plan = self._app.library.cleanup_plan(int(days), int(gigabytes))
        except Exception:
            plan = []
        return {"count": len(plan), "bytes": sum(c["size"] for c in plan)}

    def delete_clips(self, paths):
        """Удалить сразу несколько клипов. Возвращает, сколько удалено."""
        return sum(1 for path in list(paths or [])[:5000] if self.delete_clip(path))

    def set_favorites(self, paths, value):
        return sum(1 for path in list(paths or [])[:5000] if self._app.library.set_favorite(path, value))

    def syv_state(self):
        """Состояние Steal Your Voice (для настроек): запущена ли панель и какие в ней пресеты."""
        self._app.syv.refresh(wait=True)
        return self._app.syv.state

    def set_voices_off(self, path, names):
        """Выключить в клипе друзей из Discord (их фразы приглушаются)."""
        return self._app.library.set_voices_off(path, names)

    def set_voices_vol(self, path, levels):
        """Громкость друзей из Discord в клипе: {имя: 0..2} (их фразы тише или громче)."""
        return self._app.library.set_voices_vol(path, levels)

    def set_markers(self, path, seconds):
        """Отметки в клипе — из окна клипа (поставить, убрать)."""
        return self._app.library.set_markers(path, seconds)

    def rename_clip(self, path, new_name):
        return self._app.library.rename(path, new_name or "")

    def pick_sound(self, event):
        """Выбрать свой файл для сигнала."""
        import webview
        if event not in SOUND_EVENTS:
            return self.get_settings()
        types = ("Звук (*.wav;*.mp3;*.ogg;*.flac;*.m4a;*.opus)", "Все файлы (*.*)")
        try:
            result = self._app.window.create_file_dialog(webview.OPEN_DIALOG, file_types=types)
        except Exception:
            try:
                result = self._app.window.create_file_dialog(webview.OPEN_DIALOG)
            except Exception:
                result = None
        if result:
            path = result[0] if isinstance(result, (list, tuple)) else result
            self._app.cfg.update({"sound_" + event: path})
            self._app.sounds.play(event, force=True)
        return self.get_settings()

    def test_sound(self, event):
        self._app.sounds.play(event, force=True)
        return True

    def pick_folder(self):
        """Выбрать папку для клипов (на любом диске). Возвращает то же, что set_clips_dir, или None — если отменили."""
        import webview
        try:
            result = self._app.window.create_file_dialog(webview.FOLDER_DIALOG, directory=self._app.cfg.clips_dir())
        except Exception:
            try:
                result = self._app.window.create_file_dialog(webview.FOLDER_DIALOG)
            except Exception:
                result = None
        if not result:
            return None
        folder = result[0] if isinstance(result, (list, tuple)) else result
        return self.set_clips_dir(folder)

    def list_drives(self):
        """Диски компьютера — чтобы одним нажатием сохранять клипы на другой диск."""
        current = os.path.splitdrive(os.path.realpath(self._app.cfg.clips_dir()))[0].upper()
        out = []
        for d in winutil.drives():
            d["current"] = d["root"][:2].upper() == current
            d["target"] = storage.resolve_target(d["root"])
            out.append(d)
        return out

    def use_drive(self, root):
        """Сохранять клипы на этот диск — в папку MidnightClips в его корне."""
        return self.set_clips_dir(root)

    def use_default_folder(self):
        return self.set_clips_dir(default_clips_dir())

    def set_clips_dir(self, folder):
        """Сменить папку клипов. Ответ: {ok, error, settings, old, old_count, old_bytes} — по old_count
        интерфейс предлагает перенести уже сохранённые клипы."""
        app = self._app
        if app.mover.busy:
            return {"ok": False, "error": "Сначала дождитесь, пока закончится перенос клипов.", "settings": self.get_settings()}
        target = storage.resolve_target(folder)
        error = storage.check_writable(target)
        if error:
            return {"ok": False, "error": error, "settings": self.get_settings()}
        old = app.cfg.clips_dir()
        if storage.same(old, target):
            if app.cfg.clips_dir_missing:   # выбрали ту же папку, а она снова доступна
                app.cfg.update({"clips_dir": "" if storage.same(target, default_clips_dir()) else target})
            return {"ok": True, "error": "", "settings": self.get_settings(), "old": "", "old_count": 0, "old_bytes": 0}
        if storage.inside(old, target):
            return {"ok": False, "error": "Новая папка не может содержать старую — выберите другую.", "settings": self.get_settings()}
        app.cfg.update({"clips_dir": "" if storage.same(target, default_clips_dir()) else target})
        threading.Thread(target=app.run_cleanup, daemon=True).start()
        info = storage.summary(old, skip=target if storage.inside(target, old) else None)
        return {"ok": True, "error": "", "settings": self.get_settings(), "old": old,
                "old_count": info["count"], "old_bytes": info["bytes"]}

    def move_clips(self, old):
        """Перенести клипы из прежней папки в текущую (в фоне, ход — событиями move / move_done)."""
        app = self._app
        new = app.cfg.clips_dir()
        if not old or not os.path.isdir(old) or storage.same(old, new) or storage.inside(old, new):
            return False
        return app.mover.start(old, new)

    def cancel_move(self):
        self._app.mover.cancel()
        return True

    def open_discord_invite(self, url):
        """Открыть в браузере ссылку приглашения бота на сервер (только адреса discord.com/oauth2)."""
        url = str(url or "")
        if not url.startswith("https://discord.com/oauth2/authorize?"):
            return False
        import webbrowser
        return bool(webbrowser.open(url))

    def open_clips_folder(self):
        winutil.open_path(self._app.cfg.clips_dir())
        return True

    def open_log(self):
        path = self._app.log_path
        if not os.path.isfile(path):
            open(path, "a").close()
        winutil.open_path(path)
        return True


def main():
    winutil.quiet_errors()
    winutil.set_dpi_aware()
    winutil.precise_timers()
    if not winutil.single_instance():
        winutil.message_box("MidnightClips уже запущен — значок в трее, возле часов.")
        return
    import webview

    app = App()
    if app.cfg["autostart"]:
        winutil.set_autostart(True)  # обновить путь, если программу перенесли
    minimized = "--minimized" in sys.argv
    app.visible = not minimized
    app.api = Api(app)
    app.window = webview.create_window(
        "MidnightClips", os.path.join(app.res, "ui", "index.html"), js_api=app.api,
        width=1180, height=760, min_size=(940, 620), background_color="#FFE100",
        hidden=minimized, frameless=True, easy_drag=False)   # полоса заголовка — своя, в стиле программы
    app.window.events.closing += app.on_closing
    webview.start(app.on_start)
    app.shutdown()
    os._exit(0)  # фоновые потоки (трей, уведомления) не должны держать процесс


if __name__ == "__main__":
    main()
