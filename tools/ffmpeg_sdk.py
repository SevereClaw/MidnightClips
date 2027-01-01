"""Подготовка FFmpeg для сборки (запускается из build.bat и на сервере сборки).

Скачивает сборку FFmpeg с отдельными библиотеками (DLL), кладёт ffmpeg.exe и библиотеки
в корень проекта, а заголовки — в ffmpeg_sdk\\include. Если доступен компилятор MSVC,
делает библиотеки импорта (build\\fflib\\*.lib): с ними движок mccap кодирует видео сам.
"""
import glob
import hashlib
import os
import re
import shutil
import subprocess
import sys
import urllib.request
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Версия закреплена: сборка «latest» меняется каждый день и могла сломать запись без единой правки у нас.
# Берите сборку за последний день месяца (хранится два года, остальные — две недели) из стабильной ветки n…;
# сумма — в файле checksums.sha256 той же сборки: https://github.com/BtbN/FFmpeg-Builds/releases
BUILD = "autobuild-2026-12-31-12-43"
NAME = "ffmpeg-n9.1-70-g8012bd6348-win64-gpl-shared-9.1.zip"
SHA256 = "0f20e09e8488cb414206742534610d12b863a365a85ed654026f1056a3912ca9"
URL = "https://github.com/BtbN/FFmpeg-Builds/releases/download/%s/%s" % (BUILD, NAME)
SDK = os.path.join(ROOT, "ffmpeg_sdk")
LIBS = os.path.join(ROOT, "build", "fflib")
STAMP = os.path.join(SDK, "version.txt")   # какая версия уже скачана
NEEDED = ["avcodec", "avformat", "avutil"]


def have():
    try:
        with open(STAMP, encoding="utf-8") as f:
            return f.read().strip() == NAME and bool(glob.glob(os.path.join(ROOT, "avcodec-*.dll")))
    except OSError:
        return False


def libs():
    return sorted(os.path.basename(p) for n in NEEDED for p in glob.glob(os.path.join(ROOT, n + "-*.dll")))


def check(archive):
    seen = hashlib.sha256()
    with open(archive, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            seen.update(chunk)
    if seen.hexdigest() != SHA256:
        os.remove(archive)
        raise SystemExit("FFmpeg: не сошлась контрольная сумма — файл скачался с ошибкой или его подменили")


def fetch():
    if have():
        return
    archive = os.path.join(ROOT, "ffmpeg.zip")
    print("Скачиваю FFmpeg: " + NAME, flush=True)
    urllib.request.urlretrieve(URL, archive)
    check(archive)
    before = libs()
    tmp = os.path.join(ROOT, "ffmpeg_tmp")
    shutil.rmtree(tmp, ignore_errors=True)
    with zipfile.ZipFile(archive) as z:
        z.extractall(tmp)
    top = [d for d in glob.glob(os.path.join(tmp, "*")) if os.path.isdir(os.path.join(d, "bin"))][0]
    for old in glob.glob(os.path.join(ROOT, "*.dll")):
        os.remove(old)
    for path in glob.glob(os.path.join(top, "bin", "*")):
        name = os.path.basename(path).lower()
        if name.endswith(".dll") or name in ("ffmpeg.exe", "ffplay.exe"):
            shutil.copy2(path, os.path.join(ROOT, os.path.basename(path)))
    shutil.rmtree(SDK, ignore_errors=True)
    os.makedirs(SDK)
    shutil.copytree(os.path.join(top, "include"), os.path.join(SDK, "include"))
    engine = os.path.join(ROOT, "mccap.exe")
    if before and before != libs() and os.path.isfile(engine):
        os.remove(engine)   # движок собран под библиотеки прежней версии и с новыми не запустится — build.bat соберёт заново
    with open(STAMP, "w", encoding="utf-8") as f:
        f.write(NAME)
    shutil.rmtree(tmp, ignore_errors=True)
    os.remove(archive)


def import_libs():
    """Библиотеки импорта для MSVC — из списка функций самих DLL."""
    if not shutil.which("dumpbin") or not shutil.which("lib"):
        print("Компилятор MSVC не найден — движок соберётся без кодировщика", flush=True)
        return False
    os.makedirs(LIBS, exist_ok=True)
    for name in NEEDED:
        dlls = glob.glob(os.path.join(ROOT, name + "-*.dll"))
        if not dlls:
            print("Нет библиотеки %s" % name, flush=True)
            return False
        dll = dlls[0]
        out = subprocess.run(["dumpbin", "/nologo", "/exports", dll], capture_output=True, text=True, errors="replace").stdout
        names = re.findall(r"^\s+\d+\s+[0-9A-Fa-f]+\s+[0-9A-Fa-f]{8}\s+(\S+)", out, re.M)
        if len(names) < 50:
            print("Не удалось прочитать список функций %s" % dll, flush=True)
            return False
        definition = os.path.join(LIBS, name + ".def")
        with open(definition, "w", encoding="ascii") as f:
            f.write('LIBRARY "%s"\nEXPORTS\n' % os.path.basename(dll))
            f.writelines("    %s\n" % n for n in names)
        done = subprocess.run(["lib", "/nologo", "/def:" + definition, "/out:" + os.path.join(LIBS, name + ".lib"),
                               "/machine:x64"], capture_output=True, text=True, errors="replace")
        if done.returncode != 0:
            print(done.stdout + done.stderr, flush=True)
            return False
        print("%s: %d функций" % (os.path.basename(dll), len(names)), flush=True)
    return True


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):   # в консоли Windows русские буквы могут не печататься
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass
    fetch()
    sys.exit(0 if import_libs() or "--optional" in sys.argv else 1)
