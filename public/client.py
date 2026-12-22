"""Основной клиент: единая точка входа.

Публичные методы работают без ключа.
Свойства shop/observations/wallet доступны только при наличии api_key.
"""

from typing import Iterator, List, Optional, Tuple

from .config import ClientConfig
from .http import HttpClient
from .models import Listing, ListingsResponse, SignListing
from .public import history as _history
from .public import listings as _listings
from .public import market as _market
from .public import overview as _overview
from .public import prices as _prices
from .shop import ShopAPI
from .observations import ObservationsAPI
from .wallet import WalletAPI


class PPLTradesClient:
    """Клиент PPLTrades.

    Аргументы:
        api_key — секрет для приватных маршрутов. Если не задан,
                  приватные свойства поднимут AuthenticationError.
        config  — ClientConfig; по умолчанию разумные значения.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        config: Optional[ClientConfig] = None,
    ):
        self.config = config or ClientConfig()
        self.http = HttpClient(self.config)
        self._api_key = api_key
        self._shop: Optional[ShopAPI] = None
        self._obs: Optional[ObservationsAPI] = None
        self._wallet: Optional[WalletAPI] = None

    def __repr__(self) -> str:
        auth = "with-key" if self._api_key else "public-only"
        return f"<PPLTradesClient {auth} base={self.config.base_url}>"

    # ---------- Публичные: цены и лоты ----------
    def prices(self):
        """Прайс-лист: PricesResponse(generated_at, unit, items)."""
        return _prices.get_prices(self.http)

    def listings(self, key: str, limit: int = 200, cursor: Optional[str] = None) -> ListingsResponse:
        """Одна страница лотов товара (обычные + sign_listings)."""
        return _listings.get_listings(self.http, key, limit, cursor)

    def iter_listings(self, key: str, limit: int = 200) -> Iterator[Listing]:
        """Ленивый генератор всех обычных лотов товара (автопагинация)."""
        return _listings.iter_listings(self.http, key, limit)

    def sign_listings(
        self, key: str, limit: int = 200, cursor: Optional[str] = None,
    ) -> Tuple[List[SignListing], Optional[str]]:
        """Одна страница signListings товара: (signs, next_cursor)."""
        return _listings.get_sign_listings(self.http, key, limit, cursor)

    def iter_sign_listings(self, key: str, limit: int = 200) -> Iterator[SignListing]:
        """Все signListings одного товара (генератор)."""
        return _listings.iter_sign_listings(self.http, key, limit)

    def iter_all_sign_listings(
        self, keys: Optional[List[str]] = None, limit: int = 200,
    ) -> Iterator[SignListing]:
        """ВСЕ таблички по всем товарам (генератор).

        Без keys — сначала берёт ключи из /v1/prices.
        Может быть медленно: 1+ запрос на товар.
        """
        return _listings.iter_all_sign_listings(self.http, keys, limit)

    def listing_history(
        self, key, dimension, x, y, z, seller, world=None, range_="month",
    ):
        """История цены по месту и продавцу."""
        return _listings.get_listing_history(
            self.http, key, dimension, x, y, z, seller, world, range_
        )

    # ---------- Публичные: история, аналитика, рынок ----------
    def history(self, key: str, range_: str = "week", resolution: Optional[str] = None):
        """История цен товара."""
        return _history.get_history(self.http, key, range_, resolution)

    def analysis(self, key: str):
        """Аналитика товара."""
        return _history.get_analysis(self.http, key)

    def market_changes(self, after: int = 0, limit: int = 200):
        """Одна страница /v1/market/changes."""
        return _market.get_market_changes(self.http, after, limit)

    def overview(self):
        return _overview.get_overview(self.http)

    def stats(self):
        return _overview.get_stats(self.http)

    def players(self):
        return _overview.get_players(self.http)

    def player(self, nick: str):
        return _overview.get_player(self.http, nick)

    # ---------- Приватные (ленивая инициализация) ----------
    @property
    def shop(self) -> ShopAPI:
        if self._shop is None:
            self._shop = ShopAPI(self.http, self._api_key)
        return self._shop

    @property
    def observations(self) -> ObservationsAPI:
        if self._obs is None:
            self._obs = ObservationsAPI(self.http, self._api_key)
        return self._obs

    @property
    def wallet(self) -> WalletAPI:
        if self._wallet is None:
            self._wallet = WalletAPI(self.http, self._api_key)
        return self._wallet