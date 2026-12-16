"""Звук игры: пишется, даже если выключатель «Игра» не трогали, и игры на Unreal/Unity узнаются где угодно."""
import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from midnightclips import winutil  # noqa: E402
from midnightclips.config import Config  # noqa: E402
from midnightclips.recorder import Recorder  # noqa: E402

tmp = tempfile.mkdtemp(prefix="mc_game_audio_")
try:
    cfg = Config(os.path.join(tmp, "s.json"))
    cfg.update({"audio_mode": "apps", "capture_target": "game", "separate_tracks": True, "mic": "",
                "app_volumes": '{"discord.exe": {"on": true, "vol": 60}}'})
    rec = Recorder(cfg, None, os.path.join(tmp, "buf"), os.path.join(tmp, "log.txt"), lambda *_: None, engine="mccap.exe")
    rec._game_exe = "calabiyau-win64-shipping.exe"
    plan = rec.audio_plan()
    assert plan["gains"].get("calabiyau-win64-shipping.exe") == 1.0, ("игра без строки «@game» молчит", plan["gains"])
    assert plan["app_track"]["calabiyau-win64-shipping.exe"] == plan["names"].index("Игра"), plan
    cfg.update({"app_volumes": '{"@game": {"on": false, "vol": 100}}'})
    assert rec.audio_plan()["gains"]["calabiyau-win64-shipping.exe"] == 0.0, "выключенная игра должна молчать"
    cfg.update({"app_volumes": '{"@game": {"on": true, "vol": 40}}'})
    assert rec.audio_plan()["gains"]["calabiyau-win64-shipping.exe"] == 0.4
finally:
    shutil.rmtree(tmp, ignore_errors=True)

# игра вне Steam и «Games», в окне с рамкой (не во весь экран)
for exe, path, want in (
        ("calabiyau-win64-shipping.exe", "c:\\strinova\\calabiyau\\binaries\\win64\\calabiyau-win64-shipping.exe", True),
        ("game.exe", "d:\\stuff\\mygame\\binaries\\win64\\game.exe", True),
        ("unrealeditor.exe", "c:\\ue\\engine\\binaries\\win64\\unrealeditor.exe", False),
        ("notepad++.exe", "c:\\program files\\notepad++\\notepad++.exe", False)):
    assert winutil.is_game(exe, path, False) == want, (exe, want)
if sys.platform != "win32":   # Unity: рядом папка «<имя>_Data»
    root = tempfile.mkdtemp(prefix="mc_unity_")
    os.makedirs(os.path.join(root, "neon_data"))
    assert winutil.looks_like_engine_game("neon.exe", os.path.join(root, "neon.exe"))
    assert not winutil.looks_like_engine_game("tool.exe", os.path.join(root, "tool.exe"))
    shutil.rmtree(root)
print("ЗВУК ИГРЫ: OK")
