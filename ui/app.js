"use strict";

// ---------------------------------------------------------------- связь с программой
// В самой программе методы даёт pywebview. Если открыть index.html просто в браузере,
// включается демо-режим с выдуманными клипами — удобно править оформление.

const demo = {
  presets: [["Слабый компьютер", 720, 30, 6, 30], ["Для Discord", 720, 60, 6, 30], ["Стандарт", 1080, 60, 12, 60], ["Высокое качество", 0, 60, 20, 60],
    ["Плавность", 0, 120, 50, 60], ["Долгие моменты", 1080, 30, 12, 600]].map((p) => ({ name: p[0], builtin: true, height: p[1], fps: p[2], bitrate_mbps: p[3], buffer_seconds: p[4] }))
    .concat([{ name: "Рейды", builtin: false, height: 1440, fps: 90, bitrate_mbps: 30, buffer_seconds: 120 }]),
  settings: {
    clips_dir: "", clips_dir_resolved: "C:\\Users\\you\\Videos\\MidnightClips", buffer_enabled: true,
    buffer_seconds: 60, fps: 60, height: 0, bitrate_mbps: 12, monitor: 0, encoder: "auto", capture: "auto",
    audio: true, mic: "", audio_offset_ms: 0, hotkey_clip: "Alt+F10", hotkey_record: "Alt+F9", hotkey_overlay: "Alt+Z", hotkey_marker: "Alt+F6", hotkey_clip_a: "Alt+F8", clip_a_seconds: 30, hotkey_clip_b: "Alt+F7", clip_b_seconds: 15, hotkey_clip_after: "Alt+F11", clip_after_seconds: 15,
    folder_per_game: true, sound: true, toast: true, autostart: false, auto_update: true, discord_webhook: "https://discord.com/api/webhooks/1/demo", discord_channels: '[{"name": "клипы", "url": "https://discord.com/api/webhooks/1/demo"}, {"name": "мемы", "url": "https://discord.com/api/webhooks/2/demo"}]', discord_channel: "", discord_limit_mb: 10, discord_presence: true, presence_note: "показывается", intro: true, shinri_id: "", intro_note: "в заставке — Северный Коготь", cloud_mode: "big", cloud_service: "", cloud_endpoint: "https://0123abcd.r2.cloudflarestorage.com", cloud_bucket: "clips", cloud_key_id: "a1b2c3d4e5", cloud_secret: "demo-secret", cloud_region: "", cloud_public_url: "https://pub-demo.r2.dev", cleanup_days: 0, cleanup_gb: 0, trash_days: 30, capture_target: "game", window_exe: "p3r.exe", app_volumes: '{"discord.exe": {"on": true, "vol": 60}}', audio_mode: "apps", mic_on: true, separate_tracks: true, mic: "Voicemeeter Out B2 (VB-Audio Voicemeeter VAIO)", clean_voice: true, syv_mic_device: "Микрофон (Fifine K669)", game_include: "", game_exclude: "", cursor: true, preset_record: "Высокое качество", buffer_storage: "auto", rec_volume_system: 60, rec_volume_mic: 100, indicator: true, indicator_corner: "tl", sound_volume: 100, sound_saved: "C:\\Sounds\\velvet.mp3", sound_rec_on: "", sound_rec_off: "", sound_error: "",
  },
  clips: [
    ["P3R 2026-11-12 21-40-03", "P3R", 60, 88e6, 0], ["P3R 2026-11-12 21-12-47", "P3R", 60, 91e6, 0],
    ["hl2 запись 2026-11-11 19-05-10", "hl2", 754, 1.1e9, 1], ["Тройное убийство", "cs2", 30, 44e6, 0],
    ["cs2 2026-11-10 23-58-31", "cs2", 30, 46e6, 0], ["Рабочий стол 2026-11-09 14-02-00", "Рабочий стол", 15, 9e6, 0],
    ["firefox 2026-11-08 23-27-14", "firefox", 61, 307e6, 0], ["DyingLightGame_x64_rwdi 2026-11-07 22-10-05", "DyingLightGame_x64_rwdi", 60, 120e6, 0],
  ].map((c, i) => ({ path: "demo" + i, name: c[0], game: c[1], duration: c[2], size: c[3], recording: !!c[4], mtime: Date.now() / 1000 - i * 5400,
    favorite: i === 0 || i === 3, markers: i === 0 ? [5.5, 18.2, 33] : [],
    voices: i === 0 ? [{ name: "Вася", s: 2, e: 4.5 }, { name: "Петя", s: 6, e: 9 }, { name: "Вася", s: 12, e: 13.2 }, { name: "Петя", s: 12.8, e: 16 }, { name: "Вася", s: 24, e: 29 }] : [],
    shown_game: ["P3R", "", "", "", "", "", "", "Dying Light 2"][i], desk: i === 2 || i === 5 || i === 6,
    show: i === 6 ? "Невероятные приключения ДжоДжо" : "", people: i === 2 ? ["Вася", "Петя", "Лёша"] : i === 6 ? ["Мама Максима"] : [],
    title: i === 7 ? "Dying Light 2 2026-11-07 22-10-05" : "", game_title: i === 7 ? "Dying Light 2" : "",
    voices_off: i === 0 ? ["Вася"] : [], voices_vol: i === 0 ? { "Петя": 0.4 } : {}, tags: [["босс"], [], [], ["эйс", "смешное"], ["эйс"], [], [], []][i] })),
};
demo.trash = [];
const demoApi = {
  get_state: async () => ({ state: "on", message: "", encoder: "NVIDIA NVENC", capture: "Desktop Duplication", audio_note: "", window_active: true, buffer_in_memory: true, buffer_mb: 99, fps_real: 59.8, fps_target: 60, slow: false, fallback: false, recording: !!demo.rec, hotkeys: { clip: true, record: true }, version: "демо", update: { status: "ready", latest: "0.1.7", current: "0.1.5", message: "" } }),
  get_settings: async () => Object.assign(demo.settings, { clips_free: 412e9, moving: false }),
  presence_status: async () => demo.settings.presence_note,
  syv_state: async () => ({ ok: true, connected: true, muted: false, fx: false, fxVoice: "ДЕМОН", presets: ["ЧИСТЫЙ", "СТРИМ", "СЫРОЙ", "Гирсешен"], active: "СТРИМ" }),
  list_drives: async () => [
    { root: "C:\\", label: "Windows", free: 84e9, total: 512e9, removable: false, network: false, current: !demo.settings.clips_dir },
    { root: "D:\\", label: "Игры", free: 1.2e12, total: 2e12, removable: false, network: false, current: demo.settings.clips_dir.startsWith("D") },
    { root: "E:\\", label: "", free: 30e9, total: 64e9, removable: true, network: false, current: demo.settings.clips_dir.startsWith("E") },
  ],
  use_drive: async (root) => {
    const old = demo.settings.clips_dir_resolved;
    Object.assign(demo.settings, { clips_dir: root + "MidnightClips", clips_dir_resolved: root + "MidnightClips" });
    return { ok: true, error: "", settings: demo.settings, old, old_count: demo.clips.length, old_bytes: 1.4e9 };
  },
  use_default_folder: async () => demoApi.use_drive("C:\\Users\\you\\Videos\\"),
  pick_folder: async () => demoApi.use_drive("D:\\Клипы\\"),
  move_clips: async () => {
    let n = 0;
    const timer = setInterval(() => {
      n += 7;
      window.onBackendEvent("move", { percent: Math.min(n, 100), name: "P3R 2026-11-12 21-40-03.mp4" });
      if (n >= 100) { clearInterval(timer); window.onBackendEvent("move_done", { ok: true, moved: 6, failed: 0, text: "Клипы перенесены: 6" }); }
    }, 200);
    return true;
  },
  set_settings: async (v) => Object.assign(demo.settings, v),
  get_options: async () => ({ monitors: ["Монитор 1 — 2560×1440 (основной)", "Монитор 2 — 1920×1080"], mics: ["Микрофон (USB Audio)"] }),
  list_clips: async () => demo.clips,
  gallery_art: async (names, games) => {
    const pic = (hue, text) => "data:image/svg+xml," + encodeURIComponent(`<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 96 96'><rect width='96' height='96' fill='hsl(${hue},60%,45%)'/><text x='48' y='66' font-size='52' text-anchor='middle' fill='white'>${text}</text></svg>`);
    const people = Object.fromEntries(names.map((n, i) => [n, { id: n === "Лёша" ? "" : String(i + 1), image: n === "Лёша" ? "" : pic(i * 97, "☺") }]));
    return { people, games: Object.fromEntries(Object.keys(games).map((g, i) => [g, /firefox|стол|ДжоДжо/.test(g) ? "" : /^(hl2|Half)/.test(g) ? pic(30, "λ") : pic(i * 61 + 200, "★")])) };
  },
  clip_wave: async () => ({ peaks: Array.from({ length: 800 }, (_, i) => Math.max(0, Math.min(1, 0.35 + 0.25 * Math.sin(i / 17) + (i % 97 < 6 ? 0.5 : 0)
    + ((i > 230 && i < 262) || (i > 540 && i < 590) ? 0.4 : 0) + Math.random() * 0.15))) }),   // выстрелы и два места, где кричали
  get_thumb: async (path) => {
    const hue = (parseInt(path.slice(4), 10) * 67) % 360;
    const svg = `<svg xmlns='http://www.w3.org/2000/svg' width='400' height='225'><rect width='400' height='225' fill='hsl(${hue},45%,28%)'/><circle cx='300' cy='70' r='90' fill='hsl(${hue + 40},60%,45%)'/><rect y='150' width='400' height='75' fill='hsl(${hue},40%,16%)'/></svg>`;
    return { image: "data:image/svg+xml," + encodeURIComponent(svg), duration: null };
  },
  save_clip: async () => { setTimeout(() => window.onBackendEvent("saving", {}), 50); setTimeout(() => window.onBackendEvent("saved", { kind: "clip", path: "Клип.mp4" }), 900); },
  toggle_record: async () => { demo.rec = !demo.rec; window.onBackendEvent("state", { state: "on", encoder: "NVIDIA NVENC", capture: "Desktop Duplication", recording: demo.rec, recording_since: Date.now() / 1000 }); },
  rename_clip: async (p, n) => { Object.assign(demo.clips.find((c) => c.path === p), { name: n, title: "" }); return p; },
  delete_clip: async (p) => (await demoApi.delete_clips([p])) === 1,
  copy_clip: async () => true,
  pick_sound: async () => demo.settings,
  get_presets: async () => demo.presets,
  list_windows: async () => [{ exe: "p3r.exe", title: "Persona 3 Reload" }, { exe: "chrome.exe", title: "YouTube — Google Chrome" }],
  list_audio_apps: async () => ["chrome.exe", "discord.exe", "p3r.exe", "spotify.exe"],
  save_preset: async (name) => { demo.presets.push({ name, builtin: false, height: demo.settings.height, fps: demo.settings.fps, bitrate_mbps: demo.settings.bitrate_mbps, buffer_seconds: demo.settings.buffer_seconds }); return ""; },
  delete_preset: async (name) => { demo.presets = demo.presets.filter((p) => p.name !== name); return true; },
  delete_clips: async (paths) => {
    demo.clips.filter((c) => paths.includes(c.path)).forEach((c) => demo.trash.unshift({ id: c.path, path: c.path, name: c.name, title: c.title || c.name, size: c.size,
      mtime: c.mtime, deleted: Date.now() / 1000, left: 30, favorite: c.favorite, tags: c.tags, markers: c.markers.length, game_title: c.game_title, clip: c }));
    demo.clips = demo.clips.filter((c) => !paths.includes(c.path));
    return paths.length;
  },
  list_trash: async () => demo.trash,
  trash_summary: async () => ({ count: demo.trash.length, bytes: demo.trash.reduce((sum, t) => sum + t.size, 0) }),
  restore_clips: async (ids) => {
    demo.trash.filter((t) => ids.includes(t.id)).forEach((t) => demo.clips.push(t.clip));
    demo.clips.sort((x, y) => y.mtime - x.mtime);
    demo.trash = demo.trash.filter((t) => !ids.includes(t.id));
    return ids.length;
  },
  empty_trash: async (ids) => {
    const gone = demo.trash.filter((t) => !ids || ids.includes(t.id));
    demo.trash = demo.trash.filter((t) => !gone.includes(t));
    return { count: gone.length, bytes: gone.reduce((sum, t) => sum + t.size, 0) };
  },
  best_moments: async (paths) => {
    const from = demo.clips.filter((c) => (paths ? paths.includes(c.path) : true) && c.duration).slice(0, 5).reverse();
    return { pieces: from.map((c) => ({ path: c.path, name: c.name, a: Math.max(0, c.duration - 14), b: c.duration })), clips: from.length, from: from.length ? from[0].mtime : 0 };
  },
  set_favorites: async (paths, v) => { demo.clips.forEach((c) => { if (paths.includes(c.path)) c.favorite = v; }); return paths.length; },
  set_tags: async (p, tags) => { demo.clips.find((c) => c.path === p).tags = tags; return true; },
  set_label: async (p, text) => { demo.clips.find((c) => c.path === p).label = text; return true; },
  rename_game: async (name, title) => {
    demo.clips.forEach((c) => {
      if (c.shown_game === name || c.game_title === name || (!c.shown_game && c.game === name)) Object.assign(c, { shown_game: title, game_title: title });
    });
    return true;
  },
  cleanup_preview: async (days, gb) => ({ count: days || gb ? 3 : 0, bytes: 1.25e9 }),
  media_url: async () => window.DEMO_VIDEO || "",
  pick_music: async () => ({ path: "C:\\Music\\Backside of the TV.mp3", name: "Backside of the TV" }),
  music_url: async () => window.DEMO_MUSIC || "",
  clip_tracks: async () => ["Всё вместе", "Микрофон", "Голос без эффекта", "Игра", "Discord", "Остальное"],
  set_voices_off: async () => true,
  set_voices_vol: async () => true,
  clip_track_urls: async () => window.DEMO_TRACKS || [],
  clip_track_fx: async (p, n) => (window.DEMO_TRACKS || [])[n - 1] || "",
  set_fullscreen: async (on) => on,
  clip_action: async (p, action, a, b, t, parts, channel) => demoJob(p, action, channel),
  send_clips: async (paths, channel) => paths.map((p) => ({ id: demoJob(p, "send", channel), path: p })),
  clip_jobs: async () => [],
  webhook_name: async () => "клипы-" + Math.floor(Math.random() * 90 + 10),
  discord_bot: async (token) => {
    if (token !== null && token !== undefined) demo.settings.discord_bot_token = token;
    if (!demo.settings.discord_bot_token) return { error: "Вставьте токен бота." };
    const known = channelsList().map((c) => c.url);
    return { name: "MidnightBot", invite: "https://discord.com/oauth2/authorize?client_id=1&scope=bot&permissions=536871936",
      servers: [{ id: "1", name: "Наш сервер", error: "", channels: [{ id: "11", name: "клипы", url: known[0] || "" }, { id: "12", name: "мемы", url: "" }, { id: "13", name: "общий", url: "" }] },
        { id: "2", name: "Чужой сервер", error: "У бота нет права «Управлять вебхуками» на этом сервере — каналы видно, но добавить их не выйдет.", channels: [{ id: "21", name: "general", url: "" }] }] };
  },
  discord_bot_add: async (id, name) => {
    const list = channelsList(), url = "https://discord.com/api/webhooks/" + id + "/demo";
    if (!list.some((c) => c.url === url)) list.push({ name, url });
    demo.settings.discord_channels = JSON.stringify(list);
    return { url, name, channels: demo.settings.discord_channels };
  },
  open_discord_invite: async () => true,
  copy_text: async () => true,
  cloud_check: async () => (demo.settings.cloud_public_url ? { ok: true } : { ok: false, error: "Вставьте публичный адрес корзины." }),
  cancel_job: async (id) => { demoCancel.add(id); return true; },
};
let demoJobs = 0;
const demoCancel = new Set();
function demoJob(p, action, channel) {
  const id = ++demoJobs;
  const clip = demo.clips.find((c) => c.path === p);
  const ch = channelsList().find((c) => c.url === channel) || channelsList()[0] || { name: "" };
  const base = { id, action, name: clip ? clip.name : p, channel: action === "send" ? ch.name : action === "link" ? "ссылка" : "" };
  let n = 0;
  const timer = setInterval(() => {
    n += 10;
    if (demoCancel.has(id)) { clearInterval(timer); window.onBackendEvent("job_done", { ...base, ok: false, text: "Отменено.", path: "" }); return; }
    window.onBackendEvent("job", { ...base, stage: action === "send" && n > 60 ? "Отправляю в Discord…" : "Сжимаю до 10 МБ…", percent: action === "send" && n > 60 ? null : n });
    if (n >= 100 && action === "link") { clearInterval(timer); window.onBackendEvent("job_done", { ...base, ok: true, path: "", link: "https://pub-demo.r2.dev/clips/2026-12/a1b2c3d4e5-demo.mp4", text: "Ссылка скопирована — вставьте её в чат (Ctrl+V)" }); return; }
    if (n >= 100) { clearInterval(timer); window.onBackendEvent("job_done", { ...base, ok: id % 4 !== 0, text: id % 4 ? (action === "send" ? "Клип отправлен в «" + ch.name + "»" : "Готово (демо)") : "Discord просит подождать — слишком много отправок подряд.", path: "" }); }
  }, 400);
  return id;
}
const api = new Proxy({}, {
  get: (_t, name) => (...args) => {
    const real = window.pywebview && window.pywebview.api && window.pywebview.api[name];
    if (real) return real(...args);
    return demoApi[name] ? demoApi[name](...args) : Promise.resolve(true);
  },
});

// ---------------------------------------------------------------- мелочи

const $ = (id) => document.getElementById(id);
let settings = {};
let clips = [];
let gameFilter = "";
let favOnly = false;
let tagFilter = "";
let friendFilter = "";
let shownClips = [];
const picked = new Set();   // пути выбранных клипов
let recSince = null;

function flash(text, isError) {
  const el = document.createElement("div");
  el.className = "flash" + (isError ? " is-error" : "");
  el.textContent = text;
  $("flashes").appendChild(el);
  setTimeout(() => el.remove(), isError ? Math.max(6000, text.length * 90) : 3200);   // длинную ошибку нужно успеть прочитать
}

function fmtDuration(sec) {
  if (sec == null) return "";
  sec = Math.round(sec);
  const m = Math.floor(sec / 60), s = sec % 60;
  return (m >= 60 ? Math.floor(m / 60) + ":" + String(m % 60).padStart(2, "0") : m) + ":" + String(s).padStart(2, "0");
}
function fmtSize(bytes) {
  return bytes >= 1e9 ? (bytes / 1073741824).toFixed(1).replace(".", ",") + " ГБ" : Math.max(1, Math.round(bytes / 1048576)) + " МБ";
}
function fmtDate(ts) {
  const d = new Date(ts * 1000), now = new Date();
  const time = d.toLocaleTimeString("ru-RU", { hour: "2-digit", minute: "2-digit" });
  if (d.toDateString() === now.toDateString()) return "сегодня, " + time;
  if (d.toDateString() === new Date(now.getFullYear(), now.getMonth(), now.getDate() - 1).toDateString()) return "вчера, " + time;
  const year = d.getFullYear() === now.getFullYear() ? "" : " " + d.getFullYear();   // год — только у прошлогодних
  return d.toLocaleDateString("ru-RU", { day: "numeric", month: "long" }) + year + ", " + time;
}
function fmtBuffer(sec) {
  return sec >= 60 ? "последние " + sec / 60 + " мин" : "последние " + sec + " с";
}

// check — подпись галочки под полем: тогда ответ — { value, checked }
function ask({ title, text, input, okLabel, check }) {
  return new Promise((resolve) => {
    $("modalTitle").textContent = title;
    $("modalText").textContent = text || "";
    const field = $("modalInput");
    field.hidden = input == null;
    field.value = input || "";
    $("modalCheckRow").hidden = !check;
    $("modalCheckText").textContent = check || "";
    $("modalCheck").checked = false;
    $("modalOk").textContent = okLabel || "Ок";
    $("modal").hidden = false;
    (input == null ? $("modalOk") : field).focus();
    if (input != null) field.select();
    const done = (value) => { $("modal").hidden = true; cleanup(); resolve(value); };
    const onOk = () => done(input == null ? true
      : check ? { value: field.value.trim(), checked: $("modalCheck").checked } : field.value.trim());
    const onCancel = () => done(null);
    const onKey = (e) => { if (e.key === "Enter") onOk(); if (e.key === "Escape") onCancel(); };
    function cleanup() {
      $("modalOk").removeEventListener("click", onOk);
      $("modalCancel").removeEventListener("click", onCancel);
      $("modal").removeEventListener("keydown", onKey);
    }
    $("modalOk").addEventListener("click", onOk);
    $("modalCancel").addEventListener("click", onCancel);
    $("modal").addEventListener("keydown", onKey);
  });
}

// ---------------------------------------------------------------- состояние эфира

function applyState(st) {
  const tv = $("tv");
  recSince = st.recording ? (st.recording_since || Date.now() / 1000) : null;
  tv.dataset.state = st.recording ? "rec" : st.state;
  const titles = { on: "В эфире", starting: "Настраиваю эфир…", off: "Эфир выключен", error: "Нет сигнала" };
  $("statusLine").textContent = st.recording ? "Идёт запись" : (titles[st.state] || "");
  let sub = st.message || "";
  if (st.state === "on") {
    sub = [st.encoder, st.capture].filter(Boolean).join(", ");
    if (!settings.buffer_enabled) sub = "Буфер повтора выключен. " + sub;
    if (st.audio_note) sub = st.audio_note;
  }
  let warn = false;
  if (st.state === "on" && st.slow) {
    sub = "Запись не успевает: " + Math.round(st.fps_real) + " из " + st.fps_target + " кадров в секунду. Выберите набор попроще в настройках.";
    warn = true;
  } else if (st.state === "on" && st.fallback && !st.audio_note) {
    sub += ". Запасной режим — возможны рывки";
    warn = true;
  }
  $("statusSub").textContent = sub;
  $("statusSub").classList.toggle("is-warn", warn);
  $("captureInfo").textContent = st.state === "on"
    ? [st.encoder, st.capture, st.fps_real != null ? "пишется " + Math.round(st.fps_real) + " из " + st.fps_target + " кадров в секунду" : "",
       ["mux", "enc", "own", "owncpu"].includes(st.capture_kind) && st.screen_fps != null ? "экран обновляется " + Math.round(st.screen_fps) + " раз в секунду" : ""].filter(Boolean).join(", ")
    : (st.message || "");
  $("btnRec").classList.toggle("is-on", !!st.recording);
  $("recTitle").textContent = st.recording ? "Остановить" : "Начать запись";
  if (st.buffer_mb != null) {
    const size = st.buffer_mb >= 1024 ? (st.buffer_mb / 1024).toFixed(1) + " ГБ" : st.buffer_mb + " МБ";
    $("bufferInfo").textContent = st.state === "on"
      ? (st.buffer_in_memory ? "Сейчас в памяти, около " + size + ". На диск ничего не пишется, пока клип не сохранён"
                             : "Сейчас на диске, около " + size + ". «Авто» держит в памяти буфер до 768 МБ")
      : "";
  }
  $("targetInfo").textContent = st.state !== "on" ? ""
    : st.window_active ? "Сейчас записывается окно " + (st.window_name || settings.window_exe || "")
    : settings.capture_target === "window" ? "Сейчас записывается весь монитор: окно программы не открыто"
    : settings.capture_target === "game" ? "Сейчас записывается весь монитор: игра не запущена" : "";
  if (st.hotkeys) applyHotkeyStatus(st.hotkeys);
  if (st.version) $("version").textContent = "MidnightClips " + st.version;
  if (st.update) applyUpdate(st.update);
}
function applyUpdate(u) {
  const texts = {
    disabled: "Обновления работают только в собранной программе (exe)",
    checking: "Проверяю…", downloading: "Скачиваю версию " + u.latest + "…",
    ready: "Версия " + u.latest + " скачана и готова к установке",
    current: "Установлена последняя версия", error: u.message, idle: "",
  };
  $("updateInfo").textContent = "Сейчас " + u.current + ". " + (texts[u.status] || "");
  $("updateBar").hidden = u.status !== "ready";
  $("updateBarText").textContent = "Готово обновление " + u.latest;
  $("btnCheckUpdate").disabled = u.status === "checking" || u.status === "downloading" || u.status === "disabled";
}
function applyHotkeyStatus(h) {
  $("warnClip").hidden = h.clip !== false;
  $("warnRec").hidden = h.record !== false;
  $("warnClipA").hidden = h.clip_a !== false;
  $("warnClipB").hidden = h.clip_b !== false;
  $("warnClipAfter").hidden = h.clip_after !== false;
  $("warnOverlay").hidden = h.overlay !== false;
  $("warnMarker").hidden = h.marker !== false;
  markSetTabs();
}
setInterval(() => {
  if (recSince) $("recTimer").textContent = fmtDuration(Math.max(0, Date.now() / 1000 - recSince));
}, 500);

window.onBackendEvent = (kind, data) => {
  if (kind === "state") applyState(data);
  else if (kind === "hotkeys") applyHotkeyStatus(data);
  else if (kind === "open") { const item = document.querySelector('.nav-item[data-view="' + data.view + '"]'); if (item) item.click(); }
  else if (kind === "update") applyUpdate(data);
  else if (kind === "settings") api.get_settings().then(applySettings);
  else if (kind === "job") routeJob(data, false);
  else if (kind === "cleaned") {
    flash("Автоочистка: в корзину ушло клипов — " + data.count + " (" + fmtSize(data.bytes) + ")");
    loadClips();
  }
  else if (kind === "trash") loadTrash();
  else if (kind === "faces") loadArt();   // нашлись аватарки друзей или значки игр
  else if (kind === "moments") { if (data.total > 1) $("mvBest").textContent = "Ищу… " + (data.done + 1) + " из " + data.total; }
  else if (kind === "job_done") routeJob(data, true);
  else if (kind === "files_dropped") mvFilesDropped(data.items || []);
  else if (kind === "open_clip") {   // «Открыть в программе» из галереи меню поверх игры
    openView("clips");
    loadClips().then(() => { const clip = clips.find((c) => c.path === data.path); if (clip) openEditor(clip); });
  }
  else if (kind === "clip_meta") loadClips().then(() => {   // к клипу добавились фразы друзей из Discord
    const fresh = clips.find((c) => c.path === data.path);
    if (fresh && edClip && edClip.path === data.path) { edClip.voices = fresh.voices; renderFriends(); }
  });
  else if (kind === "move") showMove(data);
  else if (kind === "move_done") finishMove(data);
  else if (kind === "saving") $("btnClip").classList.add("is-busy");
  else if (kind === "clip_wait") {   // клип с продолжением: до сохранения ещё несколько секунд
    $("btnClip").classList.add("is-busy");
    flash((data.more ? "Пишу ещё " : "Клип сохранится через ") + data.seconds + " с — нажмите ещё раз, чтобы дописать дольше", false);
  }
  else if (kind === "saved") {
    $("btnClip").classList.remove("is-busy");
    flash(data.kind === "clip" ? "Клип сохранён" : "Запись сохранена");
    loadClips();
  } else if (kind === "error") { $("btnClip").classList.remove("is-busy"); flash(data.text, true); }
  else if (kind === "warning") flash(data.text, true);
};

// ---------------------------------------------------------------- клипы

