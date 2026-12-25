"""Тесты библиотеки ppltrades.

Запуск из корня проекта (рядом с папкой ppltrades):
    python -m unittest test_ppltrades -v
или:
    python test_ppltrades.py
"""
import importlib
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from ppltrades import (
    PPLTradesClient,
    ClientConfig,
    RawAnalyzer,
    detect_seller,
    price_per_n,
    price_per_stack,
    price_to_diamond_blocks,
    blocks_to_diamonds,
    per_item_from_n,
    items_per_diamond,
    price_per_n_in_blocks,
    per_item_from_blocks,
    format_price,
    format_price_blocks,
    format_per_n,
    MarketSync,
    LocalMarket,
    MarketChange,
    MarketChangesPage,
    ObservationReport,
    ObservationOutcome,
    ObservationResponse,
    RequestIdStore,
    new_request_id,
    new_observation_id_simple,
    new_observation_id_v3,
    new_capture_clock,
    raw_file,
)
from ppltrades.http import HttpClient
from ppltrades.exceptions import (
    AuthenticationError,
    ObservationError,
    RateLimitError,
    RetryExhaustedError,
    NetworkError,
    ServerError,
)
from ppltrades.observations import ObservationsAPI
from ppltrades.ratelimit import RateLimiter
from ppltrades.urls import build_query, encode_param
from ppltrades.detect.price import parse_qty_price, resolve_qty, DEFAULT_MAX_STACK

try:
    from ppltrades import ObservationQueue
except ImportError:  # если ещё не экспортирован из корня
    from ppltrades.observations import ObservationQueue


def _load_item_module():
    """detect/item.py или detect/items.py — смотря как назван файл."""
    for modname in ("ppltrades.detect.item", "ppltrades.detect.items"):
        try:
            return importlib.import_module(modname)
        except ModuleNotFoundError as exc:
            if exc.name != modname:
                raise
    raise AssertionError("Не найден модуль detect.item / detect.items")


# ---------------------------------------------------------------------------
# Экспорты
# ---------------------------------------------------------------------------

class TestExports(unittest.TestCase):
    def test_top_level_exports(self):
        import ppltrades
        for name in (
                "PPLTradesClient", "RawAnalyzer", "detect_seller", "raw_file",
                "ObservationQueue", "MarketSync", "LocalMarket",
        ):
            self.assertTrue(hasattr(ppltrades, name), f"нет экспорта {name}")


# ---------------------------------------------------------------------------
# detect_seller
# ---------------------------------------------------------------------------

class TestSellerDetection(unittest.TestCase):
    def test_moroka_cyrillic(self):
        self.assertEqual(
            detect_seller(["Продавец", "Морока", "10 алм"]), "МОРОКА"
        )

    def test_moroka_wins_over_latin(self):
        self.assertEqual(detect_seller(["Steve", "морока"]), "МОРОКА")

    def test_last_latin_word_from_reversed_lines(self):
        self.assertEqual(
            detect_seller(["Продавец", "Steve_99", "Цена"]), "Steve_99"
        )

    def test_none_if_no_latin(self):
        self.assertIsNone(detect_seller(["цена", "алмазы"]))
        self.assertIsNone(detect_seller([]))


# ---------------------------------------------------------------------------
# price.py
# ---------------------------------------------------------------------------

class TestPriceParsing(unittest.TestCase):
    def test_parse_items(self):
        self.assertEqual(
            parse_qty_price("64 шт 32 алм"), (("items", 64.0), 32.0)
        )

    def test_parse_stacks(self):
        self.assertEqual(
            parse_qty_price("1 стак 16 алм"), (("stacks", 1.0), 16.0)
        )

    def test_parse_slots(self):
        self.assertEqual(
            parse_qty_price("2 слота 18 алм"), (("slots", 2.0), 18.0)
        )

    def test_parse_shulkers(self):
        self.assertEqual(
            parse_qty_price("1 шб 144 алм"), (("shulkers", 1.0), 144.0)
        )

    def test_price_in_blocks(self):
        # 16 аб = 16 * 9 = 144 алмаза
        self.assertEqual(
            parse_qty_price("32 шт 16 аб"), (("items", 32.0), 144.0)
        )

    def test_decimal_dot(self):
        self.assertEqual(
            parse_qty_price("1.5 стака 9 алм"), (("stacks", 1.5), 9.0)
        )

    def test_no_space_units(self):
        self.assertEqual(
            parse_qty_price("64шт 32алм"), (("items", 64.0), 32.0)
        )

    def test_invalid(self):
        self.assertIsNone(parse_qty_price("просто текст"))
        self.assertIsNone(parse_qty_price("64 шт"))
        self.assertIsNone(parse_qty_price("32 алм"))
        self.assertIsNone(parse_qty_price(""))

    def test_resolve_qty(self):
        self.assertEqual(resolve_qty("items", 10, 64), 10)
        self.assertEqual(resolve_qty("stacks", 2, 64), 128)
        self.assertEqual(resolve_qty("slots", 1, 64), 64)
        self.assertEqual(resolve_qty("shulkers", 1, 64), 27 * 64)
        self.assertEqual(resolve_qty("unknown", 1, 64), 0)
        self.assertEqual(DEFAULT_MAX_STACK, 64)


