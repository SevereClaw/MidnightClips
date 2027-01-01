"""Лучшие моменты: что из записанного за вечер взять в черновик монтажа.

Момент — это отметка (поставлена клавишей или в окне клипа), громкое место (крики, смех) или, если в клипе нет
ни того ни другого, его конец: клип сохраняют сразу после того, как что-то случилось.
"""
import math
import os
import re

EVENING_GAP = 5 * 3600     # перерыв длиннее — это уже другой вечер
TOTAL = 180.0              # сколько секунд набирать в черновик
MAX_PIECES = 60
MARK_BEFORE, MARK_AFTER = 7.0, 5.0     # вокруг отметки: её ставят, когда всё уже случилось
LOUD_BEFORE, LOUD_AFTER = 3.0, 2.0     # вокруг громкого места: чтобы было видно, с чего началось
TAIL = 12.0                # конец клипа, в котором ничего не нашлось
LONGEST = 20.0             # один кусок не длиннее
JOIN = 1.5                 # куски ближе друг к другу — один кусок
# то, что программа сделала из других клипов: там те же моменты второй раз
DERIVED = re.compile(r"^Монтаж \d{4}-|\((?:обрезка|дорожки|вертикально|склейка[^)]*|\d+ МБ)\)(?: \(\d+\))?$")


def evening(clips):
    """Клипы последнего вечера: от самого нового назад, пока между ними нет большого перерыва."""
    rows = sorted((c for c in clips if not DERIVED.search(c["name"])), key=lambda c: c["mtime"], reverse=True)
    out = []
    for clip in rows:
        # mtime — конец записи, поэтому у длинной записи начало раньше на её длину
        if out and out[-1]["mtime"] - (out[-1].get("duration") or 0) - clip["mtime"] > EVENING_GAP:
            break
        out.append(clip)
    return out[::-1]


def bars(duration):
    """Сколько столбиков волны нужно, чтобы столбик был не длиннее полсекунды (в окне клипа их всегда 800)."""
    return max(800, int(math.ceil(duration * 2)))


def loud(wave, duration, limit=10):
    """Громкие места: [(начало, конец, насколько громко)]. Так же считает loudMoments в ui/app.js."""
    n = len(wave or [])
    if not n or not duration:
        return []
    step = duration / n
    heard = sorted(v for v in wave if v > 0.05)
    if len(heard) < n * 0.2:
        return []   # почти тишина
    usual, top = heard[int(len(heard) * 0.5)], heard[int(len(heard) * 0.98)]
    thr = min(0.97, max(usual + 0.2, top - 0.08))
    win = max(3, int(math.floor(1.0 / step + 0.5)))
    need = max(2, math.ceil(win / 2))
    over = [0]
    for v in wave:
        over.append(over[-1] + (v >= thr))
    found, start, score = [], -1, 0.0
    for i in range(n + 1):
        lo = i - (win >> 1)
        if i < n and over[min(n, lo + win)] - over[max(0, lo)] >= need:
            if start < 0:
                start, score = i, 0.0
            score += wave[i] - thr + 0.01
        elif start >= 0:
            a, b = start * step, i * step
            if found and a - found[-1][1] < 3.0:
                found[-1][1] = b
                found[-1][2] += score
            else:
                found.append([a, b, score])
            start = -1
    best = sorted(found, key=lambda m: -m[2])[:limit]
    return sorted((a, b, s) for a, b, s in best)


def of_clip(clip, wave):
    """Моменты клипа от лучшего к худшему: [{"a", "b", "rank"}] — rank: 3 отметка, 2 громкое место, 1 конец клипа."""
    duration = float(clip.get("duration") or 0)
    if duration <= 0:
        return []
    spans = [(m - MARK_BEFORE, m + MARK_AFTER, 3, 0.0) for m in clip.get("markers") or [] if 0 <= m <= duration]
    spans += [(a - LOUD_BEFORE, min(b + LOUD_AFTER, a - LOUD_BEFORE + LONGEST), 2, s) for a, b, s in loud(wave, duration)]
    if not spans:
        if clip.get("recording"):
            return []   # у обычной записи конец ничего не значит
        spans = [(duration - TAIL, duration, 1, 0.0)]
    joined = []
    for a, b, rank, score in sorted((max(0.0, a), min(duration, b), r, s) for a, b, r, s in spans):
        last = joined[-1] if joined else None
        if last and a - last["b"] < JOIN and max(b, last["b"]) - last["a"] <= LONGEST:
            last.update(b=max(b, last["b"]), rank=max(rank, last["rank"]), score=last["score"] + score)
        else:
            if last:
                a = max(a, last["b"])   # одно и то же место дважды не показываем
            if b - a >= 1.0:
                joined.append({"a": a, "b": b, "rank": rank, "score": score})
    return sorted(joined, key=lambda m: (-m["rank"], -m["score"], m["a"]))


def pick(found, total=TOTAL):
    """found = [(клип, моменты)] по порядку записи. Сначала по лучшему моменту из каждого клипа, потом вторые и
    так далее, пока не наберётся total секунд. Возвращает куски для дорожки монтажа — снова по порядку записи."""
    queue = []
    for order, (clip, moments) in enumerate(found):
        for turn, m in enumerate(moments):
            queue.append((turn, -int(bool(clip.get("favorite"))), -m["rank"], -m["score"], order, m))
    chosen, length = [], 0.0
    for *_key, order, m in sorted(queue, key=lambda q: q[:5]):
        size = m["b"] - m["a"]
        if len(chosen) >= MAX_PIECES or (chosen and length + size > total):
            continue
        chosen.append((order, m))
        length += size
    chosen.sort(key=lambda c: (c[0], c[1]["a"]))
    return [{"path": found[o][0]["path"], "name": found[o][0]["name"],
             "a": round(m["a"], 2), "b": round(m["b"], 2)} for o, m in chosen]


def collect(clips, duration_of, wave_of, on_progress=None):
    """Черновик из клипов: duration_of(path) -> секунды, wave_of(path, столбиков) -> волна или None."""
    found = []
    for i, clip in enumerate(clips):
        if on_progress:
            on_progress(i, len(clips))
        if not os.path.isfile(clip["path"]):
            continue
        clip = dict(clip, duration=clip.get("duration") or duration_of(clip["path"]))
        if clip["duration"]:
            found.append((clip, of_clip(clip, wave_of(clip["path"], bars(clip["duration"])))))
    return pick(found)
