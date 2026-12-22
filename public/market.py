"""Публичный /v1/market/changes — синхронизация состояния рынка."""

from ..http import HttpClient
from ..models import MarketChange, MarketChangesPage


def _to_change(raw: dict) -> MarketChange:
    return MarketChange(
        op=raw.get("op", ""),
        world=raw.get("world", ""),
        dimension=raw.get("dimension", ""),
        x=int(raw.get("x", 0)),
        y=int(raw.get("y", 0)),
        z=int(raw.get("z", 0)),
        seller=raw.get("seller"),
        item=raw.get("item"),
        variant=raw.get("variant"),
        price=raw.get("price"),
        count=raw.get("count"),
        last_seen=raw.get("lastSeen"),
    )


def get_market_changes(
    http: HttpClient,
    after: int = 0,
    limit: int = 200,
) -> MarketChangesPage:
    """Одна страница изменений.

    after — ИСКЛЮЧИТЕЛЬНАЯ нижняя граница (строго больше).
    Курсор (next_cursor) — не время; просто сохраняйте его между опросами.
    """
    data = http.request(
        "GET", "/v1/market/changes",
        params={"after": after, "limit": limit},
    )
    return MarketChangesPage(
        changes=[_to_change(c) for c in (data.get("changes") or [])],
        next_cursor=data.get("nextCursor", after),
        has_more=bool(data.get("hasMore", False)),
    )