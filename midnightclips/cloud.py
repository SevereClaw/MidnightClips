"""Ссылки на клипы: загрузка на catbox.moe (без настройки) или в своё хранилище (Cloudflare R2 или любое
другое S3-совместимое).

Зачем: в Discord без Nitro файл не больше 10 МБ, и клип приходится сильно ужимать. Вместо файла клип
целиком, в исходном качестве, кладётся в хранилище, а в Discord уходит ссылка — Discord сам покажет
по ней видео с плеером.

catbox.moe — бесплатно и без регистрации, файл хранится всегда, но не больше 200 МБ (клип больше
перед загрузкой ужимается). Удалить загруженное без аккаунта нельзя, ссылку может открыть любой, у кого она есть.

Запрос подписывается AWS Signature V4 (её понимают R2, Backblaze B2, AWS S3, MinIO) — без сторонних
библиотек. Ссылка для зрителей строится из «публичного адреса» корзины (у R2 — домен r2.dev или свой
домен), а не из адреса загрузки: тот закрыт ключом.
"""
import datetime
import hashlib
import hmac
import os
import re
import secrets
import urllib.error
import urllib.parse
import urllib.request

from . import APP_NAME, __version__

MODES = ("off", "big", "always")   # отправлять ссылку: никогда / если файл больше предела Discord / всегда
SERVICES = ("catbox", "own")       # куда загружать: catbox.moe (без настройки) / своё хранилище S3
CATBOX_API = "https://catbox.moe/user/api.php"
CATBOX_LIMIT_MB = 185              # у catbox предел 200 МБ — клип больше ужимается до этого (МиБ, с запасом)


class CloudError(Exception):
    """Ошибка с понятным пользователю текстом."""


def _setting(cfg, key):
    try:
        return str(cfg[key] or "").strip()
    except (KeyError, TypeError):
        return ""


def settings(cfg):
    """Настройки хранилища из общих настроек: dict или None, если чего-то не хватает."""
    s = {k: _setting(cfg, "cloud_" + k) for k in ("endpoint", "bucket", "key_id", "secret", "public_url", "region")}
    if not all(s[k] for k in ("endpoint", "bucket", "key_id", "secret", "public_url")):
        return None
    endpoint = s["endpoint"]
    if not re.match(r"^https?://", endpoint, re.I):
        endpoint = "https://" + endpoint
    s["endpoint"] = endpoint.rstrip("/")
    public = s["public_url"]
    if not re.match(r"^https?://", public, re.I):
        public = "https://" + public
    s["public_url"] = public.rstrip("/")
    s["region"] = s["region"] or "auto"   # R2 понимает «auto»; для AWS — настоящий регион
    return s


def service(cfg):
    """Куда загружать клипы: "catbox", "own" (своё хранилище) или "" — никуда (не выбрано или не настроено).
    Пока ничего не выбрано, а своё хранилище заполнено (так было до catbox) — значит, своё."""
    chosen = _setting(cfg, "cloud_service")
    if chosen == "catbox":
        return "catbox"
    if chosen in ("own", "") and settings(cfg):
        return "own"
    return ""


def target(cfg):
    """Куда загружать: {"service": "catbox", …} или настройки своего хранилища с "service": "own"; None — никуда."""
    chosen = service(cfg)
    if chosen == "catbox":
        return {"service": "catbox", "name": "catbox.moe"}
    if chosen == "own":
        return dict(settings(cfg), service="own", name="хранилище")
    return None


def mode(cfg):
    """Когда отправлять ссылку вместо файла: off / big / always (off — если загружать некуда)."""
    m = _setting(cfg, "cloud_mode")
    return m if m in MODES and service(cfg) else "off"


def object_key(filename, now=None):
    """Имя файла в хранилище: clips/2026-12/a1b2c3d4e5-Имя клипа.mp4 — случайная часть, чтобы ссылку нельзя было угадать."""
    now = now or datetime.datetime.now()
    base = os.path.basename(filename)
    stem, ext = os.path.splitext(base)
    stem = re.sub(r'[\\/:*?"<>|#%\x00-\x1f]+', " ", stem)
    stem = re.sub(r"\s+", " ", stem).strip(" .")[:80] or "clip"
    return "clips/%s/%s-%s%s" % (now.strftime("%Y-%m"), secrets.token_hex(5), stem, ext.lower() or ".mp4")


def _quote(key):
    return urllib.parse.quote(key, safe="/-_.~")


def public_link(s, key):
    return s["public_url"] + "/" + _quote(key)


def _sign(key, msg):
    return hmac.new(key, msg.encode("utf-8"), hashlib.sha256).digest()


