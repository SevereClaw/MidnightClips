"""Как показывать игры: вместо имени программы — настоящее название (gmod_win64 → Garry's Mod)."""
import re

# (что ищем в имени программы или клипа, как назвать)
NAMES = [
    (re.compile(r"gmod", re.I), "Garry's Mod"),
]


def nice_game(name):
    """Название игры по имени программы или окна: «gmod_win64» → «Garry's Mod». Незнакомое — как есть."""
    text = str(name or "")
    for pattern, nice in NAMES:
        if pattern.search(text):
            return nice
    return text


def nice_clip_name(name):
    """Имя клипа для показа: слово с именем программы заменяется названием игры
    («gmod_win64 2026-12-17 08-11-46» → «Garry's Mod 2026-12-17 08-11-46»). Сам файл не переименовывается."""
    text = str(name or "")
    for pattern, nice in NAMES:
        text = re.sub(r"\S*(?:%s)\S*" % pattern.pattern, lambda m: nice, text, flags=re.I)
    return text
