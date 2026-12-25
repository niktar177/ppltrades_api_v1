# Патч ppltrades (0.2.1 → 0.3.0)

Документ описывает изменения от базовой версии `0.2.1` к текущей `0.3.0`:
исправления регрессий, поддержка окон статистики в `/v1/prices`, интеграция
`detect/`, `tools/raw_file.py` и `ObservationQueue`.

---

## Содержание

- [Сводка изменений](#сводка-изменений)
- [1. detect/analyzer.py](#1-detectanalyzerpy)
- [2. detect/__init__.py](#2-detect__init__py)
- [3. ratelimit.py](#3-ratelimitpy)
- [4. observations.py](#4-observationspy)
- [5. sync.py](#5-syncpy)
- [6. models.py](#6-modelspy)
- [7. public/prices.py](#7-publicpricespy)
- [8. public/listings.py](#8-publiclistingspy)
- [9. tools/raw_file.py](#9-toolsraw_filepy)
- [10. __init__.py](#10-__init__py)
- [11. detect/price.py (отложенный фикс)](#11-detectpricepy-отложенный-фикс)
- [Проверка после патча](#проверка-после-патча)

---

## Сводка изменений

| Файл | Что меняется |
|---|---|
| `ppltrades/detect/analyzer.py` | Импорт `.item` вместо `.items` (если файл `item.py`) |
| `ppltrades/detect/__init__.py` | Расширенные экспорты модуля `detect` |
| `ppltrades/ratelimit.py` | `acquire()` с `while True` — устранена гонка после `sleep` |
| `ppltrades/observations.py` | Валидация v3-полей + защита `ObservationQueue.flush()` от зацикливания |
| `ppltrades/sync.py` | Приведение типов в `LocalMarket.load()` + защита `MarketSync.sync()` от неподвижного курсора |
| `ppltrades/models.py` | `PriceWindow`, `PriceStats`, `PricesResponse.items: Dict[str, Any]` |
| `ppltrades/public/prices.py` | Парсер окон статистики `/v1/prices` |
| `ppltrades/public/listings.py` | Fallback `detect_seller` для `SignListing` |
| `ppltrades/tools/raw_file.py` | Уточнение docstring `_caller_dir()` |
| `ppltrades/__init__.py` | Версия `0.2.1`, экспорты `RawAnalyzer`, `detect_seller`, `raw_file`, `ObservationQueue`, `PriceWindow`, `PriceStats` |

---

## 1. `detect/analyzer.py`

Заменить строку импорта:

```python
# было:
from .items import ItemsIndex, detect_items

# стало (если файл называется item.py):
from .item import ItemsIndex, detect_items
```

Если файл переименован в `items.py` (множественное число) — импорт `.items`
оставляется без изменений.

---

## 2. `detect/__init__.py`

Заменить файл целиком:

```python
"""Детекторы полей, которые API не заполняет."""
from .analyzer import RawAnalyzer
from .data import load_categories, load_potions_enchanted
from .detect_seller import detect_seller
from .item import ItemsIndex, detect_items, split_item_names
from .price import DEFAULT_MAX_STACK, parse_qty_price, resolve_qty

__all__ = [
    "RawAnalyzer",
    "detect_seller",
    "ItemsIndex", "detect_items", "split_item_names",
    "parse_qty_price", "resolve_qty", "DEFAULT_MAX_STACK",
    "load_categories", "load_potions_enchanted",
]
```

---

## 3. `ratelimit.py`

Заменить метод `acquire` целиком:

```python
    def acquire(self, tokens: int = 1) -> None:
        """Забрать tokens токенов; если не хватает — подождать нужное время."""
        while True:
            with self.lock:
                now = time.monotonic()
                self.tokens = min(
                    self.capacity,
                    self.tokens + (now - self.last) * self.fill_rate,
                )
                self.last = now
                if self.tokens >= tokens:
                    self.tokens -= tokens
                    return
                wait = (tokens - self.tokens) / self.fill_rate
            time.sleep(wait)
```

---

## 4. `observations.py`

### 4.1. Валидация в `ObservationsAPI.submit()`

Заменить цикл проверки отчётов на версию с веткой `else`:

```python
        for r in reports:
            if r.capture_clock is not None:
                if r.capture_ms is None:
                    raise ObservationError(
                        f"v3: {r.observation_id} требует capture_ms вместе с capture_clock"
                    )
                if r.age_ms is None and r.captured_at is None:
                    raise ObservationError(
                        f"v3: {r.observation_id} требует age_ms или captured_at"
                    )
            else:
                if r.capture_ms is not None:
                    raise ObservationError(
                        f"{r.observation_id}: capture_ms задан без capture_clock"
                    )
                if r.age_ms is not None:
                    raise ObservationError(
                        f"{r.observation_id}: age_ms задан без capture_clock"
                    )
```

### 4.2. Антизацикливание в `ObservationQueue.flush()`

Заменить тело `while self._pending:`:

```python
        outcomes: List[ObservationOutcome] = []
        while self._pending:
            batch = self._pending[: self.api.MAX_REPORTS_PER_REQUEST]
            resp = self.api.submit(batch, server=self.server)
            outcomes.extend(resp.outcomes)
            by_id = {o.observation_id: o for o in resp.outcomes}
            retry_present = any(o.outcome == "retry" for o in resp.outcomes)

            before = len(self._pending)
            kept: List[ObservationReport] = []
            for r in self._pending:
                o = by_id.get(r.observation_id)
                if o is None:
                    kept.append(r)              # не в этом батче
                elif o.outcome in ("processed", "duplicate", "rejected"):
                    continue                    # снимаем с очереди
                else:
                    kept.append(r)              # retry — оставляем
            self._pending = kept

            # Нет прогресса (пустые outcomes или всё осталось в очереди) — выходим.
            if retry_present or len(self._pending) == before:
                break
        return outcomes
```

---

## 5. `sync.py`

### 5.1. `LocalMarket.load()` — приведение типов

Заменить загрузку `lots` и возврат:

```python
        lots: Dict[BarrelKey, Dict[str, Any]] = {}
        for item in data.get("lots", []):
            k = item["key"]
            lots[(str(k[0]), str(k[1]), int(k[2]), int(k[3]), int(k[4]))] = item["value"]
        return cls(lots=lots, cursor=int(data.get("cursor", 0)), state_path=path)
```

### 5.2. `MarketSync.sync()` — защита от неподвижного курсора

Заменить обновление курсора в цикле:

```python
            prev = self.state.cursor
            self.state.cursor = page.next_cursor
            if not page.has_more or self.state.cursor == prev:
                break
```

---

## 6. `models.py`

### 6.1. Импорт `Tuple`

```python
from typing import Any, Dict, List, Optional, Tuple
```

### 6.2. Новые модели после `PriceInfo`

```python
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
        prefer: Tuple[str, ...] = (
            "week", "day", "month", "week_prev", "day_prev", "month_prev"
        ),
        field: str = "avg",
    ) -> Optional[float]:
        """Выбрать одно число: первое доступное окно из prefer."""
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
```

### 6.3. `PricesResponse`

```python
@dataclass
class PricesResponse:
    generated_at: int
    unit: str
    items: Dict[str, Any]  # ключ -> float или PriceStats
```

---

## 7. `public/prices.py`

Заменить файл целиком:

```python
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

    items[key] — PriceStats (статистика по окнам) либо float.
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
```

---

## 8. `public/listings.py`

### 8.1. Импорт

```python
from ..detect.detect_seller import detect_seller
```

### 8.2. `_to_sign_listing()`

Перед `return SignListing(...)` добавить:

```python
    seller = raw.get("seller")
    if not seller:
        seller = detect_seller(signs[0])
```

В самом вызове `SignListing(...)` заменить:

```python
        seller=raw.get("seller"),
```

на:

```python
        seller=seller,
```

---

## 9. `tools/raw_file.py`

Уточнить docstring `_caller_dir()` (поведение не меняется):

```python
def _caller_dir() -> Path:
    """Каталог вызывающего скрипта (через f_back.f_back).

    ВАЖНО: рассчитано на ПРЯМОЙ вызов raw_file() из скрипта.
    Если raw_file() обёрнут в вашу функцию — вернётся каталог обёртки,
    поэтому в таком случае передавайте cd явно.
    """
    try:
        frame = inspect.currentframe()
        caller = frame.f_back.f_back
        filename = caller.f_code.co_filename
        if filename and not filename.startswith("<"):
            return Path(filename).resolve().parent
    except Exception:
        pass
    return Path.cwd()
```

---

## 10. `__init__.py`

Добавить импорты:

```python
from .detect.analyzer import RawAnalyzer
from .detect.detect_seller import detect_seller
from .observations import ObservationQueue
from .tools.raw_file import raw_file
```

В импорте из `.models` добавить `PriceWindow, PriceStats`:

```python
from .models import (
    PriceInfo, PriceWindow, PriceStats, PricesResponse,
    Listing, SignListing, ListingsResponse,
    MarketChange, MarketChangesPage, Event, EventsResponse,
    ObservationReport, ObservationOutcome, ObservationResponse,
    WalletDiamonds, WalletResponse, Withdrawal,
)
```

Версия:

```python
__version__ = "0.2.1"
```

В `__all__` добавить:

```python
    "PriceWindow", "PriceStats",
    "ObservationQueue",
    "RawAnalyzer", "detect_seller", "raw_file",
```

---

## 11. `detect/price.py` (отложенный фикс)

Когда будете готовы исправить десятичную запятую (`1,5` → `1.5`),
замените `_normalize`:

```python
def _normalize(line: str) -> str:
    s = (line or "").lower()
    s = re.sub(r"(?<=\d),(?=\d)", ".", s)
    s = re.sub(r"[,\-=/\\+\(\)\|;:]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()
```

И добавьте тест в `TestPriceParsing`:

```python
    def test_decimal_comma(self):
        self.assertEqual(
            parse_qty_price("1,5 стака 9 алм"), (("stacks", 1.5), 9.0)
        )
        self.assertEqual(
            parse_qty_price("0,5 стака 3 алм"), (("stacks", 0.5), 3.0)
        )
```

---

## Проверка после патча

Из корня проекта (рядом с папкой `ppltrades/`):

```powershell
python -m compileall -q ppltrades
python -m unittest test_ppltrades -v
python smoke_public.py
```

Ожидаемый результат:

- `compileall` завершается без вывода;
- `unittest` — `Ran 65 tests ... OK`;
- `smoke_public.py` проходит все публичные секции, печатает типы элементов
  `/v1/prices` (`PriceStats`), успешно разбирает реальные `signListings`
  через `RawAnalyzer` и подтверждает, что приватные методы без ключа дают
  `AuthenticationError` локально.
### Работа не окончена,это временное решение,есть баги