// Подпись в углу превью: название игры, которая была на экране, — или «запись» и кто сидел со мной в Discord,
// если на экране часто был рабочий стол или Discord. У старых клипов, где это не запомнено, — по папке игры.
const DESK_FOLDERS = ["рабочий стол", "discord"];
// имя программы → название игры. Настоящие названия даёт программа (clip.title, game_title, shown_game:
// из Steam и т.п., см. midnightclips/games.py); этот список — только для демо-режима в браузере.
const GAME_NAMES = [[/gmod/i, "Garry's Mod"]];
function niceGame(name) {
  const text = String(name || "");
  const hit = GAME_NAMES.find(([re]) => re.test(text));
  return hit ? hit[1] : text;
}
function niceName(name) {   // для показа: файл не переименовывается
  let text = String(name || "");
  GAME_NAMES.forEach(([re, nice]) => { text = text.replace(new RegExp("\\S*(?:" + re.source + ")\\S*", "gi"), () => nice); });
  return text;
}
function clipName(clip) { return clip.title || niceName(clip.name); }   // «DyingLightGame_x64_rwdi …» → «Dying Light 2 …»
// дата, которую программа сама дописывает к имени файла; после неё бывает « (2)» и « (вертикально)»
const STAMP = /\s*(\d{4})-(\d\d)-(\d\d)[ _](\d\d)-(\d\d)-(\d\d)(?: \(\d+\))?(?=\s*(?:\(|$))/;
function bareName(text) {   // «hl2 запись 2026-11-11 19-05-10 (обрезка)» → «hl2 — запись (обрезка)»
  if (!STAMP.test(text)) return text;
  return text.replace(/(\S)\s+запись(?=\s+\d{4}-)/i, "$1 — запись").replace(STAMP, "").trim() || "Клип";
}
function prettyName(text) {   // там, где имя — одной строкой: «P3R 2026-11-12 21-40-03» → «P3R, 12 ноября, 21:40»
  const m = STAMP.exec(text || "");
  return m ? bareName(text) + ", " + fmtDate(new Date(+m[1], m[2] - 1, +m[3], +m[4], +m[5], +m[6]) / 1000) : text;
}
function folderGame(clip) { return clip.game ? clip.game_title || niceGame(clip.game) : ""; }
// К чему относится клип в фильтрах галереи и в «Месте по играм»: игра (по папке), а у записей рабочего стола
// и браузера — что смотрели («ДжоДжо» вместо «firefox») или своя подпись.
function topicOf(clip) {
  const watched = clip.desk || clip.show ? clip.label || clip.show : "";
  return watched || folderGame(clip) || clip.label || "";
}
function shownGame(clip) {   // игра на превью: что было на экране, а у старых клипов — папка игры
  if (clip.desk) return "";
  const folder = clip.game && !DESK_FOLDERS.includes(clip.game.toLowerCase()) ? folderGame(clip) : "";
  return niceGame(clip.shown_game) || folder;
}
const LABEL_HINT = "Нажмите, чтобы изменить подпись";
function clipLabel(clip) {
  const game = shownGame(clip);
  const el = document.createElement("span");
  el.className = "badge badge-rec";
  el.onclick = (e) => {
    if (picked.size || e.ctrlKey || e.shiftKey) return;   // идёт выбор клипов — нажатие выбирает, как везде
    e.stopPropagation();
    editLabel(clip);
  };
  if (game) {
    el.textContent = clip.label || game;
    el.title = (clip.label ? "Своя подпись (игра: " + game + ")" : "Игра: " + game) + "\n" + LABEL_HINT;
    return el;
  }
  if (!clip.desk && !clip.recording && !(clip.game && DESK_FOLDERS.includes(clip.game.toLowerCase()))) {
    if (clip.label) {   // программа не поняла, что на клипе, — а подпись вписали сами
      el.textContent = clip.label;
      el.title = "Своя подпись\n" + LABEL_HINT;
    } else {            // подписи нет — «✎ подпись» видно при наведении
      el.textContent = "✎ подпись";
      el.classList.add("badge-ghost");
      el.title = LABEL_HINT;
    }
    return el;
  }
  const word = document.createElement("b");
  word.textContent = "запись";
  el.appendChild(word);
  const tips = [];
  const people = clip.people || [];
  if (people.length) {
    const who = document.createElement("span");
    who.className = "badge-people";
    who.textContent = people.join(", ");
    el.appendChild(who);
    tips.push("В Discord со мной: " + people.join(", "));
  }
  const shown = clip.label || clip.show;
  if (shown) {   // что смотрели в браузере или плеере (или своя подпись) — второй строкой под «запись · друзья»
    const show = document.createElement("span");
    show.className = "badge-show";
    show.textContent = shown;
    el.appendChild(show);
    el.classList.add("has-show");
    tips.unshift((clip.label ? "Своя подпись: " : "На экране: ") + shown);
  }
  tips.push(LABEL_HINT);
  el.title = tips.join("\n");
  return el;
}

// Своя подпись на превью: название игры (можно сразу для всех клипов этой игры и новых)
// или что было на экране — например, аниме. Пусто — как определила программа.
async function editLabel(clip) {
  const game = shownGame(clip);
  const auto = game || clip.show || "";
  const res = await ask({
    title: "Подпись на превью",
    text: game ? "Название игры. Пусто — как определила программа."
      : "Что было на экране — например, название аниме. Пусто — как определила программа.",
    input: clip.label || auto,
    okLabel: "Сохранить",
    check: game ? "Все клипы «" + game + "», и новые тоже" : "",
  });
  if (res == null) return;
  const { value, checked } = typeof res === "object" ? res : { value: res, checked: false };
  if (checked) {
    await api.rename_game(game, value);
    if (clip.label) await api.set_label(clip.path, "");
  } else {
    await api.set_label(clip.path, value === auto ? "" : value);
  }
  loadClips();
}

const thumbObserver = new IntersectionObserver((entries) => {
  entries.forEach((entry) => {
    if (!entry.isIntersecting) return;
    thumbObserver.unobserve(entry.target);
    const el = entry.target;
    api.get_thumb(el.dataset.path).then((res) => {
      if (!res) return;
      if (res.image) { el.style.backgroundImage = `url("${res.image}")`; el.classList.add("has-image"); }
      if (res.duration != null) {
        const badge = el.querySelector(".badge-time");
        if (badge) { badge.textContent = fmtDuration(res.duration); badge.hidden = false; }
      }
    });
  });
}, { rootMargin: "200px" });

// С кем записан клип: кто сидел в голосовом канале и чьи фразы попали в клип («Друг» — имя не узнали).
function friendsOf(clip) {
  return [...new Set([...(clip.people || []), ...(clip.voices || []).map((v) => v.name)])].filter((n) => n && n !== "Друг");
}

const FRIEND_CHIPS = 8;   // аватарками — самые частые; остальные — под «+N»
const GAME_CHIPS = 8;
let art = { people: {}, games: {} };   // аватарки друзей и значки игр: {имя: {id, image}}, {название: картинка}

// Один человек мог сменить имя: имена с одним номером Discord — одна аватарка.
function friendKey(name) { const a = art.people[name]; return a && a.id ? "#" + a.id : name; }

// Одна игра под разными подписями («Garry's Mod» и своя подпись у её клипов) — один значок.
function gameKey(topic) {
  const image = art.games[topic];
  return image ? Object.keys(art.games).find((t) => art.games[t] === image) : topic;
}

async function loadArt() {
  const names = [...new Set(clips.flatMap(friendsOf))], games = {};
  clips.forEach((c) => { const t = topicOf(c); if (t && !games[t]) games[t] = c.game || ""; });
  const before = friendFilter && Object.keys(art.people).concat(names).find((n) => friendKey(n) === friendFilter);
  art = (await api.gallery_art(names, games)) || art;
  if (before) friendFilter = friendKey(before);
  if (gameFilter) gameFilter = gameKey(gameFilter);
  renderChips();
  if (friendFilter || gameFilter) renderClips();   // у друга мог найтись номер — а с ним и клипы под прежним именем
}

function renderChips() {
  const count = new Map();   // игра или что смотрели → сколько клипов
  const titles = new Map();  // она же → {подпись: сколько клипов}
  clips.forEach((c) => {
    const t = topicOf(c), key = t && gameKey(t);
    if (!t) return;
    count.set(key, (count.get(key) || 0) + 1);
    const own = titles.get(key) || titles.set(key, {}).get(key);
    own[t] = (own[t] || 0) + 1;
  });
  const titlesOf = (key) => Object.keys(titles.get(key)).sort((a, b) => titles.get(key)[b] - titles.get(key)[a]);   // частая — первой
  const games = [...count.keys()].sort((a, b) => count.get(b) - count.get(a) || a.localeCompare(b, "ru"));
  const tags = [...new Set(clips.flatMap((c) => c.tags || []))].sort((a, b) => a.localeCompare(b, "ru"));
  const hasFav = clips.some((c) => c.favorite);
  const box = $("chips");
  box.innerHTML = "";
  if (games.length < 2) gameFilter = "";
  if (gameFilter && !games.includes(gameFilter)) gameFilter = "";
  if (tagFilter && !tags.includes(tagFilter)) tagFilter = "";
  const met = new Map();     // друг → {имя (последнее), прежние имена, сколько клипов, картинка}
  clips.forEach((c) => {
    const here = new Set();
    friendsOf(c).forEach((n) => {
      const key = friendKey(n);
      const f = met.get(key) || { key, name: n, names: new Set(), n: 0, image: "" };
      f.names.add(n);
      f.image = f.image || (art.people[n] || {}).image || "";
      if (!here.has(key)) { here.add(key); f.n++; }
      met.set(key, f);
    });
  });
  if (friendFilter && !met.has(friendFilter)) friendFilter = "";
  const friends = [...met.values()].sort((a, b) => b.n - a.n || a.name.localeCompare(b.name, "ru"));
  if (!hasFav) favOnly = false;
  if (games.length < 2 && !tags.length && !hasFav && !friends.length) return;
  const redraw = () => { renderChips(); renderClips(); };
  const chip = (label, active, cls, fn) => {
    const b = document.createElement("button");
    b.className = "chip" + (cls ? " " + cls : "") + (active ? " is-active" : "");
    b.textContent = label;
    b.setAttribute("aria-pressed", String(active));
    b.onclick = () => { fn(); redraw(); };
    box.appendChild(b);
    return b;
  };
  const group = (title) => {
    const g = document.createElement("div");
    g.className = "chip-group";
    g.setAttribute("role", "group");
    g.setAttribute("aria-label", title);
    const t = document.createElement("span");
    t.className = "chip-title";
    t.textContent = title;
    g.appendChild(t);
    box.appendChild(g);
    return g;
  };
  // Картинка вместо надписи; название — при наведении, а у выбранной — рядом.
  const face = (to, { name, tip, image, active, cls, pick }) => {
    const b = document.createElement("button");
    b.className = "face " + cls + (active ? " is-active" : "");
    b.dataset.tip = tip;
    b.setAttribute("aria-label", tip);
    b.setAttribute("aria-pressed", String(active));
    const pic = document.createElement("i");
    if (image) pic.style.backgroundImage = `url("${image}")`;
    else { pic.textContent = ([...name.replace(/[^\p{L}\p{N}]/gu, "")][0] || "?").toUpperCase(); pic.className = "is-letter"; }
    b.appendChild(pic);
    if (active) { const s = document.createElement("span"); s.textContent = name; b.appendChild(s); }
    b.onclick = () => { pick(); redraw(); };
    to.appendChild(b);
  };
  const more = (to, label, title, items, pick) => {
    const b = document.createElement("button");
    b.className = "chip chip-more";
    b.textContent = label;
    b.setAttribute("aria-haspopup", "menu");
    b.onclick = async () => {
      const item = await showMenu(title, items, b, "is-card");
      if (item) { pick(item.value); redraw(); }
    };
    to.appendChild(b);
  };
  const clipsWord = (n) => n + " " + plural(n, "клип", "клипа", "клипов");

  chip("Все", !gameFilter && !favOnly && !tagFilter && !friendFilter, "", () => { gameFilter = ""; favOnly = false; tagFilter = ""; friendFilter = ""; });
  if (hasFav) chip("★ Избранное", favOnly, "chip-fav", () => { favOnly = !favOnly; });
  if (games.length >= 2) {
    // значками — игры, у которых он есть; браузер, программы, аниме и редкое — списком под «Другое»
    const shown = games.filter((g) => art.games[g]).slice(0, GAME_CHIPS);
    if (gameFilter && !shown.includes(gameFilter)) shown.push(gameFilter);
    const rest = games.filter((g) => !shown.includes(g));
    const g = group("Игры");
    shown.forEach((name) => face(g, { name: titlesOf(name)[0], tip: titlesOf(name).join(", ") + " · " + clipsWord(count.get(name)), image: art.games[name], active: name === gameFilter,
      cls: "face-game", pick: () => { gameFilter = name === gameFilter ? "" : name; } }));
    if (rest.length) more(g, shown.length ? "Другое · " + rest.length : "Выбрать · " + rest.length, "Игры и программы",
      rest.map((name) => ({ label: titlesOf(name)[0] + " · " + count.get(name), value: name })), (v) => { gameFilter = v; });
  }
  if (friends.length) {
    const shown = friends.filter((f, i) => i < FRIEND_CHIPS || f.key === friendFilter);
    const rest = friends.filter((f) => !shown.includes(f));
    const g = group("С кем");
    shown.forEach((f) => {
      const old = [...f.names].filter((n) => n !== f.name);
      face(g, { name: f.name, tip: f.name + (old.length ? " (раньше " + old.join(", ") + ")" : "") + " · " + clipsWord(f.n), image: f.image,
        active: f.key === friendFilter, cls: "face-friend", pick: () => { friendFilter = f.key === friendFilter ? "" : f.key; } });
    });
    if (rest.length) more(g, "+" + rest.length, "С кем", rest.map((f) => ({ label: f.name + " · " + f.n, value: f.key })), (v) => { friendFilter = v; });
  }
  if (tags.length) {
    const g = group("Теги");
    tags.forEach((t) => g.appendChild(chip("#" + t, t === tagFilter, "chip-tag", () => { tagFilter = t === tagFilter ? "" : t; })));
  }
}

function renderClips() {
  const query = $("search").value.trim().toLowerCase();
  const grid = $("grid");
  grid.innerHTML = "";
  const shown = clips.filter((c) => (!gameFilter || gameKey(topicOf(c)) === gameFilter)
    && (!favOnly || c.favorite) && (!tagFilter || (c.tags || []).includes(tagFilter))
    && (!friendFilter || friendsOf(c).some((n) => friendKey(n) === friendFilter))
    && (!query || c.name.toLowerCase().includes(query) || clipName(c).toLowerCase().includes(query)
      || fmtDate(c.mtime).includes(query) || (c.show || "").toLowerCase().includes(query) || (c.label || "").toLowerCase().includes(query)
      || shownGame(c).toLowerCase().includes(query) || (c.tags || []).some((t) => t.toLowerCase().includes(query))
      || friendsOf(c).some((n) => n.toLowerCase().includes(query))));
  $("empty").hidden = clips.length > 0;
  shownClips = shown;
  shown.forEach((clip) => {
    const card = document.createElement("article");
    card.className = "card";
    card.dataset.path = clip.path;

    const pick = document.createElement("button");
    pick.className = "pick";
    pick.textContent = "✓";
    pick.title = "Выбрать";
    pick.setAttribute("aria-label", "Выбрать клип " + clip.name);
    pick.onclick = (e) => togglePick(clip.path, e.shiftKey);

    const thumb = document.createElement("button");
    thumb.className = "thumb";
    thumb.dataset.path = clip.path;
    thumb.title = "Смотреть и обрезать";
    thumb.innerHTML = '<span class="play"></span><span class="badge badge-time" hidden></span>';
    const label = clipLabel(clip);
    if (label) thumb.appendChild(label);
    if (clip.duration != null) { const b = thumb.querySelector(".badge-time"); b.textContent = fmtDuration(clip.duration); b.hidden = false; }
    if (clip.markers && clip.markers.length) {
      const m = document.createElement("span");
      m.className = "badge badge-mark"; m.textContent = "⚑ " + clip.markers.length;
      m.title = "Отметок: " + clip.markers.length;
      thumb.appendChild(m);
    }
    thumb.onclick = (e) => {   // пока что-то выбрано, нажатие отмечает клип — как в галерее телефона
      if (picked.size || e.ctrlKey || e.shiftKey) togglePick(clip.path, e.shiftKey);
      else openEditor(clip);
    };
    thumbObserver.observe(thumb);

    const star = document.createElement("button");
    star.className = "star" + (clip.favorite ? " is-on" : "");
    star.textContent = "★";
    star.title = clip.favorite ? "Убрать из избранного" : "В избранное — автоочистка такие клипы не трогает";
    star.setAttribute("aria-pressed", clip.favorite ? "true" : "false");
    star.onclick = async () => {
      clip.favorite = !clip.favorite;
      if (await api.set_favorite(clip.path, clip.favorite) === false) {
        clip.favorite = !clip.favorite;
        flash("Не удалось сохранить пометку — файл избранного сейчас недоступен", true);
      }
      renderChips();
      renderClips();
    };

    const tagBox = document.createElement("div");
    tagBox.className = "card-tags";
    (clip.tags || []).forEach((t) => {
      const b = document.createElement("button");
      b.className = "tag";
      b.textContent = "#" + t;
      b.title = "Показать клипы с этим тегом";
      b.onclick = () => { tagFilter = t; renderChips(); renderClips(); };
      tagBox.appendChild(b);
    });

    const name = document.createElement("div");
    name.className = "card-name";
    name.textContent = cardTitle(clip);
    name.title = "Файл: " + clip.name;
    const meta = document.createElement("div");
    meta.className = "card-meta";
    const when = document.createElement("span");
    when.className = "card-when"; when.textContent = fmtDate(clip.mtime);
    const size = document.createElement("span");
    size.textContent = fmtSize(clip.size);
    meta.append(when, size);

    // на виду — то, что нужно чаще всего; остальное — под «⋯» и по правой кнопке мыши
    const copy = async () => {
      flash((await api.copy_clip(clip.path)) ? "Скопировано — вставьте через Ctrl+V" : "Не удалось скопировать", false);
    };
    const more = [
      { label: "Показать в папке", run: () => api.reveal_clip(clip.path) },
      { label: "Теги…", run: async () => {
        const value = await ask({ title: "Теги клипа", text: "Через запятую, например: эйс, смешное, босс", input: (clip.tags || []).join(", "), okLabel: "Сохранить" });
        if (value == null) return;
        await api.set_tags(clip.path, value.split(",").map((t) => t.trim()).filter(Boolean));
        loadClips();
      } },
      { label: "Переименовать…", run: async () => {
        const value = await ask({ title: "Переименовать клип", input: clip.name, okLabel: "Переименовать" });
        if (!value || value === clip.name) return;
        if (await api.rename_clip(clip.path, value)) loadClips();
        else flash("Не удалось переименовать: такое имя уже есть или в нём недопустимые знаки", true);
      } },
      { label: "Удалить…", cls: "is-danger", run: async () => {
        const ok = await ask({ title: "Удалить клип?", text: "«" + prettyName(clipName(clip)) + "» отправится в корзину" + trashTerm() + ".", okLabel: "Удалить" });
        if (!ok) return;
        if (await api.delete_clip(clip.path)) loadClips();
        else flash("Не удалось удалить: файл занят другой программой", true);
      } },
    ];
    const actions = document.createElement("div");
    actions.className = "card-actions";
    const action = (label, fn, cls) => {
      const b = document.createElement("button");
      b.className = "link" + (cls ? " " + cls : "");
      b.textContent = label;
      b.onclick = fn;
      actions.appendChild(b);
      return b;
    };
    action("Скопировать", copy);
    action("В Discord", (e) => sendWhole([clip.path], e.currentTarget), "link-discord");
    const dots = action("⋯", async () => {
      if (menuAnchor === dots) { closeMenu(null); return; }   // второе нажатие закрывает
      const item = await showMenu(cardTitle(clip), more, dots, "is-card");
      if (item) item.run();
    }, "link-more");
    dots.title = "Папка, теги, переименовать, удалить (или правая кнопка мыши по клипу)";
    dots.setAttribute("aria-label", "Ещё действия с клипом");
    dots.setAttribute("aria-haspopup", "menu");
    card.addEventListener("contextmenu", async (e) => {
      e.preventDefault();
      const spot = { getBoundingClientRect: () => ({ left: e.clientX, top: e.clientY, bottom: e.clientY }) };
      const item = await showMenu(cardTitle(clip), [{ label: "Скопировать", run: copy },
        { label: "В Discord", run: () => sendWhole([clip.path], spot) }, ...more], spot, "is-card");
      if (item) item.run();
    });

    card.append(thumb, pick, star, name, meta, tagBox, actions);
    grid.appendChild(card);
  });
  syncPicked();
}

// ---------------------------------------------------------------- выбор нескольких клипов

let lastPicked = null;
function syncPicked() {
  const existing = new Set(clips.map((c) => c.path));
  [...picked].forEach((p) => { if (!existing.has(p)) picked.delete(p); });
  document.querySelectorAll("#grid .card").forEach((card) => {
    const on = picked.has(card.dataset.path);
    card.classList.toggle("is-picked", on);
    card.querySelector(".pick").setAttribute("aria-pressed", on ? "true" : "false");
  });
  $("grid").classList.toggle("is-selecting", picked.size > 0);
  $("selectBar").hidden = picked.size === 0 || !$("view-clips").classList.contains("is-active");
  if (picked.size) {
    const size = clips.filter((c) => picked.has(c.path)).reduce((sum, c) => sum + c.size, 0);
    $("selectText").textContent = "Выбрано: " + picked.size + ", " + fmtSize(size);
    const allFav = clips.filter((c) => picked.has(c.path)).every((c) => c.favorite);
    $("selFav").textContent = allFav ? "Убрать из избранного" : "В избранное";
  }
}
function togglePick(path, range) {
  if (range && lastPicked && lastPicked !== path) {   // с Shift — весь промежуток
    const order = shownClips.map((c) => c.path);
    const a = order.indexOf(lastPicked), b = order.indexOf(path);
    if (a >= 0 && b >= 0) order.slice(Math.min(a, b), Math.max(a, b) + 1).forEach((p) => picked.add(p));
  } else if (picked.has(path)) picked.delete(path);
  else picked.add(path);
  lastPicked = path;
  syncPicked();
}
function clearPicked() { picked.clear(); lastPicked = null; syncPicked(); }

$("selCancel").onclick = clearPicked;
$("selAll").onclick = () => { shownClips.forEach((c) => picked.add(c.path)); syncPicked(); };
$("selFav").onclick = async () => {
  const chosen = clips.filter((c) => picked.has(c.path));
  const value = !chosen.every((c) => c.favorite);
  await api.set_favorites(chosen.map((c) => c.path), value);
  chosen.forEach((c) => { c.favorite = value; });
  flash(value ? "Добавлено в избранное: " + chosen.length : "Убрано из избранного: " + chosen.length);
  clearPicked();
  loadClips();
};
async function deletePicked() {
  const paths = [...picked];
  if (!paths.length) return;
  const size = clips.filter((c) => picked.has(c.path)).reduce((sum, c) => sum + c.size, 0);
  const ok = await ask({ title: "Удалить выбранные клипы?", text: "В корзину отправится клипов: " + paths.length + " (" + fmtSize(size) + ")" + trashTerm() + ".", okLabel: "Удалить" });
  if (!ok) return;
  const count = await api.delete_clips(paths);
  flash("Удалено клипов: " + count, count !== paths.length);
  clearPicked();
  loadClips();
}
$("selDelete").onclick = deletePicked;
$("selSend").onclick = async () => { if (await sendWhole([...picked], $("selSend"))) clearPicked(); };

document.addEventListener("keydown", (e) => {
  const typing = /^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement.tagName);
  if (!$("view-clips").classList.contains("is-active") || !$("editor").hidden || !$("modal").hidden || typing) return;
  if (trashOpen) { if (e.key === "Escape") openTrash(false); return; }   // клипы сейчас не видно — и выделять их нельзя
  if (e.key === "Escape" && picked.size) clearPicked();
  else if (e.key === "Delete" && picked.size) deletePicked();
  else if ((e.ctrlKey || e.metaKey) && e.code === "KeyA" && shownClips.length) {
    e.preventDefault();
    shownClips.forEach((c) => picked.add(c.path));
    syncPicked();
  }
});

// Обводка рамкой: зажать мышь на свободном месте и протянуть по клипам.
(() => {
  const view = $("view-clips"), box = $("lasso");
  let start = null, base = null, active = false;
  const hit = (r, x1, y1, x2, y2) => r.left < x2 && r.right > x1 && r.top < y2 && r.bottom > y1;
  function update(e) {
    const x1 = Math.min(start.x, e.clientX), y1 = Math.min(start.y, e.clientY);
    const x2 = Math.max(start.x, e.clientX), y2 = Math.max(start.y, e.clientY);
    Object.assign(box.style, { left: x1 + "px", top: y1 + "px", width: (x2 - x1) + "px", height: (y2 - y1) + "px" });
    picked.clear();
    base.forEach((p) => picked.add(p));
    document.querySelectorAll("#grid .card").forEach((card) => {
      if (hit(card.querySelector(".thumb").getBoundingClientRect(), x1, y1, x2, y2)) picked.add(card.dataset.path);
    });
    syncPicked();
  }
  view.addEventListener("mousedown", (e) => {
    if (e.button !== 0 || trashOpen || e.target.closest("button, input, select, a, .view-head")) return;
    if (e.clientX > view.getBoundingClientRect().right - 14) return;   // полоса прокрутки
    start = { x: e.clientX, y: e.clientY };
    base = e.ctrlKey || e.shiftKey ? new Set(picked) : new Set();
    active = false;
  });
  window.addEventListener("mousemove", (e) => {
    if (!start) return;
    if (!active && Math.hypot(e.clientX - start.x, e.clientY - start.y) < 6) return;
    active = true;
    box.hidden = false;
    const r = view.getBoundingClientRect();   // у края списка — прокручиваем
    if (e.clientY > r.bottom - 30) view.scrollBy(0, 18);
    else if (e.clientY < r.top + 30) view.scrollBy(0, -18);
    update(e);
  });
  window.addEventListener("mouseup", () => {
    if (start && !active && picked.size && !base.size) clearPicked();   // клик по пустому месту снимает выбор
    start = null;
    active = false;
    box.hidden = true;
  });
})();

async function loadClips() {
  clips = (await api.list_clips()) || [];
  renderChips();
  renderClips();
  loadArt();
  renderSpace();
  loadTrash();
  if ($("view-montage").classList.contains("is-active")) mvRenderBin();
}

