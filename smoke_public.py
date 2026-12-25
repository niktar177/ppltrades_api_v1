"""Проверка публичного API ppltrades на реальных данных.

Запуск из корня проекта (рядом с папкой ppltrades):
    python smoke_public.py
"""
from __future__ import annotations

import json
import tempfile
from itertools import islice
from pathlib import Path

from ppltrades import (
    PPLTradesClient,
    ClientConfig,
    RawAnalyzer,
    LocalMarket,
    MarketSync,
    detect_seller,
    price_per_n,
    price_to_diamond_blocks,
    format_per_n,
)
from ppltrades.exceptions import (
    AuthenticationError,
    NotFoundError,
    PPLTradesError,
)


def section(title: str) -> None:
    print("\n" + "=" * 70)
    print(title)
    print("=" * 70)


def short(value, limit: int = 400) -> str:
    try:
        text = json.dumps(value, ensure_ascii=False, default=str)
    except Exception:
        text = repr(value)
    return text if len(text) <= limit else text[:limit] + "..."


def safe(label: str, fn):
    try:
        result = fn()
        print(f"[OK] {label}")
        return result
    except NotFoundError as exc:
        print(f"[SKIP] {label}: 404 (маршрут отключён сервером?): {exc}")
    except PPLTradesError as exc:
        print(f"[FAIL] {label}: {type(exc).__name__}: {exc}")
    except Exception as exc:  # noqa: BLE001
        print(f"[FAIL] {label}: {type(exc).__name__}: {exc}")
    return None


