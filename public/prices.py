"""Публичный маршрут /v1/prices."""

from ..http import HttpClient
from ..models import PricesResponse


def get_prices(http: HttpClient) -> PricesResponse:
    """Вернуть прайс-лист: generatedAt, unit, items (ключ товара -> цена)."""
    data = http.request("GET", "/v1/prices")
    return PricesResponse(
        generated_at=data.get("generatedAt", 0),
        unit=data.get("unit", ""),
        items=dict(data.get("items") or {}),
    )