// ---------------------------------------------------------------- корзина
let trashOpen = false;
function trashTerm() {   // «…на 30 дней» — в вопросах перед удалением
  const days = settings.trash_days;
  return days ? ", оттуда его можно вернуть " + days + " " + plural(days, "день", "дня", "дней") : " Windows";
}
async function loadTrash() {
  const sum = (await api.trash_summary()) || { count: 0, bytes: 0 };
  $("btnTrash").hidden = !sum.count && !trashOpen;
  $("btnTrash").textContent = "Корзина" + (sum.count ? " · " + sum.count : "");
  if (trashOpen) renderTrash((await api.list_trash()) || [], sum);
}
function openTrash(on) {
  trashOpen = on;
  clearPicked();
  $("trash").hidden = !on;
  ["chips", "grid", "search", "btnFolder"].forEach((id) => { $(id).hidden = on; });
  $("btnTrash").classList.toggle("is-open", on);
  $("empty").hidden = on || clips.length > 0;
  loadTrash();
}
function renderTrash(items, sum) {
  const grid = $("trashGrid");
  grid.innerHTML = "";
  $("trashNone").hidden = items.length > 0;
  $("trashAll").hidden = $("trashEmpty").hidden = !items.length;
  $("trashNote").textContent = items.length ? sum.count + " " + plural(sum.count, "клип", "клипа", "клипов") + ", " + fmtSize(sum.bytes) : "";
  items.forEach((item) => {
    const card = document.createElement("article");
    card.className = "card card-trash";
    const thumb = document.createElement("div");
    thumb.className = "thumb";
    thumb.dataset.path = item.path;
    thumb.innerHTML = '<span class="badge badge-time" hidden></span>';
    thumbObserver.observe(thumb);
    const name = document.createElement("div");
    name.className = "card-name";
    name.textContent = prettyName(item.title || item.name);
    name.title = "Файл: " + item.name;
    const meta = document.createElement("div");
    meta.className = "card-meta";
    const left = document.createElement("span");
    left.textContent = "ещё " + item.left + " " + plural(item.left, "день", "дня", "дней");
    left.title = "Удалён: " + fmtDate(item.deleted);
    const size = document.createElement("span");
    size.textContent = fmtSize(item.size);
    meta.append(left, size);
    const kept = document.createElement("div");   // что вернётся вместе с клипом
    kept.className = "card-tags";
    const keeps = (item.favorite ? ["★ избранное"] : []).concat((item.tags || []).map((t) => "#" + t), item.markers ? ["⚑ " + item.markers] : []);
    keeps.forEach((text) => { const el = document.createElement("span"); el.className = "tag"; el.textContent = text; kept.appendChild(el); });
    const actions = document.createElement("div");
    actions.className = "card-actions";
    const action = (label, fn) => {
      const b = document.createElement("button");
      b.className = "link"; b.textContent = label; b.onclick = fn;
      actions.appendChild(b);
    };
    action("Вернуть", () => restoreTrash([item.id]));
    action("Удалить насовсем", async () => {
      if (await ask({ title: "Удалить насовсем?", text: "«" + prettyName(item.title || item.name) + "» уже нельзя будет вернуть.", okLabel: "Удалить" })) dropTrash([item.id], 1);
    });
    card.append(thumb, name, meta, kept, actions);
    grid.appendChild(card);
  });
}
async function restoreTrash(ids) {
  const count = await api.restore_clips(ids);
  flash(count ? (count === 1 ? "Клип вернулся на место" : "Вернулось клипов: " + count) : "Не удалось вернуть клип", count !== ids.length);
  loadClips();
}
async function dropTrash(ids, wanted) {
  const res = await api.empty_trash(ids);
  flash("Удалено насовсем: " + res.count + " (" + fmtSize(res.bytes) + ")" + (res.count < wanted ? ". Остальные файлы заняты — попробуйте позже" : ""), res.count < wanted);
  loadTrash();
}
$("btnTrash").onclick = () => openTrash(!trashOpen);
$("trashBack").onclick = () => openTrash(false);
$("trashAll").onclick = async () => restoreTrash(((await api.list_trash()) || []).map((t) => t.id));
$("trashEmpty").onclick = async () => {
  const items = (await api.list_trash()) || [];   // только то, что показали: удалённое позже не заденет
  const size = items.reduce((sum, t) => sum + t.size, 0);
  if (await ask({ title: "Очистить корзину?", text: "Удалятся насовсем: " + items.length + " " + plural(items.length, "клип", "клипа", "клипов") + " (" + fmtSize(size) + "). Вернуть их будет нельзя.", okLabel: "Очистить" }))
    dropTrash(items.map((t) => t.id), items.length);
};

// ---------------------------------------------------------------- место по играм (Настройки → Файлы)
const SPACE_ROWS = 12;
function spaceGroups() {
  const groups = new Map();
  clips.forEach((c) => {
    const name = topicOf(c) || "Без игры";
    const g = groups.get(name) || { name, size: 0, count: 0, clips: [] };
    g.size += c.size || 0; g.count += 1; g.clips.push(c);
    groups.set(name, g);
  });
  return [...groups.values()].sort((a, b) => b.size - a.size);
}
function renderSpace() {
  const box = $("spaceList");
  if (!box) return;
  const groups = spaceGroups();
  $("rowSpace").hidden = !groups.length;
  box.innerHTML = "";
  groups.slice(0, SPACE_ROWS).forEach((g) => {
    const name = document.createElement("span");
    name.className = "space-name";
    name.textContent = g.name;
    name.title = g.name;
    const size = document.createElement("span");
    size.className = "space-size";
    size.textContent = fmtSize(g.size);
    const count = document.createElement("small");
    count.textContent = g.count + " " + plural(g.count, "клип", "клипа", "клипов");
    size.appendChild(count);
    const btn = document.createElement("button");
    btn.className = "mini mini-quiet";
    btn.textContent = "Удалить старые";
    btn.title = "Отправить в корзину старые клипы «" + g.name + "» — избранное останется";
    btn.onclick = () => deleteOldOf(g.name);
    box.append(name, size, btn);
  });
  if (groups.length > SPACE_ROWS) {
    const more = document.createElement("span");
    more.className = "space-more";
    const rest = groups.slice(SPACE_ROWS);
    more.textContent = "И ещё " + rest.length + ": " + fmtSize(rest.reduce((sum, g) => sum + g.size, 0));
    box.appendChild(more);
  }
}
async function deleteOldOf(name) {
  const group = spaceGroups().find((g) => g.name === name);
  if (!group) return;
  const answer = await ask({ title: "Старые клипы «" + name + "»",
    text: "Старше скольких дней удалить? Избранное останется, клипы уйдут в корзину.", input: "30", okLabel: "Дальше" });
  if (answer == null) return;
  const days = parseInt(answer, 10);
  if (!(days >= 0)) { flash("Нужно число дней, например 30", true); return; }
  const edge = Date.now() / 1000 - days * 86400;
  const old = group.clips.filter((c) => c.mtime < edge);
  const doomed = old.filter((c) => !c.favorite && !c.recording);   // идущую запись не трогаем
  const kept = old.filter((c) => c.favorite).length;
  if (!doomed.length) {
    flash(!old.length ? "Клипов «" + name + "» старше " + days + " дн. нет"
      : !kept ? "Запись «" + name + "» ещё идёт — удалять нечего"
      : "Старые клипы «" + name + "» в избранном" + (kept < old.length ? " или ещё записываются" : "") + " — удалять нечего");
    return;
  }
  const size = doomed.reduce((sum, c) => sum + c.size, 0);
  const ok = await ask({ title: "Удалить старые клипы «" + name + "»?",
    text: "В корзину уйдёт " + doomed.length + " " + plural(doomed.length, "клип", "клипа", "клипов") + " (" + fmtSize(size) + ")"
      + (kept ? ". Избранные (" + kept + ") останутся." : "."),
    okLabel: "Удалить" });
  if (!ok) return;
  const count = await api.delete_clips(doomed.map((c) => c.path));
  flash("«" + name + "»: в корзину ушло клипов — " + count + " (" + fmtSize(size) + ")", count !== doomed.length);
  loadClips();
}

// ---------------------------------------------------------------- просмотр и обрезка

const video = $("edVideo");
let edClip = null;
let edBusy = false;
let edSeekTo = null;   // куда перемотать, когда клип загрузится (открыли кусок из монтажа)
let edVol = 1, edMuted = false;   // громкость плеера — одна на видео и на отдельные дорожки
try { const saved = parseFloat(localStorage.getItem("mc_volume")); if (saved >= 0 && saved <= 1) edVol = saved; } catch (e) { /* без памяти */ }

const ICONS = {
  play: '<svg viewBox="0 0 24 24"><path d="M6 3l15 9-15 9z"/></svg>',
  pause: '<svg viewBox="0 0 24 24"><path d="M5 3h5v18H5zM14 3h5v18h-5z"/></svg>',
  sound: '<svg viewBox="0 0 24 24"><path d="M3 9h4l6-5v16l-6-5H3zM16 8a5 5 0 010 8v-2a3 3 0 000-4zM16 3a10 10 0 010 18v-2a8 8 0 000-14z"/></svg>',
  muted: '<svg viewBox="0 0 24 24"><path d="M3 9h4l6-5v16l-6-5H3zM15.5 9.4l1.4-1.4 2.1 2.1L21.1 8l1.4 1.4-2.1 2.1 2.1 2.1-1.4 1.4-2.1-2.1-2.1 2.1-1.4-1.4 2.1-2.1z"/></svg>',
  full: '<svg viewBox="0 0 24 24"><path d="M3 3h7v3H6v4H3zM14 3h7v7h-3V6h-4zM3 14h3v4h4v3H3zM18 14h3v7h-7v-3h4z"/></svg>',
};
$("pFull").innerHTML = ICONS.full;

function fmtTime(sec) {
  sec = Math.max(0, sec || 0);
  const m = Math.floor(sec / 60), s = sec - m * 60;
  return m + ":" + (s < 9.95 ? "0" : "") + s.toFixed(1);
}
// Куски клипа, которые остаются: [{a, b}] по порядку. Всё между ними вырезано.
let segs = [];
let segSel = -1;        // выбранный кусок (тянуть ручки, убрать, I / O)
let segUndo = [];       // прошлые состояния — для Ctrl+Z
const MIN_SEG = 0.2;    // короче кусок не бывает
function edDur() { return video.duration || 0; }
function segsWhole() {
  const dur = edDur();
  return !dur || (segs.length === 1 && segs[0].a < 0.05 && segs[0].b > dur - 0.05);
}
function trimmed() { return !segsWhole(); }
function segAt(t) { return segs.findIndex((g) => t >= g.a - 0.001 && t < g.b - 0.001); }
function keptLength() { return segs.reduce((sum, g) => sum + g.b - g.a, 0); }
function rememberSegs() {
  segUndo.push(JSON.stringify({ segs, segSel }));
  if (segUndo.length > 60) segUndo.shift();
}
function undoSegs() {
  const last = segUndo.pop();
  if (!last) { osd("Отменять нечего"); return; }
  const state = JSON.parse(last);
  segs = state.segs; segSel = state.segSel;
  drawTrim();
  osd("Отменено");
}
function setSegs(list, sel) {
  segs = list.map((g) => ({ a: g.a, b: g.b })).sort((x, y) => x.a - y.a);
  segSel = sel == null ? -1 : Math.min(sel, segs.length - 1);
  drawTrim();
}
function setTrim(a, b) {   // один кусок [a, b] — как прежняя обрезка
  const dur = edDur();
  a = Math.max(0, Math.min(a, dur - MIN_SEG));
  b = Math.max(a + MIN_SEG, Math.min(b, dur));
  setSegs([{ a, b }], 0);
}
function pct(t) { const dur = edDur(); return dur ? t / dur * 100 : 0; }
function drawTrim() {
  const dur = edDur();
  if (!dur) return;
  // куски и вырезанные промежутки между ними
  const box = $("tlCuts");
  box.innerHTML = "";
  let from = 0;
  const gap = (a, b) => {
    if (b - a < 0.01) return;
    const el = document.createElement("div");
    el.className = "tl-gap";
    el.style.left = pct(a) + "%"; el.style.width = pct(b - a) + "%";
    box.appendChild(el);
  };
  const width = $("edTrack").clientWidth || 1;
  segs.forEach((g, i) => {
    gap(from, g.a);
    from = g.b;
    const el = document.createElement("div");
    el.className = "tl-seg" + (i === segSel ? " is-sel" : "");
    el.dataset.seg = i;
    el.style.left = pct(g.a) + "%"; el.style.width = pct(g.b - g.a) + "%";
    if ((g.b - g.a) / dur * width > 70) {
      const label = document.createElement("b");
      label.textContent = (segs.length > 1 ? (i + 1) + " · " : "") + fmtTime(g.b - g.a);
      el.appendChild(label);
    }
    ["l", "r"].forEach((side) => {
      const h = document.createElement("div");
      h.className = "tl-h " + side;
      h.dataset.seg = i; h.dataset.side = side;
      h.title = side === "l" ? "Начало куска — тяните" : "Конец куска — тяните";
      el.appendChild(h);
    });
    box.appendChild(el);
  });
  gap(from, dur);
  ((edClip && edClip.markers) || []).forEach((t, i) => {
    if (t > dur + 0.5) return;
    const pin = document.createElement("div");
    pin.className = "tl-mark";
    pin.dataset.mark = i;
    pin.style.left = pct(Math.min(t, dur)) + "%";
    pin.title = "Отметка " + fmtTime(t) + " — нажмите, чтобы перейти. Правая кнопка — убрать";
    box.appendChild(pin);
  });

  const whole = segsWhole();
  const kept = keptLength();
  $("trimText").textContent = whole ? "Весь клип, " + fmtTime(dur)
    : segs.length === 1 ? "Отрезок " + fmtTime(segs[0].a) + " – " + fmtTime(segs[0].b) + ", длина " + fmtTime(kept)
    : "Кусков: " + segs.length + " · вместе " + fmtTime(kept) + " из " + fmtTime(dur);
  const picked = pickedTracks() !== null || friendsOff();
  $("edTrim").disabled = (whole && !picked) || edBusy;
  // подпись группы уже «Сохранить» — на кнопке только что именно
  $("edTrim").textContent = segs.length > 1 ? "Склейку из " + segs.length + " " + plural(segs.length, "куска", "кусков", "кусков")
    : whole && pickedTracks() === null && friendsOff() ? (friendsMuted() ? "Без выключенных друзей" : "С громкостью друзей")
    : whole && picked ? (voiceFx() ? "С эффектами голоса" : "С этими дорожками") : "Обрезку";
  $("edCompress").textContent = (segs.length > 1 ? "Склеить и сжать до " : "Сжать до ") + settings.discord_limit_mb + " МБ";
  const gifLong = keptLength() > 30;   // GIF — только для коротких моментов
  $("edGif").disabled = edBusy || gifLong;
  $("edGif").title = gifLong ? "GIF — до 30 секунд: выберите отрезок покороче ползунками под видео (сейчас " + fmtTime(keptLength()) + ")"
    : "GIF из " + (whole ? "клипа" : "выбранного отрезка") + " — для чатов, где видео не играет. Сразу копируется: вставьте через Ctrl+V";
  $("cutDelete").disabled = segs.length < 2;
  $("cutUndo").disabled = !segUndo.length;
  $("trimReset").hidden = whole;
  drawRuler();
}
function plural(n, one, few, many) {
  const m = Math.abs(n) % 100, d = m % 10;
  return m >= 11 && m <= 19 ? many : d === 1 ? one : d >= 2 && d <= 4 ? few : many;
}
function drawRuler() {
  const dur = edDur(), box = $("tlRuler");
  const width = box.clientWidth || 1;
  box.innerHTML = "";
  if (!dur) return;
  const steps = [0.5, 1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 900, 1800, 3600];
  const step = steps.find((v) => v / dur * width >= 64) || 3600;
  for (let t = 0; t <= dur + 0.001; t += step) {
    const tick = document.createElement("span");
    tick.style.left = pct(t) + "%";
    const label = document.createElement("em");
    const m = Math.floor(t / 60), sec = t - m * 60;
    label.textContent = m + ":" + String(Math.floor(sec)).padStart(2, "0") + (step < 1 ? "." + Math.round((sec % 1) * 10) : "");
    if (pct(t) < 96) tick.appendChild(label);
    box.appendChild(tick);
  }
}
// ---- монтаж и резка
function splitHere() {
  const t = video.currentTime, k = segAt(t);
  if (k < 0) { osd("Метка во вырезанном месте"); return; }
  const g = segs[k];
  if (t - g.a < MIN_SEG || g.b - t < MIN_SEG) { osd("Слишком близко к краю куска"); return; }
  rememberSegs();
  const list = segs.slice();
  list.splice(k, 1, { a: g.a, b: t }, { a: t, b: g.b });
  setSegs(list, k + 1);
  osd("Разрезано");
}
function deleteSeg() {
  if (segs.length < 2) { osd(segs.length ? "Последний кусок не убрать — сначала разрежьте" : ""); return; }
  let k = segSel >= 0 ? segSel : segAt(video.currentTime);
  if (k < 0) { osd("Выберите кусок — нажмите на него"); return; }
  rememberSegs();
  const list = segs.slice();
  list.splice(k, 1);
  setSegs(list, Math.min(k, list.length - 1));
  const next = segs[Math.min(k, segs.length - 1)];
  if (next && segAt(video.currentTime) < 0) seekTo(next.a);
  osd("Кусок убран");
}
function markStart() {
  const t = video.currentTime;
  let k = segSel >= 0 && t < segs[segSel].b ? segSel : segAt(t);
  if (k < 0) k = segs.findIndex((g) => g.a > t);   // во вырезанном месте — тянем к метке начало следующего куска
  if (k < 0) { osd("Дальше кусков нет"); return; }
  const lo = k > 0 ? segs[k - 1].b : 0;
  const a = Math.max(lo, Math.min(t, segs[k].b - MIN_SEG));
  rememberSegs();
  segs[k].a = a; segSel = k;
  drawTrim();
  osd("Начало куска");
}
function markEnd() {
  const t = video.currentTime;
  let k = segSel >= 0 && t > segs[segSel].a ? segSel : segAt(t);
  if (k < 0) { for (let i = segs.length - 1; i >= 0; i--) if (segs[i].b <= t) { k = i; break; } }
  if (k < 0) { osd("Раньше кусков нет"); return; }
  const hi = k < segs.length - 1 ? segs[k + 1].a : edDur();
  const b = Math.min(hi, Math.max(t, segs[k].a + MIN_SEG));
  rememberSegs();
  segs[k].b = b; segSel = k;
  drawTrim();
  osd("Конец куска");
}
window.addEventListener("resize", () => { if (!$("editor").hidden) { drawTrim(); drawWave(); drawCrop(); } });
$("edName").addEventListener("dblclick", renameInEditor);
$("edKeysBtn").onclick = () => {
  const open = $("edKeys").hidden;
  $("edKeys").hidden = !open;
  $("edKeysBtn").setAttribute("aria-expanded", String(open));
  $("edStage").focus();
};

// ---- плеер: своя панель вместо встроенной

let osdTimer = null;
function osd(text) {
  $("edOsd").textContent = text;
  $("edOsd").hidden = false;
  clearTimeout(osdTimer);
  osdTimer = setTimeout(() => { $("edOsd").hidden = true; }, Math.max(800, text.length * 45));   // длинную подсказку — успеть прочитать
}
const pShown = { time: "", left: "" };   // что сейчас на панели плеера
function drawPlayer() {
  const dur = video.duration || 0;
  // меняем страницу, только когда есть что менять: цифры — раз в 0,1 с, метку — на тысячную долю шкалы
  const time = fmtTime(video.currentTime) + " / " + fmtTime(dur);
  if (time !== pShown.time) $("pTime").textContent = pShown.time = time;
  const left = dur ? (video.currentTime / dur * 100).toFixed(1) + "%" : "";
  if (left && left !== pShown.left) $("tlHead").style.left = pShown.left = left;
  // Значок меняем только когда меняется состояние. Раньше он перерисовывался каждый кадр, и нажатие,
  // попавшее между кадрами, терялось: пауза срабатывала через раз.
  const icon = video.paused ? "play" : "pause";
  if ($("pPlay").dataset.icon !== icon) { $("pPlay").dataset.icon = icon; $("pPlay").innerHTML = ICONS[icon]; }
  const big = !video.paused || !dur || scrubbing;
  if ($("edBig").hidden !== big) $("edBig").hidden = big;
}
// Раз на кадр видео, а не на каждое обновление экрана: на мониторе 144–240 Гц иначе окно перерисовывалось бы
// в несколько раз чаще, чем меняется картинка, и отнимало кадры у игры.
let playerWaiting = false;
function playerNext() {
  if (playerWaiting) return;
  playerWaiting = true;
  const go = () => { playerWaiting = false; playerLoop(); };
  if (video.requestVideoFrameCallback) video.requestVideoFrameCallback(go); else requestAnimationFrame(go);
}
function playerLoop() {   // пока идёт воспроизведение, метка времени движется плавно
  if ($("editor").hidden) return;
  drawPlayer();
  if (!video.paused) {
    // вырезанное при просмотре пропускается: дошли до конца куска — прыжок к следующему
    if (trimmed() && !scrubbing) {
      const t = video.currentTime;
      const k = segAt(playLast);
      if (k >= 0 && t >= segs[k].b - 0.02) {
        if (k + 1 < segs.length) video.currentTime = segs[k + 1].a;
        else { video.pause(); video.currentTime = segs[0].a; }
      }
    }
    playLast = video.currentTime;
    if (edSplit && edDiscord >= 0 && edAudio[edDiscord]) {   // друг говорит — Discord звучит с его громкостью
      const a = edAudio[edDiscord], level = voiceLevelAt(video.currentTime);
      const mute = edMuted || !edTracks[edDiscord].checked || level === 0;
      if (a.muted !== mute) a.muted = mute;
      const want = Math.min(1, edVol * trackVol(edTracks[edDiscord]) * level);
      if (Math.abs(a.volume - want) > 0.001) a.volume = want;
    }
    playerNext();
  }
}
let playLast = 0;
function togglePlay() {
  if (!video.duration) return;
  if (video.paused) {
    if (trimmed() && segAt(video.currentTime) < 0) {   // метка во вырезанном месте — играть со следующего куска
      const next = segs.find((g) => g.a > video.currentTime) || segs[0];
      video.currentTime = next.a;
    } else if (video.ended) video.currentTime = trimmed() ? segs[0].a : 0;
    playLast = video.currentTime;
    video.play().catch(() => {});
  } else video.pause();
}
function seekTo(time) {
  const dur = video.duration || 0;
  if (!dur) return;
  video.currentTime = Math.max(0, Math.min(time, dur - 0.01));
  drawPlayer();
}
function seekBy(delta) {
  seekTo(video.currentTime + delta);
  osd((delta > 0 ? "+" : "−") + Math.abs(delta) + " с");
}
function stepFrame(direction) {
  video.pause();
  seekTo(video.currentTime + direction / 60);
}
function applyVolume() {
  if (edSplit) {
    video.muted = true;
    edAudio.forEach((a, i) => { a.muted = edMuted || !edTracks[i].checked; a.volume = edVol * trackVol(edTracks[i]); });
  } else {
    video.muted = edMuted;
    video.volume = edVol;
  }
  $("edVolume").value = edMuted ? 0 : edVol;
  $("pMute").innerHTML = edMuted || edVol === 0 ? ICONS.muted : ICONS.sound;
}
function setVolume(value, quiet) {
  edVol = Math.max(0, Math.min(1, value));
  edMuted = false;
  try { localStorage.setItem("mc_volume", String(edVol)); } catch (e) { /* без памяти */ }
  applyVolume();
  if (!quiet) osd("Громкость " + Math.round(edVol * 100) + "%");
}
function toggleMute() {
  edMuted = !edMuted;
  applyVolume();
  osd(edMuted ? "Звук выключен" : "Звук включён");
}
function setSpeed(value) {
  video.playbackRate = value;
  $("pSpeed").value = String(value);
  osd("Скорость " + value + "×");
}
function toggleFull() {
  if (document.fullscreenElement) document.exitFullscreen();
  else if ($("edStage").requestFullscreen) $("edStage").requestFullscreen().catch(() => {});
}
document.addEventListener("fullscreenchange", () => { api.set_fullscreen(!!document.fullscreenElement); edWake(); });

// на весь экран во время просмотра: мышь не двигается 2,5 с — шкала и кнопки гаснут, курсор прячется
let edIdleTimer = 0;
function edWake() {
  $("edStage").classList.remove("is-idle");
  clearTimeout(edIdleTimer);
  if (document.fullscreenElement === $("edStage") && !video.paused) {
    edIdleTimer = setTimeout(() => {
      if (document.fullscreenElement === $("edStage") && !video.paused && !$("edStage").matches(":has(> :not(.ed-screen):hover)"))
        $("edStage").classList.add("is-idle");
    }, 2500);
  }
}
["mousemove", "mousedown", "wheel"].forEach((name) => $("edStage").addEventListener(name, edWake, { passive: true }));
document.addEventListener("keydown", () => { if (document.fullscreenElement) edWake(); });
video.addEventListener("play", edWake);
video.addEventListener("pause", edWake);

["play", "pause", "seeked", "loadedmetadata", "ended", "timeupdate"].forEach((name) => video.addEventListener(name, drawPlayer));
video.addEventListener("play", playerNext);
$("pPlay").onclick = togglePlay;
$("pBack").onclick = (e) => seekBy(e.shiftKey ? -1 : -5);
$("pFwd").onclick = (e) => seekBy(e.shiftKey ? 1 : 5);
$("pPrevF").onclick = () => stepFrame(-1);
$("pNextF").onclick = () => stepFrame(1);
$("pMute").onclick = toggleMute;
$("pFull").onclick = toggleFull;
$("pSpeed").onchange = () => { setSpeed(parseFloat($("pSpeed").value)); $("pSpeed").blur(); };
$("edVolume").addEventListener("input", () => setVolume(parseFloat($("edVolume").value), true));
let screenClick = null;
$("edScreen").addEventListener("click", () => {   // одиночное нажатие — пауза, двойное — на весь экран
  clearTimeout(screenClick);
  screenClick = setTimeout(togglePlay, 220);
});
$("edScreen").addEventListener("dblclick", () => { clearTimeout(screenClick); toggleFull(); });
$("edScreen").addEventListener("wheel", (e) => { e.preventDefault(); setVolume(edVol + (e.deltaY < 0 ? 0.05 : -0.05)); }, { passive: false });

// шкала: нажатие и протяжка перематывают, ручки тянут края кусков, наведение показывает время
let scrubbing = false;
let edgeDrag = null;   // {seg, side}
function trackTime(e) {
  const r = $("edTrack").getBoundingClientRect();
  const part = Math.max(0, Math.min(1, (e.clientX - r.left) / r.width));
  return [part * (video.duration || 0), part * 100];
}
$("edTrack").addEventListener("pointerdown", (e) => {
  if (e.button !== 0 || !video.duration) return;
  $("edTrack").setPointerCapture(e.pointerId);
  const pin = e.target.closest(".tl-mark");
  if (pin) { seekTo(edClip.markers[parseInt(pin.dataset.mark, 10)]); return; }
  const handle = e.target.closest(".tl-h");
  if (handle) {   // тянут край куска
    rememberSegs();
    edgeDrag = { seg: parseInt(handle.dataset.seg, 10), side: handle.dataset.side };
    segSel = edgeDrag.seg;
    video.pause();
    drawTrim();
    return;
  }
  const seg = e.target.closest(".tl-seg");
  const was = segSel;
  segSel = seg ? parseInt(seg.dataset.seg, 10) : -1;
  if (segSel !== was) drawTrim();
  scrubbing = true;
  seekTo(trackTime(e)[0]);
});
$("edTrack").addEventListener("pointermove", (e) => {
  if (!video.duration) return;
  const [time, percent] = trackTime(e);
  $("trimTip").textContent = fmtTime(time);
  $("trimTip").style.left = percent + "%";
  $("trimTip").hidden = false;
  if (edgeDrag) {
    const k = edgeDrag.seg, g = segs[k];
    if (!g) return;
    if (edgeDrag.side === "l") g.a = Math.max(k > 0 ? segs[k - 1].b : 0, Math.min(time, g.b - MIN_SEG));
    else g.b = Math.min(k < segs.length - 1 ? segs[k + 1].a : video.duration, Math.max(time, g.a + MIN_SEG));
    seekTo(edgeDrag.side === "l" ? g.a : g.b);   // видно кадр, на котором встанет край
    drawTrim();
  } else if (scrubbing) seekTo(time);
});
["pointerup", "pointercancel"].forEach((name) => $("edTrack").addEventListener(name, () => {
  scrubbing = false;
  edgeDrag = null;
  drawPlayer();
}));
$("edTrack").addEventListener("pointerleave", () => { if (!scrubbing && !edgeDrag) $("trimTip").hidden = true; });

