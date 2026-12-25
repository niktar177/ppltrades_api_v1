# ppltrades

Python-библиотека для работы с API [PPLTrades](https://ppltrades.pages.dev).

Только стандартная библиотека (`urllib`, `json`, `uuid`) — **без внешних зависимостей**. Достаточно положить пакет `ppltrades/` в проект.

- Все эндпоинты API: публичные и приватные.
- Типизированные модели вместо сырых словарей.
- Автопагинация (`iter_listings`, `iter_events`, `MarketSync.sync`).
- Идемпотентность кошелька и наблюдений из коробки.
- Ретраи с экспоненциальной задержкой, уважение `Retry-After`.
- Клиентский token-bucket.
- Конверсия цен (за N штук, в алмазные блоки, обратные функции).
- Доступ ко всем табличкам (`signListings`) с текстом и координатами.
- Локальная синхронизация рынка через `/v1/market/changes`.
- Анализ сырых табличек: `RawAnalyzer`, `detect_seller`, парсер количества/цены.
- Скачивание и разбор всех табличек: `raw_file`.
- Офлайн-очередь наблюдений: `ObservationQueue`.
- Поддержка протокола наблюдений v3.
- Прайс-лист с поддержкой окон статистики (`PriceStats` / `PriceWindow`).

---

## Содержание

- [Установка](#установка)
- [Быстрый старт](#быстрый-старт)
- [Конфигурация](#конфигурация)
- [Публичные методы](#публичные-методы)
  - [Цены и лоты](#цены-и-лоты)
  - [Таблички](#таблички)
  - [История и аналитика](#история-и-аналитика)
  - [Рынок и сводки](#рынок-и-сводки)
- [Конверсия цен](#конверсия-цен)
- [Анализ табличек](#анализ-табличек)
- [Скачивание всех табличек](#скачивание-всех-табличек)
- [Синхронизация рынка](#синхронизация-рынка)
- [Приватный API](#приватный-api)
  - [Магазин](#магазин)
  - [Наблюдения](#наблюдения)
  - [Кошелёк](#кошелёк)
- [Идемпотентность](#идемпотентность)
- [Ошибки](#ошибки)
- [Лимиты и ретраи](#лимиты-и-ретраи)
- [Модели данных](#модели-данных)
- [Тесты](#тесты)
- [Полный пример](#полный-пример)
- [Структура пакета](#структура-пакета)
- [Покрытие API](#покрытие-api)
- [Важные предупреждения](#важные-предупреждения)

---

## Установка

Скопируйте папку `ppltrades/` в корень проекта.

```python
from ppltrades import PPLTradesClient
```

Требуется Python 3.8+.

---

## Быстрый старт

```python
from ppltrades import PPLTradesClient, price_per_n, format_per_n

# Публичные данные — без ключа
c = PPLTradesClient()

prices = c.prices()
stats = prices.items["redstone"]
price = stats.as_float() if hasattr(stats, "as_float") else stats
print(price, price_per_n(price), format_per_n(price))

for lot in c.iter_listings("redstone"):    # автопагинация
    print(lot.seller, lot.price, lot.count)

# Приватные данные — нужен api_key
c = PPLTradesClient(api_key="ваш_секрет")
for ev in c.shop.iter_events(unread=True):
    print(ev.kind, ev.key, ev.quantity)
```

---

## Конфигурация

```python
from ppltrades import PPLTradesClient, ClientConfig

config = ClientConfig(
    base_url="https://ppltrades.pages.dev",  # адрес сервера без '/'
    timeout=30.0,                             # таймаут запроса, сек
    max_retries=5,                            # повторов при 429/5xx/сети
    backoff_base=1.0,                         # база экспоненциальной задержки
    backoff_max=60.0,                         # потолок задержки
    rate_limit_per_minute=120,                # клиентский token-bucket
)
c = PPLTradesClient(api_key="секрет", config=config)
```

| Параметр | По умолчанию | Описание |
|---|---|---|
| `base_url` | `https://ppltrades.pages.dev` | Только HTTPS, без редиректов |
| `timeout` | `30.0` | Таймаут HTTP-запроса (сек) |
| `user_agent` | `ppltrades-python/0.2` | User-Agent |
| `max_retries` | `5` | Максимум повторов |
| `backoff_base` | `1.0` | База экспоненциальной задержки (сек) |
| `backoff_max` | `60.0` | Потолок задержки (сек) |
| `rate_limit_per_minute` | `120` | Токенов в минуту (клиентский лимитер) |

---

## Публичные методы

Публичные маршруты — без авторизации. Параметр `key` в них означает **товар** (`stone`, `redstone`, `предмет@вариант` без префикса `minecraft:`). Берите ключи из `prices().items`.

### Цены и лоты

#### `client.prices() -> PricesResponse`

Прайс-лист.

Сервер отдаёт статистику по окнам (`day`, `week`, `day_prev`, `week_prev`, ...). Каждый элемент `items` — это `PriceStats` (или `float`, если формат упрощённый).

```python
p = c.prices()
p.generated_at     # Unix-время формирования
p.unit             # например, "diamond_per_item"
p.items            # {"stone": PriceStats(...), "redstone": PriceStats(...), ...}

stats = p.items["redstone"]       # PriceStats
stats.windows                     # {"day": PriceWindow(...), "week": PriceWindow(...), ...}
stats.window("week").avg          # 0.0276786
stats.window("day").median        # 0.015625
stats.as_float()                  # первое доступное значение (week → day → ...)
stats.as_float(field="median")    # предпочитать median
```

`PriceStats.as_float(prefer=..., field="avg")` выбирает одно число: идёт по окнам из `prefer`, внутри окна берёт `field`, затем `median`, затем `min`.

#### `client.listings(key, limit=200, cursor=None) -> ListingsResponse`

Одна страница лотов товара. `limit` — 1..250.

```python
page = c.listings("stone", limit=50)
page.listings         # list[Listing] — обычные лоты (остаток известен)
page.sign_listings    # list[SignListing] — по табличкам (остаток неизвестен)
page.next_cursor      # str | None — курсор для следующей страницы
```

#### `client.iter_listings(key, limit=200) -> Iterator[Listing]`

Ленивый генератор всех обычных лотов товара. Автоматически листает страницы до `next_cursor == None`.

```python
for lot in c.iter_listings("redstone"):
    print(lot.x, lot.y, lot.z, lot.seller, lot.price, lot.count)
```

> ⚠️ Между страницами данные могут меняться — «фотография» рынка не гарантируется. Отсутствие лота ≠ продажа.

#### `client.listing_history(key, dimension, x, y, z, seller, world=None, range_="month")`

История цены в конкретной бочке у конкретного продавца.

```python
h = c.listing_history(
    key="redstone", dimension="minecraft:overworld",
    x=10, y=64, z=-5, seller="MrGrand434", range_="month",
)
```

### Таблички

`signListings` — предложения, известные только по табличкам. **Остаток неизвестен.** Точная структура полей в документации API не детализирована, поэтому парсер гибкий: понимает `signs`/`lines`, плоский вид `['a','b','c','d']` и вложенный `[['a','b','c','d'], ...]`. Каждая табличка нормализуется до ровно 4 строк. Если сервер не заполнил `seller`, он извлекается через `detect_seller`.

#### `client.sign_listings(key, limit=200, cursor=None) -> (list[SignListing], next_cursor)`

Одна страница signListings товара. Пагинация общая с обычными лотами (тот же `/v1/listings`).

```python
signs, next_cursor = c.sign_listings("redstone", limit=50)
for s in signs:
    print(s.x, s.y, s.z, s.lines, s.seller, s.price)
```

#### `client.iter_sign_listings(key, limit=200) -> Iterator[SignListing]`

Все signListings одного товара (автопагинация).

```python
for sign in c.iter_sign_listings("redstone"):
    print(f"[{sign.x},{sign.y},{sign.z}] {sign.dimension}")
    for i, line in enumerate(sign.lines):
        print(f"  строка {i+1}: {line!r}")
    for extra in sign.signs[1:]:               # доп. таблички бочки (если есть)
        print("  --- следующая табличка ---")
        for line in extra:
            print("  ", repr(line))
```

#### `client.iter_all_sign_listings(keys=None, limit=200) -> Iterator[SignListing]`

**Все таблички по всем товарам.** Глобального эндпоинта `GET /v1/signs` в API **нет** — только per-item. Поэтому:

- Если `keys=None`, сначала запрашивается `/v1/prices`, чтобы взять все ключи.
- По каждому ключу листается `/v1/listings` (1+ запрос на товар).

> ⚠️ Может быть медленно и расходовать квоту. Возвращает ленивый генератор — можно остановиться в любой момент. Если знаете нужные товары — передавайте `keys=[...]`.

```python
for sign in c.iter_all_sign_listings():
    ...

# только интересующие товары
for sign in c.iter_all_sign_listings(keys=["redstone", "stone"]):
    ...
```

### История и аналитика

#### `client.history(key, range_="week", resolution=None)`

История цен. `range_`: `day` | `week` | `month`. `resolution="updates"` — вернуть отдельные обновления вместо агрегата.

```python
c.history("stone", range_="day")
c.history("stone", range_="month", resolution="updates")
```

#### `client.analysis(key)`

Готовая аналитика товара от сервера.

```python
c.analysis("redstone")
```

### Рынок и сводки

#### `client.market_changes(after=0, limit=200) -> MarketChangesPage`

Одна страница `/v1/market/changes`.

> ⚠️ `after` — **исключительная** нижняя граница (строго больше). Курсор (`next_cursor`) — **не время**. При `has_more=True` страницы читаются подряд, **даже если `changes` пуст**.

```python
page = c.market_changes(after=0, limit=200)
page.changes          # list[MarketChange]
page.next_cursor      # int — следующее значение after
page.has_more         # bool
```

Для полноценной синхронизации используйте [`MarketSync`](#синхронизация-рынка).

#### `client.overview()`, `client.stats()`

Сводка и статистика рынка.

#### `client.players()`, `client.player(nick)`

Публичный каталог и профиль (если включены сервером; иначе `404`).

---

## Конверсия цен

Все цены в API — **в алмазах за один предмет**. Один алмазный блок = 9 алмазов. Стак по умолчанию — 64.

```python
from ppltrades import (
    price_per_n, price_per_stack, diamonds_for_items,
    per_item_from_n, items_per_diamond,
    price_to_diamond_blocks, blocks_to_diamonds,
    price_per_n_in_blocks, per_item_from_blocks,
    format_price, format_price_blocks, format_per_n,
    DIAMONDS_PER_BLOCK, DEFAULT_STACK,
)

price = 0.0078125                          # алмазов за 1 редстоун

price_per_n(price)                         # 0.5 — за стак (64)
price_per_n(price, n=32)                   # 0.25 — за 32 шт
price_per_stack(price)                     # 0.5
diamonds_for_items(price, 100)             # 0.78125 — за 100 шт
per_item_from_n(0.5)                       # 0.0078125 — обратно
items_per_diamond(price)                   # 128.0 — сколько штук на 1 алмаз

price_to_diamond_blocks(price)             # 0.000868... — за 1 шт в блоках
blocks_to_diamonds(1.0)                    # 9.0 — обратно
price_per_n_in_blocks(price)               # 0.0555... — за стак в блоках
per_item_from_blocks(0.000868)             # 0.0078125 — обратно

format_price(price)                        # '0.0078 алм.'
format_price_blocks(price)                 # '0.0009 бл.'
format_per_n(price)                        # 'за стак: 0.5000 алм.'
```

### На моделях

Методы-шорткаты есть прямо на `Listing`, `SignListing`, `MarketChange`:

```python
for lot in c.iter_listings("redstone"):
    print(lot.price, lot.price_per_n(), lot.price_in_blocks())
    break
```

| Метод | Что возвращает |
|---|---|
| `lot.price_per_n(n=64)` | Цена за `n` штук |
| `lot.price_in_blocks()` | Цена за 1 шт в алмазных блоках |
| `sign.price_per_n(n=64)` | То же для `SignListing` (`None`, если цена неизвестна) |
| `sign.price_in_blocks()` | То же |

---

## Анализ табличек

Модуль `ppltrades.detect` извлекает поля, которые API не заполняет: товар по тексту таблички, продавца, количество и цену.

```python
from ppltrades import RawAnalyzer, detect_seller

a = RawAnalyzer("signs_cache.json")

a.item(7, 1, -85)          # ['redstone']
a.categories("redstone")   # ['blocks'] / [] если нет
a.price(7, 1, -85)         # цена от сервера или None
a.seller(7, 1, -85)        # 'Steve' / 'МОРОКА' / None

full = a.full(7, 1, -85)   # подробный dict
all_records = a.all()      # список по всем записям кэша
```

`RawAnalyzer.full()` возвращает:

- `items`, `item_candidates`, `categories`;
- `seller`, `lines`;
- `server_price`;
- `price_parsed`: `qty`, `qty_unit`, `qty_num`, `price_diamonds`, `price_line`, `computed`, `rel_diff`;
- `is_potion` / `is_book`, `potion_info` / `book_info`;
- `meta`: `max_stack`, `pack_size`, `pack_price`, `last_seen`, `stock_unknown`, `sign_index`, `reporters`, `count`.

Формат кэша `signs_cache.json` — словарь `{key: [records...]}` или список записей; запись содержит `x`, `y`, `z`, `signs`, `price`, `key`, `raw`.

Парсер количества/цены (`parse_qty_price`, `resolve_qty`) понимает:

- количество: `шт`, `стак`, `слот`, `шб`/`шалкер`;
- цену: `алм` (алмазы), `аб`/`блок` (алмазные блоки);
- `maxStack` из `raw` (по умолчанию 64), `SHULKER_SLOTS = 27`;
- десятичные числа с точкой (и с запятой, если применён фикс нормализации: `1,5` → `1.5`).

`detect_seller(lines)`:

- если в любой строке встречается «морока» (кириллица, без учёта регистра) — возвращает `МОРОКА` (кириллицей, не переводит в латиницу);
- иначе идёт по строкам с конца и берёт последнее слово из `[A-Za-z0-9_]+` в последней непустой строке, где оно есть;
- если ничего не найдено — `None`.

---

## Скачивание всех табличек

`raw_file()` скачивает `signListings` по всем ключам из `/v1/prices`, кэширует в `signs_cache.json`, разбирает каждую запись через `RawAnalyzer` и пишет `raw_{currency}.json`.

```python
from ppltrades import raw_file

result = raw_file(
    cd="data_raw",       # каталог для файлов; пусто — каталог вызывающего скрипта
    quantity=64,         # для пересчёта цены (db/dm)
    currency="db",       # "db" — алмазные блоки, "dm" — алмазы
    verbose=True,
    force_refresh=False,
)
print(result)
```

Возвращает dict: `completed`, `total`, `with_items`, `with_categories`, `potions`, `books`, `price_matched`, `errors`, `output_path`, `cache_path`, `errors_path`.

Файлы:

- `signs_cache.json` — кэш сырых табличек (можно докачивать);
- `raw_db.json` / `raw_dm.json` — разобранные записи + `price_converted`;
- `raw_errors.json` — записи без распознанных товаров.

> ⚠️ `raw_file()` может быть долгим: 1+ запрос на товар. Запускайте осознанно. `_caller_dir()` рассчитан на прямой вызов из скрипта; если оборачиваете в функцию — передавайте `cd` явно.

---

## Синхронизация рынка

`MarketSync` применяет поток `/v1/market/changes` к локальной базе. Это правильный способ держать актуальную картину без перекачивания всех лотов.

```python
from ppltrades import PPLTradesClient, MarketSync

c = PPLTradesClient()
sync = MarketSync(c, state_path="~/market.json")

# Применить все доступные страницы
applied = sync.sync()
print("применено изменений:", applied)
print("курсор:", sync.state.cursor)

# Найти лот по координатам
lot = sync.find(world="", dimension="minecraft:overworld", x=10, y=64, z=-5)
print(lot)

# Итерировать все лоты локальной базы
for lot in sync.iter_lots():
    print(lot["seller"], lot["item"], lot["price"])
```

### Как это работает

1. Читается состояние из `state_path` (если файла нет — старт с `cursor=0`).
2. Пока `has_more=True` — запрашиваются страницы `after=<cursor>`.
3. Каждое изменение применяется: `upsert` — полная замена, `remove` — удаление.
4. Курсор сохраняется **после применения всей страницы**.
5. При следующем запуске опрос идёт с сохранённого курсора.
6. Если `has_more=True`, но курсор не изменился (пустая страница без прогресса) — цикл прерывается (защита от зацикливания).
7. `LocalMarket.load` приводит координаты и курсор к `int`, даже если в JSON они оказались строками.

### Ключ бочки

`(world, dimension, x, y, z)` — **не товар**. Одна и та же бочка может сегодня продавать редстоун, а завтра камень. `upsert` полностью заменяет лот.

### `sync.sync_once() -> (applied, has_more)`

Применить ровно одну страницу.

### Важные детали

- `upsert` — **полная замена**, даже если сменился продавец или товар.
- `remove` — удалить из базы, если есть. Не ошибка, если нет.
- `remove` **не обязательно продажа**: бочка могла опустеть, сменить товар или давно не проверяться.
- Применение идемпотентно: повторная обработка страницы безопасна.
- `signListings` (только по табличкам) в поток изменений **не входят**.

---

## Приватный API

Все приватные маршруты — на `/v1/api/...` с `Authorization: Bearer <секрет>`. Свойства `shop`, `observations`, `wallet` лениво инициализируются при первом обращении.

### Магазин

Требует `api_key` с правом `shop:read` (или соответствующего права на конкретный метод).

#### `client.shop.get_shop() -> dict`

Свои бочки, totals, history (до 5000 продаж за 30 дней), unread.

> ⚠️ Поле `barrel` в `history` — это **индекс** в `barrels` **этого ответа**. Не используйте между запросами — сохраняйте координаты.

#### `client.shop.get_events(after=0, limit=50, unread=False) -> EventsResponse`

Одна страница событий. `after` — исключительная нижняя граница `id`.

- `unread=True` — сначала старые непрочитанные (удобно для пагинации).
- `unread=False` — сначала новые (включая прочитанные).

#### `client.shop.iter_events(unread=True, limit=200) -> Iterator[Event]`

Итератор с автопагинацией. Для корректной пагинации используйте `unread=True` (id растёт).

```python
for ev in c.shop.iter_events(unread=True):
    print(ev.id, ev.kind, ev.key, ev.quantity, ev.revenue)
```

#### `client.shop.ack(up_to: int) -> int`

Подтвердить **ВСЕ** события аккаунта с `id <= up_to`. Возвращает число подтверждённых.

> ⚠️ Подтверждает общую очередь аккаунта, включая события, которые вы не видели. Если вы бот и не хотите мешать уведомлениям мода — **не вызывайте `ack`**, храните обработанные `id` самостоятельно.

```python
# Только если вы заменяете мод и управляете общей очередью
c.shop.ack(123)
```

#### `client.shop.remove_barrel(world, dimension, x, y, z) -> bool`

Снять бочку с отслеживания. Блок в мире не меняется. Требует права `barrels:remove`.

```python
c.shop.remove_barrel("", "minecraft:overworld", 10, 64, -5)
```

### Наблюдения

Требует `api_key` с правом `observations:write`. Каждый игрок создаёт **свой** ключ; общий секрет в мод встраивать нельзя.

#### `client.observations.get_window() -> dict`

Окно для протокола v3: `{"ackVersion": 1, "window": "..."}`. Живёт 7 дней. Используйте для `new_observation_id_v3(window)`.

#### `client.observations.submit(reports, server=None, mod_version=...) -> ObservationResponse`

Отправить 1–50 отчётов `ObservationReport`.

```python
from ppltrades import ObservationReport

r = ObservationReport(
    observation_id="8cba7a700a1743ec92e3f7de8b247334",
    dimension="minecraft:overworld", x=10, y=64, z=-5,
    item="redstone", count=1280, max_stack=64, distinct_items=1,
    signs=[["Редстоун", "2 ст - 1 алм", "", "MrGrand434"]],
)
resp = c.observations.submit([r], server="mc.pepeland.net")
print(resp.accepted, resp.duplicates, resp.unparsed, resp.ignored)
for o in resp.outcomes:
    print(o.observation_id, o.outcome, o.reason)
```

Поля отчёта:

| Поле | Описание |
|---|---|
| `observation_id` | UUID без дефисов (или v3-формат) |
| `age` | Возраст проверки в секундах (по умолч. 0) |
| `captured_at` | Unix-время проверки; если задано — `age` пересчитается при отправке |
| `dimension`, `x`, `y`, `z` | Координаты бочки |
| `world` | Хеш сида мира, ≤16 hex (опционально) |
| `item`, `variant` | Товар |
| `count`, `max_stack`, `distinct_items` | Количество, стак, число разных товаров |
| `signs` | Список табличек `[[4 строки], ...]` — сервер сам парсит продавца/цену |
| `empty` | `True` — бочка пуста/осталась только оплата. **Только если реально открывали** |
| `capture_clock`, `capture_ms`, `age_ms` | Поля протокола v3 |

Валидация перед отправкой:

- `capture_clock` требует `capture_ms` и (`age_ms` или `captured_at`);
- `capture_ms` без `capture_clock` — ошибка;
- `age_ms` без `capture_clock` — ошибка;
- число отчётов — от 1 до 50.

**Outcomes:**

- `processed` — обработано. Убрать из очереди. **Не гарантирует публикацию цены.**
- `duplicate` — уже было. Убрать.
- `rejected` — отклонено. Смотреть `reason`. **Не повторять.**
- `retry` — повторить позже **с тем же ID** и обновлённым `age`.

#### `ObservationQueue` — офлайн-очередь

Автоматически обрабатывает outcomes и оставляет только `retry` (или элементы, отсутствующие в `outcomes`).

```python
from ppltrades import ObservationReport, ObservationQueue

queue = ObservationQueue(c.observations, server="mc.pepeland.net")
queue.add(ObservationReport(...))
queue.add(ObservationReport(...))
outcomes = queue.flush()
```

Поведение `flush()`:

- `processed` / `duplicate` / `rejected` — удаляются из очереди;
- `retry` или отсутствие ID в `outcomes` — остаются для следующего вызова;
- отправка идёт пачками до 50;
- если после батча очередь не уменьшилась (например, сервер вернул пустые `outcomes`) — `flush()` выходит, чтобы не зациклиться.

Если задан `captured_at`, возраст (`age` / `ageMs`) пересчитается автоматически при каждой отправке — удобно для retry.

#### Протокол v3 (устойчивая офлайн-очередь)

```python
from ppltrades import (
    new_observation_id_v3, new_capture_clock, ObservationReport,
)

window = c.observations.get_window()["window"]
clock = new_capture_clock()                # сохранить на время запуска клиента

r = ObservationReport(
    observation_id=new_observation_id_v3(window),
    dimension="minecraft:overworld", x=10, y=64, z=-5,
    item="redstone", count=1280, max_stack=64, distinct_items=1,
    capture_clock=clock,
    capture_ms=12345,                       # монотонное время проверки, мс
    age_ms=300,                             # возраст на момент отправки, мс
    signs=[["Редстоун", "2 ст - 1 алм", "", "MrGrand434"]],
)
```

### Кошелёк

Требует `wallet:read` / `wallet:deposit` / `wallet:withdraw`.

#### `client.wallet.get_wallet() -> WalletResponse`

```python
w = c.wallet.get_wallet()
w.uuid
w.units_per_diamond
w.diamonds.available              # в unitsPerDiamond
w.diamonds.reserved               # в unitsPerDiamond
w.diamonds.withdrawable_diamonds  # уже в целых алмазах
w.withdrawal                      # активная заявка или None
w.withdrawals                     # история заявок
```

Чтобы получить алмазы из `available` / `reserved`:

```python
available_diamonds = w.diamonds.available / w.units_per_diamond
```

#### `client.wallet.notice_deposit(diamonds, request_id=None)`

Сообщить офису о внесении алмазов. **НЕ пополняет баланс.** Не чаще раза в 5 минут.

#### `client.wallet.request_withdrawal(diamonds, request_id=None)`

Создать заявку на выдачу. Пока активна — вторая невозможна (`409`). Это **не перевод на ник** — заявка на выдачу **вам** в офисе. Отзыв ключа заявку **не отменяет**.

```python
c.wallet.request_withdrawal(2)
```

> `diamonds` — **целое положительное** число (не дробное).

---

## Идемпотентность

### `RequestIdStore`

Хранит `requestId` до подтверждения операции. При обрыве связи повторный вызов с теми же параметрами использует **тот же** ID — дубля финансовой операции не возникнет.

```python
from ppltrades import PPLTradesClient, RequestIdStore

c = PPLTradesClient(api_key="секрет")
c.wallet.id_store = RequestIdStore("~/.ppltrades_ops.json")

# Обрыв → повторите вызов → ID тот же → дубля нет
c.wallet.request_withdrawal(2)
```

### Генераторы ID

```python
from ppltrades import (
    new_request_id, new_observation_id_simple,
    new_observation_id_v3, new_capture_clock,
)

new_request_id()                         # 32 hex — для POST кошелька
new_observation_id_simple()              # 32 hex — простой observationId
new_observation_id_v3(window)            # v3-формат из window
new_capture_clock()                      # 32 hex — на запуск клиента
```

### Правило

> ID сохраняется **ДО отправки** и **не меняется при повторе**. Сервер помнит `requestId` кошелька и `observationId` (7 дней) — повтор с тем же ID безопасен.

---

## Ошибки

Все ошибки наследуются от `PPLTradesError` — можно ловить одним `except`.

```python
from ppltrades import (
    PPLTradesError,
    HttpError, BadRequestError, AuthenticationError,
    ForbiddenError, NotFoundError, ConflictError,
    UnsupportedMediaTypeError, RateLimitError, ServerError,
    NetworkError, RetryExhaustedError,
    ObservationError, WalletError,
)

try:
    c.wallet.request_withdrawal(2)
except RateLimitError as e:
    print(f"Слишком часто. Повторить через {e.retry_after} с")
except ConflictError:
    print("Активная заявка уже есть")
except ForbiddenError:
    print("Ключу не хватает права wallet:withdraw")
except AuthenticationError:
    print("Ключ неверный или истёк")
except PPLTradesError as e:
    print("Что-то пошло не так:", e)
```

| Исключение | Когда |
|---|---|
| `BadRequestError` | 400 / 422 — неверные параметры |
| `AuthenticationError` | 401 — нет/невалидный ключ |
| `ForbiddenError` | 403 — права не покрывают действие |
| `NotFoundError` | 404 — путь/функция недоступны |
| `ConflictError` | 409 — конфликт состояния (например, активная заявка) |
| `UnsupportedMediaTypeError` | 415 — нужен JSON |
| `RateLimitError` | 429 — превышен лимит (`retry_after` — из `Retry-After`) |
| `ServerError` | 5xx |
| `NetworkError` | Таймаут / обрыв соединения |
| `RetryExhaustedError` | Исчерпаны `max_retries` |
| `ObservationError` | Ошибка формирования/отправки наблюдений |
| `WalletError` | Ошибка операции кошелька (например, нецелое `diamonds`) |

У `HttpError` есть `.status` и `.body` (разобранный JSON или строка).

---

## Лимиты и ретраи

### Серверные лимиты

| Лимит | Значение |
|---|---|
| Приватный API с IP | 120/мин |
| Магазин на аккаунт | 60/мин |
| Кошелёк на аккаунт | 30/мин |
| Кошелёк на тип записи | 10/мин |
| Наблюдения на игрока | 300/час |
| Наблюдения на IP | 600/час |

Несколько ключей одного игрока **не увеличивают** квоту аккаунта. Лимиты могут учитываться совместно с сайтом и модом.

### Клиентское поведение

- **Ретраи** при `429` (уважает `Retry-After`), `5xx`, `NetworkError` — с экспоненциальной задержкой и джиттером.
- `400/401/403/404/409/415` **не ретраятся**.
- **Клиентский token-bucket** (по умолчанию 120/мин) — вежливость, чтобы реже получать `429`. Это **не заменяет** серверные лимиты и не гарантирует их отсутствие.
- `5xx` на кошельке **не считается отменой** операции. Повторяйте с **тем же** `requestId`.

---

## Модели данных

Все модели — `@dataclass`. У большинства есть поле `raw` с исходным `dict` (на случай полей, которых нет в модели).

### `PricesResponse`

```text
generated_at: int
unit: str
items: Dict[str, Any]   # ключ -> PriceStats или float
```

### `PriceStats`

```text
windows: Dict[str, PriceWindow]
raw: dict

window(name) -> Optional[PriceWindow]
as_float(prefer=("week", "day", "month", "week_prev", "day_prev", "month_prev"),
         field="avg") -> Optional[float]
```

`as_float` выбирает первое доступное значение: в окне берёт `field`, затем `median`, затем `min`.

### `PriceWindow`

```text
min: Optional[float]
avg: Optional[float]
median: Optional[float]
n: Optional[int]
sources: Optional[int]
raw: dict
```

### `Listing`

```text
world, dimension: str
x, y, z: int
seller: Optional[str]
item, variant: str
price: float          # алмазов за 1 шт
count: int            # остаток в штуках
last_seen: Optional[int]
raw: dict
```

Методы: `price_per_n(n=64)`, `price_in_blocks()`.

### `SignListing`

```text
world, dimension: str
x, y, z: int
lines: List[str]           # 4 строки первой таблички
signs: List[List[str]]     # все таблички бочки
item, variant, seller: Optional[str]
price: Optional[float]
raw: dict
```

Методы: `price_per_n(n=64)`, `price_in_blocks()` (возвращают `None`, если `price is None`).

### `ListingsResponse`

```text
listings: List[Listing]
sign_listings: List[SignListing]
next_cursor: Optional[str]
raw: dict
```

### `MarketChange`

```text
op: str                # "upsert" | "remove"
world, dimension: str
x, y, z: int
seller: Optional[str]
item, variant: Optional[str]
price: Optional[float]
count: Optional[int]
last_seen: Optional[int]
```

Методы: `price_per_n(n=64)`, `price_in_blocks()`.

### `MarketChangesPage`

```text
changes: List[MarketChange]
next_cursor: int
has_more: bool
```

### `Event`

```text
id: int
ts: int
kind: str              # "sale" | "sold_out" | "undercut"
key: str               # товар
world, dimension: str
x, y, z: int
quantity: Optional[int]
revenue: Optional[float]
estimated: Optional[bool]
delivered: Optional[bool]
remaining: Optional[int]  # для sale; может отсутствовать
raw: dict
```

> ⚠️ Отсутствие поля **не означает ноль** — это «неизвестно / не применимо».

### `EventsResponse`

```text
events: List[Event]
tracked: Optional[int]
unread: Optional[int]
```

### `ObservationReport`

См. [Наблюдения](#наблюдения). Метод `to_dict()` сериализует в тело запроса.

### `ObservationResponse`

```text
accepted, duplicates, unparsed, ignored: int
ack_version: int
outcomes: List[ObservationOutcome]
```

### `ObservationOutcome`

```text
observation_id: str
outcome: str           # "processed" | "duplicate" | "rejected" | "retry"
reason: Optional[str]
raw: dict
```

### `WalletResponse`

```text
uuid: str
units_per_diamond: int
diamonds: WalletDiamonds
withdrawals: List[Withdrawal]
withdrawal: Optional[Withdrawal]
history: List[dict]
history_cursor: Optional[str]
```

### `WalletDiamonds`

```text
available: int              # в unitsPerDiamond
reserved: int               # в unitsPerDiamond
withdrawable_diamonds: int  # уже в целых алмазах
```

### `Withdrawal`

```text
id: str
request_id: str
diamonds: int
status: str    # "reserved" | "ready"
```

---

## Тесты

В корне проекта (рядом с папкой `ppltrades/`):

```powershell
python -m unittest test_ppltrades -v
```

Покрыты:

- транспорт и ретраи (`HttpClient`, `RateLimiter`, `Retry-After`, запрет редиректов);
- модели (`ObservationReport.to_dict`, v2/v3, `empty`, `captured_at`);
- `ObservationQueue` (пустые `outcomes`, батчи, `retry`/`rejected`/`duplicate`);
- `MarketSync` / `LocalMarket` (курсор, неподвижный курсор, пустые страницы, загрузка типов);
- `PriceStats` / разбор `/v1/prices`;
- `RawAnalyzer`, `detect_items`, `detect_seller`, `parse_qty_price`, `resolve_qty`;
- `units`, `urls`, идемпотентность (`RequestIdStore` и генераторы ID);
- связка `PPLTradesClient` (prices, listings, signListings, market_changes);
- приватные методы без ключа (`AuthenticationError` без сети).

Тесты не ходят в сеть (везде моки).

Для проверки на реальном публичном API:

```powershell
python smoke_public.py
```

Скрипт проходит по публичным маршрутам, печатает краткую сводку, проверяет `RawAnalyzer` на реальных `signListings` и удостоверяется, что приватные методы без ключа дают `AuthenticationError` локально.

---

## Полный пример

Синхронизация рынка + поиск табличек + конверсия цены + проверка своих бочек:

```python
import time
from ppltrades import (
    PPLTradesClient, MarketSync, ObservationReport,
    RequestIdStore, price_per_n, format_per_n,
)

# --- Публичные данные ---
c = PPLTradesClient()

# Синхронизация рынка с сохранением состояния
sync = MarketSync(c, state_path="~/market.json")
print("применено:", sync.sync())

# Топ-5 самых дешёвых лотов редстоуна за стак
lots = list(c.iter_listings("redstone"))
lots.sort(key=lambda l: l.price)
for lot in lots[:5]:
    print(f"{lot.seller}: {format_per_n(lot.price)} @ ({lot.x},{lot.y},{lot.z})")

# Все таблички по интересующим товарам
for sign in c.iter_all_sign_listings(keys=["redstone", "stone"]):
    print(f"[{sign.dimension} {sign.x},{sign.y},{sign.z}]")
    for i, line in enumerate(sign.lines):
        print(f"  {i+1}: {line!r}")
    if sign.price is not None:
        print(f"  ~ {format_per_n(sign.price)}")

# --- Приватные данные ---
c = PPLTradesClient(api_key="ваш_секрет")
c.wallet.id_store = RequestIdStore("~/.ppltrades_ops.json")

# Свои события
for ev in c.shop.iter_events(unread=True):
    print(ev.kind, ev.key, ev.quantity, ev.revenue)

# Баланс в алмазах
w = c.wallet.get_wallet()
print("доступно:", w.diamonds.available / w.units_per_diamond, "алм.")
print("можно вывести:", w.diamonds.withdrawable_diamonds, "алм.")

# Наблюдение с автопересчётом возраста
r = ObservationReport(
    observation_id="2dacbc515dd742f19a6c85ffd62da0dc",
    captured_at=time.time(),
    dimension="minecraft:overworld", x=11, y=64, z=-5,
    item="redstone", count=1280, max_stack=64, distinct_items=1,
    signs=[["Редстоун", "2 ст - 1 алм", "", "MrGrand434"]],
)
print(c.observations.submit([r]).accepted)
```

---

## Структура пакета

```text
ppltrades/
├── __init__.py              # публичные экспорты
├── client.py                # PPLTradesClient — единая точка входа
├── config.py                # ClientConfig
├── exceptions.py            # иерархия исключений
├── urls.py                  # кодирование параметров
├── retry.py                 # экспоненциальная задержка
├── ratelimit.py             # token bucket
├── http.py                  # HTTP + разбор статусов + ретраи
├── units.py                 # конверсия цен
├── models.py                # типизированные модели
├── idempotency.py           # RequestIdStore и генераторы ID
├── sync.py                  # LocalMarket, MarketSync
├── shop.py                  # ShopAPI
├── observations.py          # ObservationsAPI, ObservationQueue
├── wallet.py                # WalletAPI
├── detect/
│   ├── __init__.py
│   ├── analyzer.py          # RawAnalyzer
│   ├── data.py              # загрузка categories/potions
│   ├── detect_seller.py     # ник продавца
│   ├── item.py              # ItemsIndex, detect_items, split_item_names
│   └── price.py             # parse_qty_price, resolve_qty
├── tools/
│   ├── __init__.py
│   └── raw_file.py          # скачивание и разбор всех табличек
└── public/
    ├── __init__.py
    ├── prices.py            # /v1/prices (+ PriceStats)
    ├── listings.py          # /v1/listings, signListings, /v1/listing-history
    ├── history.py           # /v1/history, /v1/analysis
    ├── market.py            # /v1/market/changes
    └── overview.py          # /v1/overview, /v1/stats, /v1/players
```

---

## Покрытие API

| Метод библиотеки | HTTP-маршрут | Право |
|---|---|---|
| `client.prices()` | `GET /v1/prices` | — |
| `client.listings()` | `GET /v1/listings` | — |
| `client.iter_listings()` | `GET /v1/listings` (пагинация) | — |
| `client.sign_listings()` | `GET /v1/listings` (signListings) | — |
| `client.iter_sign_listings()` | `GET /v1/listings` (пагинация signListings) | — |
| `client.iter_all_sign_listings()` | `GET /v1/prices` + `GET /v1/listings` по всем ключам | — |
| `client.listing_history(...)` | `GET /v1/listing-history` | — |
| `client.history(...)` | `GET /v1/history` | — |
| `client.analysis(...)` | `GET /v1/analysis` | — |
| `client.market_changes(...)` | `GET /v1/market/changes` | — |
| `client.overview()` | `GET /v1/overview` | — |
| `client.stats()` | `GET /v1/stats` | — |
| `client.players()` | `GET /v1/players` | — |
| `client.player(nick)` | `GET /v1/players/{ник}` | — |
| `client.shop.get_shop()` | `GET /v1/api/shop` | `shop:read` |
| `client.shop.get_events()` | `GET /v1/api/shop/events` | `events:read` |
| `client.shop.iter_events()` | `GET /v1/api/shop/events` (пагинация) | `events:read` |
| `client.shop.ack()` | `POST /v1/api/shop/events/ack` | `events:ack` |
| `client.shop.remove_barrel()` | `POST /v1/api/shop/barrels/remove` | `barrels:remove` |
| `client.observations.get_window()` | `GET /v1/api/observation-window` | `observations:write` |
| `client.observations.submit()` | `POST /v1/api/observations` | `observations:write` |
| `client.wallet.get_wallet()` | `GET /v1/api/wallet` | `wallet:read` |
| `client.wallet.notice_deposit()` | `POST /v1/api/wallet/deposit-notices` | `wallet:deposit` |
| `client.wallet.request_withdrawal()` | `POST /v1/api/wallet/withdrawals` | `wallet:withdraw` |

---

## Важные предупреждения

- **Публичные vs приватные.** В публичных маршрутах `key` — это **товар**. Секрет для приватных — только в заголовке `Authorization: Bearer`. Не путайте.
- **`/v1/prices` отдаёт окна статистики.** Элемент `items[key]` — это `PriceStats`, а не всегда `float`. Используйте `as_float()` или конкретное окно (`stats.window("week").avg`).
- **`signListings`** — остаток **неизвестен**. Не путайте с обычными лотами, где `count` известен.
- **«Лот пропал» ≠ «продано».** Мог опустеть, сменить товар или давно не проверяться.
- **`barrel` в `/v1/api/shop`** — индекс в текущем ответе, не постоянный ID. Между запросами не используйте.
- **`events.ack(up_to)`** подтверждает **все** события аккаунта `<= up_to`, а не только увиденные. Боту лучше хранить `id` самому.
- **Отсутствие поля в событии ≠ ноль** — это «неизвестно».
- **`empty` в наблюдении** — только если бочку реально открывали.
- **`requestId` / `observationId`** — сохраняйте **до** отправки, при повторе используйте тот же.
- **`5xx` на кошельке** — не отмена операции. Повторяйте с тем же `requestId`.
- **`Retry-After`** — уважайте его при `429`.
- **`diamonds`** в кошельке — целое положительное число, не дробное.
- **`withdrawals`** — не перевод на ник; отзыв ключа заявку не отменяет.
- **`raw_file()`** может выполняться долго (1+ запрос на товар) и расходовать квоту.