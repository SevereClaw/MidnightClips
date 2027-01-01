"""Лучшие моменты: отбор, последний вечер, совпадение с «Громкими моментами» в окне клипа, настоящие файлы.

Запуск:  python tests/test_moments.py   (нужен ffmpeg; сверка с окном клипа — если есть node)
"""
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile

tmp = tempfile.mkdtemp(prefix="mc_moments_")
os.environ["APPDATA"] = os.path.join(tmp, "appdata")
os.environ["LOCALAPPDATA"] = os.path.join(tmp, "local")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from midnightclips import moments  # noqa: E402

H = 3600


def clip(name, mtime, duration=60, **more):
    return dict({"path": name, "name": name, "mtime": mtime, "duration": duration, "markers": [], "recording": False, "favorite": False}, **more)


def evenings():
    t = 1_000_000
    rows = [clip("вчера", t - 20 * H), clip("раз", t - 3 * H), clip("два", t), clip("Монтаж 2026-12-31 20-00-00", t + 60),
            clip("два (обрезка)", t + 61), clip("два (10 МБ) (2)", t + 62), clip("два (склейка, вертикально)", t + 63), clip("два (2)", t + 64)]
    assert [c["name"] for c in moments.evening(rows)] == ["раз", "два", "два (2)"]
    # четырёхчасовая запись: от её конца до прошлого клипа 6 часов, но между ними всего два
    assert len(moments.evening([clip("до", t - 6 * H), clip("запись", t, 4 * H)])) == 2
    assert moments.evening([]) == []


def choosing():
    quiet = [0.3] * 800
    assert moments.of_clip(clip("a", 0), quiet) == [{"a": 48.0, "b": 60.0, "rank": 1, "score": 0.0}]
    assert moments.of_clip(clip("a", 0, recording=True), quiet) == []
    assert moments.of_clip(clip("a", 0, 5), None)[0]["a"] == 0
    assert moments.of_clip(clip("a", 0, None), quiet) == []
    one, = moments.of_clip(clip("a", 0, markers=[30, 33, 999]), quiet)
    assert (one["a"], one["b"], one["rank"]) == (23, 38, 3)
    many = moments.of_clip(clip("a", 0, 600, markers=list(range(100, 200, 4))), quiet)
    spans = sorted((m["a"], m["b"]) for m in many)
    assert all(b - a <= moments.LONGEST for a, b in spans) and all(x[1] <= y[0] for x, y in zip(spans, spans[1:])), spans
    # сначала по куску из каждого клипа; итог — по порядку записи и не длиннее предела
    found = [(clip(str(i), i, 600), [{"a": 50.0 * k, "b": 50.0 * k + 12, "rank": 3, "score": 0} for k in range(5)]) for i in range(10)]
    pieces = moments.pick(found)
    assert {p["path"] for p in pieces} == {str(i) for i in range(10)}
    assert [(p["path"], p["a"]) for p in pieces] == sorted((p["path"], p["a"]) for p in pieces)
    assert sum(p["b"] - p["a"] for p in pieces) <= moments.TOTAL


def same_as_window():
    """Расчёт в midnightclips/moments.py и в окне клипа (ui/app.js) обязан давать одно и то же."""
    if not shutil.which("node"):
        print("node не найден — сверка с окном клипа пропущена")
        return
    with open(os.path.join(ROOT, "ui", "app.js"), encoding="utf-8") as f:
        text = f.read()
    code = re.search(r"const LOUD_HOLD.*?\n}\n", text, re.S).group(0)
    rnd = random.Random(7)
    cases = []
    for i in range(60):
        n, duration = rnd.choice([(800, 30), (800, 60), (800, 720), (800, 3000), (7200, 3600)]), 0
        n, duration = n
        wave = [round(min(1, max(0, rnd.gauss(0.5, 0.08))), 3) for _ in range(n)]
        for _ in range(rnd.randrange(6)):
            at, size = rnd.randrange(n), rnd.randrange(1, 60)
            for j in range(at, min(n, at + size)):
                wave[j] = round(rnd.uniform(0.85, 1), 3)
        cases.append((wave, duration))
    script = ("let edWave, dur; const edDur = () => dur;\n" + code +
              "const cases = JSON.parse(require('fs').readFileSync(0));"
              "console.log(JSON.stringify(cases.map(([w, d]) => { edWave = w; dur = d; return loudMoments().map((m) => [m.a, m.b]); })));")
    js = json.loads(subprocess.run(["node", "-e", script], input=json.dumps(cases), capture_output=True, text=True, check=True).stdout)
    for (wave, duration), theirs in zip(cases, js):
        ours = [(a, b) for a, b, _s in moments.loud(wave, duration)]
        assert len(ours) == len(theirs) and all(abs(x - y) < 1e-6 for o, t in zip(ours, theirs) for x, y in zip(o, t)), (duration, ours, theirs)
    assert any(js), "в проверке не нашлось ни одного громкого места"


def real_files():
    import main as app_main
    app = app_main.App()
    root = os.path.join(tmp, "clips")
    app.cfg.update({"clips_dir": root})
    api = app_main.Api(app)
    os.makedirs(root)
    paths = [os.path.join(root, n + ".mp4") for n in ("крик", "тихо", "отметка")]
    for i, path in enumerate(paths):
        # тихий тон 40 секунд; в первом клипе с 20-й по 23-ю секунду — громкий
        loud = "if(between(t,20,23),0.9,0.05)" if i == 0 else "0.05"
        subprocess.run([app.ffmpeg, "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=blue:s=160x90:r=10:d=40", "-f", "lavfi",
                        "-i", "aevalsrc='%s*sin(880*t)':d=40" % loud, "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", "-shortest", path], check=True)
        os.utime(path, (1_800_000_000 + i * 600,) * 2)
    app.library.set_markers(paths[2], [10])
    told = []
    app.push = lambda kind, data: told.append((kind, data))
    res = api.best_moments()
    assert res["clips"] == 3 and [os.path.basename(p["path"]) for p in res["pieces"]] == ["крик.mp4", "тихо.mp4", "отметка.mp4"], res
    shout, tail, mark = res["pieces"]
    assert 16 <= shout["a"] <= 18 and 24 <= shout["b"] <= 26, shout
    assert 27 <= tail["a"] <= 29 and tail["b"] <= 40.2, tail
    assert (mark["a"], mark["b"]) == (3, 15), mark
    assert [d["done"] for k, d in told if k == "moments"] == [0, 1, 2]
    assert app.clean_montage(res, app.allowed)["pieces"], "дорожка монтажа не приняла куски"
    assert [p["path"] for p in api.best_moments([paths[1]])["pieces"]] == [paths[1]]
    # удалили и вернули через интерфейс
    assert api.delete_clip(paths[2]) and len(api.list_clips()) == 2 and api.trash_summary()["count"] == 1
    assert api.restore_clips([api.list_trash()[0]["id"]]) == 1
    assert [c["markers"] for c in api.list_clips() if c["path"] == paths[2]] == [[10.0]]
    assert api.delete_clips(paths[:2]) == 2 and api.empty_trash([api.list_trash()[0]["id"]])["count"] == 1
    assert api.empty_trash()["count"] == 1 and api.trash_summary() == {"count": 0, "bytes": 0}


if __name__ == "__main__":
    for check in (evenings, choosing, same_as_window, real_files):
        check()
        print(check.__name__, "ok", flush=True)
    print("ВСЁ ПРОШЛО", flush=True)
    os._exit(0)
