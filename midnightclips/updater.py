"""Автообновление из релизов GitHub.

Проверяет последний релиз, скачивает MidnightClips-win64.zip и сверяет контрольную сумму. После выхода
программы готовит новую версию рядом со старой, подменяет её и запускает. Если новая не встала или
упала при запуске, возвращается старая.
Работает только в собранной версии (exe), из исходников — выключено.
"""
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
import urllib.request
import zipfile

from . import APP_NAME, __version__

REPO = "SevereClaw/MidnightClips"
ASSET = "MidnightClips-win64.zip"
API_URL = "https://api.github.com/repos/%s/releases/latest" % REPO
EXE = "MidnightClips.exe"

APPLY_PS1 = r"""$procId = @PID@
$src = '@SRC@'
$dst = '@DST@'
$tmp = '@TMP@'
$log = '@LOG@'
$exeArgs = '@ARGS@'
$signal = '@SIGNAL@'
$exe = Join-Path $dst 'MidnightClips.exe'
$fresh = Join-Path $dst '_update_new'
$old = Join-Path $dst '_update_old'
function Log($m) {
  try { Add-Content -LiteralPath $log -Value ((Get-Date -Format 'yyyy-MM-dd HH:mm:ss') + ' ' + $m) -Encoding UTF8 } catch {}
}
# Движок захвата, ffmpeg и прочее из папки программы могли не закрыться вместе с ней — тогда их файлы
# заняты и заменить их нельзя (обновление «не доходило»). Закрываем всё, что запущено из этой папки.
function Stop-Left {
  try {
    $root = (Resolve-Path -LiteralPath $dst).ProviderPath.TrimEnd('\') + '\'
    $left = @(Get-Process -ErrorAction SilentlyContinue | Where-Object { $_.Path -and $_.Path.StartsWith($root, [System.StringComparison]::OrdinalIgnoreCase) })
    foreach ($p in $left) {
      Log ("stop " + $p.ProcessName + " (" + $p.Id + ")")
      try { Stop-Process -Id $p.Id -Force -ErrorAction Stop } catch { Log ("stop failed: " + $_.Exception.Message) }
    }
    if ($left.Count -gt 0) { Start-Sleep -Milliseconds 1200 }
  } catch { Log ("process check failed: " + $_.Exception.Message) }
}
function Remove-Dir($path) {
  if (Test-Path -LiteralPath $path) { Remove-Item -LiteralPath $path -Recurse -Force -ErrorAction Stop }
}
# Переименовать целиком или никак. Move-Item здесь нельзя: если в папке занят хоть один файл, он переносит
# остальные по одному и бросает на полпути — от старой версии остаётся половина.
function Move-Whole($from, $to) {
  if (Test-Path -LiteralPath $from -PathType Container) { [System.IO.Directory]::Move($from, $to) }
  else { [System.IO.File]::Move($from, $to) }
}
# Все ли файлы из $a есть в $b и того же размера.
function Assert-Same($a, $b) {
  foreach ($item in @(Get-ChildItem -LiteralPath $a -Force)) {
    $copy = Get-Item -LiteralPath (Join-Path $b $item.Name) -Force -ErrorAction Stop
    if ($item.PSIsContainer) { Assert-Same $item.FullName $copy.FullName }
    elseif ($copy.Length -ne $item.Length) { throw ("incomplete file " + $item.Name) }
  }
}
# Новая версия сначала целиком копируется рядом со старой и сверяется — старая в это время не тронута.
function Copy-Fresh {
  Remove-Dir $fresh
  New-Item -ItemType Directory -Path $fresh -ErrorAction Stop | Out-Null
  foreach ($item in @(Get-ChildItem -LiteralPath $src -Force)) {
    Copy-Item -LiteralPath $item.FullName -Destination $fresh -Recurse -Force -ErrorAction Stop
  }
  Assert-Same $src $fresh
}
# Вернуть старую версию. Имена — то, что уже успели отложить.
function Restore-Old($names) {
  $good = $true
  foreach ($n in $names) {
    $back = $false
    for ($k = 0; $k -lt 10 -and -not $back; $k++) {
      try {
        $kept = Join-Path $old $n
        if (Test-Path -LiteralPath $kept) {
          Remove-Dir (Join-Path $dst $n)
          Move-Whole $kept (Join-Path $dst $n)
        }
        $back = $true
      } catch { Log ("restore failed: " + $_.Exception.Message); Start-Sleep -Seconds 1 }
    }
    if (-not $back) { $good = $false }
  }
  return $good
}
# Подмена — переименованием: это мгновенно. Не вышло — всё возвращается на место.
function Switch-Version {
  Remove-Dir $old
  New-Item -ItemType Directory -Path $old -ErrorAction Stop | Out-Null
  $moved = @()
  try {
    foreach ($n in $names) {
      $now = Join-Path $dst $n
      if (Test-Path -LiteralPath $now) {
        Move-Whole $now (Join-Path $old $n)
        $moved += $n
      }
      Move-Whole (Join-Path $fresh $n) $now
    }
  } catch {
    $why = $_.Exception.Message
    if (-not (Restore-Old $moved)) { $script:broken = $true }
    throw $why
  }
}
function Start-App {
  try {
    if ($exeArgs) { $p = Start-Process -FilePath $exe -ArgumentList $exeArgs -WorkingDirectory $dst -PassThru -ErrorAction Stop }
    else { $p = Start-Process -FilePath $exe -WorkingDirectory $dst -PassThru -ErrorAction Stop }
    $null = $p.Handle   # без этого PowerShell не узнает код выхода
    Log "started"
    return $p
  } catch { Log ("start failed: " + $_.Exception.Message); return $null }
}

Log "update start: $src -> $dst"
try { Wait-Process -Id $procId -Timeout 40 -ErrorAction SilentlyContinue } catch {}
Start-Sleep -Milliseconds 700
Stop-Left
$names = @(Get-ChildItem -LiteralPath $src -Force | ForEach-Object { $_.Name })
$broken = $false
$ok = $false
for ($i = 0; $i -lt 15 -and -not $ok -and -not $broken; $i++) {
  try { Copy-Fresh; Switch-Version; $ok = $true }
  catch { Log ("copy failed: " + $_.Exception.Message); Start-Sleep -Seconds 2 }
}
Log "copied: $ok"
try { Remove-Item -LiteralPath $signal -Force -ErrorAction Stop } catch {}
$p = Start-App
if ($ok) {
  # Новая версия подаёт знак, когда её окно открылось. Упала раньше — возвращаем прежнюю.
  $bad = ($null -eq $p)
  for ($i = 0; $i -lt 360 -and -not $bad; $i++) {
    if (Test-Path -LiteralPath $signal) { Log "confirmed"; break }
    if ($p.HasExited) {
      if ($p.ExitCode -ne 0) { Log ("new version failed: exit code " + $p.ExitCode); $bad = $true }
      break
    }
    Start-Sleep -Milliseconds 500
  }
  if ($bad) {
    Stop-Left
    if (Restore-Old $names) { Log "rolled back: True" } else { Log "rolled back: False"; $broken = $true }
    $null = Start-App
  }
}
# Если вернуть старую версию не удалось, её файлы остаются в _update_old — их можно достать вручную.
try { Remove-Dir $fresh } catch {}
if (-not $broken) { try { Remove-Dir $old } catch {} }
Start-Sleep -Seconds 2
Set-Location $env:TEMP
Remove-Item -LiteralPath $tmp -Recurse -Force -ErrorAction SilentlyContinue
Log "done"
"""