# ---------------------------------------------------------------------------
# units.py
# ---------------------------------------------------------------------------

class TestUnits(unittest.TestCase):
    def test_price_per_n(self):
        self.assertEqual(price_per_n(0.5), 32.0)
        self.assertEqual(price_per_n(0.5, n=1), 0.5)
        self.assertEqual(price_per_stack(0.5), 32.0)

    def test_blocks(self):
        self.assertEqual(price_to_diamond_blocks(9), 1.0)
        self.assertEqual(blocks_to_diamonds(1), 9)
        self.assertEqual(price_per_n_in_blocks(0.5), 32.0 / 9.0)
        self.assertEqual(per_item_from_blocks(1.0), 9.0)

    def test_inverse(self):
        self.assertEqual(per_item_from_n(32.0), 0.5)
        with self.assertRaises(ValueError):
            per_item_from_n(32.0, n=0)
        self.assertEqual(items_per_diamond(0.5), 2.0)
        self.assertEqual(items_per_diamond(0), float("inf"))

    def test_format(self):
        self.assertEqual(format_price(0.5, 2), "0.50 алм.")
        self.assertEqual(format_price_blocks(9, 2), "1.00 бл.")
        self.assertEqual(format_per_n(0.5), "за стак: 32.0000 алм.")
        self.assertEqual(format_per_n(0.5, n=10), "за 10 шт: 5.0000 алм.")


# ---------------------------------------------------------------------------
# urls.py
# ---------------------------------------------------------------------------

class TestUrls(unittest.TestCase):
    def test_build_query(self):
        self.assertEqual(build_query(None), "")
        self.assertEqual(build_query({}), "")
        self.assertEqual(build_query({"a": None}), "")
        self.assertEqual(
            build_query({"key": "minecraft:redstone", "limit": 10, "unread": True}),
            "?key=minecraft%3Aredstone&limit=10&unread=true",
        )
        self.assertEqual(build_query({"flag": False}), "?flag=false")

    def test_encode_param(self):
        self.assertEqual(encode_param("a/b@c d"), "a%2Fb%40c%20d")


# ---------------------------------------------------------------------------
# idempotency.py
# ---------------------------------------------------------------------------

class TestIdempotency(unittest.TestCase):
    def test_ids(self):
        rid = new_request_id()
        self.assertEqual(len(rid), 32)
        int(rid, 16)

        self.assertEqual(len(new_observation_id_simple()), 32)
        self.assertEqual(len(new_capture_clock()), 32)

        window = "0123456789abcdef"
        nonce = "a" * 32
        self.assertEqual(
            new_observation_id_v3(window, nonce=nonce),
            "v3-" + "01234567" + nonce + "89abcdef",
            )
        generated = new_observation_id_v3(window)
        self.assertTrue(generated.startswith("v3-01234567"))
        self.assertTrue(generated.endswith("89abcdef"))
        self.assertEqual(len(generated), 3 + 8 + 32 + 8)

    def test_request_id_store(self):
        with tempfile.TemporaryDirectory() as td:
            path = str(Path(td) / "ops.json")
            store = RequestIdStore(path)
            key = "withdraw:2"
            rid1 = store.begin(key)
            self.assertEqual(store.begin(key), rid1)
            self.assertEqual(RequestIdStore(path).begin(key), rid1)
            store.finish(key)
            rid2 = store.begin(key)
            self.assertNotEqual(rid2, rid1)

    def test_request_id_store_memory(self):
        store = RequestIdStore()
        rid = store.begin("k")
        self.assertEqual(store.begin("k"), rid)
        store.finish("k")
        self.assertNotEqual(store.begin("k"), rid)


# ---------------------------------------------------------------------------
# models: ObservationReport.to_dict
# ---------------------------------------------------------------------------

