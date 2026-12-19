"""Проверка ссылок на клипы: загрузка в хранилище S3 и на catbox.moe (здесь — поддельные, на этом же компьютере),
ссылка в Discord вместо файла, память загруженных клипов, отдельные дорожки наружу не уходят,
HEVC перекодируется, для catbox большой клип ужимается до 200 МБ, а если хранилище не отвечает — клип уходит
файлом, как раньше (работает и на Linux)."""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from midnightclips import cloud, tools  # noqa: E402
from midnightclips.config import Config  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FFMPEG = os.path.join(ROOT, "ffmpeg.exe") if os.path.isfile(os.path.join(ROOT, "ffmpeg.exe")) else shutil.which("ffmpeg")
SECRET = "wJalrXUtnFEMI/K7MDENG+bPxRfiCYEXAMPLEKEY"


class Fake(BaseHTTPRequestHandler):
    """Хранилище (PUT /корзина/ключ с подписью, GET /pub/ключ без неё), catbox (POST /catbox, GET /cat/имя)
    и вебхук Discord (POST /hook)."""
    objects, messages, files, down, cat = {}, [], [], [False], {}

    def log_message(self, *args):
        pass

    def _reply(self, code, body=b"", kind="text/plain"):
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_PUT(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        if self.down[0]:
            return self._reply(503, b"<Error><Code>ServiceUnavailable</Code></Error>")
        path = urllib.parse.unquote(urllib.parse.urlsplit(self.path).path)
        assert path.startswith("/bucket/"), path
        key = path[len("/bucket/"):]
        assert hashlib.sha256(body).hexdigest() == self.headers["x-amz-content-sha256"], "хэш тела не тот"
        # подпись: пересчитать тем же способом по времени из запроса и сравнить
        s = {"endpoint": "http://%s" % self.headers["Host"], "bucket": "bucket", "key_id": "KEY", "secret": SECRET,
             "region": "auto"}
        import datetime
        when = datetime.datetime.strptime(self.headers["x-amz-date"], "%Y%m%dT%H%M%SZ").replace(tzinfo=datetime.timezone.utc)
        _url, want = cloud.signed_headers(s, "PUT", key, self.headers["x-amz-content-sha256"],
                                          self.headers.get("Content-Type", ""), now=when)
        if want["authorization"] != self.headers["Authorization"]:
            return self._reply(403, b"<Error><Code>SignatureDoesNotMatch</Code></Error>")
        self.objects[key] = (body, self.headers.get("Content-Type", ""))
        self._reply(200)

    def do_GET(self):
        path = urllib.parse.unquote(urllib.parse.urlsplit(self.path).path)
        if path.startswith("/cat/") and path[5:] in self.cat:
            return self._reply(200, self.cat[path[5:]], "video/mp4")
        found = self.objects.get(path[len("/pub/"):]) if path.startswith("/pub/") else None
        if not found:
            return self._reply(404)
        self._reply(200, found[0], found[1])

    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        if self.path.startswith("/catbox"):   # как catbox.moe: форма reqtype=fileupload + fileToUpload, в ответ — ссылка
            if self.down[0]:
                return self._reply(412, b"Something went wrong.")
            boundary = self.headers["Content-Type"].split("boundary=")[1].encode()
            fields = {}
            for part in body.split(b"--" + boundary)[1:-1]:
                head, _, data = part.partition(b"\r\n\r\n")
                fields[re.search(rb'name="([^"]+)"', head).group(1).decode()] = data[:-2]
            assert fields.get("reqtype") == b"fileupload", fields.keys()
            name = "%s.mp4" % hashlib.sha1(fields["fileToUpload"]).hexdigest()[:6]
            self.cat[name] = fields["fileToUpload"]
            return self._reply(200, ("http://%s/cat/%s" % (self.headers["Host"], name)).encode())
        if self.headers.get("Content-Type", "").startswith("application/json"):
            self.messages.append(json.loads(body)["content"])
        else:
            self.files.append(len(body))
        self._reply(204)


def wait(t):
    end = time.time() + 300
    while t.busy:
        assert time.time() < end, "работа не закончилась"
        time.sleep(0.05)


def make_clip(path, seconds, extra=None):
    subprocess.run([FFMPEG, "-loglevel", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=1280x720:rate=30",
                    "-f", "lavfi", "-i", "sine=frequency=440", "-f", "lavfi", "-i", "sine=frequency=880",
                    "-vf", "noise=alls=20:allf=t", "-t", str(seconds)] + (extra or [
                    "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-preset", "ultrafast", "-b:v", "6M", "-g", "30", "-c:a", "aac"]) + [path],
                   check=True)


def main():
    tmp = tempfile.mkdtemp(prefix="mc_cloud_")
    os.environ["APPDATA"] = tmp
    server = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = "http://127.0.0.1:%d" % server.server_port

    # Настройки: без хранилища режим всегда «off», ссылка не делается
    cfg = Config(os.path.join(tmp, "s.json"))
    cfg.update({"clips_dir": tmp, "discord_limit_mb": 1})
    assert cloud.settings(cfg) is None and cloud.mode(cfg) == "off" and cloud.target(cfg) is None
    cfg.update({"cloud_service": "own"})                   # своё хранилище выбрано, но не заполнено — некуда
    assert cloud.target(cfg) is None and cloud.mode(cfg) == "off"
    cfg.update({"cloud_service": "catbox"})                # catbox — без настройки
    assert cloud.service(cfg) == "catbox" and cloud.mode(cfg) == "big" and cloud.target(cfg)["service"] == "catbox"
    cfg.update({"cloud_service": ""})
    cfg.update({"cloud_endpoint": base, "cloud_bucket": "bucket", "cloud_key_id": "KEY", "cloud_secret": SECRET,
                "cloud_public_url": base + "/pub/"})
    # хранилище заполнено ещё до catbox (выбора не было) — значит, своё, как раньше
    assert cloud.service(cfg) == "own" and cloud.target(cfg)["bucket"] == "bucket"
    assert cloud.mode(cfg) == "big" and cloud.settings(cfg)["public_url"] == base + "/pub"

    key = cloud.object_key('C:\\клипы\\Garry\'s Mod: 18.12 #1?.MP4')
    assert key.startswith("clips/") and key.endswith(".mp4") and ":" not in key and "#" not in key and "?" not in key, key

    # Проверка настроек из окна: загрузить и открыть по публичному адресу
    link = cloud.check(cloud.settings(cfg), os.path.join(tmp, "work"))
    assert link == base + "/pub/clips/check.txt", link
    bad = dict(cloud.settings(cfg), secret="не тот")
    try:
        cloud.check(bad, os.path.join(tmp, "work"))
        raise AssertionError("неверный ключ прошёл")
    except cloud.CloudError as exc:
        assert "Secret Access Key" in str(exc), exc
    try:
        cloud.check(dict(cloud.settings(cfg), public_url=base + "/nope"), os.path.join(tmp, "work"))
        raise AssertionError("неверный публичный адрес прошёл")
    except cloud.CloudError as exc:
        assert "публичному адресу" in str(exc), exc
    print("проверка настроек: ok")

    clip = os.path.join(tmp, "Клип (тест).mp4")
    make_clip(clip, 6)
    size = os.path.getsize(clip)
    assert size > 1024 * 1024, "клип должен быть больше предела в 1 МБ"
    events = []
    t = tools.ClipTools(cfg, FFMPEG, os.path.join(tmp, "work"), lambda k, p: events.append((k, dict(p))))
    hook = base + "/api/webhooks/1/abc"
    cfg.update({"discord_channels": json.dumps([{"name": "клипы", "url": hook}])})
    tools.WEBHOOK_RE = __import__("re").compile(r"^http://127\.0\.0\.1:\d+/api/webhooks/")   # поддельный Discord

    def done():
        return [p for k, p in events if k == "job_done"][-1]

    # 1. «Ссылка»: целый клип загружается как есть, ссылка открывается и отдаёт тот же файл
    events.clear()
    assert t.start(clip, "link")
    wait(t)
    d = done()
    assert d["ok"] and d["link"].startswith(base + "/pub/clips/"), d
    with urllib.request.urlopen(d["link"]) as r:
        got = r.read()
        assert r.headers["Content-Type"] == "video/mp4"
    with open(clip, "rb") as f:
        assert got == f.read(), "по ссылке не тот файл"
    assert any(k == "job" and p.get("stage", "").startswith("Загружаю") and p.get("percent") == 100 for k, p in events)
    first = d["link"]
    print("ссылка: ok (%.1f МБ, без сжатия)" % (size / 1048576))

    # 2. Тот же клип ещё раз — второй загрузки нет, ссылка та же
    count = len(Fake.objects)
    events.clear()
    t.start(clip, "link")
    wait(t)
    assert done()["link"] == first and len(Fake.objects) == count, "клип загрузился второй раз"
    print("память загруженных: ok")

    # 3. Отправка в Discord: файл больше предела → в канал уходит ссылка, файл не шлётся и не сжимается
    events.clear()
    t.start(clip, "send", channel=hook)
    wait(t)
    d = done()
    assert d["ok"] and Fake.messages[-1] == first and not Fake.files, (d, Fake.messages, Fake.files)
    assert not [n for n in os.listdir(tmp) if "МБ)" in n], "сжатая копия не нужна"
    print("отправка ссылкой: ok")

    # 4. Отрезок клипа — загружается обрезка, а не весь клип
    events.clear()
    t.start(clip, "link", 1.0, 3.0)
    wait(t)
    d = done()
    assert d["ok"] and d["link"] != first
    with urllib.request.urlopen(d["link"]) as r:
        part = r.read()
    assert len(part) < size * 0.6, "загрузился не отрезок"
    print("отрезок: ok")

    # 5. Отдельные дорожки наружу не уходят — только общая
    multi = os.path.join(tmp, "Две дорожки.mp4")
    make_clip(multi, 3, ["-map", "0:v", "-map", "1:a", "-map", "2:a", "-c:v", "libx264", "-preset", "ultrafast",
                         "-b:v", "4M", "-c:a", "aac", "-metadata:s:a:1", "title=Голос без эффекта"])
    assert len(tools.audio_tracks(FFMPEG, multi)) == 2
    events.clear()
    t.start(multi, "link")
    wait(t)
    d = done()
    assert d["ok"], d
    with urllib.request.urlopen(d["link"]) as r, open(os.path.join(tmp, "got.mp4"), "wb") as f:
        f.write(r.read())
    assert len(tools.audio_tracks(FFMPEG, os.path.join(tmp, "got.mp4"))) == 1, "ушла лишняя дорожка"
    print("одна общая дорожка: ok")

    # 6. HEVC перекодируется в H.264 (если в этом ffmpeg есть libx265)
    hevc = os.path.join(tmp, "hevc.mp4")
    try:
        make_clip(hevc, 2, ["-map", "0:v", "-map", "1:a", "-c:v", "libx265", "-preset", "ultrafast", "-x265-params", "log-level=error", "-c:a", "aac"])
    except subprocess.CalledProcessError:
        print("HEVC: пропуск — в ffmpeg нет libx265")
    else:
        events.clear()
        t.start(hevc, "link")
        wait(t)
        d = done()
        assert d["ok"], d
        with urllib.request.urlopen(d["link"]) as r, open(os.path.join(tmp, "got_hevc.mp4"), "wb") as f:
            f.write(r.read())
        assert tools.video_codec(FFMPEG, os.path.join(tmp, "got_hevc.mp4")) == "h264"
        print("HEVC → H.264: ok")

    # 7. «Никогда» — отправка файлом, как раньше
    cfg.update({"cloud_mode": "off"})
    Fake.files.clear()
    events.clear()
    t.start(clip, "send", channel=hook)
    wait(t)
    assert done()["ok"] and Fake.files and Fake.files[-1] <= 1024 * 1024 + 4096, Fake.files
    print("режим «никогда»: ok")

    # 8. Хранилище не отвечает — клип всё равно уходит сжатым файлом
    cfg.update({"cloud_mode": "always"})
    Fake.down[0] = True
    Fake.files.clear()
    events.clear()
    short = os.path.join(tmp, "Короткий.mp4")
    make_clip(short, 2)
    t.start(short, "send", channel=hook)
    wait(t)
    d = done()
    assert d["ok"] and Fake.files and "link" not in d, d
    assert any("Хранилище не ответило" in p.get("stage", "") for k, p in events if k == "job")
    events.clear()
    t.start(short, "link")   # а «Ссылка» без хранилища — честная ошибка
    wait(t)
    d = done()
    assert not d["ok"] and "503" in d["text"], d
    Fake.down[0] = False
    print("хранилище не отвечает: ok")

    # 9. Отмена во время загрузки
    big = os.path.join(tmp, "Большой.mp4")
    make_clip(big, 25)
    events.clear()
    job = t.start(big, "link")
    for _ in range(600):
        if any(k == "job" and p.get("stage", "").startswith("Загружаю") for k, p in events):
            break
        time.sleep(0.01)
    t.cancel(job)
    wait(t)
    d = done()
    assert not d["ok"] and d["text"] == "Отменено.", d
    print("отмена: ok")

    # 10. catbox.moe: без настройки — клип уходит как есть, ссылка в Discord, второй раз не загружается
    cloud.CATBOX_API = base + "/catbox"
    cfg.update({"cloud_service": "catbox", "cloud_mode": "big"})
    link = cloud.check(cloud.target(cfg), os.path.join(tmp, "work"))   # «Проверить»: загрузить и открыть
    assert link.startswith(base + "/cat/"), link
    Fake.messages.clear()
    Fake.files.clear()
    events.clear()
    t.start(clip, "send", channel=hook)
    wait(t)
    d = done()
    assert d["ok"] and d["link"].startswith(base + "/cat/") and Fake.messages[-1] == d["link"] and not Fake.files, d
    with urllib.request.urlopen(d["link"]) as r, open(clip, "rb") as f:
        assert r.read() == f.read(), "на catbox не тот файл"
    assert any(p.get("stage", "").startswith("Загружаю на catbox.moe") for k, p in events if k == "job")
    count = len(Fake.cat)
    events.clear()
    t.start(clip, "link")
    wait(t)
    assert done()["link"] == d["link"] and len(Fake.cat) == count, "клип загрузился на catbox второй раз"
    print("catbox: ok")

    # 11. catbox: клип больше предела ужимается перед загрузкой (здесь предел — 1 МБ вместо 185)
    cloud.CATBOX_LIMIT_MB = 1
    events.clear()
    t.start(multi, "link")
    wait(t)
    d = done()
    assert d["ok"], d
    with urllib.request.urlopen(d["link"]) as r, open(os.path.join(tmp, "got_cat.mp4"), "wb") as f:
        f.write(r.read())
    got = os.path.join(tmp, "got_cat.mp4")
    assert os.path.getsize(got) <= 1024 * 1024, os.path.getsize(got)
    assert len(tools.audio_tracks(FFMPEG, got)) == 1 and tools.video_codec(FFMPEG, got) == "h264"
    assert any(p.get("stage", "").startswith("Сжимаю до 1 МБ") for k, p in events if k == "job")
    cloud.CATBOX_LIMIT_MB = 185
    print("catbox, большой клип: ok (%.2f МБ)" % (os.path.getsize(got) / 1048576))

    # 12. catbox не отвечает — клип уходит сжатым файлом; «Ссылка» — честная ошибка
    Fake.down[0] = True
    Fake.files.clear()
    events.clear()
    t.start(short, "send", channel=hook)
    wait(t)
    d = done()
    assert d["ok"] and Fake.files and "link" not in d, d
    events.clear()
    t.start(short, "link")
    wait(t)
    d = done()
    assert not d["ok"] and "catbox.moe ответил ошибкой 412" in d["text"], d
    Fake.down[0] = False
    print("catbox не отвечает: ok")

    server.shutdown()
    shutil.rmtree(tmp, ignore_errors=True)
    print("ВСЁ ХОРОШО")


if __name__ == "__main__":
    main()