let edTracks = [];
let edDiscord = -1;   // какая из отдельных дорожек — Discord (номер в edTracks), -1 — нет такой
const VOICE_COLORS = ["#3EC6FF", "#FF5DA2", "#7CFF6B", "#B48CFF", "#FF9F1C", "#00E0C6", "#FFFFFF", "#FF4D4D"];
function edVoices() { return (edClip && edClip.voices) || []; }
function edPeople() { const seen = []; edVoices().forEach((v) => { if (!seen.includes(v.name)) seen.push(v.name); }); return seen; }
// Громкость друга в клипе: 0 — выключен, 1 — как есть (Discord отдаёт всех одним потоком — по его фразам)
function friendLevel(name) {
  if (((edClip && edClip.voices_off) || []).includes(name)) return 0;
  const v = ((edClip && edClip.voices_vol) || {})[name];
  return typeof v === "number" ? Math.max(0, Math.min(1, v)) : 1;
}
function friendsOff() { return edDiscord >= 0 && edPeople().some((n) => friendLevel(n) < 1); }
function friendsMuted() { return edDiscord >= 0 && edPeople().some((n) => friendLevel(n) === 0); }
function voiceLevelAt(t) {   // где говорят двое — тише из двух, как и в сохранённом клипе
  let level = 1, any = false;
  edVoices().forEach((v) => {
    if (t >= v.s - 0.12 && t <= v.e + 0.12) { any = true; level = Math.min(level, friendLevel(v.name)); }
  });
  return any ? level : 1;
}
function renderFriends() {
  const people = edPeople(), off = (edClip && edClip.voices_off) || [];
  $("edFriends").hidden = !people.length;
  $("tlVoices").hidden = !people.length;
  const dur = edDur();
  const lanes = $("tlVoices"), list = $("edFriendList");
  lanes.innerHTML = ""; list.innerHTML = "";
  if (!people.length) return;
  people.forEach((name, k) => {
    const color = VOICE_COLORS[k % VOICE_COLORS.length];
    const row = document.createElement("div");
    row.className = "tl-vrow" + (friendLevel(name) === 0 ? " is-off" : friendLevel(name) < 1 ? " is-quiet" : "");
    const label = document.createElement("b"); label.textContent = name;
    row.appendChild(label);
    edVoices().filter((v) => v.name === name).forEach((v) => {
      const bar = document.createElement("i");
      bar.style.left = (dur ? v.s / dur * 100 : 0) + "%";
      bar.style.width = (dur ? (v.e - v.s) / dur * 100 : 0) + "%";
      bar.style.background = color;
      row.appendChild(bar);
    });
    row.onclick = (e) => {   // к ближайшей фразе этого человека
      const r = row.getBoundingClientRect(), t = (e.clientX - r.left) / r.width * dur;
      const near = edVoices().filter((v) => v.name === name).sort((x, y) => Math.abs(x.s - t) - Math.abs(y.s - t))[0];
      if (near) seekTo(near.s);
    };
    lanes.appendChild(row);
    const item = document.createElement("label");
    const box = document.createElement("input");
    box.type = "checkbox"; box.checked = !off.includes(name); box.tabIndex = -1; box.disabled = edDiscord < 0;
    box.onchange = () => {
      const now = new Set((edClip.voices_off || []).filter((n) => n !== name));
      if (!box.checked) now.add(name);
      edClip.voices_off = [...now];
      api.set_voices_off(edClip.path, edClip.voices_off);
      renderFriends(); drawTrim(); applyTracks();
      osd(box.checked ? name + " — слышно" : name + " — приглушён в Discord");
    };
    const dot = document.createElement("i"); dot.style.background = color;
    item.append(box, dot, document.createTextNode(name));
    // своя громкость друга: 0–100% (там, где он говорит, Discord звучит тише)
    const vol = document.createElement("input");
    vol.type = "range"; vol.className = "tvol"; vol.min = "0"; vol.max = "1"; vol.step = "0.05"; vol.tabIndex = -1;
    vol.value = String(off.includes(name) ? 0 : friendLevel(name));
    vol.disabled = edDiscord < 0;
    vol.setAttribute("aria-label", "Громкость: " + name);
    const pct = document.createElement("em");
    pct.className = "tvol-pct";
    const showVol = () => {
      const v = Math.round(parseFloat(vol.value) * 100);
      pct.textContent = v === 100 || !box.checked ? "" : v + "%";
      vol.title = name + " в клипе: " + v + "% (двойное нажатие — 100%)";
    };
    showVol();
    const saveVol = (v) => {
      const levels = { ...(edClip.voices_vol || {}) };
      if (v >= 0.999 || v <= 0) delete levels[name]; else levels[name] = Math.round(v * 100) / 100;
      edClip.voices_vol = levels;
      api.set_voices_vol(edClip.path, levels);
      const wasOff = (edClip.voices_off || []).includes(name);
      if ((v <= 0) !== wasOff) {   // ползунок в ноль — друг выключен (снята галочка), поднят — снова слышен
        const now = new Set((edClip.voices_off || []).filter((n) => n !== name));
        if (v <= 0) now.add(name);
        edClip.voices_off = [...now];
        api.set_voices_off(edClip.path, edClip.voices_off);
      }
      renderFriends(); drawTrim(); applyTracks(); $("edStage").focus();
      osd(name + " — " + (v === 0 ? "приглушён в Discord" : Math.round(v * 100) + "%"));
    };
    vol.oninput = showVol;
    vol.onchange = () => saveVol(parseFloat(vol.value));
    vol.ondblclick = () => { vol.value = "1"; saveVol(1); };
    const wrap = document.createElement("span");
    wrap.className = "track-item";
    wrap.append(item, vol, pct);
    list.appendChild(wrap);
  });
  // где выключенный друг говорил одновременно с другим, приглушится и тот: звук Discord — общий на всех
  const offSpans = edVoices().filter((v) => friendLevel(v.name) < 1);
  const overlap = edVoices().some((v) => offSpans.some((o) => o !== v && o.name !== v.name && friendLevel(o.name) < friendLevel(v.name) && v.s < o.e && o.s < v.e));
  const note = $("edFriendNote");
  note.hidden = edDiscord >= 0 && !overlap;
  note.textContent = edDiscord < 0
    ? "Выключать друзей можно, когда у клипа есть отдельная дорожка Discord: Настройки → Звук → Дополнительно → «Отдельные дорожки» и Discord в списке программ (для новых клипов)"
    : "Discord отдаёт звук всех друзей одним потоком: где двое говорили одновременно, этот кусок звучит с громкостью тише из двух";
}
// Номера оставленных дорожек; null — все на месте (звук как есть).
const CLEAN_VOICE = "Голос без эффекта";
function trackVol(b) { return b.vol ? parseFloat(b.vol.value) : 1; }
function pickedTracks() {
  const fx = voiceFx();
  // как есть (общая дорожка) — все обычные дорожки включены на 100%, запасной голос без эффекта выключен, эффектов голоса нет
  if (!edTracks.length || (!fx && edTracks.every((b) => b.checked === !b.dataset.spare && (!b.checked || trackVol(b) === 1)))) return null;
  // дорожка с громкостью не 100% уходит как [номер, громкость], голос с эффектами — [номер, громкость, эффекты]
  return edTracks.filter((b) => b.checked).map((b) => {
    const n = parseInt(b.dataset.track, 10), v = trackVol(b);
    if (fx && isVoiceTrack(b)) return [n, v, fx];
    return v === 1 ? n : [n, v];
  });
}

// ---------------------------------------------------------------- эффекты голоса: ИИ-шумодав, компрессор, тембр
// Как у микрофона в Steal Your Voice, но для уже записанного клипа: на дорожки «Микрофон» и «Голос без эффекта».
// Слышно сразу в просмотре (дорожка с эффектами готовится в фоне) и так же — в сохранённом клипе.
const VOICE_FX = [
  { key: "denoise", name: "ИИ-шумодав", min: 0, max: 100, step: 5, def: 100,
    text: (v) => v + "%", hint: "Нейросеть убирает клавиатуру, вентилятор и гул даже под голосом. 100% — убрать всё, 60–80% — голос естественнее" },
  { key: "comp", name: "Компрессор", min: 0.5, max: 10, step: 0.5, def: 4,
    text: (v) => (v <= 3 ? "мягко " : v <= 6 ? "средне " : "сильно ") + v, hint: "Выравнивает громкость: тихое громче, крик тише" },
  { key: "tone", name: "Тембр", min: -5, max: 5, step: 0.5, def: 1.5,
    text: (v) => (v < 0 ? "теплее " : v > 0 ? "ярче " : "ровно ") + (v > 0 ? "+" : "") + v, hint: "Влево — теплее и глуше, вправо — ярче и разборчивее" },
];
const edFx = {};   // key: {on, box, range}
function isVoiceTrack(b) { return b.dataset.name === "Микрофон" || b.dataset.name === CLEAN_VOICE; }
function voiceFx() {
  if (!edTracks.some(isVoiceTrack)) return null;
  const out = { denoise: 0, comp: 0, tone: 0 };
  let any = false;
  VOICE_FX.forEach((f) => {
    const c = edFx[f.key];
    if (!c || !c.box.checked) return;
    const v = parseFloat(c.range.value);
    out[f.key] = f.key === "denoise" ? v / 100 : v;
    any = any || Math.abs(out[f.key]) >= 0.01;
  });
  return any ? out : null;
}
function renderVoiceFx() {
  const list = $("edFxList");
  list.innerHTML = "";
  const has = edTracks.some(isVoiceTrack);
  $("edVoiceFx").hidden = !has;
  if (!has) return;
  let saved = {};
  try { saved = JSON.parse(localStorage.getItem("mc_voice_fx") || "{}"); } catch (e) { saved = {}; }
  VOICE_FX.forEach((f) => {
    const label = document.createElement("label");
    const box = document.createElement("input");
    box.type = "checkbox"; box.checked = false; box.tabIndex = -1;   // каждый клип — без эффектов, пока не включишь
    label.append(box, document.createTextNode(f.name));
    label.title = f.hint;
    const range = document.createElement("input");
    range.type = "range"; range.className = "tvol"; range.min = String(f.min); range.max = String(f.max); range.step = String(f.step); range.tabIndex = -1;
    range.value = String(saved[f.key] != null ? saved[f.key] : f.def);
    range.setAttribute("aria-label", f.name);
    const pct = document.createElement("em");
    pct.className = "tvol-pct fx-val";
    const show = () => { pct.textContent = box.checked ? f.text(parseFloat(range.value)) : "выкл"; range.title = f.name + ": " + f.text(parseFloat(range.value)) + ". " + f.hint; };
    show();
    const changed = () => {
      show();
      saved[f.key] = parseFloat(range.value);
      try { localStorage.setItem("mc_voice_fx", JSON.stringify(saved)); } catch (e) { /* без памяти — не страшно */ }
      drawTrim(); applyTracks(); previewVoiceFx(); $("edStage").focus();
    };
    box.onchange = changed;
    range.oninput = show;
    range.onchange = () => { box.checked = true; changed(); };   // двинул ползунок — значит, нужен
    range.ondblclick = () => { range.value = String(f.def); box.checked = true; changed(); };
    edFx[f.key] = { box, range };
    const item = document.createElement("span");
    item.className = "track-item";
    item.append(label, range, pct);
    list.appendChild(item);
  });
  $("edFxNote").hidden = true;
}
let fxTimer = null, fxSerial = 0;
function previewVoiceFx() {
  clearTimeout(fxTimer);
  fxTimer = setTimeout(async () => {
    const clip = edClip, serial = ++fxSerial, fx = voiceFx(), note = $("edFxNote");
    if (!clip || !edAudio.length || edAudio.length !== edTracks.length) {
      note.hidden = !fx;
      note.textContent = "Эффекты голоса применятся в сохранённом клипе";
      return;
    }
    const jobs = edTracks.map((b, i) => [b, edAudio[i]]).filter(([b]) => isVoiceTrack(b));
    if (fx) { note.hidden = false; note.textContent = "Готовлю голос с эффектами — минутку…"; }
    let failed = false;
    for (const [b, a] of jobs) {
      const url = fx ? await api.clip_track_fx(clip.path, parseInt(b.dataset.track, 10), fx) : a.dataset.orig;
      if (serial !== fxSerial || edClip !== clip) return;   // пока готовили, эффекты поменяли
      if (!url) { failed = true; continue; }
      if (a.src !== url) { a.src = url; a.fixedAt = 0; }
    }
    syncAudio(true);
    note.hidden = !fx;
    note.textContent = failed ? "Голос с эффектами не подготовился для просмотра — в сохранённом клипе эффекты всё равно будут"
      : "Голос слышно с эффектами — так он и сохранится";
  }, 450);
}
// Отдельные дорожки играют рядом с видео: слышно только включённые — так же, как будет в сохранённом клипе.
let edAudio = [];      // по одному <audio> на каждую отдельную дорожку
let edSplit = false;   // сейчас звук идёт от отдельных дорожек, а само видео без звука
function syncAudio(force) {
  if (!edSplit) return;
  edAudio.forEach((a) => {
    a.playbackRate = video.playbackRate;
    const now = performance.now();   // подравниваем не чаще раза в секунду, иначе звук будет заикаться
    if (force || (Math.abs(a.currentTime - video.currentTime) > 0.05 && now - (a.fixedAt || 0) > 1000)) {
      a.fixedAt = now;
      try { a.currentTime = video.currentTime; } catch (e) { /* дорожка ещё не загрузилась */ }
    }
    const playing = !video.paused && !video.ended && video.readyState > 2 && !video.seeking;
    if (playing && a.paused) a.play().catch(() => {});
    else if (!playing && !a.paused) a.pause();
  });
}
function applyTracks() {
  const want = (pickedTracks() !== null || friendsOff()) && edAudio.length === edTracks.length && edAudio.length > 0;
  $("edTrackNote").hidden = pickedTracks() === null || want;
  if (!want && edSplit) edAudio.forEach((a) => a.pause());
  edSplit = want;
  applyVolume();
  syncAudio(true);
}
function dropAudio() {
  edAudio.forEach((a) => { a.pause(); a.removeAttribute("src"); a.load(); });
  edAudio = [];
  edSplit = false;
  $("edTrackNote").hidden = true;
  applyVolume();
}
["play", "playing", "pause", "waiting", "seeking", "ended", "ratechange", "timeupdate"].forEach((name) => video.addEventListener(name, () => syncAudio(false)));
video.addEventListener("seeked", () => syncAudio(true));

function editorNeighbors() {
  const index = edClip ? shownClips.findIndex((c) => c.path === edClip.path) : -1;
  return [index, index > 0 ? shownClips[index - 1] : null, index >= 0 && index < shownClips.length - 1 ? shownClips[index + 1] : null];
}
function stepClip(direction) {
  if (edBusy) return;
  const [, prev, next] = editorNeighbors();
  const clip = direction < 0 ? prev : next;
  if (clip) openEditor(clip);
}
// имя, которое программа дала сама («gmod_win64 2026-12-17 08-11-46»): вместо него — игра, а дата видна рядом
function editorTitle(clip) {
  const stamp = STAMP.exec(clip.name);
  if (!stamp) return clipName(clip);
  // имя без даты: «gmod_win64 2026-12-17 08-11-46» → «Garry's Mod»; у «Клип …» и «Запись …» — само слово;
  // смотрели видео — его название («firefox …» → «ДжоДжо»); « (вертикально)» и « (обрезка)» остаются
  const tail = clip.name.slice(stamp.index + stamp[0].length);
  const full = clipName(clip), at = STAMP.exec(full);
  const stem = (at ? full.slice(0, at.index) : full).replace(/\s*запись$/i, "").trim();
  return (clip.label || shownGame(clip) || clip.show || stem || (clip.recording ? "Запись" : "Клип")) + tail;
}
function cardTitle(clip) {   // в галерее у записи так и написано: «hl2 — запись»
  const title = editorTitle(clip);
  return clip.recording && STAMP.test(clip.name) && !/^Запись/.test(title) ? title + " — запись" : title;
}

// ---------------------------------------------------------------- звуковая волна на шкале
let edWave = null;
function drawWave() {
  const cv = $("tlWave");
  const w = cv.clientWidth, h = cv.clientHeight, dpr = window.devicePixelRatio || 1;
  cv.width = Math.round(w * dpr); cv.height = Math.round(h * dpr);
  const ctx = cv.getContext("2d");
  ctx.clearRect(0, 0, cv.width, cv.height);
  if (!edWave || !edWave.length || !w) return;
  const bars = Math.max(1, Math.floor(w / 3)), bw = cv.width / bars;
  ctx.fillStyle = "rgba(255, 230, 0, .85)";
  for (let i = 0; i < bars; i++) {   // в каждый столбик — самый громкий кусок своего отрезка
    let v = 0;
    const from = Math.floor(i * edWave.length / bars), to = Math.max(from + 1, Math.floor((i + 1) * edWave.length / bars));
    for (let j = from; j < to && j < edWave.length; j++) v = Math.max(v, edWave[j]);
    const bh = Math.max(1 * dpr, v * cv.height);
    ctx.fillRect(i * bw + dpr * 0.5, cv.height - bh, Math.max(1, bw - dpr), bh);
  }
}

let edRestore = null;   // после переименования: где была метка и какие куски
async function renameInEditor() {
  if (!edClip || edBusy) return;
  const clip = edClip;
  const value = await ask({ title: "Переименовать клип", input: clip.name, okLabel: "Переименовать" });
  if (!value || value === clip.name || edClip !== clip) return;
  const keep = { t: video.currentTime || 0, segs: JSON.parse(JSON.stringify(segs)), sel: segSel };
  // плеер держит файл открытым — отпускаем, иначе Windows не даст переименовать
  dropAudio();
  video.pause();
  video.removeAttribute("src");
  video.load();
  const target = await api.rename_clip(clip.path, value);
  if (!target) flash("Не удалось переименовать: такое имя уже есть или в нём недопустимые знаки", true);
  await loadClips();
  const fresh = shownClips.find((c) => c.path === (target || clip.path)) || Object.assign({}, clip, target ? { path: target, name: value, title: "" } : {});
  edRestore = keep;
  edSeekTo = keep.t;
  await openEditor(fresh, true);
  video.pause();
}

async function openEditor(clip, quiet) {
  edClip = clip;
  $("edCrop").hidden = true; drawCrop();
  $("edName").textContent = editorTitle(clip);
  $("edName").title = clip.name + " — дважды нажмите, чтобы переименовать";
  $("edWhen").textContent = clip.mtime ? fmtDate(clip.mtime) : "";
  edWave = null;
  drawWave();
  if (api.clip_wave) api.clip_wave(clip.path).then((res) => { if (edClip === clip && res && res.peaks) { edWave = res.peaks; drawWave(); } });
  const [index, prev, next] = editorNeighbors();
  $("edCount").textContent = index >= 0 ? (index + 1) + " из " + shownClips.length : "";
  $("edPrev").disabled = !prev;
  $("edNext").disabled = !next;
  $("editor").hidden = false;
  document.body.classList.add("is-watching");
  segs = []; segSel = -1; segUndo = [];
  $("tlCuts").innerHTML = ""; $("tlRuler").innerHTML = "";
  $("tlStrip").style.backgroundImage = "";
  api.clip_strip(clip.path).then((res) => { if (edClip === clip && res && res.image) $("tlStrip").style.backgroundImage = 'url("' + res.image + '")'; });
  $("edJob").hidden = true;
  $("trimText").textContent = "Загружаю клип…";
  $("pSpeed").value = "1";
  // отдельные звуковые дорожки: переключателями выбирается, что слышно здесь и что останется в сохранённом клипе
  edTracks = [];
  edDiscord = -1;
  dropAudio();
  $("edTracks").hidden = true;
  $("edOneTrack").hidden = true;
  $("edVoiceFx").hidden = true;
  renderFriends();
  video.autoplay = !quiet;   // открыли клип — он сразу играет
  video.src = await api.media_url(clip.path);
  $("edStage").focus();
  drawPlayer();
  const names = (await api.clip_tracks(clip.path)) || [];
  if (edClip !== clip) return;
  if (names.length < 2) { showOneTrack(names.length); return; }
  const list = $("edTrackList");
  list.innerHTML = "";
  names.slice(1).forEach((name, i) => {
    const label = document.createElement("label");
    const box = document.createElement("input");
    const spare = name === CLEAN_VOICE;   // голос без эффекта — запаска: в «Всё вместе» его нет, включается вместо «Микрофона»
    box.type = "checkbox"; box.checked = !spare; box.dataset.track = String(i + 1); box.dataset.spare = spare ? "1" : ""; box.tabIndex = -1;
    box.dataset.name = name;
    if (spare) label.title = "Голос до эффекта Steal Your Voice, прямо с микрофона. Выключите «Микрофон» и включите эту — в клипе будет обычный голос";
    box.onchange = () => { drawTrim(); applyTracks(); };
    label.append(box, document.createTextNode(name));
    // своя громкость дорожки в сохранённом клипе: 0–100%
    const vol = document.createElement("input");
    vol.type = "range"; vol.className = "tvol"; vol.min = "0"; vol.max = "1"; vol.step = "0.05"; vol.value = "1"; vol.tabIndex = -1;
    vol.setAttribute("aria-label", "Громкость дорожки «" + name + "»");
    const pctLabel = document.createElement("em");
    pctLabel.className = "tvol-pct";
    const showVol = () => {
      const v = Math.round(parseFloat(vol.value) * 100);
      pctLabel.textContent = v === 100 ? "" : v + "%";
      vol.title = "Громкость «" + name + "» в клипе: " + v + "% (двойное нажатие — 100%)";
    };
    showVol();
    vol.oninput = () => { showVol(); applyVolume(); };
    vol.onchange = () => { if (!box.checked && parseFloat(vol.value) > 0) box.checked = true; drawTrim(); applyTracks(); $("edStage").focus(); };
    vol.ondblclick = () => { vol.value = "1"; showVol(); drawTrim(); applyTracks(); };
    box.vol = vol;
    const item = document.createElement("span");
    item.className = "track-item";
    item.append(label, vol, pctLabel);
    list.appendChild(item);
    edTracks.push(box);
  });
  $("edTracks").hidden = false;
  renderVoiceFx();
  edDiscord = names.indexOf("Discord", 1) - 1;
  renderFriends();
  drawTrim();
  const urls = (await api.clip_track_urls(clip.path)) || [];
  if (edClip !== clip || urls.length !== edTracks.length) return;
  edAudio = urls.map((url) => { const a = new Audio(); a.preload = "auto"; a.src = url; a.dataset.orig = url; return a; });
  applyTracks();
  if (voiceFx()) previewVoiceFx();
}
// У клипа одна общая дорожка: игру не отделить от голоса. Объясняем почему и включаем отдельные дорожки для новых клипов.
function showOneTrack(count) {
  if (!count) return;   // в клипе нет звука вовсе
  const on = !!settings.separate_tracks;
  $("edTracksOn").hidden = on;
  $("edOneTrackNote").hidden = !on;
  $("edOneTrackNote").textContent = on ? "Отдельные дорожки уже включены — в новых клипах игру, микрофон и Discord можно будет убавлять по отдельности" : "";
  $("edOneTrack").hidden = false;
}
$("edTracksOn").addEventListener("click", async () => {
  applySettings(await api.set_settings({ separate_tracks: true }));
  if (edClip) showOneTrack(1);
  osd("Отдельные дорожки включены — для новых клипов");
  $("edStage").focus();
});
function closeEditor() {
  if (edBusy) api.cancel_job(edJobId || null);   // обрезку и сжатие — отменить; отправки идут дальше в фоне
  if (document.fullscreenElement) document.exitFullscreen();
  dropAudio();
  video.pause();
  video.removeAttribute("src");
  video.load();
  $("editor").hidden = true;
  document.body.classList.remove("is-watching");
  edClip = null;
}
video.addEventListener("loadedmetadata", () => {
  segUndo = [];
  if (edRestore && edRestore.segs.length) setSegs(edRestore.segs, edRestore.sel);
  else setSegs([{ a: 0, b: video.duration }], -1);
  edRestore = null;
  renderFriends();   // полоски фраз — по длине клипа
  if (edSeekTo != null) { seekTo(edSeekTo); edSeekTo = null; }
  applyVolume();
  drawCrop();
});
video.addEventListener("error", () => { if (edClip) $("trimText").textContent = "Этот клип не открывается во встроенном плеере — нажмите «Открыть в плеере»."; });
$("trimSetStart").onclick = markStart;
$("trimSetEnd").onclick = markEnd;
$("cutSplit").onclick = splitHere;
$("cutDelete").onclick = deleteSeg;
$("cutUndo").onclick = undoSegs;
$("trimReset").onclick = () => { rememberSegs(); setSegs([{ a: 0, b: video.duration || 0 }], -1); };
$("cutToMontage").onclick = addToMontage;
$("markAdd").onclick = addMarker;
$("edTrack").addEventListener("contextmenu", (e) => {
  const pin = e.target.closest(".tl-mark");
  if (!pin || !edClip) return;
  e.preventDefault();
  const list = edClip.markers.slice();
  list.splice(parseInt(pin.dataset.mark, 10), 1);
  saveMarkers(list);
  osd("Отметка убрана");
});
function saveMarkers(list) {
  if (!edClip) return;
  edClip.markers = list.slice().sort((a, b) => a - b);
  api.set_markers(edClip.path, edClip.markers);
  drawTrim();
  renderClips();
}
function addMarker() {
  if (!edClip || !edDur()) return;
  const t = Math.round(video.currentTime * 100) / 100;
  const list = (edClip.markers || []).filter((m) => Math.abs(m - t) > 0.3);
  list.push(t);
  saveMarkers(list);
  osd("Отметка " + fmtTime(t));
}
function jumpMarker(direction) {
  const list = (edClip && edClip.markers) || [];
  const t = video.currentTime;
  const next = direction > 0 ? list.find((m) => m > t + 0.15) : [...list].reverse().find((m) => m < t - 0.15);
  if (next == null) { osd(list.length ? (direction > 0 ? "Дальше отметок нет" : "Раньше отметок нет") : "Отметок нет"); return; }
  seekTo(next);
  osd("Отметка " + (list.indexOf(next) + 1) + " из " + list.length);
}
$("edClose").onclick = closeEditor;
$("edPrev").onclick = () => stepClip(-1);
$("edNext").onclick = () => stepClip(1);
$("edOpen").onclick = () => { video.pause(); if (edClip) api.open_clip(edClip.path); };
$("edCancel").onclick = () => api.cancel_job(edJobId || null);
document.addEventListener("keydown", (e) => {
  if ($("editor").hidden || !$("modal").hidden) return;
  const el = e.target, tag = el.tagName;
  if (tag === "TEXTAREA" || tag === "SELECT" || el.isContentEditable || (tag === "INPUT" && !["range", "checkbox"].includes(el.type))) return;
  if (e.ctrlKey && e.code === "KeyZ") { e.preventDefault(); undoSegs(); return; }
  if (e.ctrlKey || e.altKey || e.metaKey) return;
  const keys = {
    KeyS: splitHere, Delete: deleteSeg, Backspace: deleteSeg,
    KeyB: addMarker, KeyQ: () => jumpMarker(-1), KeyE: () => jumpMarker(1),
    Space: togglePlay, KeyK: togglePlay,
    ArrowLeft: () => seekBy(e.shiftKey ? -1 : -5), ArrowRight: () => seekBy(e.shiftKey ? 1 : 5),
    ArrowUp: () => setVolume(edVol + 0.05), ArrowDown: () => setVolume(edVol - 0.05),
    Comma: () => stepFrame(-1), Period: () => stepFrame(1),
    KeyI: markStart, KeyO: markEnd, KeyM: toggleMute, KeyF: toggleFull,
    Home: () => seekTo(0), End: () => seekTo(video.duration || 0),
    PageUp: () => stepClip(-1), PageDown: () => stepClip(1),
    Escape: () => { if (!$("edCrop").hidden) toggleCrop(false); else if (!document.fullscreenElement) closeEditor(); },
  };
  const action = keys[e.code];
  if (!action) return;
  e.preventDefault();
  if (e.code === "Space" && tag === "BUTTON") el.blur();   // иначе пробел ещё и «нажмёт» кнопку под фокусом
  action();
});
document.addEventListener("keyup", (e) => {
  if (e.code === "Space" && !$("editor").hidden && e.target.tagName === "BUTTON") e.preventDefault();
});

