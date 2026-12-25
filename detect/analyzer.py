"""RawAnalyzer — единая точка входа для анализа сырых табличек."""
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .data import load_categories
from .detect_seller import detect_seller
from .item import ItemsIndex, detect_items
from .price import parse_qty_price, resolve_qty, DEFAULT_MAX_STACK


class RawAnalyzer:
    """Пример:
        a = RawAnalyzer("signs_cache.json")
        a.item(7, 1, -85)         # -> ["amethyst_block"]
        a.categories("calcite")    # -> ["blocks"]
        a.full(7, 1, -85)          # -> dict
        a.all()                    # -> list[dict]
    """

    def __init__(self, raw_path: str = "signs_cache.json"):
        self.raw_path = Path(raw_path)
        self._records: Optional[List[Dict[str, Any]]] = None
        self._by_coord: Optional[Dict[Tuple[int, int, int], Dict[str, Any]]] = None
        self._categories: Optional[Dict[str, List[str]]] = None
        self._items: Optional[ItemsIndex] = None

    def _load(self) -> None:
        if self._records is not None:
            return
        data = json.loads(self.raw_path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            records: List[Dict[str, Any]] = []
            for key, recs in data.items():
                if not isinstance(recs, list):
                    continue
                for r in recs:
                    r.setdefault("key", key)
                    records.append(r)
        else:
            records = list(data)
        self._records = records
        self._by_coord = {(r["x"], r["y"], r["z"]): r for r in records}

    def _get(self, x, y, z) -> Optional[Dict[str, Any]]:
        self._load()
        return self._by_coord.get((int(x), int(y), int(z)))

    def _items_index(self) -> ItemsIndex:
        if self._items is None:
            self._items = ItemsIndex()
        return self._items

    def _categories_index(self) -> Dict[str, List[str]]:
        if self._categories is None:
            self._categories = load_categories()
        return self._categories

    # ---------------- public API ----------------

    def item(self, x: int, y: int, z: int) -> List[str]:
        rec = self._get(x, y, z)
        if rec is None:
            return []
        return detect_items(rec, self._items_index())["items"]

    def categories(self, name: str) -> List[str]:
        """Категории по ключу (например, "calcite" -> ["blocks"])."""
        idx = self._categories_index()
        if name in idx:
            return list(idx[name])
        norm = str(name).strip().lower().replace(" ", "_")
        return list(idx.get(norm, []))

    def price(self, x: int, y: int, z: int) -> Optional[float]:
        rec = self._get(x, y, z)
        return rec.get("price") if rec else None

    def seller(self, x: int, y: int, z: int) -> Optional[str]:
        rec = self._get(x, y, z)
        if rec is None:
            return None
        lines = rec.get("signs", [[]])[0] if rec.get("signs") else []
        return rec.get("seller") or detect_seller(lines)

    def full(self, x: int, y: int, z: int) -> Dict[str, Any]:
        rec = self._get(x, y, z)
        if rec is None:
            return {"error": "not found", "coord": (int(x), int(y), int(z))}
        lines = rec.get("signs", [[]])[0] if rec.get("signs") else []
        raw = rec.get("raw") or {}
        max_stack = int(raw.get("maxStack") or DEFAULT_MAX_STACK)

        detect = detect_items(rec, self._items_index())
        items = detect["items"]

        cats: List[str] = []
        seen = set()
        for it in items:
            for c in self.categories(it):
                if c not in seen:
                    cats.append(c)
                    seen.add(c)

        # qty/price — пропускаем для potions/books
        qty_unit = qty_num = price_diamonds = price_line = None
        if not (detect["is_potion"] or detect["is_book"]):
            for idx in (1, 2):
                if idx < len(lines):
                    p = parse_qty_price(lines[idx])
                    if p is not None:
                        (qty_unit, qty_num), price_diamonds = p
                        price_line = idx
                        break

        qty = resolve_qty(qty_unit, qty_num, max_stack) if qty_unit else None
        server_price = rec.get("price")
        computed = (price_diamonds / qty) if (qty and price_diamonds) else None
        rel_diff = (
            abs(computed - server_price) / abs(server_price)
            if (computed is not None and server_price) else None
        )

        return {
            "x": int(x), "y": int(y), "z": int(z),
            "key": rec.get("key"),
            "items": items,
            "item_candidates": detect["item_candidates"],
            "categories": cats,
            "seller": rec.get("seller") or detect_seller(lines),
            "lines": lines,
            "server_price": server_price,
            "price_parsed": {
                "qty": qty,
                "qty_unit": qty_unit,
                "qty_num": qty_num,
                "price_diamonds": price_diamonds,
                "price_line": price_line,
                "computed": computed,
                "rel_diff": rel_diff,
            },
            "is_potion": detect["is_potion"],
            "is_book": detect["is_book"],
            "potion_info": detect["potion_info"],
            "book_info": detect["book_info"],
            "meta": {
                "max_stack": max_stack,
                "pack_size": raw.get("packSize"),
                "pack_price": raw.get("packPrice"),
                "last_seen": raw.get("lastSeen"),
                "stock_unknown": raw.get("stockUnknown"),
                "sign_index": raw.get("signIndex"),
                "reporters": raw.get("reporters"),
                "count": raw.get("count"),
            },
        }

    def all(self) -> List[Dict[str, Any]]:
        self._load()
        return [self.full(r["x"], r["y"], r["z"]) for r in self._records]

    def __len__(self) -> int:
        self._load()
        return len(self._records)