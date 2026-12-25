"""Публичный маршрут /v1/prices."""

from typing import Any, Dict

from ..http import HttpClient
from ..models import PricesResponse, PriceStats, PriceWindow


def _f(v) -> Any:
    if v is None:
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _parse_window(raw: dict) -> PriceWindow:
    return PriceWindow(
        min=_f(raw.get("min")),
        avg=_f(raw.get("avg")),
        median=_f(raw.get("median")),
        n=raw.get("n"),
        sources=raw.get("sources"),
        raw=raw,
    )


def _parse_item_value(value: Any) -> Any:
    if isinstance(value, dict):
        windows = {
            name: _parse_window(w)
            for name, w in value.items()
            if isinstance(w, dict)
        }
        return PriceStats(windows=windows, raw=value)
    if isinstance(value, (int, float)):
        return float(value)
    return value


def get_prices(http: HttpClient) -> PricesResponse:
    """Вернуть прайс-лист: generatedAt, unit, items.

    items[key] — PriceStats (новый формат со статистикой по окнам)
    либо float (старый/упрощённый формат).
    """
    data = http.request("GET", "/v1/prices")
    items: Dict[str, Any] = {
        k: _parse_item_value(v)
        for k, v in (data.get("items") or {}).items()
    }
    return PricesResponse(
        generated_at=data.get("generatedAt", 0),
        unit=data.get("unit", ""),
        items=items,
    )