function setEditorBusy(busy) {
  edBusy = busy;
  $("edCompress").disabled = busy;
  $("edVertical").disabled = busy;
  $("edGif").disabled = busy;
  drawTrim();
}
let edJobId = 0;
async function runAction(action) {
  if (!edClip || (edBusy && action !== "send")) return;
  const dur = video.duration || 0;
  let a = null, b = null, parts = null;
  if (dur && trimmed()) {
    a = segs[0].a; b = segs[segs.length - 1].b;
    if (segs.length > 1) parts = segs.map((g) => [g.a, g.b]);
  }
  if (action === "link") {   // загрузка в хранилище — тоже в фоне, ссылка сама попадёт в буфер обмена
    const id = await api.clip_action(edClip.path, "link", a, b, pickedTracks(), parts, null);
    if (!id) { flash("Не получилось поставить клип в очередь", true); return; }
    sendUpsert({ id, name: clipName(edClip), channel: "ссылка", stage: "Готовлю…", percent: null });
    osd("Загружаю → ссылка");
    return;
  }
  if (action === "send") {   // отправка уходит в фон: окно свободно, можно сразу открывать следующий клип
    const chans = channelsList();
    if (!chans.length) { flash("Сначала добавьте канал: Настройки → Discord", true); return; }
    const ch = chans.find((c) => c.url === $("edChannel").value) || chans[0];
    const id = await api.clip_action(edClip.path, "send", a, b, pickedTracks(), parts, ch.url);
    if (!id) { flash("Не получилось поставить клип в очередь", true); return; }
    sendUpsert({ id, name: clipName(edClip), channel: ch.name, stage: "Готовлю…", percent: null });
    settings.discord_channel = ch.url;
    osd("В очередь → " + ch.name);
    return;
  }
  video.pause();
  setEditorBusy(true);
  edJobId = 0;
  showJob({ stage: "Начинаю…", percent: null });
  const id = await api.clip_action(edClip.path, action, a, b, pickedTracks(), parts, null, action === "vertical" ? edCropX : null);
  if (!id) finishJob({ ok: false, text: "Не получилось начать — подождите и попробуйте ещё раз." });
  else if (edBusy) edJobId = id;
}
function routeJob(data, done) {
  if (data.action === "send" || data.action === "link") (done ? sendDone : sendUpsert)(data);
  else if (data.action === "montage") (done ? mvFinishJob : mvShowJob)(data);
  else (done ? finishJob : showJob)(data);
}
function showJob(job) {
  if (job.id) edJobId = job.id;
  $("edJob").hidden = false;
  $("edJobText").textContent = job.stage + (job.percent != null ? " " + job.percent + "%" : "");
  $("edJobFill").parentElement.classList.toggle("is-unknown", job.percent == null);
  $("edJobFill").style.width = job.percent != null ? job.percent + "%" : "";
}
function finishJob(result) {
  setEditorBusy(false);
  edJobId = 0;
  $("edJob").hidden = true;
  flash(result.text, !result.ok);
  if (result.path || result.ok) loadClips();
}
$("edTrim").onclick = () => runAction("trim");
$("edGif").onclick = () => runAction("gif");

// ---------------------------------------------------------------- вертикальное видео 9:16
// Первое нажатие показывает рамку на видео (её можно двигать), второе — сохраняет.
let edCropX = 0.5;
try { edCropX = Math.max(0, Math.min(1, parseFloat(localStorage.getItem("mc_crop_x") || "0.5"))) || 0; } catch (e) { /* без памяти */ }
function videoRect() {   // где на экране сама картинка (видео вписано с чёрными полями)
  const box = $("edScreen").getBoundingClientRect();
  const vw = video.videoWidth || 16, vh = video.videoHeight || 9;
  const scale = Math.min(box.width / vw, box.height / vh);
  const w = vw * scale, h = vh * scale;
  return { left: (box.width - w) / 2, top: (box.height - h) / 2, w, h, box };
}
function drawCrop() {
  const on = !$("edCrop").hidden;
  $("edVertical").textContent = on ? "Сохранить 9:16" : "9:16";
  $("edVertical").classList.toggle("is-armed", on);
  $("edCropCancel").hidden = !on;
  if (!on) return;
  const r = videoRect();
  const fw = Math.min(r.w, r.h * 9 / 16);
  const f = $("edCropFrame");
  f.style.left = (r.left + (r.w - fw) * edCropX) + "px";
  f.style.top = r.top + "px";
  f.style.width = fw + "px";
  f.style.height = r.h + "px";
}
function toggleCrop(on) {
  $("edCrop").hidden = !on;
  drawCrop();
}
$("edVertical").onclick = () => {
  if ($("edCrop").hidden) { toggleCrop(true); osd("Подвиньте рамку и нажмите «Сохранить 9:16»"); return; }
  toggleCrop(false);
  runAction("vertical");
};
$("edCropCancel").onclick = () => toggleCrop(false);
$("edCrop").addEventListener("click", (e) => e.stopPropagation());
$("edCrop").addEventListener("dblclick", (e) => e.stopPropagation());
$("edCrop").addEventListener("pointerdown", (e) => {
  e.preventDefault(); e.stopPropagation();
  const r = videoRect();
  const fw = Math.min(r.w, r.h * 9 / 16);
  if (r.w - fw < 1) return;
  const frame = $("edCropFrame").getBoundingClientRect();
  const grab = e.target === $("edCropFrame") ? e.clientX - frame.left : fw / 2;   // за рамку — держим за то место, мимо — центр к курсору
  const move = (ev) => {
    const x = ev.clientX - r.box.left - r.left - grab;
    edCropX = Math.max(0, Math.min(1, x / (r.w - fw)));
    drawCrop();
  };
  move(e);
  const up = () => {
    window.removeEventListener("pointermove", move); window.removeEventListener("pointerup", up);
    try { localStorage.setItem("mc_crop_x", String(edCropX)); } catch (err) { /* без памяти */ }
  };
  window.addEventListener("pointermove", move); window.addEventListener("pointerup", up);
});

// ---------------------------------------------------------------- убрать тишину
// По звуковой волне: места, где долго тихо (на 14 дБ и больше тише громких моментов клипа), вырезаются из кусков.
const QUIET_MIN = 2.0, QUIET_PAD = 0.4;
function quietSpans() {
  const dur = edDur();
  if (!edWave || !edWave.length || !dur) return [];
  const sorted = edWave.slice().sort((x, y) => x - y);
  const loud = sorted[Math.floor(sorted.length * 0.9)];
  const thr = Math.max(0.15, Math.min(0.6, loud - 0.3));
  const step = dur / edWave.length, out = [];
  let from = -1;
  edWave.concat([1]).forEach((v, i) => {
    if (v < thr && i < edWave.length) { if (from < 0) from = i; return; }
    if (from >= 0) {
      const a = from * step, b = Math.min(dur, i * step);
      if (b - a >= QUIET_MIN) out.push({ a: a === 0 ? 0 : a + QUIET_PAD, b: b >= dur - 0.01 ? dur : b - QUIET_PAD });
      from = -1;
    }
  });
  return out.filter((q) => q.b - q.a > 0.3);
}
// ---------------------------------------------------------------- громкие моменты
// По той же волне: места, где звук держится заметно громче обычного для этого клипа (на ~10 дБ) хотя бы около
// секунды — крики, смех. Короткий выстрел или удар столько не держится. Флажок — чуть раньше, чтобы видеть, с чего началось.
const LOUD_HOLD = 1.0, LOUD_GAP = 3.0, LOUD_LEAD = 1.5, LOUD_MAX = 10;
function loudMoments() {
  const dur = edDur();
  if (!edWave || !edWave.length || !dur) return [];
  const n = edWave.length, step = dur / n;
  const heard = edWave.filter((v) => v > 0.05).sort((x, y) => x - y);
  if (heard.length < n * 0.2) return [];   // почти тишина
  const usual = heard[Math.floor(heard.length * 0.5)], top = heard[Math.floor(heard.length * 0.98)];
  const thr = Math.min(0.97, Math.max(usual + 0.2, top - 0.08));   // 0.2 — около 10 дБ громче обычного
  // В волне пик каждого столбика, а в долгой записи столбик почти секунда — один выстрел займёт его целиком.
  // Поэтому громко должно быть хотя бы в двух столбиках из трёх подряд.
  const win = Math.max(3, Math.round(LOUD_HOLD / step)), need = Math.max(2, Math.ceil(win / 2));
  const hot = edWave.map((_, i) => {   // за краем клипа — тишина, иначе выстрел в первые полсекунды сошёл бы за крик
    let over = 0;
    for (let j = Math.max(0, i - (win >> 1)); j < Math.min(n, i - (win >> 1) + win); j++) if (edWave[j] >= thr) over++;
    return over >= need;
  });
  const found = [];
  let from = -1, score = 0;
  hot.concat([false]).forEach((on, i) => {
    if (on) { if (from < 0) { from = i; score = 0; } score += edWave[i] - thr + 0.01; return; }
    if (from < 0) return;
    const a = from * step, b = i * step, last = found[found.length - 1];
    if (last && a - last.b < LOUD_GAP) { last.b = b; last.score += score; } else found.push({ a, b, score });
    from = -1;
  });
  return found.sort((x, y) => y.score - x.score).slice(0, LOUD_MAX).sort((x, y) => x.a - y.a);
}
function markLoud() {
  if (!edClip || !edDur()) return;
  if (!edWave) { osd("Звуковая волна ещё не готова"); return; }
  const loud = loudMoments();
  const old = edClip.markers || [];
  const fresh = loud.map((m) => Math.round(Math.max(0, m.a - LOUD_LEAD) * 100) / 100)
    .filter((t) => !old.some((m) => Math.abs(m - t) < 2));
  if (!loud.length) { osd("Громких моментов не нашлось"); return; }
  if (!fresh.length) { osd("Громкие моменты уже отмечены — Q и E, чтобы перейти"); return; }
  saveMarkers(old.concat(fresh));
  osd("Громких моментов: " + fresh.length + " — E к следующему, правая кнопка по флажку — убрать");
  if (video.paused) seekTo(fresh.find((t) => t > video.currentTime + 0.5) ?? fresh[0]);
}
$("markLoud").onclick = markLoud;

function cutSilence() {
  if (!edWave) { osd("Звуковая волна ещё не готова"); return; }
  const quiet = quietSpans();
  let list = segs.slice(), removed = 0;
  quiet.forEach((q) => {
    const next = [];
    list.forEach((g) => {
      if (q.b <= g.a || q.a >= g.b) { next.push(g); return; }
      removed += Math.min(g.b, q.b) - Math.max(g.a, q.a);
      if (q.a - g.a >= MIN_SEG) next.push({ a: g.a, b: q.a });
      if (g.b - q.b >= MIN_SEG) next.push({ a: q.b, b: g.b });
    });
    list = next;
  });
  if (removed < 0.3 || !list.length) { osd(list.length ? "Тихих мест не нашлось" : "Тут почти всё тихо — убирать нечего"); return; }
  rememberSegs();
  setSegs(list, -1);
  osd("Тишина убрана: −" + fmtTime(removed) + " (Ctrl+Z — вернуть)");
}
$("cutSilence").onclick = cutSilence;
$("edCompress").onclick = () => runAction("compress");
$("edSend").onclick = () => runAction("send");
$("edLink").onclick = async () => { if (await linkReady()) runAction("link"); };

// ---------------------------------------------------------------- Discord: каналы и отправка в фоне
// Каждая отправка встаёт в очередь и идёт сама: окно клипа свободно, можно сразу открыть и кинуть следующий.
// Ход отправок — в панели в левом нижнем углу, её можно свернуть.

const WEBHOOK_RE = /^https:\/\/(?:[a-z]+\.)?discord(?:app)?\.com\/api\/(?:v\d+\/)?webhooks\/\d+\/[\w-]+/i;
function channelsList() {
  let list = [];
  try { list = JSON.parse(settings.discord_channels || "[]"); } catch (_e) { list = []; }
  const out = [], seen = new Set();
  (Array.isArray(list) ? list : []).forEach((c) => {
    const url = String((c && c.url) || "").trim();
    if (!url || seen.has(url)) return;
    seen.add(url);
    out.push({ name: String(c.name || "").trim() || "Канал " + (out.length + 1), url });
  });
  const legacy = String(settings.discord_webhook || "").trim();
  if (!out.length && legacy) out.push({ name: "Канал", url: legacy });
  return out;
}
function lastChannel(chans) {
  return chans.find((c) => c.url === settings.discord_channel) || chans[0];
}

// меню у кнопки или у курсора: каналы Discord, действия с клипом. Ответ — выбранный пункт или null
let menuDone = null, menuAnchor = null;
function closeMenu(item) {
  $("chanMenu").hidden = true;
  const done = menuDone;
  menuDone = menuAnchor = null;
  if (done) done(item);
}
function showMenu(title, items, anchor, cls) {
  closeMenu(null);
  const menu = $("chanMenu");
  menu.className = "chan-menu" + (cls ? " " + cls : "");
  menu.innerHTML = "";
  const head = document.createElement("div");
  head.className = "chan-menu-head";
  head.textContent = title;
  menu.appendChild(head);
  items.forEach((item) => {
    const b = document.createElement("button");
    b.className = "chan-item" + (item.cls ? " " + item.cls : "");
    b.setAttribute("role", "menuitem");
    b.textContent = item.label;
    b.onclick = (e) => { e.stopPropagation(); closeMenu(item); };
    menu.appendChild(b);
  });
  menu.hidden = false;
  menuAnchor = anchor;
  const r = anchor.getBoundingClientRect();
  const w = menu.offsetWidth, h = menu.offsetHeight;
  menu.style.left = Math.max(8, Math.min(window.innerWidth - w - 8, r.left)) + "px";
  menu.style.top = (r.bottom + h + 8 < window.innerHeight ? r.bottom + 4 : Math.max(8, r.top - h - 4)) + "px";
  (menu.querySelector(".is-last") || menu.querySelector(".chan-item")).focus({ preventScroll: true });
  return new Promise((resolve) => { menuDone = resolve; });
}
document.addEventListener("mousedown", (e) => {
  if ($("chanMenu").hidden || $("chanMenu").contains(e.target)) return;
  if (menuAnchor instanceof Element && menuAnchor.classList.contains("link-more") && menuAnchor.contains(e.target) && e.button === 0) return;   // «⋯» закроет само
  closeMenu(null);
}, true);
document.addEventListener("wheel", (e) => { if (!$("chanMenu").hidden && !$("chanMenu").contains(e.target)) closeMenu(null); }, { capture: true, passive: true });
document.addEventListener("keydown", (e) => {
  if ($("chanMenu").hidden) return;
  if (e.key === "Escape" || e.key === "Tab") {
    e.preventDefault(); e.stopImmediatePropagation();
    const back = menuAnchor;
    closeMenu(null);
    if (back instanceof Element) back.focus({ preventScroll: true });
    return;
  }
  if (e.key === "ArrowDown" || e.key === "ArrowUp") {
    e.preventDefault();
    const items = [...$("chanMenu").querySelectorAll(".chan-item")];
    const i = items.indexOf(document.activeElement);
    items[(i + (e.key === "ArrowDown" ? 1 : -1) + items.length) % items.length].focus();
  }
}, true);
// выбор канала: один канал — сразу он, несколько — меню у кнопки
async function chooseChannel(anchor) {
  const chans = channelsList();
  if (!chans.length) {
    flash("Сначала добавьте канал: Настройки → Discord", true);
    return null;
  }
  if (chans.length === 1) return chans[0];
  const last = lastChannel(chans);
  const item = await showMenu("В какой канал?", chans.map((ch) => ({ label: "# " + ch.name, cls: ch === last ? "is-last" : "", ch })), anchor);
  return item && item.ch;
}

// клипы целиком — из галереи (одной кнопкой или выбранные пачкой)
async function sendWhole(paths, anchor) {
  if (!paths.length) return false;
  const ch = await chooseChannel(anchor);
  if (!ch) return false;
  const jobs = (await api.send_clips(paths, ch.url)) || [];
  jobs.forEach((j) => {
    const clip = clips.find((c) => c.path === j.path);
    sendUpsert({ id: j.id, name: clip ? clipName(clip) : j.path, channel: ch.name, stage: "В очереди…", percent: null });
  });
  if (!jobs.length) { flash("Не получилось поставить в очередь", true); return false; }
  settings.discord_channel = ch.url;
  syncChannelSelect();
  if (jobs.length > 1) flash("В очередь на отправку в «" + ch.name + "»: " + jobs.length);
  return true;
}

// панель отправок
const sends = new Map();          // id → {id, name, channel, stage, percent, state: run | ok | err, text}
const sendsFinished = new Set();  // итог мог прийти раньше, чем ответ «поставлено в очередь»
let sendsCollapsed = false;
try { sendsCollapsed = localStorage.getItem("mc_sends_collapsed") === "1"; } catch (_e) { /* хранилище недоступно */ }
function sendUpsert(d) {
  if (!d.id || sendsFinished.has(d.id)) return;
  const item = sends.get(d.id) || { id: d.id, state: "run" };
  ["name", "channel", "stage", "percent"].forEach((k) => { if (d[k] !== undefined && d[k] !== "") item[k] = d[k]; });
  if (d.percent === null) item.percent = null;
  sends.set(d.id, item);
  renderSends();
}
function sendDone(d) {
  sendsFinished.add(d.id);
  const item = sends.get(d.id) || { id: d.id };
  Object.assign(item, { name: d.name || item.name, channel: d.channel || item.channel, state: d.ok ? "ok" : "err", text: d.text || "", link: d.link || "" });
  sends.set(d.id, item);
  if (d.ok) setTimeout(() => { sends.delete(d.id); renderSends(); }, d.link ? 20000 : 7000);
  else if (d.text === "Отменено.") setTimeout(() => { sends.delete(d.id); renderSends(); }, 2500);
  if (d.path || d.ok) loadClips();   // рядом могла остаться сжатая копия
  renderSends();
}
function renderSends() {
  const list = $("sendsList");
  const items = [...sends.values()];
  $("sends").hidden = !items.length;
  if (!items.length) { document.documentElement.style.setProperty("--sends-h", "0px"); return; }
  const active = items.filter((i) => i.state === "run").length;
  const failed = items.filter((i) => i.state === "err").length;
  $("sendsTitle").textContent = active ? "Отправка в Discord · " + active : failed ? "Не отправилось: " + failed : "Отправлено";
  $("sends").classList.toggle("is-collapsed", sendsCollapsed);
  $("sends").classList.toggle("is-busy", active > 0);
  $("sendsHead").setAttribute("aria-expanded", sendsCollapsed ? "false" : "true");
  list.innerHTML = "";
  items.forEach((it) => {
    const row = document.createElement("div");
    row.className = "send-item is-" + it.state;
    const top = document.createElement("div");
    top.className = "send-top";
    const name = document.createElement("b");
    name.textContent = name.title = prettyName(niceName(it.name)) || "Клип";
    const ch = document.createElement("span");
    ch.className = "send-ch";
    ch.textContent = it.channel ? (it.channel === "ссылка" ? "🔗 " : "# ") + it.channel : "";
    const x = document.createElement("button");
    x.className = "send-x";
    x.textContent = "×";
    x.title = it.state === "run" ? "Отменить отправку" : "Убрать из списка";
    x.onclick = () => {
      if (it.state === "run") api.cancel_job(it.id);
      else { sends.delete(it.id); renderSends(); }
    };
    top.append(name, ch, x);
    row.appendChild(top);
    if (it.state === "run") {
      const bar = document.createElement("div");
      bar.className = "job-bar" + (it.percent == null ? " is-unknown" : "");
      const fill = document.createElement("i");
      if (it.percent != null) fill.style.width = it.percent + "%";
      bar.appendChild(fill);
      row.appendChild(bar);
    }
    const note = document.createElement("small");
    note.textContent = it.state === "run" ? (it.stage || "") + (it.percent != null ? " " + it.percent + "%" : "") : it.text;
    row.appendChild(note);
    if (it.link) {   // ссылка на клип в хранилище — можно скопировать ещё раз
      const copy = document.createElement("button");
      copy.className = "link send-copy";
      copy.textContent = "Скопировать ссылку";
      copy.title = it.link;
      copy.onclick = async () => { const ok = await api.copy_text(it.link); copy.textContent = ok ? "Скопировано" : "Не вышло"; };
      row.appendChild(copy);
    }
    list.appendChild(row);
  });
  document.documentElement.style.setProperty("--sends-h", ($("sends").offsetHeight + 12) + "px");   // сообщения — над панелью
}
$("sendsHead").onclick = () => {
  sendsCollapsed = !sendsCollapsed;
  try { localStorage.setItem("mc_sends_collapsed", sendsCollapsed ? "1" : "0"); } catch (_e) { /* не страшно */ }
  renderSends();
};

// выбор канала в окне клипа
function syncChannelSelect() {
  const sel = $("edChannel");
  const chans = channelsList();
  sel.innerHTML = "";
  chans.forEach((c) => sel.add(new Option("# " + c.name, c.url)));
  const last = lastChannel(chans);
  if (last) sel.value = last.url;
  sel.hidden = chans.length < 2;
  $("edSend").title = (chans.length === 1 ? "В канал «" + chans[0].name + "». " : "") + "Клип уйдёт в фоне — можно сразу открывать следующий";
}
$("edChannel").addEventListener("change", () => { api.set_settings({ discord_channel: $("edChannel").value }); settings.discord_channel = $("edChannel").value; });

// настройки: список каналов
let chanRows = [];
function renderChannels() {
  syncChannelSelect();
  const box = $("channelList");
  if (box.contains(document.activeElement)) return;   // не мешать, пока пользователь печатает
  chanRows = channelsList().map((c) => ({ ...c }));
  drawChannelRows();
}
function drawChannelRows() {
  const box = $("channelList");
  box.innerHTML = "";
  if (!chanRows.length) {
    const empty = document.createElement("small");
    empty.className = "channels-empty";
    empty.textContent = "Каналов пока нет — добавьте первый";
    box.appendChild(empty);
  }
  chanRows.forEach((row, i) => {
    const line = document.createElement("div");
    line.className = "channel";
    const name = document.createElement("input");
    name.type = "text"; name.className = "channel-name"; name.placeholder = "Название"; name.value = row.name; name.spellcheck = false;
    const url = document.createElement("input");
    url.type = "text"; url.className = "channel-url"; url.placeholder = "https://discord.com/api/webhooks/…"; url.value = row.url; url.spellcheck = false;
    const markUrl = () => url.classList.toggle("is-bad", !!url.value.trim() && !WEBHOOK_RE.test(url.value.trim()));
    markUrl();
    const del = document.createElement("button");
    del.className = "mini mini-quiet channel-del"; del.textContent = "×"; del.title = "Убрать канал";
    name.onchange = () => { row.name = name.value.trim(); saveChannels(); };
    url.oninput = markUrl;
    url.onchange = async () => {
      row.url = url.value.trim();
      saveChannels();
      if (row.url && !row.name && WEBHOOK_RE.test(row.url)) {   // имя вебхука из Discord — как подсказка
        const found = await api.webhook_name(row.url);
        if (found && !row.name) { row.name = found; name.value = found; saveChannels(); }
      }
    };
    del.onclick = () => { chanRows.splice(i, 1); saveChannels(); drawChannelRows(); };
    line.append(name, url, del);
    box.appendChild(line);
  });
}
async function saveChannels() {
  const clean = chanRows.filter((c) => c.url).map((c, i) => ({ name: c.name || "Канал " + (i + 1), url: c.url }));
  const values = { discord_channels: JSON.stringify(clean), discord_webhook: clean.length ? clean[0].url : "" };
  if (settings.discord_channel && !clean.some((c) => c.url === settings.discord_channel)) values.discord_channel = "";
  Object.assign(settings, values);
  syncChannelSelect();
  applySettings(await api.set_settings(values));
  drawBot();   // отметки «уже добавлен» у каналов бота
}
// бот Discord: серверы и каналы, вебхук канала — одним нажатием
let botData = null;
async function loadBot(token) {
  $("btnBot").disabled = true;
  $("botError").hidden = true;
  const data = await api.discord_bot(token === undefined ? null : token);
  $("btnBot").disabled = false;
  if (!data || data.error) {
    botData = null;
    $("botInfo").hidden = true;
    $("botServers").innerHTML = "";
    if (token !== undefined || settings.discord_bot_token) { $("botError").textContent = (data && data.error) || "Не вышло"; $("botError").hidden = false; }
    return;
  }
  botData = data;
  drawBot();
  if (data.id && !settings.discord_app_id) applySettings(await api.get_settings());   // номер для статуса взят у бота
}
function drawBot() {
  const box = $("botServers");
  box.innerHTML = "";
  if (!botData) return;
  $("botInfo").hidden = false;
  $("botStatus").textContent = "Бот " + botData.name + (botData.servers.length ? " · серверов: " + botData.servers.length : " пока ни на одном сервере");
  const have = new Set(channelsList().map((c) => c.url));
  botData.servers.forEach((srv) => {
    const block = document.createElement("div");
    block.className = "bot-server";
    const title = document.createElement("h3");
    title.textContent = srv.name;
    block.appendChild(title);
    if (srv.error) {
      const warn = document.createElement("small");
      warn.className = "warn"; warn.textContent = srv.error;
      block.appendChild(warn);
    }
    const list = document.createElement("div");
    list.className = "bot-channels";
    srv.channels.forEach((ch) => {
      const btn = document.createElement("button");
      const added = !!ch.url && have.has(ch.url);
      btn.className = "bot-channel" + (added ? " is-added" : "");
      btn.textContent = (added ? "✓ # " : "＋ # ") + ch.name;
      btn.title = added ? "Уже в списке каналов" : ch.url ? "В канале уже есть вебхук — добавить его" : "Создать вебхук и добавить канал";
      if (!added) btn.onclick = async () => {
        btn.disabled = true;
        const res = await api.discord_bot_add(ch.id, ch.name);
        if (!res || res.error) {
          btn.disabled = false;
          $("botError").textContent = (res && res.error) || "Не вышло"; $("botError").hidden = false;
          return;
        }
        ch.url = res.url;
        settings.discord_channels = res.channels;
        settings.discord_webhook = (channelsList()[0] || { url: "" }).url;
        renderChannels();
        drawBot();
      };
      list.appendChild(btn);
    });
    if (!srv.channels.length) {
      const none = document.createElement("small");
      none.textContent = "Текстовых каналов не видно";
      list.appendChild(none);
    }
    block.appendChild(list);
    box.appendChild(block);
  });
}
$("btnBot").onclick = () => loadBot($("botToken").value.trim());
$("botToken").addEventListener("keydown", (e) => { if (e.key === "Enter") loadBot($("botToken").value.trim()); });
$("btnBotInvite").onclick = () => { if (botData) api.open_discord_invite(botData.invite); };

