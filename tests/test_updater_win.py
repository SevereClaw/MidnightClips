"""Проверка автообновления: контрольная сумма (везде) и установщик на настоящей Windows.

Имитирует обновление: «старая» папка с пробелами, скобками и кириллицей в пути,
«новая» версия во временной папке, процесс, которого нужно дождаться. Потом — новая версия,
которая падает при запуске, и файл, который нельзя заменить: должна остаться рабочая старая.
"""
import hashlib
import io
import os
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from midnightclips import updater  # noqa: E402


def checksum():
    """Правильный архив распаковывается, подменённый или битый — нет."""
    packed = io.BytesIO()
    with zipfile.ZipFile(packed, "w") as z:
        z.writestr("MidnightClips/MidnightClips.exe", b"new")
    data = packed.getvalue()
    original = updater.urllib.request.urlopen
    updater.urllib.request.urlopen = lambda *_a, **_k: io.BytesIO(data)
    tmp = tempfile.mkdtemp(prefix="mc_sum_")
    try:
        up = updater.Updater(tmp, lambda *_: None)
        good = "sha256:" + hashlib.sha256(data).hexdigest()
        for digest in (good, ""):
            up._download("https://example.invalid/a.zip", digest)
            assert up._src and os.path.isfile(os.path.join(up._src, updater.EXE))
            up._cleanup()
        try:
            up._download("https://example.invalid/a.zip", "sha256:" + "0" * 64)
        except RuntimeError as exc:
            assert "контрольная сумма" in str(exc)
        else:
            raise AssertionError("архив с чужой суммой принят")
        assert not up._src
        up._cleanup()
    finally:
        updater.urllib.request.urlopen = original
        shutil.rmtree(tmp, ignore_errors=True)
    print("контрольная сумма: OK")


def run_case(name, exe_args="", confirm=False, lock=False, expect="new", app="whoami.exe"):
    """confirm — новая версия подаёт знак, что запустилась; lock — файл программы занят чужим процессом."""
    base = tempfile.mkdtemp(prefix="mc upd ")
    dst = os.path.join(base, "New folder (3) тест")
    tmp = tempfile.mkdtemp(prefix="MidnightClips_update_")
    src = os.path.join(tmp, "new", "MidnightClips")
    os.makedirs(os.path.join(dst, "_internal"))
    os.makedirs(os.path.join(src, "_internal", "sub"))
    log = os.path.join(base, "update.log")
    signal = os.path.join(base, "update_started")
    with open(signal, "w") as f:
        f.write("old")   # знак от прошлого обновления не должен сойти за новый
    system = os.path.join(os.environ["SystemRoot"], "System32")
    for folder, mark in ((dst, "old"), (src, "new")):
        shutil.copy(os.path.join(system, app), os.path.join(folder, "MidnightClips.exe"))
        # движок захвата из папки программы не закроется вместе с ней: установщик должен его закрыть
        shutil.copy(os.path.join(system, "PING.EXE"), os.path.join(folder, "_internal", "mccap.exe"))
        with open(os.path.join(folder, "_internal", "version.txt"), "w") as f:
            f.write(mark)
    with open(os.path.join(dst, "_internal", "avcodec-old.dll"), "w") as f:
        f.write("old")
    with open(os.path.join(src, "_internal", "sub", "extra.txt"), "w") as f:
        f.write("new")
    with open(os.path.join(dst, "мой файл.txt"), "w") as f:
        f.write("mine")      # чужое в папке программы обновление не трогает
    stuck = subprocess.Popen([os.path.join(dst, "_internal", "mccap.exe"), "-n", "120", "127.0.0.1"],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    waiter = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(4)"])
    held = open(os.path.join(dst, "_internal", "version.txt")) if lock else None   # открытый файл не даёт переименовать папку
    updater.launch_script(updater.build_script(waiter.pid, src, dst, tmp, log, exe_args, signal), tmp)
    deadline = time.time() + 120
    text = ""
    while time.time() < deadline:
        if os.path.isfile(log):
            text = open(log, encoding="utf-8-sig", errors="replace").read()
            if confirm and "started" in text and not os.path.exists(signal):
                with open(signal, "w") as f:
                    f.write("new")
            if "done" in text:
                break
        time.sleep(0.2)
    if held:
        held.close()
    print("--- %s\n%s" % (name, text), flush=True)
    internal = os.path.join(dst, "_internal")
    assert "done" in text, "установщик не закончил"
    assert "stop mccap" in text and stuck.poll() is not None, "оставшийся движок захвата не закрыт"
    assert "started" in text and "start failed" not in text, "программа не запущена"
    assert open(os.path.join(internal, "version.txt")).read() == expect, "не та версия"
    assert os.path.isfile(os.path.join(dst, "MidnightClips.exe")), "нет программы"
    assert os.path.exists(os.path.join(internal, "avcodec-old.dll")) == (expect == "old"), "смешались файлы двух версий"
    assert os.path.exists(os.path.join(internal, "sub", "extra.txt")) == (expect == "new"), "смешались файлы двух версий"
    assert os.path.isfile(os.path.join(dst, "мой файл.txt")), "пропал файл пользователя"
    assert not [n for n in os.listdir(dst) if n.startswith("_update_")], "не убраны временные папки"
    assert not os.path.exists(tmp), "временная папка не убрана"
    shutil.rmtree(base, ignore_errors=True)
    return text


if __name__ == "__main__":
    checksum()
    if sys.platform != "win32":
        print("установщик — только для Windows, пропуск")
        sys.exit(0)
    assert "copied: True" in run_case("обычное обновление")
    # ping работает полминуты — как открытая программа; установщик ждёт знака, а не её закрытия
    alive = run_case("новая версия запустилась", "-n 30 127.0.0.1", confirm=True, app="PING.EXE")
    assert "confirmed" in alive and "rolled back" not in alive
    # whoami с непонятным ключом выходит с ошибкой — так выглядит версия, которая не запускается
    bad = run_case("новая версия падает при запуске", "--minimized", expect="old")
    assert "new version failed" in bad and "rolled back: True" in bad, "нет отката"
    busy = run_case("файл занят чужой программой", lock=True, expect="old")
    assert "copied: False" in busy and "copy failed" in busy
    print("УСТАНОВЩИК ОБНОВЛЕНИЙ: OK")
