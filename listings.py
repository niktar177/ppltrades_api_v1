"""Публичные маршруты /v1/listings и /v1/listing-history.

/listings возвращает в одном ответе и обычные лоты (с известным остатком),
и signListings (предложения только по табличкам, остаток неизвестен).
Оба парсятся в типизированные модели: Listing и SignListing.
"""

from typing import Iterator, List, Optional, Tuple

from ..http import HttpClient
from ..models import Listing, ListingsResponse, SignListing
from ..detect.detect_seller import detect_seller


def _to_listing(raw: dict) -> Listing:
    return Listing(
        world=raw.get("world", ""),
        dimension=raw.get("dimension", ""),
        x=int(raw.get("x", 0)),
        y=int(raw.get("y", 0)),
        z=int(raw.get("z", 0)),
        seller=raw.get("seller"),
        item=raw.get("item", ""),
        variant=raw.get("variant", ""),
        price=float(raw.get("price", 0.0)),
        count=int(raw.get("count", 0)),
        last_seen=raw.get("lastSeen"),
        raw=raw,
    )


def _to_sign_listing(raw: dict) -> SignListing:
    """Гибкий парсер signListings.

    Точная структура в документе не детализирована. Поддерживаются:
      signs как [['a','b','c','d'], ...] — несколько табличек;
      signs как ['a','b','c','d']       — одна табличка;
      lines как ['a','b','c','d']       — синоним.
    Каждая табличка дополняется до 4 строк.
    """
    signs_raw = raw.get("signs")
    if signs_raw is None:
        signs_raw = raw.get("lines")

    if not signs_raw:
        signs: List[List[str]] = [["", "", "", ""]]
    elif isinstance(signs_raw, list) and signs_raw and isinstance(
            signs_raw[0], (list, tuple)
    ):
        signs = [[str(x) for x in s] for s in signs_raw]
    elif isinstance(signs_raw, list):
        signs = [[str(x) for x in signs_raw]]
    else:
        signs = [["", "", "", ""]]

    # Каждую табличку нормализуем до ровно 4 строк.
    signs = [(s + [""] * 4)[:4] for s in signs]

    seller = raw.get("seller")
    if not seller:
        seller = detect_seller(signs[0])

    return SignListing(
        world=raw.get("world", ""),
        dimension=raw.get("dimension", ""),
        x=int(raw.get("x", 0)),
        y=int(raw.get("y", 0)),
        z=int(raw.get("z", 0)),
        lines=signs[0],
        signs=signs,
        item=raw.get("item"),
        variant=raw.get("variant"),
        seller=seller,
        price=raw.get("price"),
        raw=raw,
    )


def get_listings(
        http: HttpClient,
        key: str,
        limit: int = 200,
        cursor: Optional[str] = None,
) -> ListingsResponse:
    """Одна страница лотов товара. limit — 1..250.

    signListings парсятся в типизированные SignListing (поле sign_listings).
    """
    params = {"key": key, "limit": limit}
    if cursor:
        params["cursor"] = cursor
    data = http.request("GET", "/v1/listings", params=params)
    return ListingsResponse(
        listings=[_to_listing(x) for x in (data.get("listings") or [])],
        next_cursor=data.get("nextCursor"),
        sign_listings=[_to_sign_listing(x) for x in (data.get("signListings") or [])],
        raw=data,
    )


def iter_listings(
        http: HttpClient,
        key: str,
        limit: int = 200,
) -> Iterator[Listing]:
    """Ленивый генератор обычных лотов товара (автопагинация).

    Внимание: между страницами данные могут меняться — не гарантируется
    «фотография» рынка.
    """
    cursor = None
    while True:
        page = get_listings(http, key, limit, cursor)
        for lot in page.listings:
            yield lot
        if not page.next_cursor:
            break
        cursor = page.next_cursor


def get_sign_listings(
        http: HttpClient,
        key: str,
        limit: int = 200,
        cursor: Optional[str] = None,
) -> Tuple[List[SignListing], Optional[str]]:
    """Одна страница signListings товара: (signs, next_cursor).

    signListings идут в том же ответе /v1/listings, что и обычные лоты,
    поэтому пагинация общая — cursor/nextCursor те же.
    """
    page = get_listings(http, key, limit, cursor)
    return page.sign_listings, page.next_cursor


def iter_sign_listings(
        http: HttpClient,
        key: str,
        limit: int = 200,
) -> Iterator[SignListing]:
    """Все signListings одного товара (автопагинация)."""
    cursor = None
    while True:
        signs, next_cursor = get_sign_listings(http, key, limit, cursor)
        for s in signs:
            yield s
        if not next_cursor:
            break
        cursor = next_cursor


def iter_all_sign_listings(
        http: HttpClient,
        keys: Optional[List[str]] = None,
        limit: int = 200,
) -> Iterator[SignListing]:
    """ВСЕ таблички по всем товарам.

    Глобального эндпоинта в API нет — только per-item signListings.
    Поэтому:
      * если keys=None, сначала запрашивается /v1/prices, чтобы взять все ключи;
      * затем по каждому ключу листается /v1/listings (1+ запрос на товар).
    Это может быть медленно и расходовать квоту — используйте осознанно.
    Возвращает генератор (ленивый).
    """
    if keys is None:
        prices = http.request("GET", "/v1/prices")
        keys = list((prices.get("items") or {}).keys())
    for key in keys:
        for sign in iter_sign_listings(http, key, limit):
            yield sign


def get_listing_history(
        http: HttpClient,
        key: str,
        dimension: str,
        x: int,
        y: int,
        z: int,
        seller: str,
        world: Optional[str] = None,
        range_: str = "month",
) -> dict:
    """История цены в конкретной бочке у конкретного продавца."""
    params = {
        "key": key, "dimension": dimension,
        "x": x, "y": y, "z": z,
        "seller": seller, "range": range_,
    }
    if world:
        params["world"] = world
    return http.request("GET", "/v1/listing-history", params=params)