class TestObservationModel(unittest.TestCase):
    def test_to_dict_basic(self):
        r = ObservationReport(
            observation_id="id1",
            dimension="overworld",
            x=1, y=2, z=3,
            age=7,
            item="redstone",
            variant="",
            count=64,
            max_stack=64,
            distinct_items=1,
            signs=[["a", "b", "c", "d"]],
            world="world",
        )
        d = r.to_dict()
        self.assertEqual(d["observationId"], "id1")
        self.assertEqual((d["x"], d["y"], d["z"]), (1, 2, 3))
        self.assertEqual(d["age"], 7)
        self.assertNotIn("captureClock", d)
        self.assertEqual(d["item"], "redstone")
        self.assertEqual(d["maxStack"], 64)
        self.assertEqual(d["distinctItems"], 1)
        self.assertEqual(d["signs"], [["a", "b", "c", "d"]])
        self.assertEqual(d["world"], "world")

    def test_captured_at_recomputes_age(self):
        r = ObservationReport(
            observation_id="id2",
            dimension="overworld",
            x=0, y=0, z=0,
            captured_at=time.time() - 10,
        )
        d = r.to_dict()
        self.assertGreaterEqual(d["age"], 8)
        self.assertLessEqual(d["age"], 12)

    def test_empty_ignores_item(self):
        r = ObservationReport(
            observation_id="id3",
            dimension="overworld",
            x=0, y=0, z=0,
            age=1,
            empty=True,
            item="redstone",
        )
        d = r.to_dict()
        self.assertTrue(d["empty"])
        self.assertNotIn("item", d)

    def test_v3_fields(self):
        r = ObservationReport(
            observation_id="v3-x",
            dimension="overworld",
            x=0, y=0, z=0,
            capture_clock="clk",
            capture_ms=12345,
            age_ms=678,
        )
        d = r.to_dict()
        self.assertEqual(d["captureClock"], "clk")
        self.assertEqual(d["captureMs"], 12345)
        self.assertEqual(d["ageMs"], 678)
        self.assertNotIn("age", d)

    def test_v3_with_captured_at(self):
        r = ObservationReport(
            observation_id="v3-y",
            dimension="overworld",
            x=0, y=0, z=0,
            capture_clock="clk",
            capture_ms=12345,
            captured_at=time.time() - 5,
        )
        d = r.to_dict()
        self.assertGreaterEqual(d["ageMs"], 4000)
        self.assertLessEqual(d["ageMs"], 7000)


# ---------------------------------------------------------------------------
# observations: валидация и payload
# ---------------------------------------------------------------------------

class TestObservationsAPIValidation(unittest.TestCase):
    def setUp(self):
        self.http = HttpClient(ClientConfig())
        self.api = ObservationsAPI(self.http, "secret")

    def _report(self, oid, **kw):
        base = dict(
            observation_id=oid, dimension="overworld", x=0, y=0, z=0, age=1
        )
        base.update(kw)
        return ObservationReport(**base)

    def test_v3_requires_capture_ms(self):
        r = self._report("v3-a", capture_clock="c")
        with self.assertRaises(ObservationError):
            self.api.submit([r])

    def test_capture_ms_without_clock(self):
        r = self._report("id", capture_ms=10)
        with self.assertRaises(ObservationError):
            self.api.submit([r])

    def test_age_ms_without_clock(self):
        r = self._report("id", age_ms=10)
        with self.assertRaises(ObservationError):
            self.api.submit([r])

    def test_v3_requires_age(self):
        r = self._report("v3-b", capture_clock="c", capture_ms=10)
        with self.assertRaises(ObservationError):
            self.api.submit([r])

    def test_batch_size_limits(self):
        with self.assertRaises(ObservationError):
            self.api.submit([])
        reports = [self._report(f"id{i}") for i in range(51)]
        with self.assertRaises(ObservationError):
            self.api.submit(reports)

    def test_valid_submit_payload(self):
        r = self._report("id1", x=1, y=2, z=3, age=5, item="redstone")
        response = {
            "accepted": 1,
            "duplicates": 0,
            "unparsed": 0,
            "ignored": 0,
            "ackVersion": 1,
            "outcomes": [{"observationId": "id1", "outcome": "processed"}],
        }
        with patch.object(self.http, "request", return_value=response) as req:
            resp = self.api.submit([r], server="world1", mod_version="test/1")

        self.assertEqual(resp.accepted, 1)
        self.assertEqual(resp.outcomes[0].observation_id, "id1")
        self.assertEqual(resp.outcomes[0].outcome, "processed")

        args, kwargs = req.call_args
        self.assertEqual(args, ("POST", "/v1/api/observations"))
        self.assertTrue(kwargs["auth"])
        self.assertEqual(kwargs["bearer"], "secret")
        body = kwargs["body"]
        self.assertEqual(body["modVersion"], "test/1")
        self.assertEqual(body["server"], "world1")
        self.assertEqual(body["reports"][0]["observationId"], "id1")
        self.assertEqual(body["reports"][0]["age"], 5)


