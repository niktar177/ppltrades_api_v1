"""PPLTrades Python-библиотека.

Пример:
    from ppltrades import PPLTradesClient, price_per_n, price_to_diamond_blocks

    c = PPLTradesClient()                              # только публичные методы
    price = c.prices().items["redstone"]
    print(price_per_n(price))                          # цена за стак
    print(price_to_diamond_blocks(price))              # в алмазных блоках

    c = PPLTradesClient(api_key="секрет")              # + приватные
    for sign in c.iter_all_sign_listings():            # все таблички
        print(sign.x, sign.y, sign.z, sign.lines)
"""

from .client import PPLTradesClient
from .config import ClientConfig, DEFAULT_BASE_URL
from .exceptions import (
    PPLTradesError, HttpError, BadRequestError, AuthenticationError,
    ForbiddenError, NotFoundError, ConflictError, UnsupportedMediaTypeError,
    RateLimitError, ServerError, NetworkError, RetryExhaustedError,
    ObservationError, WalletError,
)
from .models import (
    PriceInfo, PricesResponse, Listing, SignListing, ListingsResponse,
    MarketChange, MarketChangesPage, Event, EventsResponse,
    ObservationReport, ObservationOutcome, ObservationResponse,
    WalletDiamonds, WalletResponse, Withdrawal,
)
from .idempotency import (
    new_request_id, new_observation_id_simple,
    new_observation_id_v3, new_capture_clock, RequestIdStore,
)
from .sync import LocalMarket, MarketSync
from .units import (
    DIAMONDS_PER_BLOCK, DEFAULT_STACK,
    price_per_n, price_per_stack, diamonds_for_items, per_item_from_n,
    items_per_diamond, price_to_diamond_blocks, blocks_to_diamonds,
    price_per_n_in_blocks, per_item_from_blocks,
    format_price, format_price_blocks, format_per_n,
)

__version__ = "0.2.0"

__all__ = [
    "PPLTradesClient", "ClientConfig", "DEFAULT_BASE_URL",
    "PPLTradesError", "HttpError", "BadRequestError", "AuthenticationError",
    "ForbiddenError", "NotFoundError", "ConflictError", "UnsupportedMediaTypeError",
    "RateLimitError", "ServerError", "NetworkError", "RetryExhaustedError",
    "ObservationError", "WalletError",
    "PriceInfo", "PricesResponse", "Listing", "SignListing", "ListingsResponse",
    "MarketChange", "MarketChangesPage", "Event", "EventsResponse",
    "ObservationReport", "ObservationOutcome", "ObservationResponse",
    "WalletDiamonds", "WalletResponse", "Withdrawal",
    "new_request_id", "new_observation_id_simple",
    "new_observation_id_v3", "new_capture_clock", "RequestIdStore",
    "LocalMarket", "MarketSync",
    "DIAMONDS_PER_BLOCK", "DEFAULT_STACK",
    "price_per_n", "price_per_stack", "diamonds_for_items", "per_item_from_n",
    "items_per_diamond", "price_to_diamond_blocks", "blocks_to_diamonds",
    "price_per_n_in_blocks", "per_item_from_blocks",
    "format_price", "format_price_blocks", "format_per_n",
]