$("btnAddChannel").onclick = () => {
  chanRows.push({ name: "", url: "" });
  drawChannelRows();
  const urls = $("channelList").querySelectorAll(".channel-url");
  urls[urls.length - 1].focus();
};

// ---------------------------------------------------------------- монтаж: дорожка, как в видеоредакторе
// Куски лежат на дорожке друг за другом, ширина — по длительности. Клипы перетаскиваются на дорожку
// из списка внизу или из Проводника, куски — мышью по дорожке, края кусков подрезаются ручками.

let montage = [];        // [{path, name, a, b, tracks, speed?, zoom?, cx?, cy?}] — b = null: до конца (пока длина не известна)
const MV_OPTS = { fade: 0, kind: "fade", music: "", music_name: "", music_vol: 0.35, duck: true };
let mvOpts = Object.assign({}, MV_OPTS);   // настройки всего ролика: переходы и музыка
let mvBusy = false;      // идёт склейка монтажа
let mvJobId = 0;
let mvVideo = $("mvVideo"), mvSpare = $("mvVideo2");   // идущий кусок и следующий за ним; на стыке меняются местами
const mvInfo = {};       // path -> {duration}
const mvStrip = {};      // path -> data-URL полосы кадров
const mvUrls = {};       // path -> адрес для плеера
let mvSel = -1, mvT = 0, mvPps = 20, mvUndo = [], mvSaveTimer = null;
let mvCur = -1, mvPath = null, mvToken = 0, mvWantPlay = false;
let mvDropIndex = null, mvDropAt = 0;   // куда класть видео, перетащенные из Проводника
const MV_MIN = 0.2;

const mvSpeed = (p) => p.speed || 1;
function mvLen(p) {   // сколько кусок длится в ролике — с учётом скорости
  return Math.max(0, p.b != null ? p.b - p.a : (mvInfo[p.path] ? mvInfo[p.path].duration - p.a : 0)) / mvSpeed(p);
}
// виды переходов: названия — из фильтра xfade, которым ролик склеивается (TRANSITIONS в tools.py)
const MV_KINDS = [["fade", "Наплыв"], ["fadeblack", "Через чёрное"], ["fadewhite", "Вспышка"], ["slideleft", "Сдвиг вбок"], ["slideup", "Сдвиг вверх"],
  ["wipeleft", "Шторка"], ["circleopen", "Круг"], ["zoomin", "Рывок вперёд"]];
const MV_JOINT_FADE = 0.6;
const mvKindName = (kind) => (MV_KINDS.find(([k]) => k === kind) || ["", "Без перехода"])[1];
function mvGoesOn(i) {   // кусок i продолжает предыдущий — клип просто разрезали
  const prev = montage[i - 1], p = montage[i];
  return !!prev && prev.path === p.path && prev.b != null && Math.abs(p.a - prev.b) < 0.05;
}
function mvFade(i) {   // длина перехода перед куском i (так же считает transition_between в tools.py)
  const prev = montage[i - 1], p = montage[i];
  if (!prev || !p || p.tr === "none" || (!p.tr && mvGoesOn(i))) return 0;
  const d = Math.min(p.tr ? p.td || mvOpts.fade || MV_JOINT_FADE : mvOpts.fade, mvLen(prev) * 0.4, mvLen(p) * 0.4);
  return d >= 0.1 ? d : 0;
}
const mvKind = (i) => (mvFade(i) ? montage[i].tr || mvOpts.kind || "fade" : "none");
function mvStarts() {   // при переходе куски накладываются: следующий начинается раньше, чем кончился предыдущий
  const out = [];
  let end = 0;
  montage.forEach((p, i) => { const s = end - mvFade(i); out.push(s); end = s + mvLen(p); });
  return out;
}
function mvTotal() { const s = mvStarts(), last = montage.length - 1; return last < 0 ? 0 : s[last] + mvLen(montage[last]); }
function mvLocate(T) {
  const starts = mvStarts();
  for (let i = 0; i < montage.length; i++) if (T < starts[i] + mvLen(montage[i]) - 0.001) return { i, local: Math.max(0, T - starts[i]) };
  const last = montage.length - 1;
  return { i: last, local: last >= 0 ? mvLen(montage[last]) : 0 };
}
function mvRemember() { mvUndo.push(JSON.stringify({ montage, mvSel, mvOpts })); if (mvUndo.length > 80) mvUndo.shift(); }
function mvUndoStep() {
  const last = mvUndo.pop();
  if (!last) { flash("Отменять нечего"); return; }
  const st = JSON.parse(last);
  montage = st.montage; mvSel = st.mvSel; mvOpts = st.mvOpts;
  mvLoadMusic();
  mvLook();
  mvChanged();
}
function mvChanged() {   // что-то поменялось: сохранить, перерисовать, обновить счётчик
  clearTimeout(mvSaveTimer);
  mvSaveTimer = setTimeout(() => api.save_montage({ pieces: montage, opts: mvOpts }), 400);
  $("navMontage").hidden = !montage.length;
  $("navMontage").textContent = montage.length;
  montage.forEach((p) => mvEnsure(p.path));
  if (mvSel >= montage.length) mvSel = montage.length - 1;
  if ($("view-montage").classList.contains("is-active")) mvRender();
}
async function mvEnsure(path) {   // длина и полоса кадров для куска
  if (!mvInfo[path]) {
    mvInfo[path] = { duration: 0, loading: true };
    const clip = clips.find((c) => c.path === path);
    const info = (clip && clip.duration) ? { duration: clip.duration } : await api.clip_info(path);
    mvInfo[path] = { duration: info && info.duration ? info.duration : 0 };
    montage.forEach((p) => { if (p.path === path && p.b == null && mvInfo[path].duration) p.b = mvInfo[path].duration; });
    mvChanged();
  }
  if (mvStrip[path] === undefined) {
    mvStrip[path] = null;
    const res = await api.clip_strip(path);
    if (res && res.image) { mvStrip[path] = res.image; mvRender(); }
  }
}
function mvAdd(items, index) {   // items: [{path, name, a?, b?, tracks?}]
  if (!items.length) return;
  mvRemember();
  const pieces = items.map((it) => ({ path: it.path, name: it.name || "", a: it.a || 0, b: it.b != null ? it.b : null, tracks: it.tracks || null }));
  const at = index == null || index < 0 || index > montage.length ? montage.length : index;
  montage.splice(at, 0, ...pieces);
  mvSel = at;
  mvChanged();
}

// ---- дорожка
function mvFitPps() {
  const total = mvTotal(), width = ($("mvTimeline").clientWidth || 800) - 24;
  return total > 0 ? Math.max(0.5, width / total) : 20;
}
function mvApplyZoom() { mvPps = mvFitPps() * Math.pow(2, parseFloat($("mvZoom").value) / 12.5); }
function mvRender() {
  mvApplyZoom();
  const track = $("mvTrack"), starts = mvStarts(), total = mvTotal();
  track.innerHTML = "";
  $("mvPlaceholder").hidden = montage.length > 0;
  $("mvHello").hidden = montage.length > 0;
  $("mvInner").style.width = Math.max(($("mvTimeline").clientWidth || 0) - 8, total * mvPps + 40) + "px";
  montage.forEach((p, i) => {
    const len = mvLen(p);
    const el = document.createElement("div");
    el.className = "mv-block" + (i === mvSel ? " is-sel" : "");
    el.dataset.i = i;
    el.style.left = starts[i] * mvPps + "px";
    el.style.width = Math.max(14, len * mvPps) + "px";
    const dur = mvInfo[p.path] && mvInfo[p.path].duration;
    if (mvStrip[p.path] && dur) {   // кадры именно той части клипа, что осталась в куске
      el.style.backgroundImage = 'url("' + mvStrip[p.path] + '")';
      el.style.backgroundSize = dur / mvSpeed(p) * mvPps + "px 100%";
      el.style.backgroundPosition = (-p.a / mvSpeed(p) * mvPps) + "px 0";
    }
    el.title = prettyName(niceName(p.name)) + " · " + fmtTime(p.a) + " – " + fmtTime(p.a + len * mvSpeed(p)) + "\nТащите — поменять порядок, края — подрезать";
    el.innerHTML = '<div class="mv-h l" data-side="l"></div><div class="mv-h r" data-side="r"></div>';
    const name = document.createElement("b"); name.textContent = (i + 1) + ". " + prettyName(niceName(p.name));
    const time = document.createElement("em"); time.textContent = [fmtTime(len), p.speed ? "×" + mvNum(p.speed) : "", p.zoom ? "🔍" + mvNum(p.zoom) : ""].filter(Boolean).join(" · ");
    const x = document.createElement("button"); x.className = "mv-x"; x.textContent = "×"; x.title = "Убрать с дорожки";
    x.addEventListener("pointerdown", (e) => e.stopPropagation());
    x.onclick = (e) => { e.stopPropagation(); mvRemember(); montage.splice(i, 1); mvSel = -1; mvChanged(); };
    const fade = mvFade(i);
    if (fade) {
      const f = document.createElement("i");
      f.className = "mv-fade"; f.style.width = fade * mvPps + "px";
      el.appendChild(f);
    }
    el.append(name, time, x);
    track.appendChild(el);
  });
  montage.forEach((p, i) => {   // кружок на стыке — свой переход
    if (!i || Math.min(mvLen(p), mvLen(montage[i - 1])) * mvPps < 30) return;
    const b = document.createElement("button"), kind = mvKind(i);
    b.className = "mv-joint" + (kind !== "none" ? " is-on" : "");
    b.style.left = (starts[i] + mvFade(i) / 2) * mvPps + "px";
    b.textContent = kind !== "none" ? "◐" : "+";
    b.title = "Переход: " + mvKindName(kind).toLowerCase() + (p.tr ? "" : " (как во всём ролике)") + " — нажмите, чтобы поменять";
    b.setAttribute("aria-label", "Переход перед куском " + (i + 1));
    b.addEventListener("pointerdown", (e) => e.stopPropagation());
    b.onclick = () => mvJointMenu(i, b);
    track.appendChild(b);
  });
  // деления
  const ruler = $("mvRuler");
  ruler.innerHTML = "";
  const steps = [0.5, 1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 1800, 3600];
  const step = steps.find((v) => v * mvPps >= 70) || 3600;
  for (let t = 0; t <= total + 0.001; t += step) {
    const tick = document.createElement("span");
    tick.style.left = t * mvPps + "px";
    const label = document.createElement("em");
    const m = Math.floor(t / 60), sec = t - m * 60;
    label.textContent = m + ":" + String(Math.floor(sec)).padStart(2, "0") + (step < 1 ? "." + Math.round((sec % 1) * 10) : "");
    tick.appendChild(label);
    ruler.appendChild(tick);
  }
  $("mvDelete").disabled = mvSel < 0;
  $("mvUndo").disabled = !mvUndo.length;
  $("mvJoin").disabled = !montage.length || mvBusy;
  $("mvClear").disabled = !montage.length;
  mvRenderFx();
  mvDrawHead();
}
function mvDrawHead() {
  const total = mvTotal();
  mvT = Math.max(0, Math.min(mvT, total));
  $("mvHead").style.left = mvT * mvPps + "px";
  $("mvTime").textContent = fmtTime(mvT) + " / " + fmtTime(total);
  const icon = mvVideo.paused ? "play" : "pause";
  if ($("mvPlay").dataset.icon !== icon) { $("mvPlay").dataset.icon = icon; $("mvPlay").innerHTML = ICONS[icon]; }
}
function mvTimeAt(clientX) {
  const r = $("mvInner").getBoundingClientRect();
  return Math.max(0, (clientX - r.left) / mvPps);
}
function mvIndexAt(clientX) {   // куда вставить: перед первым куском, середина которого правее курсора
  const T = mvTimeAt(clientX), starts = mvStarts();
  for (let i = 0; i < montage.length; i++) if (T < starts[i] + mvLen(montage[i]) / 2) return i;
  return montage.length;
}
function mvShowDrop(index) {
  const starts = mvStarts();
  const at = index < montage.length ? starts[index] : mvTotal();
  $("mvDrop").hidden = false;
  $("mvDrop").style.left = at * mvPps + "px";
}

async function mvJointMenu(i, anchor) {
  const p = montage[i], now = p.tr || "", length = mvFade(i);
  const all = mvOpts.fade && !mvGoesOn(i) ? mvKindName(mvOpts.kind).toLowerCase() : "без перехода";
  const mark = (on, label) => (on ? "✓ " : "") + label;
  const items = [{ label: mark(!now, "Как везде — " + all), set: { tr: "", td: 0 }, cls: now ? "" : "is-last" },
    { label: mark(now === "none", "Без перехода"), set: { tr: "none", td: 0 }, cls: now === "none" ? "is-last" : "" }]
    .concat(MV_KINDS.map(([kind, name]) => ({ label: mark(now === kind, name), set: { tr: kind }, cls: now === kind ? "is-last" : "" })));
  if (length) [[0.3, "Короткий"], [0.6, "Плавный"], [1, "Долгий"]].forEach(([sec, name]) =>
    items.push({ label: mark(now && Math.abs((p.td || mvOpts.fade || MV_JOINT_FADE) - sec) < 0.01, name + ", " + mvNum(sec) + " с"), set: { tr: mvKind(i), td: sec } }));
  const item = await showMenu("Переход " + i + " → " + (i + 1), items, anchor);
  if (!item || montage[i] !== p) return;
  mvRemember();
  Object.assign(p, item.set);
  if (!p.tr) delete p.tr;
  if (!p.td) delete p.td;
  mvChanged();
  mvShowJoint(i);
}
let mvStopAt = null;
function mvShowJoint(i) {   // сразу проиграть стык: секунда до перехода и секунда после
  const at = mvStarts()[i];
  mvVideo.pause();
  mvCur = -1;
  mvT = Math.max(0, at - 1);
  mvStopAt = Math.min(mvTotal(), at + mvFade(i) + 1);
  const { i: first, local } = mvLocate(mvT);
  mvLoad(first, local, true);
}

// мышь на дорожке: перемотка, выбор, перестановка кусков, подрезка краёв
let mvDrag = null;
$("mvTrack").addEventListener("pointerdown", (e) => {
  if (e.button !== 0) return;
  const block = e.target.closest(".mv-block");
  $("mvTrack").setPointerCapture(e.pointerId);
  if (!block) { mvSel = -1; mvSeek(mvTimeAt(e.clientX)); mvRender(); mvDrag = { kind: "seek" }; return; }
  const i = parseInt(block.dataset.i, 10);
  const handle = e.target.closest(".mv-h");
  mvVideo.pause();
  if (handle) {
    mvRemember();
    const p = montage[i];
    mvDrag = { kind: "trim", i, side: handle.dataset.side, x0: e.clientX, a0: p.a, b0: p.b != null ? p.b : p.a + mvLen(p) * mvSpeed(p) };
  } else {
    mvDrag = { kind: "move", i, x0: e.clientX, moved: false, el: block };
  }
  mvSel = i;
  block.classList.add("is-sel");
});
$("mvTrack").addEventListener("pointermove", (e) => {
  if (!mvDrag) return;
  if (mvDrag.kind === "seek") { mvSeek(mvTimeAt(e.clientX)); return; }
  const dx = e.clientX - mvDrag.x0;
  if (mvDrag.kind === "trim") {
    const p = montage[mvDrag.i], dur = (mvInfo[p.path] && mvInfo[p.path].duration) || mvDrag.b0;
    if (mvDrag.side === "l") p.a = Math.max(0, Math.min(mvDrag.a0 + dx / mvPps * mvSpeed(p), mvDrag.b0 - MV_MIN * mvSpeed(p)));
    else p.b = Math.min(dur, Math.max(mvDrag.b0 + dx / mvPps * mvSpeed(p), p.a + MV_MIN * mvSpeed(p)));
    mvRender();
    const local = mvDrag.side === "l" ? 0 : Math.max(0, mvLen(p) - 0.04);
    mvT = mvStarts()[mvDrag.i] + local;
    mvLoad(mvDrag.i, local, false);   // видно кадр, на котором встанет край
    mvDrawHead();
    return;
  }
  if (!mvDrag.moved && Math.abs(dx) < 6) return;
  mvDrag.moved = true;
  mvDrag.el.classList.add("is-moving");
  mvDrag.el.style.transform = "translateX(" + dx + "px)";
  mvDrag.to = mvIndexAt(e.clientX);
  mvShowDrop(mvDrag.to);
});
["pointerup", "pointercancel"].forEach((name) => $("mvTrack").addEventListener(name, (e) => {
  const d = mvDrag;
  mvDrag = null;
  $("mvDrop").hidden = true;
  if (!d) return;
  if (d.kind === "trim") { mvChanged(); return; }
  if (d.kind !== "move") return;
  if (d.moved && d.to != null && d.to !== d.i && d.to !== d.i + 1) {
    mvRemember();
    const [piece] = montage.splice(d.i, 1);
    const to = d.to > d.i ? d.to - 1 : d.to;
    montage.splice(to, 0, piece);
    mvSel = to;
    mvCur = -1;
    mvChanged();
  } else {
    if (!d.moved) mvSeek(mvTimeAt(e.clientX));
    mvRender();
  }
}));
$("mvRuler").addEventListener("pointerdown", (e) => { mvSeek(mvTimeAt(e.clientX)); });
$("mvTimeline").addEventListener("wheel", (e) => {
  if (!e.ctrlKey) return;
  e.preventDefault();
  const z = $("mvZoom");
  z.value = Math.max(0, Math.min(100, parseFloat(z.value) + (e.deltaY < 0 ? 6 : -6)));
  mvRender();
}, { passive: false });
$("mvZoom").addEventListener("input", mvRender);
$("mvFit").onclick = () => { $("mvZoom").value = 0; mvRender(); };

// перетаскивание на дорожку: клип из списка внизу или видео из Проводника
$("mvTimeline").addEventListener("dragover", (e) => {
  const types = [...(e.dataTransfer.types || [])];
  if (!types.includes("text/x-mc-clip") && !types.includes("Files")) return;
  e.preventDefault();
  e.dataTransfer.dropEffect = "copy";
  $("mvTimeline").classList.add("is-target");
  mvShowDrop(mvIndexAt(e.clientX));
});
$("mvTimeline").addEventListener("dragleave", (e) => {
  if (!$("mvTimeline").contains(e.relatedTarget)) { $("mvTimeline").classList.remove("is-target"); $("mvDrop").hidden = true; }
});
$("mvTimeline").addEventListener("drop", (e) => {
  e.preventDefault();
  $("mvTimeline").classList.remove("is-target");
  $("mvDrop").hidden = true;
  const index = mvIndexAt(e.clientX);
  const path = e.dataTransfer.getData("text/x-mc-clip");
  if (path) {
    const clip = clips.find((c) => c.path === path);
    if (clip) mvAdd([{ path: clip.path, name: clip.name, b: clip.duration || null }], index);
    return;
  }
  mvDropIndex = index; mvDropAt = Date.now();   // пути к файлам пришлёт программа (files_dropped)
});
// файл, брошенный мимо дорожки, не должен открываться в окне вместо интерфейса
document.addEventListener("dragover", (e) => { if ([...(e.dataTransfer.types || [])].includes("Files")) e.preventDefault(); });
document.addEventListener("drop", (e) => { if ([...(e.dataTransfer.types || [])].includes("Files")) e.preventDefault(); });
function mvFilesDropped(items) {
  const index = Date.now() - mvDropAt < 5000 ? mvDropIndex : null;
  mvDropIndex = null;
  mvAdd(items, index);
  if ($("editor").hidden) openView("montage");   // окно клипа открыто — не уводить из него
  flash("В монтаж: " + items.length + " " + plural(items.length, "видео", "видео", "видео"));
}

// ---- просмотр всей склейки
async function mvUrl(path) { if (!mvUrls[path]) mvUrls[path] = await api.media_url(path); return mvUrls[path]; }
async function mvLoad(i, local, play) {
  const token = ++mvToken, p = montage[i];
  if (!p) return;
  if (mvPath !== p.path) {
    const url = await mvUrl(p.path);
    if (token !== mvToken) return;
    mvPath = p.path;
    mvVideo.src = url;
    await new Promise((ok) => { mvVideo.addEventListener("loadedmetadata", ok, { once: true }); mvVideo.addEventListener("error", ok, { once: true }); });
    if (token !== mvToken) return;
  }
  mvCur = i;
  mvVideo.currentTime = p.a + local * mvSpeed(p);
  mvLook();
  if (play) mvVideo.play().catch(() => {});
}
function mvSeek(T) {
  if (!montage.length) return;
  mvStopAt = null;
  mvT = Math.max(0, Math.min(T, mvTotal()));
  const { i, local } = mvLocate(mvT);
  mvLoad(i, Math.min(local, Math.max(0, mvLen(montage[i]) - 0.04)), !mvVideo.paused);
  mvDrawHead();
}
function mvToggle() {
  if (!montage.length) return;
  mvStopAt = null;
  if (!mvVideo.paused) { mvVideo.pause(); mvDrawHead(); return; }
  if (mvT >= mvTotal() - 0.05) mvT = 0;
  const { i, local } = mvLocate(mvT);
  if (mvCur !== i || mvPath !== montage[i].path) mvLoad(i, local, true);
  else mvVideo.play().catch(() => {});
}
function mvNextPiece() {   // кусок кончился — следующий
  const n = mvCur + 1, p = montage[n];
  if (!p) { mvVideo.pause(); mvT = mvTotal(); return; }
  if (mvSparePath !== p.path || mvSpare.readyState < 2 || mvSpare.seeking) { mvLoad(n, mvFade(n), true); return; }   // не успел загрузиться
  mvToken++;
  mvVideo.pause();
  [mvVideo, mvSpare] = [mvSpare, mvVideo];   // следующий уже готов (а в переходе — и играет): просто меняем местами
  mvSparePath = mvPath;
  mvPath = p.path;
  mvCur = n;
  mvLook();
  mvVideo.play().catch(() => {});
}

// Следующий кусок заранее загружен во второй плеер: стыки без паузы, а во время перехода видно и слышно оба.
let mvSparePath = null, mvSpareSeek = 0, mvPainted = "";
const mvLayer = (v) => v.parentElement.parentElement;
function mvBlend() {
  const n = mvCur + 1, p = montage[n], shown = montage[mvCur];
  const trimming = mvDrag && mvDrag.kind === "trim";   // подрезаем край — нужен чистый кадр
  if (!p || !shown || trimming || !$("view-montage").classList.contains("is-active")) { mvPaint("none", 0); return; }
  if (mvSparePath !== p.path) {
    const path = mvSparePath = p.path;
    mvSpare.pause();
    mvUrl(path).then((url) => { if (mvSparePath === path) mvSpare.src = url; });
  }
  const fade = mvFade(n), local = mvT - mvStarts()[n], inside = fade > 0 && local >= 0 && mvSpare.readyState >= 2;
  const playing = inside && !mvVideo.paused;
  if (mvSpare.readyState >= 1) {
    const want = p.a + (fade > 0 ? Math.max(0, Math.min(local, fade)) : 0) * mvSpeed(p);
    const off = Math.abs(mvSpare.currentTime - want), now = performance.now();
    if (!mvSpare.seeking && off > (playing ? 0.2 * mvSpeed(p) : 0.03) && (!playing || now - mvSpareSeek > 1000)) { mvSpareSeek = now; mvSpare.currentTime = want; }
    if (mvSpare.playbackRate !== mvSpeed(p)) mvSpare.playbackRate = mvSpeed(p);
  }
  if (playing && mvSpare.paused) mvSpare.play().catch(() => {});
  else if (!playing && !mvSpare.paused) mvSpare.pause();
  if (inside) mvFit(mvSpare, p);
  mvPaint(inside ? mvKind(n) : "none", inside ? Math.min(1, local / fade) : 0);
}
const mvSmooth = (a, b, x) => { const t = Math.max(0, Math.min(1, (x - a) / (b - a))); return t * t * (3 - 2 * t); };
function mvPaint(kind, done) {   // done: 0 — виден только уходящий кусок, 1 — только приходящий. Формулы — как у xfade в FFmpeg
  const key = kind + done + mvVideo.id;
  if (key === mvPainted) return;
  mvPainted = key;
  const from = mvLayer(mvVideo), to = mvLayer(mvSpare), left = 1 - done;
  const a = { opacity: "", transform: "" }, b = { opacity: "", transform: "", clipPath: "", maskImage: "" };
  if (kind === "fade") b.opacity = done;
  else if (kind === "fadeblack" || kind === "fadewhite") {
    const old = left * mvSmooth(0.8, 1, left), fresh = done * (1 - mvSmooth(0.2, 1, left));
    b.opacity = fresh;
    a.opacity = fresh < 1 ? old / (1 - fresh) : 0;
  } else if (kind === "slideleft") { a.transform = "translateX(" + -done * 100 + "%)"; b.transform = "translateX(" + left * 100 + "%)"; }
  else if (kind === "slideup") { a.transform = "translateY(" + -done * 100 + "%)"; b.transform = "translateY(" + left * 100 + "%)"; }
  else if (kind === "wipeleft") b.clipPath = "inset(0 0 0 " + left * 100 + "%)";
  else if (kind === "circleopen") {
    const p = (left - 0.5) * 3;
    b.maskImage = "radial-gradient(circle farthest-corner at center, #000 " + -p * 100 + "%, transparent " + (1 - p) * 100 + "%)";
  } else if (kind === "zoomin") {
    a.transform = "scale(" + 1 / Math.max(0.001, mvSmooth(0.5, 1, left)) + ")";
    b.opacity = 1 - mvSmooth(0, 0.5, left);
  }
  Object.assign(from.style, { clipPath: "", maskImage: "", zIndex: 1 }, a);
  Object.assign(to.style, { zIndex: 2 }, b);
  from.classList.remove("is-off");
  to.classList.toggle("is-off", kind === "none");
  $("mvFrame").style.background = kind === "fadewhite" ? "#fff" : "#000";
  mvVideo.volume = kind === "none" ? 1 : left;
  mvSpare.volume = done;
}
function mvLoop() {
  if (!mvVideo.paused && mvCur >= 0 && montage[mvCur]) {
    const p = montage[mvCur], t = mvVideo.currentTime;
    const end = p.a + mvLen(p) * mvSpeed(p);
    if (t >= end - 0.03 * mvSpeed(p)) mvNextPiece();
    else mvT = mvStarts()[mvCur] + Math.max(0, t - p.a) / mvSpeed(p);
    mvDrawHead();
    const box = $("mvTimeline"), x = mvT * mvPps;   // метка не уходит за край
    if (x > box.scrollLeft + box.clientWidth - 40) box.scrollLeft = x - 80;
    if (mvStopAt != null && mvT >= mvStopAt) { mvStopAt = null; mvVideo.pause(); }
  }
  mvBlend();
  mvSyncMusic();
  mvLooping = $("view-montage").classList.contains("is-active");   // монтаж закрыт — не будим экран зря
  if (mvLooping) requestAnimationFrame(mvLoop);
}
let mvLooping = false;
function mvWake() { if (!mvLooping) { mvLooping = true; requestAnimationFrame(mvLoop); } }
[mvVideo, mvSpare].forEach((v) => {
  ["play", "pause"].forEach((n) => v.addEventListener(n, mvDrawHead));
  v.addEventListener("ended", () => { if (v === mvVideo && mvCur >= 0) mvNextPiece(); });   // файл чуть короче, чем написано в его заголовке
  v.addEventListener("loadedmetadata", () => { mvSizes[v === mvVideo ? mvPath : mvSparePath] = [v.videoWidth, v.videoHeight]; mvLook(); });
});
$("mvPlay").onclick = mvToggle;