# ---------------------------------------------------------------------------
# ObservationQueue: регрессии бесконечного цикла и retry
# ---------------------------------------------------------------------------

def _obs_response(outcomes):
    return ObservationResponse(
        accepted=sum(1 for _, o in outcomes if o == "processed"),
        duplicates=sum(1 for _, o in outcomes if o == "duplicate"),
        unparsed=0,
        ignored=0,
        ack_version=1,
        outcomes=[
            ObservationOutcome(observation_id=i, outcome=o) for i, o in outcomes
        ],
    )


class _FakeObsAPI:
    def __init__(self, responder, max_reports=50, max_calls=5):
        self.responder = responder
        self.MAX_REPORTS_PER_REQUEST = max_reports
        self.max_calls = max_calls
        self.batches = []

    def submit(self, reports, server=None):
        self.batches.append([r.observation_id for r in reports])
        if len(self.batches) > self.max_calls:
            raise AssertionError("ObservationQueue.flush зациклился")
        return self.responder(reports)


class TestObservationQueue(unittest.TestCase):
    def _report(self, oid):
        return ObservationReport(
            observation_id=oid, dimension="overworld", x=0, y=0, z=0, age=1
        )

    def test_flush_empty_queue(self):
        api = _FakeObsAPI(lambda rs: _obs_response([]))
        q = ObservationQueue(api)
        self.assertEqual(q.flush(), [])
        self.assertEqual(api.batches, [])

    def test_processed_removes(self):
        api = _FakeObsAPI(
            lambda rs: _obs_response(
                [(r.observation_id, "processed") for r in rs]
            )
        )
        q = ObservationQueue(api)
        q.add(self._report("a"))
        out = q.flush()
        self.assertEqual(len(q), 0)
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0].outcome, "processed")

    def test_retry_keeps_and_breaks(self):
        state = {"calls": 0}

        def responder(rs):
            state["calls"] += 1
            if state["calls"] == 1:
                return _obs_response(
                    [(r.observation_id, "retry") for r in rs]
                )
            return _obs_response(
                [(r.observation_id, "processed") for r in rs]
            )

        api = _FakeObsAPI(responder)
        q = ObservationQueue(api)
        q.add(self._report("a"))

        out = q.flush()
        self.assertEqual(len(q), 1)
        self.assertEqual(out[0].outcome, "retry")

        out2 = q.flush()
        self.assertEqual(len(q), 0)
        self.assertEqual(out2[0].outcome, "processed")

    def test_empty_outcomes_does_not_loop(self):
        """Регрессия: пустые outcomes не должны крутить flush бесконечно."""
        api = _FakeObsAPI(lambda rs: _obs_response([]))
        q = ObservationQueue(api)
        q.add(self._report("a"))
        out = q.flush()
        self.assertEqual(out, [])
        self.assertEqual(len(q), 1)
        self.assertEqual(len(api.batches), 1)

    def test_rejected_and_duplicate_removed(self):
        def responder(rs):
            outcomes = []
            for r in rs:
                oid = r.observation_id
                if oid == "a":
                    outcomes.append((oid, "processed"))
                elif oid == "b":
                    outcomes.append((oid, "duplicate"))
                elif oid == "c":
                    outcomes.append((oid, "rejected"))
                else:
                    outcomes.append((oid, "retry"))
            return _obs_response(outcomes)

        api = _FakeObsAPI(responder)
        q = ObservationQueue(api)
        for oid in ("a", "b", "c", "d"):
            q.add(self._report(oid))

        out = q.flush()
        self.assertEqual([r.observation_id for r in q._pending], ["d"])
        self.assertEqual(len(out), 4)
        self.assertEqual(len(api.batches), 1)

    def test_batches_by_limit(self):
        api = _FakeObsAPI(
            lambda rs: _obs_response(
                [(r.observation_id, "processed") for r in rs]
            ),
            max_reports=2,
        )
        q = ObservationQueue(api)
        for oid in ("a", "b", "c"):
            q.add(self._report(oid))

        out = q.flush()
        self.assertEqual(len(q), 0)
        self.assertEqual(api.batches, [["a", "b"], ["c"]])
        self.assertEqual(len(out), 3)


