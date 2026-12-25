"""Типизированные модели ответов API.

В каждой модели есть поле raw с исходным dict — на случай,
если сервер добавит новые поля и нужен доступ к ним.
"""

import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from .units import DEFAULT_STACK, DIAMONDS_PER_BLOCK


@dataclass
class PriceInfo:
    """Одна пара (ключ товара, цена). Может пригодиться для сортировок."""
    key: str
    price: float

@dataclass
class PriceWindow:
    min: Optional[float] = None
    avg: Optional[float] = None
    median: Optional[float] = None
    n: Optional[int] = None
    sources: Optional[int] = None
    raw: Dict[str, Any] = field(default_factory=dict)


@dataclass
class PriceStats:
    """Статистика цены товара по окнам (day/week/...)."""
    windows: Dict[str, PriceWindow] = field(default_factory=dict)
    raw: Dict[str, Any] = field(default_factory=dict)

    def window(self, name: str) -> Optional[PriceWindow]:
        return self.windows.get(name)

    def as_float(
            self,
            prefer: Tuple[str, ...] = ("week", "day", "month", "week_prev", "day_prev", "month_prev"),
            field: str = "avg",
    ) -> Optional[float]:
        """Выбрать одно число: первое доступное окно из prefer, поле field → median → min."""
        def pick(w: PriceWindow):
            v = getattr(w, field, None)
            if v is not None:
                return v
            if w.median is not None:
                return w.median
            return w.min

        for name in prefer:
            w = self.windows.get(name)
            if w is not None:
                v = pick(w)
                if v is not None:
                    return float(v)
        for w in self.windows.values():
            v = pick(w)
            if v is not None:
                return float(v)
        return None

@dataclass
class PricesResponse:
    generated_at: int
    unit: str
    items: Dict[str, Any]


@dataclass
class Listing:
    world: str
    dimension: str
    x: int
    y: int
    z: int
    seller: Optional[str]
    item: str
    variant: str
    price: float
    count: int
    last_seen: Optional[int]
    raw: Dict[str, Any] = field(default_factory=dict)

    # --- Удобные конверсии цены ---
    def price_per_n(self, n: int = DEFAULT_STACK) -> float:
        """Цена за N штук (по умолчанию стак)."""
        return self.price * n

    def price_in_blocks(self) -> float:
        """Цена за 1 шт в алмазных блоках."""
        return self.price / DIAMONDS_PER_BLOCK


@dataclass
class SignListing:
    """Предложение, известное только по табличке (остаток неизвестен).

    lines — 4 строки первой таблички (для удобства).
    signs — все таблички бочки, каждая — список из 4 строк.
    seller/price/item/variant — если сервер их распарсил (могут быть None).
    """
    world: str
    dimension: str
    x: int
    y: int
    z: int
    lines: List[str]                # 4 строки первой таблички
    signs: List[List[str]]          # все таблички бочки
    item: Optional[str] = None
    variant: Optional[str] = None
    seller: Optional[str] = None
    price: Optional[float] = None
    raw: Dict[str, Any] = field(default_factory=dict)

    def price_per_n(self, n: int = DEFAULT_STACK) -> Optional[float]:
        """Цена за N штук, если цена известна."""
        return None if self.price is None else self.price * n

    def price_in_blocks(self) -> Optional[float]:
        """Цена за 1 шт в блоках, если цена известна."""
        return None if self.price is None else self.price / DIAMONDS_PER_BLOCK


@dataclass
class ListingsResponse:
    listings: List[Listing]
    next_cursor: Optional[str]
    sign_listings: List[SignListing] = field(default_factory=list)
    raw: Dict[str, Any] = field(default_factory=dict)


@dataclass
class MarketChange:
    """Одно изменение в /v1/market/changes.

    Для op='remove' осмысленны только world/dimension/x/y/z.
    Для op='upsert' — все поля; seller может быть None.
    """
    op: str
    world: str
    dimension: str
    x: int
    y: int
    z: int
    seller: Optional[str] = None
    item: Optional[str] = None
    variant: Optional[str] = None
    price: Optional[float] = None
    count: Optional[int] = None
    last_seen: Optional[int] = None

    def price_per_n(self, n: int = DEFAULT_STACK) -> Optional[float]:
        return None if self.price is None else self.price * n

    def price_in_blocks(self) -> Optional[float]:
        return None if self.price is None else self.price / DIAMONDS_PER_BLOCK