def signed_headers(s, method, key, payload_hash, content_type="", now=None):
    """Заголовки запроса с подписью AWS Signature V4 (path-style: /корзина/ключ)."""
    now = now or datetime.datetime.now(datetime.timezone.utc)
    amz_date = now.strftime("%Y%m%dT%H%M%SZ")
    day = now.strftime("%Y%m%d")
    parts = urllib.parse.urlsplit(s["endpoint"])
    host = parts.netloc
    base_path = parts.path.rstrip("/")
    path = "%s/%s/%s" % (base_path, _quote(s["bucket"]), _quote(key)) if key else "%s/%s" % (base_path, _quote(s["bucket"]))
    headers = {"host": host, "x-amz-content-sha256": payload_hash, "x-amz-date": amz_date}
    if content_type:
        headers["content-type"] = content_type
    names = sorted(headers)
    canonical = "\n".join([
        method, path, "",
        "".join("%s:%s\n" % (n, headers[n].strip()) for n in names),
        ";".join(names), payload_hash])
    scope = "%s/%s/s3/aws4_request" % (day, s["region"])
    to_sign = "\n".join(["AWS4-HMAC-SHA256", amz_date, scope, hashlib.sha256(canonical.encode("utf-8")).hexdigest()])
    k = _sign(("AWS4" + s["secret"]).encode("utf-8"), day)
    k = _sign(_sign(_sign(k, s["region"]), "s3"), "aws4_request")
    signature = hmac.new(k, to_sign.encode("utf-8"), hashlib.sha256).hexdigest()
    headers["authorization"] = "AWS4-HMAC-SHA256 Credential=%s/%s, SignedHeaders=%s, Signature=%s" % (
        s["key_id"], scope, ";".join(names), signature)
    return "%s://%s%s" % (parts.scheme, host, path), headers


class _Reader:
    """Файл для отправки по кусочкам: сообщает, сколько уже ушло, и умеет прерваться по отмене."""

    def __init__(self, path, progress=None, cancelled=None):
        self.f = open(path, "rb")
        self.total = os.path.getsize(path)
        self.sent = 0
        self.progress = progress
        self.cancelled = cancelled
        self._last = -1

    def read(self, size=-1):
        if self.cancelled and self.cancelled():
            raise CloudError("Отменено.")
        chunk = self.f.read(min(size, 1 << 20) if size and size > 0 else 1 << 20)
        self.sent += len(chunk)
        if self.progress and self.total:
            percent = int(self.sent * 100 / self.total)
            if percent != self._last:
                self._last = percent
                self.progress(percent)
        return chunk

    def __len__(self):
        return self.total

    def close(self):
        self.f.close()


class _Multipart(_Reader):
    """Файл в виде формы multipart/form-data (как его отправляет браузер) — тоже по кусочкам."""

    def __init__(self, path, fields, file_field, filename, content_type, progress=None, cancelled=None):
        super().__init__(path, progress, cancelled)
        self.boundary = "----MidnightClips" + secrets.token_hex(12)
        head = b"".join(b'--%s\r\nContent-Disposition: form-data; name="%s"\r\n\r\n%s\r\n' % (
            self.boundary.encode(), k.encode(), str(v).encode("utf-8")) for k, v in fields.items())
        head += b'--%s\r\nContent-Disposition: form-data; name="%s"; filename="%s"\r\nContent-Type: %s\r\n\r\n' % (
            self.boundary.encode(), file_field.encode(), filename.encode("ascii", "replace"), content_type.encode())
        self.head, self.tail = head, b"\r\n--%s--\r\n" % self.boundary.encode()
        self.length = self.total + len(head) + len(self.tail)

    def read(self, size=-1):
        if self.head:
            chunk, self.head = self.head, b""
            return chunk
        chunk = super().read(size)
        if chunk:
            return chunk
        chunk, self.tail = self.tail, b""
        return chunk

    def __len__(self):
        return self.length


def catbox_upload(path, content_type="video/mp4", progress=None, cancelled=None, timeout=60):
    """Загрузить файл на catbox.moe. Возвращает прямую ссылку (https://files.catbox.moe/abc123.mp4)."""
    if os.path.getsize(path) > 200 * 1000 * 1000:
        raise CloudError("Файл больше 200 МБ — catbox.moe такой не примет.")
    ext = os.path.splitext(path)[1].lower() or ".mp4"
    body = _Multipart(path, {"reqtype": "fileupload"}, "fileToUpload", "clip" + ext, content_type, progress, cancelled)
    request = urllib.request.Request(CATBOX_API, data=body, method="POST", headers={
        "Content-Type": "multipart/form-data; boundary=" + body.boundary,
        "Content-Length": str(len(body)), "User-Agent": "%s/%s" % (APP_NAME, __version__)})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            answer = response.read(2048).decode("utf-8", "replace").strip()
    except urllib.error.HTTPError as exc:
        try:
            said = exc.read(300).decode("utf-8", "replace").strip()
        except Exception:
            said = ""
        raise CloudError("catbox.moe ответил ошибкой %d%s." % (exc.code, ": " + said if said and "<" not in said else ""))
    except (urllib.error.URLError, OSError) as exc:
        if isinstance(exc, CloudError):
            raise
        if cancelled and cancelled():
            raise CloudError("Отменено.")
        raise CloudError("Нет связи с catbox.moe: %s" % getattr(exc, "reason", exc))
    finally:
        body.close()
    if not re.match(r"^https?://\S+$", answer):
        raise CloudError("catbox.moe не дал ссылку%s." % (": " + answer[:200] if answer and "<" not in answer else ""))
    return answer


