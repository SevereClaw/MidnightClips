"""Что было на экране за время клипа: игра или рабочий стол / Discord.

Раз в пару секунд программа запоминает, что сейчас попадает в запись: окно игры (имя) или «не игра»
(рабочий стол, Discord, браузер…). При сохранении клипа по этим отметкам решается, что написать на превью:
название игры — или «запись», если рабочий стол и Discord были на экране часто.
"""
import collections
import threading

INTERVAL = 2.0          # раз во сколько секунд смотреть на экран
KEEP = 5 * 3600         # дольше записи не бывают — старые отметки не храним
DESK_SHARE = 0.4        # если «не игра» была на экране хотя бы столько времени — это «запись»


class Activity:
    def __init__(self):
        self._samples = collections.deque()   # (время Unix, имя игры или "" — не игра)
        self._lock = threading.Lock()

    def add(self, at, game):
        with self._lock:
            self._samples.append((float(at), game or ""))
            while self._samples and at - self._samples[0][0] > KEEP:
                self._samples.popleft()

    def summary(self, since, until):
        """{"game": имя} — почти всё время была одна игра; {"desk": True} — часто рабочий стол или Discord;
        None — отметок за это время нет (программа только что запущена)."""
        with self._lock:
            names = [g for t, g in self._samples if since - INTERVAL <= t <= until + 1]
        if not names:
            return None
        desk = sum(1 for g in names if not g)
        if desk / len(names) >= DESK_SHARE:
            return {"desk": True}
        top = collections.Counter(g for g in names if g).most_common(1)[0][0]
        return {"game": top}