# ---------------------------------------------------------------------------
# MarketSync / LocalMarket: регрессии курсора и загрузки
# ---------------------------------------------------------------------------

class _FakeMarketClient:
    def __init__(self, pages, max_calls=10):
        self._pages = list(pages)
        self.calls = []
        self.max_calls = max_calls

    def market_changes(self, after=0, limit=200):
        self.calls.append((after, limit))
        if len(self.calls) > self.max_calls:
            raise AssertionError("MarketSync.sync зациклился")
        if self._pages:
            return self._pages.pop(0)
        return MarketChangesPage(
            changes=[], next_cursor=after, has_more=False
        )


def _change(op, x, y, z, **kw):
    return MarketChange(
        op=op, world="world", dimension="overworld", x=x, y=y, z=z, **kw
    )


class TestMarketSync(unittest.TestCase):
    def test_applies_pages_and_advances_cursor(self):
        pages = [
            MarketChangesPage(
                changes=[_change(
                    "upsert", 1, 2, 3,
                    seller="Steve", item="redstone", price=1.5, count=10,
                )],
                next_cursor=10, has_more=True,
            ),
            MarketChangesPage(
                changes=[_change(
                    "upsert", 4, 5, 6,
                    seller="Alex", item="quartz", price=2.0, count=5,
                )],
                next_cursor=20, has_more=False,
            ),
        ]
        client = _FakeMarketClient(pages)
        sync = MarketSync(client)
        applied = sync.sync()

        self.assertEqual(applied, 2)
        self.assertEqual(client.calls, [(0, 200), (10, 200)])
        self.assertEqual(sync.state.cursor, 20)
        self.assertEqual(len(sync.state.lots), 2)

        lot = sync.find("world", "overworld", 1, 2, 3)
        self.assertIsNotNone(lot)
        self.assertEqual(lot["seller"], "Steve")
        self.assertEqual(lot["price"], 1.5)
        self.assertEqual(len(list(sync.iter_lots())), 2)

    def test_remove_op(self):
        pages = [
            MarketChangesPage(
                changes=[
                    _change("upsert", 1, 2, 3, item="redstone", price=1.0),
                    _change("remove", 1, 2, 3),
                ],
                next_cursor=5, has_more=False,
            )
        ]
        sync = MarketSync(_FakeMarketClient(pages))
        self.assertEqual(sync.sync(), 2)
        self.assertEqual(sync.state.lots, {})

    def test_no_progress_breaks(self):
        """Регрессия: has_more=true при неподвижном курсоре не должен зациклиться."""
        pages = [MarketChangesPage(changes=[], next_cursor=0, has_more=True)]
        client = _FakeMarketClient(pages, max_calls=3)
        sync = MarketSync(client)
        self.assertEqual(sync.sync(), 0)
        self.assertEqual(len(client.calls), 1)

    def test_empty_page_but_cursor_moves(self):
        pages = [
            MarketChangesPage(changes=[], next_cursor=5, has_more=True),
            MarketChangesPage(
                changes=[_change("upsert", 1, 1, 1, item="redstone")],
                next_cursor=10, has_more=False,
            ),
        ]
        client = _FakeMarketClient(pages)
        sync = MarketSync(client)
        self.assertEqual(sync.sync(), 1)
        self.assertEqual(client.calls, [(0, 200), (5, 200)])

    def test_sync_once(self):
        pages = [
            MarketChangesPage(
                changes=[_change("upsert", 1, 1, 1, item="redstone")],
                next_cursor=5, has_more=True,
            )
        ]
        sync = MarketSync(_FakeMarketClient(pages))
        applied, has_more = sync.sync_once()
        self.assertEqual(applied, 1)
        self.assertTrue(has_more)
        self.assertEqual(sync.state.cursor, 5)

    def test_state_persistence(self):
        with tempfile.TemporaryDirectory() as td:
            path = str(Path(td) / "market.json")
            pages = [
                MarketChangesPage(
                    changes=[_change("upsert", 1, 2, 3, item="redstone", price=1.0)],
                    next_cursor=7, has_more=False,
                )
            ]
            sync = MarketSync(_FakeMarketClient(pages), state_path=path)
            sync.sync()

            loaded = LocalMarket.load(path)
            self.assertEqual(loaded.cursor, 7)
            self.assertIn(("world", "overworld", 1, 2, 3), loaded.lots)
            key = next(iter(loaded.lots))
            self.assertIsInstance(key[2], int)

            sync2 = MarketSync(_FakeMarketClient([]), state_path=path)
            self.assertEqual(sync2.state.cursor, 7)
            self.assertEqual(len(sync2.state.lots), 1)

    def test_load_coerces_types(self):
        """Регрессия: координаты/курсор из JSON могут быть строками."""
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "state.json"
            path.write_text(
                json.dumps({
                    "cursor": "42",
                    "lots": [{
                        "key": ["world", "overworld", "1", "2", "3"],
                        "value": {"price": 1.0},
                    }],
                }),
                encoding="utf-8",
            )
            lm = LocalMarket.load(str(path))
            self.assertEqual(lm.cursor, 42)
            self.assertIn(("world", "overworld", 1, 2, 3), lm.lots)