def build_script(pid, src, dst, tmp, log, exe_args="", signal=""):
    """Текст установщика. Значения вшиты в сам скрипт: у PowerShell -File
    пустой аргумент теряется, и из-за этого обновление 0.1.2-0.1.4 не ставилось."""
    def q(value):
        return str(value).replace("'", "''")
    return (APPLY_PS1.replace("@PID@", str(int(pid))).replace("@SRC@", q(src)).replace("@DST@", q(dst))
            .replace("@TMP@", q(tmp)).replace("@LOG@", q(log)).replace("@SIGNAL@", q(signal or os.path.join(tmp, "started")))
            .replace("@ARGS@", q(exe_args)))


def launch_script(script_text, folder):
    """Записать установщик в folder и запустить его отдельно от программы."""
    script = os.path.join(folder, "apply.ps1")
    with open(script, "w", encoding="utf-8-sig") as f:   # BOM — чтобы PowerShell понял кириллицу в путях
        f.write(script_text)
    powershell = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"),
                              "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
    if not os.path.isfile(powershell):
        powershell = "powershell"
    return subprocess.Popen(
        [powershell, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
         "-WindowStyle", "Hidden", "-File", script],
        cwd=tempfile.gettempdir(), close_fds=True,
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        creationflags=0x00000200 | 0x08000000)  # своя группа процессов, без окна


def parse_version(text):
    """'v0.1.12' -> (0, 1, 12)"""
    return tuple(int(n) for n in re.findall(r"\d+", text or "")[:4])


