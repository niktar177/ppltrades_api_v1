"""Детекция зелий/книг + разбиение line0 на имена-кандидаты."""
import re
from typing import Any, Dict, List, Optional

from .data import load_potions_enchanted

_SPLIT_RE = re.compile(r"\s*(?:,|;|\||\+|/| и )\s*", re.IGNORECASE)
_MC_PREFIX = "minecraft:"


class ItemsIndex:
    """Индекс зелий и зачарованных книг для распознавания по тексту."""

    def __init__(self):
        data = load_potions_enchanted()
        self.potions: List[Dict[str, Any]] = list(data.get("potions") or [])
        self.enchanted: List[Dict[str, Any]] = list(data.get("enchanted") or [])
        self.potions.sort(key=lambda x: len(str(x.get("display_ru") or "")), reverse=True)
        self.enchanted.sort(key=lambda x: len(str(x.get("display_ru") or "")), reverse=True)

    def _match(self, items: List[Dict[str, Any]], text: str) -> Optional[Dict[str, Any]]:
        tl = text.lower()
        for it in items:
            for field in ("display_ru", "display_en"):
                name = str(it.get(field) or "").lower()
                if name and name in tl:
                    return it
        return None

    def find_potion(self, text: str) -> Optional[Dict[str, Any]]:
        return self._match(self.potions, text)

    def find_enchanted(self, text: str) -> Optional[Dict[str, Any]]:
        return self._match(self.enchanted, text)


def split_item_names(line: str) -> List[str]:
    if not line:
        return []
    parts = _SPLIT_RE.split(line)
    return [p.strip() for p in parts if p.strip() and len(p.strip()) >= 2]


def detect_items(rec: Dict[str, Any], index: ItemsIndex) -> Dict[str, Any]:
    """Вернуть: items, item_candidates, is_potion/is_book, potion_info/book_info."""
    lines = rec.get("signs", [[]])[0] if rec.get("signs") else []
    items: List[str] = []
    if rec.get("key"):
        items.append(rec["key"])

    text = " ".join(str(l) for l in lines)
    potion = index.find_potion(text)
    book = None if potion else index.find_enchanted(text)

    if potion:
        pid = str(potion.get("item_id") or "").replace(_MC_PREFIX, "")
        if pid and pid not in items:
            items.append(pid)
    if book:
        bid = str(book.get("item_id") or "").replace(_MC_PREFIX, "")
        if bid and bid not in items:
            items.append(bid)

    return {
        "items": items,
        "item_candidates": split_item_names(lines[0] if lines else ""),
        "is_potion": potion is not None,
        "is_book": book is not None,
        "potion_info": potion,
        "book_info": book,
    }