@dataclass
class MarketChangesPage:
    changes: List[MarketChange]
    next_cursor: int
    has_more: bool


@dataclass
class Event:
    id: int
    ts: int
    kind: str           # sale / sold_out / undercut
    key: str            # товар
    world: str
    dimension: str
    x: int
    y: int
    z: int
    quantity: Optional[int] = None
    revenue: Optional[float] = None
    estimated: Optional[bool] = None
    delivered: Optional[bool] = None
    remaining: Optional[int] = None  # для sale, может отсутствовать
    raw: Dict[str, Any] = field(default_factory=dict)


@dataclass
class EventsResponse:
    events: List[Event]
    tracked: Optional[int] = None
    unread: Optional[int] = None


@dataclass
class ObservationReport:
    """Один отчёт о проверке бочки.

    Обычный режим: age задаёт возраст проверки (сек). Если задан
    captured_at (Unix-время проверки) — age пересчитается при отправке
    (полезно для retry: возраст обновится сам).

    Протокол v3: заполните capture_clock, capture_ms и (опционально)
    age_ms; captured_at тоже работает — age_ms пересчитается.
    observation_id должен быть создан new_observation_id_v3.

    empty=True — только если бочку реально открывали (поля товара
    игнорируются, signs можно передавать).
    """
    observation_id: str
    dimension: str
    x: int
    y: int
    z: int
    age: int = 0
    captured_at: Optional[float] = None      # Unix-время проверки
    world: Optional[str] = None
    item: Optional[str] = None
    variant: Optional[str] = None
    count: Optional[int] = None
    max_stack: Optional[int] = None
    distinct_items: Optional[int] = None
    signs: Optional[List[List[str]]] = None
    empty: bool = False
    # v3-поля:
    capture_clock: Optional[str] = None
    capture_ms: Optional[int] = None
    age_ms: Optional[int] = None

    def to_dict(self) -> Dict[str, Any]:
        """Сериализовать в тело запроса /v1/api/observations."""
        d: Dict[str, Any] = {
            "observationId": self.observation_id,
            "dimension": self.dimension,
            "x": self.x, "y": self.y, "z": self.z,
        }
        if self.capture_clock is not None:
            d["captureClock"] = self.capture_clock
            d["captureMs"] = self.capture_ms
            if self.captured_at is not None:
                d["ageMs"] = max(0, int((time.time() - self.captured_at) * 1000))
            else:
                d["ageMs"] = self.age_ms
        else:
            if self.captured_at is not None:
                d["age"] = max(0, int(time.time() - self.captured_at))
            else:
                d["age"] = self.age
        if self.world is not None:
            d["world"] = self.world
        if self.empty:
            d["empty"] = True
        else:
            if self.item is not None:
                d["item"] = self.item
            if self.variant is not None:
                d["variant"] = self.variant
            if self.count is not None:
                d["count"] = self.count
            if self.max_stack is not None:
                d["maxStack"] = self.max_stack
            if self.distinct_items is not None:
                d["distinctItems"] = self.distinct_items
        if self.signs is not None:
            d["signs"] = self.signs
        return d


@dataclass
class ObservationOutcome:
    observation_id: str
    outcome: str          # processed / duplicate / rejected / retry
    reason: Optional[str] = None
    raw: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ObservationResponse:
    accepted: int
    duplicates: int
    unparsed: int
    ignored: int
    ack_version: int
    outcomes: List[ObservationOutcome]


@dataclass
class WalletDiamonds:
    available: int              # в unitsPerDiamond
    reserved: int               # в unitsPerDiamond
    withdrawable_diamonds: int  # уже в целых алмазах


@dataclass
class Withdrawal:
    id: str
    request_id: str
    diamonds: int
    status: str  # reserved / ready


@dataclass
class WalletResponse:
    uuid: str
    units_per_diamond: int
    diamonds: WalletDiamonds
    withdrawals: List[Withdrawal]
    withdrawal: Optional[Withdrawal]
    history: List[Dict[str, Any]]
    history_cursor: Optional[str]