class Updater:
    def __init__(self, data_dir, on_event):
        self.on_event = on_event            # on_event("update", {...})
        self.enabled = bool(getattr(sys, "frozen", False)) and sys.platform == "win32"
        self.install_dir = os.path.dirname(sys.executable) if self.enabled else ""
        self._marker = os.path.join(data_dir, "update_attempt.json")
        self._log = os.path.join(data_dir, "update.log")
        self._signal = os.path.join(data_dir, "update_started")   # новая версия запустилась — откат не нужен
        self._lock = threading.Lock()
        self.status = "idle"                # idle / checking / downloading / ready / current / error / disabled
        self.latest = ""                    # номер найденной версии
        self.message = ""
        self._src = None                    # распакованная новая версия
        self._tmp = None
        if not self.enabled:
            self.status = "disabled"

    def snapshot(self):
        return {"status": self.status, "latest": self.latest, "message": self.message,
                "current": __version__}

    def _set(self, status, message=""):
        self.status, self.message = status, message
        self.on_event("update", self.snapshot())

    def confirm_started(self):
        """Окно открылось — сказать установщику (если это он нас запустил), что новая версия работает."""
        if self.enabled:
            try:
                with open(self._signal, "w", encoding="utf-8") as f:
                    f.write(__version__)
            except OSError:
                pass

    # ------------------------------------------------------------ проверка

    def fetch_latest(self):
        request = urllib.request.Request(API_URL, headers={
            "User-Agent": APP_NAME + "/" + __version__, "Accept": "application/vnd.github+json"})
        with urllib.request.urlopen(request, timeout=20) as response:
            release = json.loads(response.read().decode("utf-8"))
        url = digest = ""
        for asset in release.get("assets", []):
            if asset.get("name") == ASSET:
                url = asset.get("browser_download_url", "")
                digest = asset.get("digest") or ""   # "sha256:…" — считает сам GitHub
        return release.get("tag_name", ""), url, digest

    def check(self, download=True):
        """Проверить и (если есть новее) скачать. Возвращает True, когда обновление готово к установке."""
        if not self.enabled:
            return False
        if not self._lock.acquire(False):
            return self.status == "ready"
        try:
            ready = self.status == "ready" and self._src
            if not ready:
                self._set("checking")
            try:
                tag, url, digest = self.fetch_latest()
            except Exception as exc:
                if ready:
                    return True   # уже скачанная версия никуда не делась
                self._set("error", "Не удалось проверить обновления: %s" % exc)
                return False
            if ready and parse_version(tag) <= parse_version(self.latest):
                return True       # скачанная — и есть последняя
            if ready:             # пока ждали установки, вышла ещё новее — качаем её, а не ставим старую
                self._cleanup()
            if not url or parse_version(tag) <= parse_version(__version__):
                self._set("current")
                return False
            self.latest = ".".join(str(n) for n in parse_version(tag))
            if not download:
                self._set("idle")
                return False
            self._set("downloading")
            try:
                self._download(url, digest)
            except Exception as exc:
                self._cleanup()
                self._set("error", "Не удалось скачать обновление: %s" % exc)
                return False
            self._set("ready")
            return True
        finally:
            self._lock.release()

    def _download(self, url, digest=""):
        self._tmp = tempfile.mkdtemp(prefix="MidnightClips_update_")
        archive = os.path.join(self._tmp, ASSET)
        request = urllib.request.Request(url, headers={"User-Agent": APP_NAME + "/" + __version__})
        with urllib.request.urlopen(request, timeout=60) as response, open(archive, "wb") as out:
            seen = hashlib.sha256()
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                seen.update(chunk)
                out.write(chunk)
        if digest.startswith("sha256:") and seen.hexdigest() != digest[7:].lower():
            raise RuntimeError("файл скачался с ошибкой (не сошлась контрольная сумма)")
        unpacked = os.path.join(self._tmp, "new")
        with zipfile.ZipFile(archive) as z:
            z.extractall(unpacked)
        os.remove(archive)
        self._src = find_app_dir(unpacked)
        if not self._src:
            raise RuntimeError("в архиве нет " + EXE)

    def _cleanup(self):
        if self._tmp:
            shutil.rmtree(self._tmp, ignore_errors=True)
        self._tmp = self._src = None

    # ------------------------------------------------------------ установка

    def _attempt(self):
        try:
            with open(self._marker, "r", encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def already_tried(self):
        """Эту версию уже дважды пытались поставить, а запущена всё ещё старая (например, папка только
        для чтения) — сама больше не пробуем, чтобы не перезапускаться по кругу. Кнопка «Обновить» работает.
        Раньше хватало одной неудачи — и версия, которая не встала из-за занятого файла, не ставилась уже никогда."""
        data = self._attempt()
        return data.get("version") == self.latest and int(data.get("tries", 1)) >= 2

    def failed_before(self):
        """Текст для окна, если прошлая установка не дошла: (версия, причина из журнала) или None."""
        data = self._attempt()
        version = data.get("version") or ""
        if not version or parse_version(version) <= parse_version(__version__):
            return None
        reason = ""
        try:
            with open(self._log, "r", encoding="utf-8-sig", errors="replace") as f:
                lines = [line.strip() for line in f.readlines()[-40:]]
            fails = [line.split(" ", 2)[-1] for line in lines if "failed" in line]
            reason = fails[-1] if fails else ""
        except OSError:
            pass
        return version, reason

    def apply(self, exe_args=""):
        """Запустить установщик. После этого программа должна сразу завершиться."""
        if self.status != "ready" or not self._src:
            return False
        try:
            before = self._attempt()
            tries = int(before.get("tries", 1)) + 1 if before.get("version") == self.latest else 1
            with open(self._marker, "w", encoding="utf-8") as f:
                json.dump({"version": self.latest, "time": time.time(), "tries": tries}, f)
            text = build_script(os.getpid(), self._src, self.install_dir, self._tmp,
                                self._log, exe_args, self._signal)
            launch_script(text, self._tmp)
            return True
        except Exception as exc:
            self._set("error", "Не удалось запустить установку: %s" % exc)
            return False


def find_app_dir(root):
    for folder, _dirs, files in os.walk(root):
        if EXE in files:
            return folder
    return None