# ---------------------------------------------------------------------------
# RateLimiter
# ---------------------------------------------------------------------------

class _FakeTime:
    def __init__(self, holder=None):
        self.now = 1000.0
        self.sleeps = []
        self.holder = {} if holder is None else holder
        self.steal_next = False

    def monotonic(self):
        return self.now

    def sleep(self, dt):
        self.sleeps.append(dt)
        self.now += dt
        if self.steal_next:
            self.steal_next = False
            limiter = self.holder.get("limiter")
            if limiter is not None:
                # Эмулируем другой поток: забрал накопившийся токен.
                limiter.tokens = 0.0
                limiter.last = self.now


class TestRateLimiter(unittest.TestCase):
    def test_waits_and_rechecks_after_steal(self):
        """Регрессия гонки: после сна acquire должен перепроверить токены."""
        holder = {}
        fake = _FakeTime(holder)
        with patch("ppltrades.ratelimit.time", fake):
            limiter = RateLimiter(60)  # capacity 60, fill 1 токен/сек
            holder["limiter"] = limiter
            for _ in range(60):
                limiter.acquire()
            self.assertEqual(fake.sleeps, [])

            fake.steal_next = True
            limiter.acquire()

        self.assertEqual(fake.sleeps, [1.0, 1.0])
        self.assertEqual(fake.now, 1002.0)
        self.assertEqual(limiter.tokens, 0.0)

    def test_capacity_caps_idle_refill(self):
        fake = _FakeTime()
        with patch("ppltrades.ratelimit.time", fake):
            limiter = RateLimiter(10)  # capacity 10, fill 10/60 в сек
            limiter.acquire(10)
            self.assertEqual(limiter.tokens, 0.0)
            fake.now += 600
            limiter.acquire(1)
            self.assertEqual(limiter.tokens, 9.0)

    def test_thread_safety(self):
        class FrozenTime:
            def monotonic(self):
                return 100.0

            def sleep(self, dt):
                raise AssertionError("sleep not expected")

        with patch("ppltrades.ratelimit.time", FrozenTime()):
            limiter = RateLimiter(1000)
            barrier = threading.Barrier(50)
            errors = []

            def worker():
                try:
                    barrier.wait(timeout=5)
                    limiter.acquire(10)
                except Exception as exc:  # noqa: BLE001
                    errors.append(exc)

            threads = [threading.Thread(target=worker) for _ in range(50)]
            for t in threads:
                t.start()
            for t in threads:
                t.join(timeout=5)

            self.assertEqual(errors, [])
            self.assertAlmostEqual(limiter.tokens, 500.0)


# ---------------------------------------------------------------------------
# HttpClient: ретраи
# ---------------------------------------------------------------------------

class TestHttpRetries(unittest.TestCase):
    def test_rate_limit_retry_after(self):
        client = HttpClient(ClientConfig(max_retries=2))
        sleeps = []
        with patch.object(
                client, "_do_once",
                side_effect=[RateLimitError(429, "rl", retry_after=0.5), {"ok": True}],
        ) as once, patch("time.sleep", side_effect=lambda s: sleeps.append(s)):
            result = client.request("GET", "/v1/test")
        self.assertEqual(result, {"ok": True})
        self.assertEqual(once.call_count, 2)
        self.assertEqual(sleeps, [0.5])

    def test_rate_limit_exhausted(self):
        client = HttpClient(ClientConfig(max_retries=1))
        with patch.object(
                client, "_do_once",
                side_effect=RateLimitError(429, "rl", retry_after=0.0),
        ) as once, patch("time.sleep"):
            with self.assertRaises(RetryExhaustedError):
                client.request("GET", "/v1/test")
        self.assertEqual(once.call_count, 2)

    def test_server_error_retried(self):
        client = HttpClient(ClientConfig(max_retries=1))
        with patch.object(
                client, "_do_once",
                side_effect=[ServerError(500, "boom"), {"ok": True}],
        ) as once, patch("time.sleep") as sleeper:
            result = client.request("GET", "/v1/test")
        self.assertEqual(result, {"ok": True})
        self.assertEqual(once.call_count, 2)
        self.assertTrue(sleeper.called)

    def test_network_error_exhausted(self):
        client = HttpClient(ClientConfig(max_retries=0))
        with patch.object(
                client, "_do_once", side_effect=NetworkError("down")
        ) as once, patch("time.sleep"):
            with self.assertRaises(NetworkError):
                client.request("GET", "/v1/test")
        self.assertEqual(once.call_count, 1)


