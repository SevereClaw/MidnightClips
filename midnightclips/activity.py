"""Что было на экране за время клипа: игра или рабочий стол / Discord.

Раз в пару секунд программа запоминает, что сейчас попадает в запись: окно игры (имя) или «не игра»
(рабочий стол, Discord, браузер…), а для браузера и плеера — что в нём смотрят. При сохранении клипа
по этим отметкам решается, что написать на превью: название игры — или «запись», если рабочий стол
и Discord были на экране часто, и рядом — что смотрели («запись · ДжоДжо»).
"""
import collections
import threading

INTERVAL = 2.0          # раз во сколько секунд смотреть на экран
KEEP = 5 * 3600         # дольше записи не бывают — старые отметки не храним
DESK_SHARE = 0.4        # если «не игра» была на экране хотя бы столько времени — это «запись»
SHOW_SHARE = 0.3        # что смотрели — пишется, если оно было на экране хотя бы столько от «не игры»


class Activity:
    def __init__(self):
        self._samples = collections.deque()   # (время Unix, имя игры или "" — не игра, что смотрели или "")
        self._lock = threading.Lock()

    def add(self, at, game, show=""):
        with self._lock:
            self._samples.append((float(at), game or "", "" if game else (show or "")))
            while self._samples and at - self._samples[0][0] > KEEP:
                self._samples.popleft()

    def summary(self, since, until):
        """{"game": имя} — почти всё время была одна игра; {"desk": True} — часто рабочий стол или Discord,
        и {"desk": True, "show": "ДжоДжо"} — когда при этом смотрели видео в браузере или плеере;
        None — отметок за это время нет (программа только что запущена)."""
        with self._lock:
            picked = [(g, s) for t, g, s in self._samples if since - INTERVAL <= t <= until + 1]
        if not picked:
            return None
        desk = [s for g, s in picked if not g]
        if len(desk) / len(picked) >= DESK_SHARE:
            result = {"desk": True}
            shows = collections.Counter(s for s in desk if s).most_common(1)
            if shows and shows[0][1] / len(desk) >= SHOW_SHARE:
                result["show"] = shows[0][0]
            return result
        top = collections.Counter(g for g, s in picked if g).most_common(1)[0][0]
        return {"game": top}
