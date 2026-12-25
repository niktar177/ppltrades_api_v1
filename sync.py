"""Локальная синхронизация рынка через /v1/market/changes.

Применяет upsert/remove к локальной базе. Курсор сохраняется ПОСЛЕ
применения всей страницы. При hasMore=true страницы читаются подряд,
даже если changes пуст.
"""

import json
import os
from dataclasses import dataclass, field
from typing import Any, Dict, Iterator, Optional, Tuple, TYPE_CHECKING

from .models import MarketChange

if TYPE_CHECKING:
    from .client import PPLTradesClient

# Ключ бочки — координаты, а не товар.
BarrelKey = Tuple[str, str, int, int, int]


def barrel_key(world: str, dimension: str, x: int, y: int, z: int) -> BarrelKey:
    return (world, dimension, int(x), int(y), int(z))


@dataclass
class LocalMarket:
    """Локальная база лотов + курсор синхронизации.

    lots: ключ бочки -> dict с полями лота (seller, item, price, count, ...).
    cursor: следующий after для /v1/market/changes.
    state_path: если задан — save()/load() работают с файлом.
    """
    lots: Dict[BarrelKey, Dict[str, Any]] = field(default_factory=dict)
    cursor: int = 0
    state_path: Optional[str] = None

    def apply(self, change: MarketChange) -> None:
        """Применить одно изменение. upsert — полная замена; remove — удалить."""
        key = barrel_key(change.world, change.dimension, change.x, change.y, change.z)
        if change.op == "remove":
            self.lots.pop(key, None)
            return
        if change.op == "upsert":
            self.lots[key] = {
                "world": change.world,
                "dimension": change.dimension,
                "x": change.x, "y": change.y, "z": change.z,
                "seller": change.seller,
                "item": change.item,
                "variant": change.variant,
                "price": change.price,
                "count": change.count,
                "last_seen": change.last_seen,
            }
        # неизвестные op — игнорируем (сервер может добавить новые)

    def save(self, path: Optional[str] = None) -> None:
        p = path or self.state_path
        if not p:
            return
        p = os.path.expanduser(p)
        dump = {
            "cursor": self.cursor,
            "lots": [{"key": list(k), "value": v} for k, v in self.lots.items()],
        }
        with open(p, "w", encoding="utf-8") as f:
            json.dump(dump, f, ensure_ascii=False)

    @classmethod
    def load(cls, path: str) -> "LocalMarket":
        path = os.path.expanduser(path)
        if not os.path.exists(path):
            return cls(state_path=path)
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        lots: Dict[BarrelKey, Dict[str, Any]] = {}
        for item in data.get("lots", []):
            k = item["key"]
            lots[(str(k[0]), str(k[1]), int(k[2]), int(k[3]), int(k[4]))] = item["value"]
        return cls(lots=lots, cursor=int(data.get("cursor", 0)), state_path=path)


class MarketSync:
    """Тянет изменения с сервера и применяет к LocalMarket."""

    def __init__(
        self,
        client: "PPLTradesClient",
        state_path: Optional[str] = None,
        page_limit: int = 200,
    ):
        self.client = client
        self.page_limit = page_limit
        self.state = LocalMarket.load(state_path) if state_path else LocalMarket()
        self.state.state_path = state_path

    def sync(self) -> int:
        """Применить все доступные страницы. Вернуть число применённых изменений."""
        applied = 0
        while True:
            page = self.client.market_changes(
                after=self.state.cursor, limit=self.page_limit
            )
            for ch in page.changes:
                self.state.apply(ch)
                applied += 1

            prev = self.state.cursor
            self.state.cursor = page.next_cursor
            # Нет прогресса (hasMore=true, но курсор тот же) — выходим.
            if not page.has_more or self.state.cursor == prev:
                break
        self.state.save()
        return applied

    def sync_once(self) -> Tuple[int, bool]:
        """Применить ровно одну страницу. Вернуть (applied, has_more)."""
        page = self.client.market_changes(after=self.state.cursor, limit=self.page_limit)
        applied = 0
        for ch in page.changes:
            self.state.apply(ch)
            applied += 1
        self.state.cursor = page.next_cursor
        self.state.save()
        return applied, page.has_more

    def find(self, world: str, dimension: str, x: int, y: int, z: int) -> Optional[Dict[str, Any]]:
        """Найти лот в локальной базе по координатам."""
        return self.state.lots.get(barrel_key(world, dimension, x, y, z))

    def iter_lots(self) -> Iterator[Dict[str, Any]]:
        """Итерировать все лоты в локальной базе."""
        yield from self.state.lots.values()