# ---------------------------------------------------------------------------
# client: связка публичных методов, парсинг моделей, приватные без ключа
# ---------------------------------------------------------------------------

class TestClientWiring(unittest.TestCase):
    def setUp(self):
        self.client = PPLTradesClient()

    def test_prices(self):
        payload = {
            "generatedAt": 123,
            "unit": "diamonds",
            "items": {"redstone": 0.5},
        }
        with patch.object(self.client.http, "request", return_value=payload) as req:
            prices = self.client.prices()
        self.assertEqual(prices.generated_at, 123)
        self.assertEqual(prices.unit, "diamonds")
        self.assertEqual(prices.items, {"redstone": 0.5})
        req.assert_called_once_with("GET", "/v1/prices")

    def test_listings_and_sign_listings(self):
        payload = {
            "listings": [{
                "world": "world",
                "dimension": "overworld",
                "x": 1, "y": 2, "z": 3,
                "seller": "Steve",
                "item": "redstone",
                "variant": "",
                "price": 0.5,
                "count": 10,
                "lastSeen": 100,
            }],
            "nextCursor": "c1",
            "signListings": [{
                "world": "world",
                "dimension": "overworld",
                "x": 4, "y": 5, "z": 6,
                "signs": ["Продавец", "Steve"],
            }],
        }
        with patch.object(self.client.http, "request", return_value=payload) as req:
            page = self.client.listings("redstone", limit=10)

        self.assertEqual(len(page.listings), 1)
        lot = page.listings[0]
        self.assertEqual((lot.x, lot.y, lot.z), (1, 2, 3))
        self.assertEqual(lot.seller, "Steve")
        self.assertEqual(lot.price, 0.5)
        self.assertEqual(lot.count, 10)
        self.assertEqual(page.next_cursor, "c1")

        sign = page.sign_listings[0]
        self.assertEqual(sign.lines, ["Продавец", "Steve", "", ""])
        self.assertEqual(sign.signs, [["Продавец", "Steve", "", ""]])
        self.assertEqual(sign.seller, "Steve")

        req.assert_called_once_with(
            "GET", "/v1/listings", params={"key": "redstone", "limit": 10}
        )

    def test_iter_listings_pagination(self):
        page1 = {
            "listings": [{
                "world": "w", "dimension": "d",
                "x": 1, "y": 0, "z": 0,
                "item": "redstone", "price": 1, "count": 1,
            }],
            "nextCursor": "cur2",
        }
        page2 = {
            "listings": [{
                "world": "w", "dimension": "d",
                "x": 2, "y": 0, "z": 0,
                "item": "redstone", "price": 2, "count": 1,
            }],
            "nextCursor": None,
        }
        with patch.object(
                self.client.http, "request", side_effect=[page1, page2]
        ) as req:
            lots = list(self.client.iter_listings("redstone", limit=1))

        self.assertEqual([lot.x for lot in lots], [1, 2])
        self.assertEqual(req.call_count, 2)
        self.assertEqual(
            req.call_args_list[0].kwargs["params"],
            {"key": "redstone", "limit": 1},
        )
        self.assertEqual(
            req.call_args_list[1].kwargs["params"],
            {"key": "redstone", "limit": 1, "cursor": "cur2"},
        )

    def test_market_changes(self):
        payload = {
            "changes": [{
                "op": "upsert",
                "world": "world",
                "dimension": "overworld",
                "x": 1, "y": 2, "z": 3,
                "seller": "Steve",
                "item": "redstone",
                "variant": "",
                "price": 0.5,
                "count": 5,
                "lastSeen": 100,
            }],
            "nextCursor": 7,
            "hasMore": True,
        }
        with patch.object(self.client.http, "request", return_value=payload) as req:
            page = self.client.market_changes(after=5, limit=10)

        self.assertEqual(page.next_cursor, 7)
        self.assertTrue(page.has_more)
        change = page.changes[0]
        self.assertEqual(change.op, "upsert")
        self.assertEqual(change.x, 1)
        self.assertEqual(change.price, 0.5)
        self.assertEqual(change.last_seen, 100)
        req.assert_called_once_with(
            "GET", "/v1/market/changes", params={"after": 5, "limit": 10}
        )

    def test_private_requires_key(self):
        calls = (
            lambda: self.client.shop.get_shop(),
            lambda: self.client.wallet.get_wallet(),
            lambda: self.client.observations.get_window(),
        )
        with patch.object(self.client.http, "request") as req:
            for call in calls:
                with self.assertRaises(AuthenticationError):
                    call()
        req.assert_not_called()


