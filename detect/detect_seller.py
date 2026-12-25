"""Извлечение ника продавца из строк таблички."""
import re
from typing import Iterable, Optional

_LATIN_WORD_RE = re.compile(r"[A-Za-z0-9_]+")
_MOROKA_RE = re.compile(r"морока", re.IGNORECASE | re.UNICODE)


def detect_seller(lines: Iterable[str]) -> Optional[str]:
    """Вернуть ник продавца или None.

    Логика (как в рабочем боте):
      * если в любой строке встречается «морока» (кириллица, без учёта
        регистра) — вернуть «МОРОКА» кириллицей (не переводить в латиницу);
      * иначе идти по строкам с конца и вернуть последнее слово из
        [A-Za-z0-9_] в последней непустой строке, где оно есть;
      * если ничего не найдено — None.
    """
    lines = [str(l) for l in (lines or [])]

    for line in lines:
        if line and _MOROKA_RE.search(line):
            return "МОРОКА"

    for line in reversed(lines):
        if not line:
            continue
        words = _LATIN_WORD_RE.findall(line)
        if words:
            return words[-1]

    return None