// ---- скорость и приближение куска, переходы и музыка ролика
const mvMusic = new Audio();
let mvMusicPath = "";
const mvNum = (v) => String(v).replace(".", ",");
const mvSizes = {};      // path -> [ширина, высота] кадра
function mvFit(video, p) {   // кадр куска внутри кадра ролика и приближение — как при склейке
  const pic = video.parentElement, bw = $("mvFrame").clientWidth, bh = $("mvFrame").clientHeight;
  const vw = video.videoWidth, vh = video.videoHeight, zoom = (p && p.zoom) || 1;
  if (vw && vh && bw && bh) {   // рамка ровно по картинке: приближение не вылезает на чёрные поля
    const k = Math.min(bw / vw, bh / vh);
    Object.assign(pic.style, { width: vw * k + "px", height: vh * k + "px", left: (bw - vw * k) / 2 + "px", top: (bh - vh * k) / 2 + "px" });
  }
  video.style.transform = zoom > 1 ? "scale(" + zoom + ")" : "";
  video.style.transformOrigin = p && p.zoom ? p.cx * 100 + "% " + p.cy * 100 + "%" : "";
}
function mvLook() {   // показать в просмотре скорость и приближение текущего куска
  const p = montage[mvCur], box = $("mvScreen"), bw = box.clientWidth, bh = box.clientHeight;
  mvVideo.playbackRate = p ? mvSpeed(p) : 1;
  const [w, h] = (montage[0] && mvSizes[montage[0].path]) || [mvVideo.videoWidth, mvVideo.videoHeight];   // кадр ролика — как у первого клипа
  if (w && h && bw && bh) {
    const k = Math.min(bw / w, bh / h);
    Object.assign($("mvFrame").style, { inset: "auto", width: w * k + "px", height: h * k + "px", left: (bw - w * k) / 2 + "px", top: (bh - h * k) / 2 + "px" });
  }
  mvFit(mvVideo, p);
  box.classList.toggle("is-zoomed", !!(p && p.zoom > 1));
}
function mvRenderFx() {
  const p = montage[mvSel];
  $("mvSpeed").disabled = $("mvCloser").disabled = !p;
  $("mvSpeed").value = String(p ? mvSpeed(p) : 1);
  $("mvCloser").value = String((p && p.zoom) || 1);
  $("mvFxHint").textContent = !p ? "Выберите кусок на дорожке" : p.zoom ? "Тяните картинку — выберите, что приблизить" : "";
  $("mvKinds").value = mvOpts.fade ? mvOpts.kind : "none";
  $("mvFades").hidden = !mvOpts.fade;
  $("mvFades").value = String(mvOpts.fade);
  $("mvMusicPick").textContent = mvOpts.music ? "♪ " + mvOpts.music_name : "Добавить музыку…";
  ["mvMusicVol", "mvDuckRow", "mvMusicOff"].forEach((id) => { $(id).hidden = !mvOpts.music; });
  $("mvMusicVol").value = mvOpts.music_vol;
  $("mvDuck").checked = mvOpts.duck;
}
function mvShowPiece(i) {   // просмотр — на кусок i, если сейчас показан другой
  if (mvCur === i) { mvLook(); return; }
  mvT = mvStarts()[i];
  mvLoad(i, 0, false);
}
$("mvSpeed").onchange = (e) => {
  const p = montage[mvSel], v = parseFloat(e.target.value);
  if (!p) return;
  mvRemember();
  if (p.b == null && mvInfo[p.path]) p.b = mvInfo[p.path].duration || null;
  if (v === 1) delete p.speed; else p.speed = v;
  mvShowPiece(mvSel);
  mvChanged();
  mvSeek(mvStarts()[mvSel] + mvFade(mvSel));
};
$("mvCloser").onchange = (e) => {
  const p = montage[mvSel], v = parseFloat(e.target.value);
  if (!p) return;
  mvRemember();
  if (v === 1) { delete p.zoom; delete p.cx; delete p.cy; }
  else Object.assign(p, { zoom: v, cx: p.cx != null ? p.cx : 0.5, cy: p.cy != null ? p.cy : 0.5 });
  mvShowPiece(mvSel);
  mvChanged();
};
[["none", "нет"]].concat(MV_KINDS).forEach(([kind, name]) => $("mvKinds").add(new Option(name.toLowerCase(), kind)));
function mvSetFades(values) {   // переход во всём ролике; сразу показать первый стык, где он есть
  mvRemember();
  Object.assign(mvOpts, values);
  mvCur = -1;
  mvChanged();
  const i = montage.findIndex((p, n) => n && !p.tr && mvFade(n));
  if (i > 0) mvShowJoint(i); else mvSeek(mvT);
}
$("mvKinds").onchange = (e) => mvSetFades(e.target.value === "none" ? { fade: 0 } : { kind: e.target.value, fade: mvOpts.fade || MV_JOINT_FADE });
$("mvFades").onchange = (e) => mvSetFades({ fade: parseFloat(e.target.value) });
$("mvMusicPick").onclick = async () => {
  const got = await api.pick_music();
  if (!got) return;
  if (got.error) { flash(got.error, true); return; }
  mvRemember();
  Object.assign(mvOpts, { music: got.path, music_name: got.name });
  mvLoadMusic();
  mvChanged();
};
$("mvMusicOff").onclick = () => { mvRemember(); Object.assign(mvOpts, { music: "", music_name: "" }); mvLoadMusic(); mvChanged(); };
$("mvMusicVol").oninput = (e) => { mvOpts.music_vol = parseFloat(e.target.value); mvChanged(); };
$("mvDuck").onchange = (e) => { mvRemember(); mvOpts.duck = e.target.checked; mvChanged(); };
async function mvLoadMusic() {
  const path = mvOpts.music;
  if (path === mvMusicPath) return;
  mvMusicPath = path;
  mvMusic.pause();
  const url = path ? await api.music_url(path) : "";
  if (path !== mvMusicPath) return;
  if (url) mvMusic.src = url; else mvMusic.removeAttribute("src");
  if (path && !url) flash("Файл с музыкой не найден: " + mvOpts.music_name, true);
}
["mvSpeed", "mvCloser", "mvKinds", "mvFades"].forEach((id) => $(id).addEventListener("change", (e) => e.target.blur()));   // пробел — снова «играть»
mvMusic.loop = true;
function mvSyncMusic() {   // музыка в просмотре идёт вместе с роликом
  const on = !mvVideo.paused && mvOpts.music && mvMusic.duration > 0;
  if (!on) { if (!mvMusic.paused) mvMusic.pause(); return; }
  mvMusic.volume = Math.max(0, Math.min(1, mvOpts.music_vol));
  const want = mvT % mvMusic.duration, off = Math.abs(mvMusic.currentTime - want);
  if (Math.min(off, mvMusic.duration - off) > 0.4) mvMusic.currentTime = want;
  if (mvMusic.paused) mvMusic.play().catch(() => {});
}
// экран: нажатие — играть или пауза, а у приближённого куска можно тянуть картинку
let mvPan = null;
$("mvScreen").addEventListener("pointerdown", (e) => {
  if (e.button !== 0) return;
  const p = montage[mvCur];
  mvPan = { x: e.clientX, y: e.clientY, cx: p ? p.cx : 0, cy: p ? p.cy : 0, p: p && p.zoom ? p : null, moved: false };
  $("mvScreen").setPointerCapture(e.pointerId);
});
$("mvScreen").addEventListener("pointermove", (e) => {
  if (!mvPan || !mvPan.p) return;
  const dx = e.clientX - mvPan.x, dy = e.clientY - mvPan.y, p = mvPan.p, pic = mvVideo.parentElement;
  if (!mvPan.moved) {
    if (Math.hypot(dx, dy) < 5) return;
    mvPan.moved = true;
    mvRemember();
    mvSel = mvCur;
  }
  const to = (from, d, size) => Math.max(0, Math.min(1, from - d / (size * (p.zoom - 1))));
  p.cx = to(mvPan.cx, dx, pic.clientWidth);
  p.cy = to(mvPan.cy, dy, pic.clientHeight);
  mvLook();
});
$("mvScreen").addEventListener("pointerup", () => {
  const pan = mvPan;
  mvPan = null;
  if (!pan) return;
  if (pan.moved) mvChanged(); else mvToggle();
});
$("mvScreen").addEventListener("pointercancel", () => { mvPan = null; });

// ---- резка и прочее
function mvSplit() {
  if (!montage.length) return;
  const { i, local } = mvLocate(mvT), p = montage[i], len = mvLen(p);
  if (local < MV_MIN || len - local < MV_MIN) { flash("Слишком близко к краю куска"); return; }
  mvRemember();
  const cut = p.a + local * mvSpeed(p);
  montage.splice(i, 1, Object.assign({}, p, { b: cut }), Object.assign({}, p, { a: cut, b: p.a + len * mvSpeed(p), tr: undefined, td: undefined }));   // переход остаётся у первой половины
  mvSel = i + 1;
  mvChanged();
}
function mvDelete() {
  const i = mvSel >= 0 ? mvSel : (montage.length ? mvLocate(mvT).i : -1);
  if (i < 0) return;
  mvRemember();
  montage.splice(i, 1);
  mvSel = Math.min(i, montage.length - 1);
  mvCur = -1; mvPath = null;
  mvChanged();
  mvSeek(mvT);
}
$("mvSplit").onclick = mvSplit;
$("mvDelete").onclick = mvDelete;
$("mvUndo").onclick = mvUndoStep;
$("mvClear").onclick = async () => {
  if (await ask({ title: "Очистить монтаж?", text: "Все куски уйдут с дорожки. Сами клипы и видео не удаляются.", okLabel: "Очистить" }) !== true) return;
  mvRemember();
  montage = []; mvSel = -1; mvT = 0; mvCur = -1; mvPath = null;
  mvOpts = Object.assign({}, MV_OPTS, { fade: mvOpts.fade, kind: mvOpts.kind, music_vol: mvOpts.music_vol, duck: mvOpts.duck });
  mvLoadMusic();
  mvVideo.pause(); mvVideo.removeAttribute("src"); mvVideo.load();
  mvChanged();
};
$("mvAdd").onclick = async () => {
  const items = (await api.add_videos()) || [];
  if (items.length) { mvAdd(items, null); flash("В монтаж: " + items.length + " видео"); }
};
$("mvJoin").onclick = async () => {
  if (!montage.length || mvBusy) return;
  mvVideo.pause();
  mvBusy = true;
  mvShowJob({ stage: "Начинаю склейку…", percent: null });
  mvRender();
  const pieces = montage.map((p) => ({ path: p.path, start: p.a, end: p.b != null ? p.b : 0, tracks: p.tracks,
    speed: p.speed, zoom: p.zoom, cx: p.cx, cy: p.cy, tr: p.tr, td: p.td }));
  if (!(await api.montage(pieces, mvOpts))) mvFinishJob({ ok: false, text: "Сейчас занято другой задачей — подождите." });
};
$("mvCancel").onclick = () => api.cancel_job(mvJobId || null);
function mvShowJob(job) {
  if (job.id) mvJobId = job.id;
  $("mvJob").hidden = false;
  $("mvJobText").textContent = job.stage + (job.percent != null ? " " + job.percent + "%" : "");
  $("mvJobFill").parentElement.classList.toggle("is-unknown", job.percent == null);
  $("mvJobFill").style.width = job.percent != null ? job.percent + "%" : "";
}
function mvFinishJob(result) {
  mvBusy = false;
  mvJobId = 0;
  $("mvJob").hidden = true;
  flash(result.text, !result.ok);
  if (result.ok) loadClips();
  mvRender();
}
document.addEventListener("keydown", (e) => {
  if (!$("view-montage").classList.contains("is-active") || !$("editor").hidden || !$("modal").hidden) return;
  const el = e.target, tag = el.tagName;
  if (tag === "TEXTAREA" || tag === "SELECT" || el.isContentEditable || (tag === "INPUT" && !["range", "checkbox"].includes(el.type))) return;
  if (e.ctrlKey && e.code === "KeyZ") { e.preventDefault(); mvUndoStep(); return; }
  if (e.ctrlKey || e.altKey || e.metaKey) return;
  const keys = {
    Space: mvToggle, KeyK: mvToggle, KeyS: mvSplit, Delete: mvDelete, Backspace: mvDelete,
    ArrowLeft: () => mvSeek(mvT - (e.shiftKey ? 1 : 5)), ArrowRight: () => mvSeek(mvT + (e.shiftKey ? 1 : 5)),
    Home: () => mvSeek(0), End: () => mvSeek(mvTotal()),
  };
  const action = keys[e.code];
  if (!action) return;
  e.preventDefault();
  if (tag === "BUTTON") el.blur();
  action();
});
window.addEventListener("resize", () => { if ($("view-montage").classList.contains("is-active")) { mvRender(); mvLook(); } });

// ---- список клипов внизу
function mvRenderBin() {
  const box = $("mvBin");
  box.innerHTML = "";
  clips.forEach((clip) => {
    const card = document.createElement("div");
    card.className = "mv-card";
    card.draggable = true;
    card.title = prettyName(clipName(clip)) + " — перетащите на дорожку";
    const thumb = document.createElement("div");
    thumb.className = "mv-thumb";
    if (clip.duration != null) thumb.innerHTML = "<em>" + fmtDuration(clip.duration) + "</em>";
    api.get_thumb(clip.path).then((res) => { if (res && res.image) thumb.style.backgroundImage = 'url("' + res.image + '")'; });
    const name = document.createElement("div");
    name.className = "mv-name"; name.textContent = prettyName(clipName(clip));
    const plus = document.createElement("button");
    plus.className = "mv-plus"; plus.textContent = "+"; plus.title = "В конец дорожки";
    plus.onclick = () => mvAdd([{ path: clip.path, name: clip.name, b: clip.duration || null }], null);
    card.addEventListener("dragstart", (e) => {
      e.dataTransfer.setData("text/x-mc-clip", clip.path);
      e.dataTransfer.effectAllowed = "copy";
    });
    card.addEventListener("dragend", () => { $("mvTimeline").classList.remove("is-target"); $("mvDrop").hidden = true; });
    card.append(thumb, name, plus);
    box.appendChild(card);
  });
}
function openView(name) {
  const item = document.querySelector('.nav-item[data-view="' + name + '"]');
  if (item && !item.classList.contains("is-active")) item.click();
}

// ---- из окна клипа и из галереи
function addToMontage() {
  if (!edClip || !edDur()) return;
  const tracks = pickedTracks();
  mvAdd(segs.map((g) => ({ path: edClip.path, name: edClip.name, a: g.a, b: g.b, tracks })), null);
  flash("В монтаж: " + segs.length + " " + plural(segs.length, "кусок", "куска", "кусков") + " — раздел «Монтаж» слева");
}
$("selJoin").onclick = () => {
  const chosen = clips.filter((c) => picked.has(c.path)).sort((x, y) => x.mtime - y.mtime);   // по порядку записи
  if (!chosen.length) return;
  mvAdd(chosen.map((c) => ({ path: c.path, name: c.name, b: c.duration || null })), null);
  picked.clear();
  syncPicked();
  openView("montage");
  flash("Клипы на дорожке монтажа: подрежьте их и нажмите «Склеить в один ролик»");
};
// Черновик из лучших моментов: что взять, решает midnightclips/moments.py
async function bestMoments(paths) {
  const btn = $("mvBest"), label = "Лучшие моменты вечера";
  if (btn.disabled) return;
  openView("montage");
  if (montage.length) {
    const ok = await ask({ title: "Собрать новый черновик?", text: "На дорожке уже есть куски (" + montage.length + "). Черновик их заменит; вернуть — Ctrl+Z.", okLabel: "Заменить" });
    if (!ok) return;
  }
  btn.disabled = true;
  btn.textContent = "Ищу…";
  let res = null;
  try { res = await api.best_moments(paths || null); } finally { btn.disabled = false; btn.textContent = label; }
  if (!res || !res.pieces.length) {
    flash(!res || !res.clips ? "Клипов пока нет — собирать не из чего" : "Отметок и громких мест не нашлось (просмотрено клипов: " + res.clips + ")", true);
    return;
  }
  mvRemember();
  mvVideo.pause();
  mvT = 0; mvCur = -1; mvPath = null;
  montage = res.pieces.map((p) => ({ path: p.path, name: p.name, a: p.a, b: p.b, tracks: null }));
  mvSel = 0;
  mvChanged();
  const used = new Set(res.pieces.map((p) => p.path)).size;
  flash("Черновик: " + montage.length + " " + plural(montage.length, "кусок", "куска", "кусков") + " из " + used + " " + plural(used, "клипа", "клипов", "клипов")
    + ", " + fmtDuration(mvTotal()) + (paths ? "" : " — вечер " + fmtDate(res.from)));
}
$("mvBest").onclick = () => bestMoments(null);
$("selBest").onclick = () => { const paths = [...picked]; clearPicked(); bestMoments(paths); };
async function loadMontage() {   // монтаж сохраняется между запусками
  const saved = await api.get_montage();
  if (!saved || !Array.isArray(saved.pieces)) return;
  mvOpts = Object.assign({}, MV_OPTS, saved.opts);
  mvLoadMusic();
  if (saved.pieces.length) { montage = saved.pieces; mvChanged(); }
}

// Steal Your Voice запущен — можно выбрать его пресет на время записи
async function renderSyv() {
  const state = await api.syv_state();
  const sel = $("selSyvPreset");
  const presets = state && state.presets ? state.presets : [];
  $("rowSyvPreset").hidden = !presets.length && !settings.syv_preset_record;
  sel.innerHTML = "";
  sel.add(new Option("Не менять", ""));
  presets.forEach((name) => sel.add(new Option(name, name)));
  if (settings.syv_preset_record && !presets.includes(settings.syv_preset_record))
    sel.add(new Option(settings.syv_preset_record + " (нет в Steal Your Voice)", settings.syv_preset_record));
  sel.value = settings.syv_preset_record || "";
  let hidden = [];
  try { hidden = JSON.parse(settings.syv_hidden_presets || "[]"); } catch (e) { hidden = []; }
  $("rowSyvHidden").hidden = !hidden.length;
  $("syvHiddenText").textContent = hidden.join(", ");
}
$("btnSyvUnhide").onclick = () => saveSetting("syv_hidden_presets", "").then(renderSyv);

async function renderDrives() {
  const list = (await api.list_drives()) || [];
  $("rowDrives").hidden = list.length < 2;   // диск один — выбирать не из чего
  const box = $("drives");
  box.innerHTML = "";
  list.forEach((d) => {
    const b = document.createElement("button");
    b.className = "drive" + (d.current ? " is-current" : "") + (d.free < 10 * 1073741824 ? " is-low" : "");
    const kind = d.network ? "сетевой" : d.removable ? "съёмный" : "";
    const name = document.createElement("span");
    name.textContent = d.root.slice(0, 2) + (d.label ? " " + d.label : "");
    const info = document.createElement("small");
    info.textContent = "свободно " + fmtSize(d.free) + " из " + fmtSize(d.total) + (kind ? " · " + kind : "");
    const fill = document.createElement("span");
    fill.className = "drive-fill";
    fill.innerHTML = "<i></i>";
    fill.firstChild.style.width = Math.round(100 * (1 - d.free / Math.max(1, d.total))) + "%";
    b.append(name, info, fill);
    b.title = d.current ? "Клипы сохраняются на этот диск" : "Сохранять клипы в " + d.target;
    b.onclick = () => { if (!d.current) changeFolder(api.use_drive(d.root)); };
    box.appendChild(b);
  });
}

async function changeFolder(request) {
  const res = await request;
  if (!res) return;   // окно выбора папки закрыли
  applySettings(res.settings);
  renderDrives();
  if (!res.ok) { flash(res.error, true); return; }
  if (!res.old) return;
  loadClips();
  flash("Новые клипы будут сохраняться в " + res.settings.clips_dir_resolved);
  if (res.old_count > 0) {
    const yes = await ask({
      title: "Перенести старые клипы?",
      text: "В прежней папке (" + res.old + ") осталось клипов: " + res.old_count + ", " + fmtSize(res.old_bytes)
        + ". Перенести их в новую папку, чтобы они были в галерее? Избранное и теги сохранятся."
        + (res.old_bytes > 5e9 ? " На другой диск это займёт какое-то время — запись при этом продолжается." : ""),
      okLabel: "Перенести",
    });
    if (yes === true && await api.move_clips(res.old)) showMove({ percent: 0, name: "" });
  }
}

function showMove(m) {
  $("moveBox").hidden = false;
  $("moveText").textContent = "Переношу" + (m.name ? ": " + m.name : " клипы…");
  $("moveFill").style.width = (m.percent || 0) + "%";
}
function finishMove(result) {
  $("moveBox").hidden = true;
  flash(result.text, !result.ok);
  loadClips();
  api.get_settings().then(applySettings);
  renderDrives();
}

// ---------------------------------------------------------------- настройки

// Разделы: открыт один, поэтому листать почти не нужно
let setTab = "rec";
function openSetTab(tab) {
  setTab = tab;
  if ($("setFind").value) { $("setFind").value = ""; findSettings(); return; }   // findSettings сам откроет раздел
  document.querySelectorAll("#setTabs .set-tab").forEach((b) => {
    const on = b.dataset.open === tab;
    b.classList.toggle("is-active", on);
    if (on) b.setAttribute("aria-current", "true"); else b.removeAttribute("aria-current");
  });
  document.querySelectorAll("#view-settings .panel").forEach((p) => p.classList.toggle("is-open", p.dataset.tab === tab));
  $("view-settings").scrollTop = 0;
}
function markSetTabs() {   // предупреждение в закрытом разделе видно по значку на вкладке
  document.querySelectorAll("#setTabs .set-tab").forEach((b) => {
    const warn = document.querySelector('#view-settings .panel[data-tab="' + b.dataset.open + '"] small.warn:not([hidden])');
    b.classList.toggle("has-warn", !!warn);
    b.title = warn ? warn.textContent : "";
  });
}
// Поиск: видны только подходящие строки всех разделов сразу, менять настройки можно прямо здесь
const plain = (text) => String(text || "").toLowerCase().replace(/ё/g, "е");
function findWords(query) {   // «клавиша» найдёт и «клавиши»: окончание длинных русских слов не важно
  return plain(query).split(/[^a-zа-я0-9.+]+/).filter(Boolean).map((w) => (w.length > 4 ? w.replace(/[аеиоуыэюяйь]{1,2}$/, "") : w));
}
let findOpened = [];   // «Дополнительно», раскрытые поиском, — потом закрыть обратно
function findSettings() {
  const view = $("view-settings"), words = findWords($("setFind").value), on = words.length > 0;
  view.classList.toggle("is-finding", on);
  view.querySelectorAll(".is-miss").forEach((el) => el.classList.remove("is-miss"));
  if (window.CSS && CSS.highlights) CSS.highlights.delete("find");
  if (!on) {
    findOpened.forEach((d) => { d.open = false; });
    findOpened = [];
    $("setNone").hidden = true;
    openSetTab(setTab);
    return;
  }
  const hit = (text) => words.every((w) => plain(text).includes(w));
  let total = 0;
  view.querySelectorAll(".panel").forEach((panel) => {
    const title = panel.querySelector("h2").textContent + " " + (panel.dataset.find || "");
    const whole = hit(title);   // «горячие клавиши» — раздел целиком
    let count = 0, named = false;   // named — слово в самом названии настройки, а не в пояснении
    panel.querySelectorAll(".row, .presets, .audio-list").forEach((el) => {
      const ok = whole || hit(title + " " + el.textContent + " " + (el.dataset.find || "")) && words.some((w) => plain(el.textContent + " " + (el.dataset.find || "")).includes(w));
      el.classList.toggle("is-miss", !ok);
      if (!ok || el.closest("[hidden]")) return;
      count++;
      const name = el.matches(".row") && el.querySelector("span");
      if (name && name.firstChild && hit(name.firstChild.textContent + " " + (el.dataset.find || ""))) named = true;
    });
    panel.querySelectorAll(".panel-note").forEach((el) => el.classList.toggle("is-miss", !whole));
    panel.querySelectorAll("details").forEach((d) => {
      const any = [...d.querySelectorAll(".row")].some((r) => !r.classList.contains("is-miss") && !r.hidden);
      d.classList.toggle("is-miss", !any);
      if (any && !d.open) { d.open = true; findOpened.push(d); }
    });
    panel.classList.toggle("is-open", count > 0);
    panel.style.order = whole ? 1 : named ? 2 : 3;   // самое подходящее — сверху
    total += count;
  });
  document.querySelectorAll("#setTabs .set-tab").forEach((b) => { b.classList.remove("is-active"); b.removeAttribute("aria-current"); });
  $("setNone").hidden = total > 0;
  if (window.CSS && CSS.highlights) {   // найденные слова — подсветкой, разметка не меняется
    const ranges = [];
    view.querySelectorAll(".panel.is-open").forEach((panel) => {
      const walk = document.createTreeWalker(panel, NodeFilter.SHOW_TEXT);
      while (walk.nextNode()) {
        const node = walk.currentNode, text = plain(node.data);
        if (node.parentElement.closest(".is-miss, select, h2, summary")) continue;
        words.forEach((w) => {
          for (let i = text.indexOf(w); i >= 0; i = text.indexOf(w, i + w.length)) {
            const r = document.createRange();
            r.setStart(node, i); r.setEnd(node, i + w.length);
            ranges.push(r);
          }
        });
      }
    });
    CSS.highlights.set("find", new Highlight(...ranges));
  }
}
$("setFind").addEventListener("input", () => { findSettings(); $("view-settings").scrollTop = 0; });
$("setFind").addEventListener("keydown", (e) => { if (e.key === "Escape") { $("setFind").value = ""; findSettings(); } });
document.addEventListener("keydown", (e) => {
  if (e.ctrlKey && e.code === "KeyF" && !rebinding && $("view-settings").classList.contains("is-active") && $("editor").hidden) {
    e.preventDefault(); $("setFind").focus(); $("setFind").select();
  }
});
document.querySelectorAll("#setTabs .set-tab").forEach((b) => { b.onclick = () => openSetTab(b.dataset.open); });
openSetTab("rec");