def upload_clip(t, path, filename, progress=None, cancelled=None):
    """Загрузить клип туда, куда выбрано (target): на catbox.moe или в своё хранилище. Возвращает ссылку."""
    if t["service"] == "catbox":
        return catbox_upload(path, progress=progress, cancelled=cancelled)
    return upload(t, path, object_key(filename), progress=progress, cancelled=cancelled)


def _file_hash(path, cancelled=None):
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            if cancelled and cancelled():
                raise CloudError("Отменено.")
            chunk = f.read(1 << 20)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


ERRORS = {
    "InvalidAccessKeyId": "Хранилище не знает такой ключ доступа — проверьте Access Key ID.",
    "SignatureDoesNotMatch": "Хранилище не приняло секретный ключ — проверьте Secret Access Key.",
    "NoSuchBucket": "В хранилище нет такой корзины — проверьте её имя.",
    "AccessDenied": "У ключа нет права записывать в эту корзину — дайте ему «Object Read & Write».",
    "EntityTooLarge": "Файл слишком большой для одной загрузки (больше 5 ГБ).",
}


def _error_text(exc):
    try:
        body = exc.read(4096).decode("utf-8", "replace")
    except Exception:
        body = ""
    code = re.search(r"<Code>([^<]+)</Code>", body)
    if code and code.group(1) in ERRORS:
        return ERRORS[code.group(1)]
    return "Хранилище ответило ошибкой %d%s." % (exc.code, " (%s)" % code.group(1) if code else "")


def upload(s, path, key=None, content_type="video/mp4", progress=None, cancelled=None, timeout=60):
    """Загрузить файл в хранилище. Возвращает публичную ссылку на него."""
    if os.path.getsize(path) > 5 * 1024 ** 3:
        raise CloudError(ERRORS["EntityTooLarge"])
    key = key or object_key(path)
    payload_hash = _file_hash(path, cancelled)
    url, headers = signed_headers(s, "PUT", key, payload_hash, content_type)
    body = _Reader(path, progress, cancelled)
    headers["content-length"] = str(body.total)
    headers["user-agent"] = "%s/%s" % (APP_NAME, __version__)
    del headers["host"]
    request = urllib.request.Request(url, data=body, method="PUT", headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            if not 200 <= response.status < 300:
                raise CloudError("Хранилище ответило кодом %d." % response.status)
    except urllib.error.HTTPError as exc:
        raise CloudError(_error_text(exc))
    except (urllib.error.URLError, OSError) as exc:
        if isinstance(exc, CloudError):
            raise
        if cancelled and cancelled():
            raise CloudError("Отменено.")
        raise CloudError("Нет связи с хранилищем: %s" % getattr(exc, "reason", exc))
    finally:
        body.close()
    return public_link(s, key)


def check(s, tmp_dir):
    """Проверка настроек: загрузить крошечный файл и открыть его по публичной ссылке. Возвращает ссылку."""
    os.makedirs(tmp_dir, exist_ok=True)
    probe = os.path.join(tmp_dir, "cloud_check.txt")
    text = "MidnightClips " + secrets.token_hex(8)
    with open(probe, "w", encoding="utf-8") as f:
        f.write(text)
    try:
        if s.get("service") == "catbox":
            link = catbox_upload(probe, "text/plain; charset=utf-8", timeout=20)
        else:
            link = upload(s, probe, "clips/check.txt", "text/plain; charset=utf-8", timeout=20)
    finally:
        try:
            os.remove(probe)
        except OSError:
            pass
    request = urllib.request.Request(link, headers={"User-Agent": "%s/%s" % (APP_NAME, __version__)})
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            got = response.read(256).decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        if s.get("service") == "catbox":
            raise CloudError("Загрузка на catbox.moe работает, но файл по ссылке не открылся (ошибка %d)." % exc.code)
        raise CloudError("Загрузка работает, но по публичному адресу файла не видно (ошибка %d). "
                         "Включите публичный доступ к корзине (у R2 — «Public Development URL» или свой домен) "
                         "и вставьте этот адрес." % exc.code)
    except (urllib.error.URLError, OSError) as exc:
        raise CloudError("Загрузка работает, но публичный адрес не открывается: %s" % getattr(exc, "reason", exc))
    if got.strip() != text:
        raise CloudError("По публичному адресу открывается что-то другое — проверьте, что это адрес той же корзины.")
    return link