def main() -> None:
    cfg = ClientConfig(rate_limit_per_minute=60, max_retries=3, timeout=20.0)
    c = PPLTradesClient(config=cfg)
    print(f"base_url: {cfg.base_url}")
    print(f"rate_limit_per_minute: {cfg.rate_limit_per_minute}")

    section("1. /v1/prices")
    prices = safe("prices()", c.prices)
    if prices is None:
        return
    print(f"generated_at={prices.generated_at} unit={prices.unit!r} items={len(prices.items)}")
    sample_keys = list(prices.items)[:5]
    print("sample keys:", sample_keys)
    print("sample types:", {k: type(prices.items[k]).__name__ for k in sample_keys})

    test_key = next(
        (k for k in ("redstone", "quartz", "iron_ingot", "diamond", "coal")
         if k in prices.items),
        sample_keys[0] if sample_keys else None,
    )
    if not test_key:
        print("Нет ключей в /v1/prices — дальше некуда")
        return

    price_raw = prices.items[test_key]
    if hasattr(price_raw, "as_float"):
        print("  windows:", list(price_raw.windows.keys()))
        price = price_raw.as_float()
    else:
        price = price_raw
    print(f"test_key={test_key!r} price={price}")

    if price is not None:
        print("  price_per_n(64) =", price_per_n(price))
        print("  price_per_n в блоках =", price_to_diamond_blocks(price_per_n(price)))
        print("  format_per_n =", format_per_n(price))

    section("2. /v1/listings")
    page = safe(
        f"listings({test_key!r}, limit=5)",
        lambda: c.listings(test_key, limit=5),
    )
    if page is not None:
        print(f"listings={len(page.listings)} "
              f"sign_listings={len(page.sign_listings)} "
              f"next_cursor={page.next_cursor!r}")
        if page.listings:
            lot = page.listings[0]
            print("first listing:", short({
                "world": lot.world, "dimension": lot.dimension,
                "x": lot.x, "y": lot.y, "z": lot.z,
                "seller": lot.seller, "item": lot.item,
                "price": lot.price, "count": lot.count,
            }))
        if page.sign_listings:
            s = page.sign_listings[0]
            print("first sign:", short({
                "world": s.world, "dimension": s.dimension,
                "x": s.x, "y": s.y, "z": s.z,
                "lines": s.lines, "seller": s.seller, "price": s.price,
            }))

    section("3. iter_listings (первые 10)")
    lots = list(islice(c.iter_listings(test_key, limit=5), 10))
    print(f"got {len(lots)} listings")
    print("coords:", [(l.x, l.y, l.z) for l in lots[:5]])

    section("4. sign_listings / iter_sign_listings")
    signs_page = safe(
        f"sign_listings({test_key!r}, limit=5)",
        lambda: c.sign_listings(test_key, limit=5),
    )
    if signs_page is not None:
        signs, cursor = signs_page
        print(f"signs={len(signs)} next_cursor={cursor!r}")
        if signs:
            print("lines:", signs[0].lines, "seller:", signs[0].seller)
            print("detect_seller:", detect_seller(signs[0].lines))

    real_signs = list(islice(c.iter_sign_listings(test_key, limit=5), 5))
    print(f"iter_sign_listings got {len(real_signs)}")
    if real_signs:
        print("sample lines:", real_signs[0].lines)

    section("5. history / analysis / listing_history")
    hist = safe(
        f"history({test_key!r}, range_='week')",
        lambda: c.history(test_key, range_="week"),
    )
    if hist is not None:
        print("history keys:", list(hist)[:10] if isinstance(hist, dict) else type(hist).__name__)
        print("history short:", short(hist))

    analysis = safe(
        f"analysis({test_key!r})",
        lambda: c.analysis(test_key),
    )
    if analysis is not None:
        print("analysis keys:", list(analysis)[:10] if isinstance(analysis, dict) else type(analysis).__name__)
        print("analysis short:", short(analysis))

    if page is not None and page.listings and page.listings[0].seller:
        lot = page.listings[0]
        lh = safe(
            "listing_history(first listing)",
            lambda: c.listing_history(
                test_key, lot.dimension, lot.x, lot.y, lot.z,
                lot.seller, world=lot.world, range_="month",
            ),
        )
        if lh is not None:
            print("listing_history short:", short(lh))
    else:
        print("[SKIP] listing_history: нет лота с seller")

    section("6. market_changes / MarketSync")
    mc = safe(
        "market_changes(after=0, limit=5)",
        lambda: c.market_changes(after=0, limit=5),
    )
    if mc is not None:
        print(f"changes={len(mc.changes)} next_cursor={mc.next_cursor} has_more={mc.has_more}")
        if mc.changes:
            ch = mc.changes[0]
            print("first change:", short({
                "op": ch.op, "world": ch.world, "dimension": ch.dimension,
                "x": ch.x, "y": ch.y, "z": ch.z,
                "seller": ch.seller, "item": ch.item,
                "price": ch.price, "count": ch.count,
            }))

    with tempfile.TemporaryDirectory() as td:
        state_path = str(Path(td) / "market_state.json")
        sync = MarketSync(c, state_path=state_path, page_limit=5)
        res = safe("MarketSync.sync_once()", sync.sync_once)
        if res is not None:
            applied, has_more = res
            print(f"applied={applied} has_more={has_more} "
                  f"cursor={sync.state.cursor} lots={len(sync.state.lots)}")
            print(f"state file exists: {Path(state_path).exists()}")
            loaded = LocalMarket.load(state_path)
            print(f"reloaded cursor={loaded.cursor} lots={len(loaded.lots)}")

    section("7. overview / stats / players")
    for label, fn in (
            ("overview()", c.overview),
            ("stats()", c.stats),
            ("players()", c.players),
    ):
        data = safe(label, fn)
        if data is not None:
            print("  keys:", list(data)[:10] if isinstance(data, dict) else type(data).__name__)
            print("  short:", short(data, 300))

    data = safe("player('Steve')", lambda: c.player("Steve"))
    if data is not None:
        print("  short:", short(data, 300))

    section("8. RawAnalyzer на реальных signListings")
    records = []
    keys_for_analysis = [test_key]
    for k in sample_keys[:3]:
        if k not in keys_for_analysis:
            keys_for_analysis.append(k)

    for key in keys_for_analysis:
        try:
            for s in islice(c.iter_sign_listings(key, limit=20), 20):
                records.append({
                    "key": key,
                    "x": s.x, "y": s.y, "z": s.z,
                    "price": s.price,
                    "signs": s.signs,
                    "raw": s.raw,
                })
        except Exception as exc:  # noqa: BLE001
            print(f"  skip key={key}: {type(exc).__name__}: {exc}")

    print(f"collected {len(records)} real sign records from {keys_for_analysis}")
    if records:
        with tempfile.TemporaryDirectory() as td:
            cache_path = Path(td) / "signs_cache.json"
            cache: dict = {}
            for r in records:
                cache.setdefault(r["key"], []).append(r)
            cache_path.write_text(
                json.dumps(cache, ensure_ascii=False), encoding="utf-8"
            )

            analyzer = RawAnalyzer(str(cache_path))
            print("RawAnalyzer len:", len(analyzer))

            first = records[0]
            full = analyzer.full(first["x"], first["y"], first["z"])
            print("full sample:", short({
                "items": full.get("items"),
                "item_candidates": full.get("item_candidates"),
                "categories": full.get("categories"),
                "seller": full.get("seller"),
                "server_price": full.get("server_price"),
                "price_parsed": full.get("price_parsed"),
                "is_potion": full.get("is_potion"),
                "is_book": full.get("is_book"),
            }, 600))

            all_full = analyzer.all()
            with_items = sum(1 for r in all_full if r.get("items"))
            with_cats = sum(1 for r in all_full if r.get("categories"))
            print(f"all: {len(all_full)} records, "
                  f"with_items={with_items}, with_categories={with_cats}")

    section("9. Приватные методы без ключа (должны упасть локально)")
    public = PPLTradesClient(config=cfg)
    for label, fn in (
            ("shop.get_shop()", lambda: public.shop.get_shop()),
            ("wallet.get_wallet()", lambda: public.wallet.get_wallet()),
            ("observations.get_window()", lambda: public.observations.get_window()),
    ):
        try:
            fn()
            print(f"[UNEXPECTED] {label} did not raise")
        except AuthenticationError as exc:
            print(f"[OK] {label} -> AuthenticationError: {exc}")
        except Exception as exc:  # noqa: BLE001
            print(f"[?] {label} -> {type(exc).__name__}: {exc}")

    print("\nГотово.")


if __name__ == "__main__":
    main()