function applySettings(s) {
  settings = s;
  document.querySelectorAll("[data-key]").forEach((el) => {
    const value = s[el.dataset.key];
    if (el.type === "checkbox") el.checked = !!value;
    else {
      if (el.tagName === "SELECT" && ![...el.options].some((o) => o.value === String(value))) {
        el.add(new Option(String(value), String(value)));
      }
      el.value = value;
    }
  });
  document.querySelectorAll("[data-cleanup]").forEach((el) => { el.value = String(s[el.dataset.cleanup] || 0); });
  $("presenceNote").textContent = s.presence_note ? "Сейчас: " + s.presence_note : "";
  $("presenceNote").hidden = !s.presence_note;
  $("introNote").textContent = s.intro_note ? "Сейчас: " + s.intro_note : "";
  $("introNote").hidden = !s.intro_note;
  document.querySelectorAll("[data-hotkey]").forEach((el) => { el.textContent = s[el.dataset.hotkey] || "Не задано"; });
  $("kbdClip").textContent = $("kbdEmpty").textContent = s.hotkey_clip || "кнопкой";
  $("kbdRec").textContent = s.hotkey_record || "кнопкой";
  $("clipLen").textContent = fmtBuffer(s.buffer_seconds);
  $("clipsDir").textContent = s.clips_dir_resolved || "";
  $("clipsFree").textContent = s.clips_free != null ? "Свободно на диске: " + fmtSize(s.clips_free) : "";
  $("clipsDirWarn").hidden = !s.clips_dir_missing;
  $("clipsDirWarn").textContent = s.clips_dir_missing ? "Выбранная папка " + s.clips_dir_missing
    + " сейчас недоступна (диск отключён?) — клипы временно сохраняются сюда" : "";
  $("btnDefaultDir").hidden = !s.clips_dir;
  if (s.moving) $("moveBox").hidden = false;
  $("edCompress").textContent = "Сжать до " + s.discord_limit_mb + " МБ";
  renderChannels();
  renderCloud(s);
  $("volText").textContent = s.sound_volume + "%" + (s.sound_volume > 100 ? " — громче исходного файла" : "");
  // голос без эффекта: только когда микрофон — шина Voicemeeter (там эффекты Steal Your Voice)
  const vmMic = /voicemeeter/i.test(s.mic || "");
  $("rowCleanVoice").hidden = !vmMic || !s.separate_tracks;
  $("cleanVoiceNote").dataset.base = $("cleanVoiceNote").dataset.base || $("cleanVoiceNote").textContent;
  $("cleanVoiceNote").textContent = $("cleanVoiceNote").dataset.base + (s.syv_mic_device
    ? ". Микрофон: " + s.syv_mic_device
    : ". Устройство микрофона узнаётся у Steal Your Voice — запустите его хотя бы раз");
  $("rowWindow").hidden = s.capture_target !== "window";
  $("rowGame").hidden = s.capture_target !== "game";
  const selWin = $("selWindow");
  if (s.window_exe && ![...selWin.options].some((o) => o.value === s.window_exe)) selWin.add(new Option(s.window_exe, s.window_exe));
  selWin.value = s.window_exe || "";
  renderSounds();
  if (s.audio_mode === "apps" && !heardAsked) { heardAsked = true; refreshHeardApps(); }
  renderApps();
  renderPresets();
  markSetTabs();
  if ($("setFind").value) findSettings();   // строки перерисованы — отобрать заново
}
async function saveSetting(key, value) {
  applySettings(await api.set_settings({ [key]: value }));
  applyState(await api.get_state());
}
document.querySelectorAll("[data-key]").forEach((el) => {
  el.addEventListener("change", () => {
    let value = el.type === "checkbox" ? el.checked : el.value;
    if (el.dataset.type === "int") value = parseInt(value, 10) || 0;
    saveSetting(el.dataset.key, value);
  });
});

// Ссылки на клипы: куда загружать (catbox.moe без настройки или своё хранилище) и проверка
const CLOUD_OWN_KEYS = ["cloud_endpoint", "cloud_bucket", "cloud_key_id", "cloud_secret", "cloud_public_url"];
function cloudService(s) {   // так же, как midnightclips/cloud.py service(): "catbox", "own" или "" — некуда
  const own = CLOUD_OWN_KEYS.every((k) => (s[k] || "").trim());
  if (s.cloud_service === "catbox") return "catbox";
  return (s.cloud_service === "own" || !s.cloud_service) && own ? "own" : "";
}
function renderCloud(s) {
  const chosen = s.cloud_service || (cloudService(s) === "own" ? "own" : "");   // до catbox было только своё хранилище
  const ready = cloudService(s);
  $("selCloudService").value = chosen;
  document.querySelectorAll(".cloud-own").forEach((el) => { el.hidden = chosen !== "own"; });
  $("rowCloudMode").hidden = !chosen;
  $("rowCloudCheck").hidden = !chosen;
  $("btnCloudCheck").disabled = !ready;
  $("cloudServiceNote").textContent = {
    catbox: "Бесплатно и без регистрации. До 200 МБ — клип больше ужмётся до 200 МБ. Ссылка работает всегда, "
      + "но открыть её может любой, у кого она есть, а удалить файл нельзя",
    own: "Клипы лежат в вашем хранилище — заполните поля ниже",
    "": "Клип больше предела Discord ужимается до " + s.discord_limit_mb + " МБ",
  }[chosen];
  const status = $("cloudStatus");
  status.classList.remove("warn");
  status.textContent = chosen === "catbox" ? "Загрузит крошечный файл на catbox.moe и откроет его по ссылке"
    : "Загрузит крошечный файл и откроет его по публичному адресу";
}
// «Ссылка» в окне клипа: если загружать некуда — один вопрос, и дальше всё на catbox.moe
async function linkReady() {
  if (cloudService(settings)) return true;
  const ok = await ask({ title: "Ссылка на клип",
    text: "Загружать клипы на catbox.moe? Бесплатно и без регистрации, клип до 200 МБ — в исходном качестве. "
      + "Ссылка работает всегда, но открыть её может любой, у кого она есть, а удалить файл нельзя. "
      + "Поменять — Настройки → Ссылки.",
    okLabel: "Загружать на catbox" });
  if (!ok) return false;
  await saveSetting("cloud_service", "catbox");
  return true;
}
$("btnCloudCheck").onclick = async () => {
  const btn = $("btnCloudCheck"), status = $("cloudStatus");
  btn.disabled = true;
  status.classList.remove("warn");
  status.textContent = "Проверяю…";
  const r = await api.cloud_check();
  btn.disabled = false;
  status.classList.toggle("warn", !r.ok);
  status.textContent = r.ok ? (cloudService(settings) === "catbox" ? "Работает: catbox.moe принимает файлы, ссылка открывается"
    : "Работает: загрузка и публичный адрес в порядке") : r.error;
};

// Наборы настроек: готовые и свои
let presets = [];
function fmtLen(sec) { return sec >= 60 ? (sec / 60) + " мин" : sec + " с"; }
function presetText(p) {
  return (p.height ? p.height + "p" : "Как на экране") + ", " + p.fps + " кадров, " + p.bitrate_mbps + " Мбит/с, клип " + fmtLen(p.buffer_seconds);
}
const PRESET_KEYS = ["height", "fps", "bitrate_mbps", "buffer_seconds"];
async function loadPresets() {
  presets = (await api.get_presets()) || [];
  renderPresets();
}
function renderPresets() {
  const box = $("presets");
  box.innerHTML = "";
  let activeName = "";
  presets.forEach((p) => {
    const b = document.createElement("button");
    const active = PRESET_KEYS.every((k) => settings[k] === p[k]);
    if (active && !activeName) activeName = p.name;
    b.className = "preset" + (active ? " is-active" : "") + (p.builtin ? "" : " is-custom");
    b.setAttribute("aria-pressed", active ? "true" : "false");
    const strong = document.createElement("strong");
    strong.textContent = p.name;
    const span = document.createElement("span");
    span.textContent = presetText(p);
    b.append(strong, span);
    b.onclick = async () => {
      const values = {};
      PRESET_KEYS.forEach((k) => { values[k] = p[k]; });
      applySettings(await api.set_settings(values));
      flash("Набор «" + p.name + "» включён для клипов");
      applyState(await api.get_state());
    };
    if (!p.builtin) {
      const del = document.createElement("span");
      del.className = "preset-del";
      del.textContent = "×";
      del.title = "Удалить набор";
      del.onclick = async (e) => {
        e.stopPropagation();
        if (!(await ask({ title: "Удалить набор?", text: "«" + p.name + "» — " + presetText(p), okLabel: "Удалить" }))) return;
        await api.delete_preset(p.name);
        applySettings(await api.get_settings());
        loadPresets();
      };
      b.appendChild(del);
    }
    box.appendChild(b);
  });
  $("presetClipText").textContent = activeName ? "Для клипов сейчас включён набор «" + activeName + "»" : "Для клипов сейчас свои настройки, не из набора";
  const sel = $("selPresetRecord");
  sel.innerHTML = "";
  sel.add(new Option("Те же настройки, что и для клипов", ""));
  presets.forEach((p) => sel.add(new Option(p.name, p.name)));
  sel.value = presets.some((p) => p.name === settings.preset_record) ? settings.preset_record : "";
}
$("btnSavePreset").onclick = async () => {
  const name = await ask({ title: "Свой набор", text: "Сохранятся текущие разрешение, кадры, качество и длина клипа. Как назвать набор?", input: "", okLabel: "Сохранить" });
  if (!name) return;
  const error = await api.save_preset(name);
  if (error) { flash(error, true); return; }
  flash("Набор «" + name + "» сохранён");
  loadPresets();
};

// Автоочистка: перед включением показываем, сколько клипов уйдёт прямо сейчас.
document.querySelectorAll("[data-cleanup]").forEach((el) => {
  el.addEventListener("change", async () => {
    const key = el.dataset.cleanup;
    const value = parseInt(el.value, 10) || 0;
    const days = key === "cleanup_days" ? value : settings.cleanup_days || 0;
    const gb = key === "cleanup_gb" ? value : settings.cleanup_gb || 0;
    if (value > 0) {
      const plan = await api.cleanup_preview(days, gb);
      if (plan && plan.count > 0) {
        const ok = await ask({
          title: "Включить автоочистку?",
          text: "Сразу после включения в корзину уйдёт клипов: " + plan.count + " (" + fmtSize(plan.bytes) + "). Избранное останется.",
          okLabel: "Включить",
        });
        if (!ok) { el.value = String(settings[key] || 0); return; }
      }
    }
    saveSetting(key, value);
  });
});

// Запись окна одной программы
async function fillWindowList() {
  const sel = $("selWindow");
  const current = settings.window_exe || "";
  const wins = (await api.list_windows()) || [];
  sel.innerHTML = "";
  sel.add(new Option("Выберите программу…", ""));
  if (current && !wins.some((w) => w.exe === current)) sel.add(new Option(current + " — сейчас не открыта", current));
  wins.forEach((w) => sel.add(new Option(w.exe + " — " + w.title, w.exe)));
  sel.value = current;
}
$("selWindow").addEventListener("mousedown", fillWindowList);
$("selWindow").addEventListener("focus", fillWindowList);
$("selWindow").addEventListener("change", () => saveSetting("window_exe", $("selWindow").value));

// Что записывать из звука: список как в Medal — галочка, название, громкость в записи.
// В настройке app_volumes лежит {ключ: {on, vol}}; ключ — имя exe, «@game» (игра) или «@self» (сигналы программы).
function appVolumes() {
  let raw = {};
  try { raw = JSON.parse(settings.app_volumes || "{}") || {}; } catch (e) { raw = {}; }
  const rows = {};
  Object.keys(raw).forEach((k) => {
    if (k.toLowerCase() === "mccap.exe") return;   // движок захвата не звучит; строка могла остаться от старых версий
    const v = raw[k];
    rows[k] = (v && typeof v === "object") ? { on: v.on !== false, vol: parseInt(v.vol, 10) || 0 } : { on: true, vol: parseInt(v, 10) || 0 };
  });
  return rows;
}
function saveAppVolumes(obj) { return saveSetting("app_volumes", Object.keys(obj).length ? JSON.stringify(obj) : ""); }
function prettyApp(exe) {
  const base = exe.replace(/\.exe$/i, "");
  return base.charAt(0).toUpperCase() + base.slice(1);
}
function renderApps() {
  const box = $("appRows");
  if (box.contains(document.activeElement) && document.activeElement.type === "range") return;   // не дёргать ползунок под рукой
  box.innerHTML = "";
  const rows = appVolumes();
  const specific = settings.audio_mode === "apps";
  const gameKnown = settings.capture_target === "game" || (settings.capture_target === "window" && settings.window_exe);
  const add = (opt) => {
    const row = document.createElement("div");
    row.className = "audio-row" + (opt.on ? "" : " is-off");
    const check = document.createElement("input");
    check.type = "checkbox"; check.checked = opt.on; check.disabled = !!opt.locked;
    check.setAttribute("aria-label", "Записывать: " + opt.name);
    check.onchange = () => opt.save(check.checked, parseInt(slider.value, 10));
    const name = document.createElement("span");
    name.className = "audio-name"; name.textContent = opt.name;
    if (opt.hint) { const small = document.createElement("small"); small.textContent = opt.hint; name.appendChild(small); }
    const slider = document.createElement("input");
    slider.type = "range"; slider.className = "vol"; slider.min = 0; slider.max = 200; slider.step = 5; slider.value = opt.vol;
    slider.setAttribute("aria-label", "Громкость в записи: " + opt.name);
    const percent = document.createElement("span");
    percent.className = "audio-percent"; percent.textContent = opt.vol + "%";
    slider.oninput = () => { percent.textContent = slider.value + "%"; };
    slider.onchange = () => { slider.blur(); opt.save(check.checked, parseInt(slider.value, 10)); };
    const tail = document.createElement("span");
    if (opt.remove) {
      const del = document.createElement("button");
      del.className = "audio-remove"; del.textContent = "×"; del.title = "Убрать из списка";
      del.setAttribute("aria-label", "Убрать из списка: " + opt.name);
      del.onclick = opt.remove;
      tail.appendChild(del);
    }
    row.append(check, name, slider, percent, tail);
    box.appendChild(row);
  };
  const saveRow = (key) => (on, vol) => { const v = appVolumes(); v[key] = { on, vol }; saveAppVolumes(v); };
  const game = rows["@game"] || { on: true, vol: 100 };
  add({ name: "Игра", on: game.on, vol: game.vol, save: saveRow("@game"),
        hint: gameKnown ? "" : "Работает, когда в «Что записывать» выбрана игра или окно программы" });
  add({ name: "Микрофон", on: settings.mic_on !== false && !!settings.mic, vol: settings.rec_volume_mic,
        hint: settings.mic ? "" : "Устройство не выбрано — выберите его выше",
        save: async (on, vol) => { applySettings(await api.set_settings({ mic_on: on, rec_volume_mic: vol })); applyState(await api.get_state()); } });
  const self = rows["@self"] || { on: true, vol: 100 };
  add({ name: "Сигналы MidnightClips", on: self.on, vol: self.vol, save: saveRow("@self") });
  Object.keys(rows).filter((k) => k.charAt(0) !== "@").sort().forEach((exe) => {
    add({ name: prettyApp(exe), on: rows[exe].on, vol: rows[exe].vol, save: saveRow(exe),
          remove: () => { const v = appVolumes(); delete v[exe]; saveAppVolumes(v); } });
  });
  if (specific) {   // программы, которые звучат сейчас, но в список не добавлены — без галочки
    heardApps.filter((exe) => !(exe in rows)).forEach((exe) => {
      add({ name: prettyApp(exe), on: false, vol: 100, save: saveRow(exe) });
    });
  } else {
    add({ name: "Остальные программы", on: true, locked: true, vol: settings.rec_volume_system,
          save: (on, vol) => saveSetting("rec_volume_system", vol) });
  }
}
let heardApps = [], heardAsked = false;
async function refreshHeardApps() {
  try { heardApps = (await api.list_audio_apps()) || []; } catch (e) { heardApps = []; }
  renderApps();
}
async function fillAppList() {
  const sel = $("selAddApp");
  const have = appVolumes();
  heardApps = (await api.list_audio_apps()) || [];
  const apps = heardApps.filter((a) => !(a in have));
  sel.innerHTML = "";
  sel.add(new Option(apps.length ? "Выбрать…" : "Сейчас больше ничего не звучит", ""));
  apps.forEach((a) => sel.add(new Option(prettyApp(a), a)));
}
$("selAddApp").addEventListener("mousedown", fillAppList);
$("selAddApp").addEventListener("focus", fillAppList);
$("selAddApp").addEventListener("change", () => {
  const exe = $("selAddApp").value;
  if (!exe) return;
  const v = appVolumes();
  v[exe] = { on: true, vol: 100 };
  saveAppVolumes(v);
  $("selAddApp").value = "";
});

// Свои звуки сигналов
const SOUNDS = [["saved", "Клип или запись сохранены"], ["rec_on", "Запись началась"], ["rec_off", "Запись остановлена"], ["marker", "Отметка поставлена"], ["error", "Что-то не получилось"]];
function renderSounds() {
  const box = $("soundRows");
  box.innerHTML = "";
  SOUNDS.forEach(([event, label]) => {
    const file = settings["sound_" + event] || "";
    const row = document.createElement("div");
    row.className = "row";
    const text = document.createElement("span");
    text.textContent = label;
    const small = document.createElement("small");
    small.textContent = file ? file.split(/[\\/]/).pop() : "Стандартный звук";
    text.appendChild(small);
    const buttons = document.createElement("span");
    buttons.className = "row-buttons";
    const add = (title, fn) => { const b = document.createElement("button"); b.className = "mini"; b.textContent = title; b.onclick = fn; buttons.appendChild(b); };
    add("Прослушать", () => api.test_sound(event));
    add("Выбрать файл", async () => applySettings(await api.pick_sound(event)));
    if (file) add("Вернуть стандартный", () => saveSetting("sound_" + event, ""));
    row.append(text, buttons);
    box.appendChild(row);
  });
}
document.querySelector('[data-key="sound_volume"]').addEventListener("change", () => setTimeout(() => api.test_sound("saved"), 250));

// Назначение горячей клавиши: нажали кнопку — ждём сочетание.
const KEY_NAMES = { Space: "Space", Enter: "Enter", Tab: "Tab", Insert: "Insert", Delete: "Delete", Home: "Home", End: "End",
  PageUp: "PageUp", PageDown: "PageDown", ArrowUp: "Up", ArrowDown: "Down", ArrowLeft: "Left", ArrowRight: "Right",
  Pause: "Pause", ScrollLock: "ScrollLock", Backquote: "`", Minus: "-", Equal: "=", BracketLeft: "[", BracketRight: "]",
  Backslash: "\\", Semicolon: ";", Quote: "'", Comma: ",", Period: ".", Slash: "/" };
function keyName(code) {
  if (/^F\d{1,2}$/.test(code)) return code;
  if (/^Key[A-Z]$/.test(code)) return code.slice(3);
  if (/^Digit\d$/.test(code)) return code.slice(5);
  if (/^Numpad\d$/.test(code)) return "Num" + code.slice(6);
  return KEY_NAMES[code] || null;
}
document.querySelectorAll("[data-hotkey]").forEach((btn) => {
  btn.addEventListener("click", () => {
    btn.classList.add("is-listening");
    btn.textContent = "Нажмите сочетание…";
    const onKey = (e) => {
      e.preventDefault();
      e.stopPropagation();
      if (e.key === "Escape") return finish(null);
      if (e.key === "Backspace") return finish("");
      const key = keyName(e.code);
      if (!key) return;  // пока нажаты только Ctrl/Alt/Shift — ждём дальше
      const mods = [e.ctrlKey && "Ctrl", e.altKey && "Alt", e.shiftKey && "Shift"].filter(Boolean);
      if (!mods.length && !/^F\d+$/.test(key)) { flash("Добавьте Ctrl, Alt или Shift — иначе клавиша перестанет печатать", true); return; }
      finish([...mods, key].join("+"));
    };
    function finish(combo) {
      window.removeEventListener("keydown", onKey, true);
      btn.classList.remove("is-listening");
      if (combo == null) applySettings(settings); else saveSetting(btn.dataset.hotkey, combo);
    }
    window.addEventListener("keydown", onKey, true);
  });
});

// Правая кнопка мыши по «Сохранить клип» и «Начать запись» — сменить клавишу прямо на месте.
let rebinding = false;
function rebindHere(settingKey, label) {
  if (rebinding) return;
  rebinding = true;
  const old = label.textContent;
  label.textContent = "Нажмите сочетание…";
  label.classList.add("is-listening");
  const onKey = (e) => {
    e.preventDefault();
    e.stopPropagation();
    if (e.key === "Escape") return finish(null);
    if (e.key === "Backspace") return finish("");
    const key = keyName(e.code);
    if (!key) return;   // пока нажаты только Ctrl/Alt/Shift — ждём дальше
    const mods = [e.ctrlKey && "Ctrl", e.altKey && "Alt", e.shiftKey && "Shift"].filter(Boolean);
    if (!mods.length && !/^F\d+$/.test(key)) { flash("Добавьте Ctrl, Alt или Shift — иначе клавиша перестанет печатать", true); return; }
    finish([...mods, key].join("+"));
  };
  const swallow = (e) => { e.preventDefault(); e.stopPropagation(); };
  const onMouse = (e) => {   // щелчок мышью отменяет и не должен нажать саму кнопку
    swallow(e);
    window.addEventListener("click", swallow, { capture: true, once: true });
    setTimeout(() => window.removeEventListener("click", swallow, true), 300);
    finish(null);
  };
  let done = false;
  function finish(combo) {
    done = true;
    window.removeEventListener("keydown", onKey, true);
    window.removeEventListener("mousedown", onMouse, true);
    label.classList.remove("is-listening");
    rebinding = false;
    if (combo == null) label.textContent = old;
    else saveSetting(settingKey, combo).then(() => flash(combo ? "Клавиша изменена: " + combo : "Клавиша снята"));
  }
  window.addEventListener("keydown", onKey, true);
  setTimeout(() => { if (!done) window.addEventListener("mousedown", onMouse, true); }, 0);
}
[["btnClip", "hotkey_clip", "kbdClip"], ["btnRec", "hotkey_record", "kbdRec"]].forEach(([btn, key, kbd]) => {
  $(btn).title = "Правая кнопка мыши — сменить клавишу";
  $(btn).addEventListener("contextmenu", (e) => { e.preventDefault(); rebindHere(key, $(kbd)); });
});

// ---------------------------------------------------------------- кнопки

$("btnClip").onclick = () => api.save_clip();
$("btnRec").onclick = () => api.toggle_record();
$("btnFolder").onclick = () => api.open_clips_folder();
$("btnLog").onclick = () => api.open_log();
$("btnCheckUpdate").onclick = () => api.check_update();
$("btnUpdate").onclick = () => api.apply_update();
$("btnRestart").onclick = () => { api.restart_capture(); flash("Перезапускаю захват"); };
$("btnPick").onclick = () => changeFolder(api.pick_folder());
$("btnDefaultDir").onclick = () => changeFolder(api.use_default_folder());
$("btnMoveCancel").onclick = () => { api.cancel_move(); $("moveText").textContent = "Останавливаю…"; };
$("search").addEventListener("input", renderClips);
document.querySelectorAll(".nav-item").forEach((item) => {
  item.onclick = () => {
    document.querySelectorAll(".nav-item").forEach((n) => n.classList.toggle("is-active", n === item));
    document.querySelectorAll(".view").forEach((v) => v.classList.toggle("is-active", v.id === "view-" + item.dataset.view));
    if (trashOpen) openTrash(false);
    if (item.dataset.view === "clips") loadClips();
    if (item.dataset.view === "montage") { mvRenderBin(); requestAnimationFrame(mvRender); mvWake(); } else mvVideo.pause();
    if (item.dataset.view === "settings") { renderDrives(); renderSyv(); }   // флешку могли вставить, панель — запустить
    $("tbWhere").textContent = VIEW_NAMES[item.dataset.view] || "";   // флешку могли вставить или вынуть
    syncPicked();
  };
});

// ---------------------------------------------------------------- своя полоса заголовка

const VIEW_NAMES = { clips: "Клипы", montage: "Монтаж", settings: "Настройки" };
function setMaxState(max) {
  document.body.classList.toggle("is-max", !!max);
  $("tbMax").title = max ? "Вернуть размер" : "Развернуть";
  $("tbMaxIcon").innerHTML = max
    ? '<path d="M3 1h8v8H9V3H3z M1 3.6h7.4V11H1z M2.8 5.4v3.8h3.8V5.4z" fill-rule="evenodd"/>'
    : '<path d="M1 1h10v10H1z M3.2 3.6v5.2h5.6V3.6z" fill-rule="evenodd"/>';
}
async function toggleMax() { const s = await api.win_maximize(); if (s) setMaxState(s.maximized); }
let tbLastDown = 0, tbLastX = 0, tbLastY = 0;
$("titlebar").addEventListener("mousedown", (e) => {
  if (e.button !== 0 || e.target.closest(".tb-btn")) return;
  const now = performance.now();
  // двойной щелчок по полосе — развернуть; считаем сами: после первого щелчка окно ведёт Windows, и браузер его «не видит»
  if (now - tbLastDown < 420 && Math.abs(e.screenX - tbLastX) < 6 && Math.abs(e.screenY - tbLastY) < 6) {
    tbLastDown = 0;
    toggleMax();
    return;
  }
  tbLastDown = now; tbLastX = e.screenX; tbLastY = e.screenY;
  api.win_drag("move").then(() => api.win_state()).then((s) => { if (s) setMaxState(s.maximized); });
});
document.querySelectorAll(".rz").forEach((el) => el.addEventListener("mousedown", (e) => {
  if (e.button === 0) { e.preventDefault(); api.win_drag(el.dataset.edge); }
}));
$("tbMin").onclick = () => api.win_minimize();
$("tbMax").onclick = toggleMax;
$("tbClose").onclick = () => api.win_close();
let tbResizeTimer = null;
window.addEventListener("resize", () => {
  clearTimeout(tbResizeTimer);
  tbResizeTimer = setTimeout(async () => { const s = await api.win_state(); if (s) setMaxState(s.maximized); }, 150);
});

async function init() {
  applySettings(await api.get_settings());
  applyState(await api.get_state());
  loadClips();
  loadPresets();
  renderDrives();
  renderSyv();
  $("botToken").value = settings.discord_bot_token || "";
  if (settings.discord_bot_token) loadBot();
  loadMontage();
  ((await api.clip_jobs()) || []).forEach((j) => { if (j.action === "send") sendUpsert({ ...j, stage: "В очереди…", percent: null }); });
  const options = await api.get_options();
  const mon = $("selMonitor");
  mon.innerHTML = "";
  options.monitors.forEach((label, i) => mon.add(new Option(label, String(i))));
  const mic = $("selMic");
  options.mics.forEach((name) => mic.add(new Option(name, name)));
  applySettings(settings);
}
setInterval(async () => { if (started && !document.hidden) applyState(await api.get_state()); }, 5000);
// строка «Сейчас: …» у статуса Discord меняется сама, пока открыты настройки
setInterval(async () => {
  const el = $("presenceNote");
  if (!started || document.hidden || !el || !el.offsetParent || !settings.discord_presence) return;
  const note = await api.presence_status();
  el.textContent = note ? "Сейчас: " + note : "";
  el.hidden = !note;
}, 2000);
let started = false;
function start() { if (!started) { started = true; init(); } }
window.addEventListener("pywebviewready", start);
window.addEventListener("load", () => setTimeout(() => { if (!window.pywebview) start(); }, 400));