# ---------------------------------------------------------------------------
# RawAnalyzer / detect_items
# ---------------------------------------------------------------------------

class TestRawAnalyzer(unittest.TestCase):
    def _write_cache(self, directory, data):
        path = Path(directory) / "signs_cache.json"
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        return str(path)

    def test_full_analysis(self):
        with tempfile.TemporaryDirectory() as td:
            cache = self._write_cache(td, {
                "redstone": [{
                    "x": 7, "y": 1, "z": -85,
                    "price": 0.5,
                    "seller": "Steve",
                    "signs": [["Редстоун", "64 шт 32 алм", "", ""]],
                    "raw": {"maxStack": 64, "lastSeen": 123},
                }],
            })
            analyzer = RawAnalyzer(cache)

            self.assertEqual(len(analyzer), 1)
            self.assertEqual(analyzer.item(7, 1, -85), ["redstone"])
            self.assertEqual(analyzer.price(7, 1, -85), 0.5)
            self.assertEqual(analyzer.seller(7, 1, -85), "Steve")

            full = analyzer.full(7, 1, -85)
            self.assertEqual(full["items"], ["redstone"])
            self.assertEqual(full["item_candidates"], ["Редстоун"])
            self.assertEqual(full["seller"], "Steve")
            self.assertEqual(full["server_price"], 0.5)

            pp = full["price_parsed"]
            self.assertEqual(pp["qty"], 64)
            self.assertEqual(pp["qty_unit"], "items")
            self.assertEqual(pp["price_diamonds"], 32.0)
            self.assertAlmostEqual(pp["computed"], 0.5)
            self.assertAlmostEqual(pp["rel_diff"], 0.0)
            self.assertEqual(full["meta"]["max_stack"], 64)
            self.assertEqual(len(analyzer.all()), 1)

    def test_missing_coord(self):
        with tempfile.TemporaryDirectory() as td:
            cache = self._write_cache(td, [])
            analyzer = RawAnalyzer(cache)

            self.assertEqual(analyzer.item(0, 0, 0), [])
            self.assertIsNone(analyzer.price(0, 0, 0))
            self.assertIsNone(analyzer.seller(0, 0, 0))

            full = analyzer.full(0, 0, 0)
            self.assertEqual(full["error"], "not found")
            self.assertEqual(full["coord"], (0, 0, 0))
            self.assertEqual(analyzer.all(), [])


class TestDetectItems(unittest.TestCase):
    def test_split_item_names(self):
        mod = _load_item_module()
        self.assertEqual(
            mod.split_item_names("Редстоун, Кварц / Уголь"),
            ["Редстоун", "Кварц", "Уголь"],
        )
        self.assertEqual(mod.split_item_names("Медь и Олово"), ["Медь", "Олово"])
        self.assertEqual(mod.split_item_names(""), [])
        self.assertEqual(mod.split_item_names("A"), [])

    def test_detect_items_without_potions_data(self):
        mod = _load_item_module()
        index = mod.ItemsIndex()
        rec = {
            "key": "redstone",
            "signs": [["Редстоун, Кварц", "64 шт 1 алм", "", ""]],
        }
        result = mod.detect_items(rec, index)
        self.assertEqual(result["items"], ["redstone"])
        self.assertEqual(result["item_candidates"], ["Редстоун", "Кварц"])
        self.assertFalse(result["is_potion"])
        self.assertFalse(result["is_book"])


# ---------------------------------------------------------------------------
# raw_file: валидация аргументов до сети
# ---------------------------------------------------------------------------

class TestRawFileValidation(unittest.TestCase):
    def test_invalid_currency(self):
        with self.assertRaises(ValueError):
            raw_file(currency="usd")

    def test_invalid_quantity(self):
        with self.assertRaises(ValueError):
            raw_file(quantity=0)


if __name__ == "__main__":
    unittest.main(verbosity=2)