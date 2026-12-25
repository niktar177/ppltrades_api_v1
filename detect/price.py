"""Парсер количества и цены из строк таблички."""
import re
from typing import List, Optional, Tuple

DEFAULT_MAX_STACK = 64
SHULKER_SLOTS = 27

_QTY_MAP = {
    "шт": 1, "штук": 1, "штуки": 1, "штука": 1, "штучек": 1,
    "ст": 0, "стак": 0, "стака": 0, "стаков": 0, "стаки": 0,
    "слот": 0, "слота": 0, "слотов": 0, "слотик": 0,
    "шб": -1, "шалкер": -1, "шалкера": -1, "шалкеров": -1,
}
_PRICE_MAP = {
    "алм": 1, "алмаз": 1, "алмаза": 1, "алмазов": 1, "алмов": 1,
    "аб": 9, "блок": 9, "блока": 9, "блоков": 9,
}
_NUM_WORD_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*([а-яёa-z]+)")
_WORD_RE = re.compile(r"[а-яёa-z]+")


def _normalize(line: str) -> str:
    s = (line or "").lower()
    s = re.sub(r"[,\-=/\\+\(\)\|;:]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _pairs(s: str) -> List[Tuple[Optional[float], str]]:
    out: List[Tuple[Optional[float], str]] = []
    for m in _NUM_WORD_RE.finditer(s):
        out.append((float(m.group(1).replace(",", ".")), m.group(2)))
    for w in _WORD_RE.findall(_NUM_WORD_RE.sub(" ", s)):
        out.append((None, w))
    return out


def parse_qty_price(line: str) -> Optional[Tuple[Tuple[str, float], float]]:
    """(unit_type, num), price_diamonds | None."""
    s = _normalize(line)
    if not s:
        return None
    qty_unit = qty_num = price_diamonds = None
    for num, raw_word in _pairs(s):
        word = raw_word.strip(".,-")
        if word in _QTY_MAP and qty_unit is None:
            tag = _QTY_MAP[word]
            n = num if num is not None else 1.0
            if tag == 1:
                qty_unit, qty_num = "items", n
            elif tag == 0:
                qty_unit = "slots" if word.startswith("слот") else "stacks"
                qty_num = n
            else:
                qty_unit, qty_num = "shulkers", n
            continue
        if word in _PRICE_MAP and price_diamonds is None and num is not None:
            price_diamonds = num * _PRICE_MAP[word]
    if qty_unit is None or price_diamonds is None:
        return None
    return (qty_unit, qty_num or 0.0), price_diamonds


def resolve_qty(qty_unit: str, qty_num: float, max_stack: int) -> int:
    if qty_unit == "items":
        return int(qty_num)
    if qty_unit in ("stacks", "slots"):
        return int(qty_num * max_stack)
    if qty_unit == "shulkers":
        return int(qty_num * SHULKER_SLOTS * max_stack)
    return 0