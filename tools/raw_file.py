"""raw_{currency}.json: скачивание (с кэшем) + полный разбор табличек."""
from __future__ import annotations

import inspect
import json
import time
from pathlib import Path
from typing import Any, Dict

from ..client import PPLTradesClient
from ..detect.analyzer import RawAnalyzer

_ALLOWED_CURRENCIES = {"db", "dm"}


def _caller_dir() -> Path:
    """Каталог вызывающего скрипта (через f_back.f_back).

    ВАЖНО: рассчитано на ПРЯМОЙ вызов raw_file() из скрипта.
    Если raw_file() обёрнут в вашу функцию и вызван оттуда — вернётся
    каталог, где определена обёртка, а не место вызова. В таком случае
    всегда передавайте cd явно.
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


def _download_all(cache_path: Path, verbose: bool) -> Dict[str, list]:
    def log(msg: str):
        if verbose:
            print(msg, flush=True)

    cache: Dict[str, list] = {}
    if cache_path.exists():
        try:
            cache = json.loads(cache_path.read_text(encoding="utf-8"))
        except Exception:
            cache = {}

    client = PPLTradesClient()
    log("[raw_file] /v1/prices...")
    prices = client.prices()
    keys = list(prices.items.keys())

    missing = [k for k in keys if k not in cache]
    log(f"[raw_file] товаров: {len(keys)}, в кэше: {len(cache)} ключей, "
        f"осталось: {len(missing)}")
    if not missing:
        return cache

    for i, key in enumerate(missing, 1):
        records = []
        try:
            for sign in client.iter_sign_listings(key):
                records.append({
                    "key": key,
                    "x": sign.x, "y": sign.y, "z": sign.z,
                    "price": sign.price,
                    "signs": sign.signs,
                    "raw": sign.raw,
                })
        except Exception as e:
            log(f"  ошибка key={key}: {type(e).__name__}: {e}")
            continue
        cache[key] = records
        if i % 10 == 0 or i == len(missing):
            cache_path.write_text(json.dumps(cache, ensure_ascii=False),
                                  encoding="utf-8")
            log(f"[raw_file] {i}/{len(missing)}  {key}: +{len(records)}")
    return cache


def raw_file(
        cd: str = "",
        quantity: int = 64,
        currency: str = "db",
        verbose: bool = True,
        force_refresh: bool = False,
) -> Dict[str, Any]:
    """Скачать все таблички, разобрать каждую, записать подробный JSON.

    Возвращает dict-триггер:
      {completed, total, with_items, with_categories, potions, books,
       price_matched, errors, output_path, cache_path, errors_path}
    """
    def log(msg: str):
        if verbose:
            print(msg, flush=True)

    currency = str(currency).lower()
    if currency not in _ALLOWED_CURRENCIES:
        raise ValueError(f"currency должна быть из {sorted(_ALLOWED_CURRENCIES)}")
    quantity = int(quantity)
    if quantity <= 0:
        raise ValueError("quantity должно быть положительным")

    base = Path(cd).expanduser() if cd else _caller_dir()
    if cd and not base.is_absolute():
        base = _caller_dir() / base
    base.mkdir(parents=True, exist_ok=True)

    cache_path = base / "signs_cache.json"
    out_path = base / f"raw_{currency}.json"
    errors_path = base / "raw_errors.json"

    t0 = time.perf_counter()
    log(f"[raw_file] currency={currency}, quantity={quantity}")
    log(f"[raw_file] кэш: {cache_path}")
    log(f"[raw_file] выход: {out_path}")

    if force_refresh and cache_path.exists():
        cache_path.unlink()

    _download_all(cache_path, verbose)

    log("[raw_file] Анализ...")
    analyzer = RawAnalyzer(str(cache_path))
    all_records = analyzer.all()
    total = len(all_records)

    with_items = with_categories = potions = books = price_matched = 0
    errors: list = []
    output: list = []

    for rec in all_records:
        if not rec.get("items"):
            errors.append({"reason": "no_items", "record": rec})
            continue
        with_items += 1
        if rec.get("categories"):
            with_categories += 1
        if rec.get("is_potion"):
            potions += 1
        if rec.get("is_book"):
            books += 1
        rp = rec.get("price_parsed") or {}
        rd = rp.get("rel_diff")
        if rd is not None and rd <= 0.02:
            price_matched += 1

        server_price = rec.get("server_price")
        price_converted = None
        if server_price is not None:
            price_converted = (
                server_price * quantity if currency == "dm"
                else (server_price * quantity) / 9
            )
        out_rec = dict(rec)
        out_rec["price_converted"] = price_converted
        output.append(out_rec)

    out_path.write_text(json.dumps(output, ensure_ascii=False, indent=2),
                        encoding="utf-8")

    err_path_str = None
    if errors:
        errors_path.write_text(json.dumps(errors, ensure_ascii=False, indent=2),
                               encoding="utf-8")
        err_path_str = str(errors_path)

    dt = time.perf_counter() - t0
    log(f"\n[raw_file] Готово за {dt:.1f} с")
    log(f"  Всего:             {total}")
    log(f"  С товарами:        {with_items} ({with_items / max(total, 1) * 100:.1f}%)")
    log(f"  С категориями:     {with_categories}")
    log(f"  Зелий:             {potions}")
    log(f"  Книг:              {books}")
    log(f"  Цена подтверждена: {price_matched}")
    log(f"  Ошибок:            {len(errors)}")
    log(f"  Файл:              {out_path}")
    if err_path_str:
        log(f"  Ошибки:            {err_path_str}")

    return {
        "completed": True,
        "total": total,
        "with_items": with_items,
        "with_categories": with_categories,
        "potions": potions,
        "books": books,
        "price_matched": price_matched,
        "errors": len(errors),
        "output_path": str(out_path),
        "cache_path": str(cache_path),
        "errors_path": err_path_str,
    }