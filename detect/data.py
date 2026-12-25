"""Загрузка data-файлов из detect/ или detect/data/."""
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

DETECT_DIR = Path(__file__).parent
DATA_DIR = DETECT_DIR / "data"


def _find(filename: str) -> Optional[Path]:
    for base in (DATA_DIR, DETECT_DIR):
        p = base / filename
        if p.exists():
            return p
    return None


def load_json(filename: str, default: Any = None) -> Any:
    p = _find(filename)
    if p is None:
        return default
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return default


def load_categories() -> Dict[str, List[str]]:
    """categories_clean.json: {category: [key]}. Возвращает key -> [cat]."""
    raw = load_json("categories_clean.json", default={})
    if not isinstance(raw, dict):
        return {}
    result: Dict[str, List[str]] = {}
    for cat, keys in raw.items():
        if not isinstance(keys, list):
            continue
        for k in keys:
            result.setdefault(str(k), []).append(str(cat))
    return result


def load_potions_enchanted() -> Dict[str, List[Dict[str, Any]]]:
    raw = load_json("potions_enchanted_ru.json", default={})
    if not isinstance(raw, dict):
        return {"potions": [], "enchanted": []}
    return {
        "potions": raw.get("potions") or [],
        "enchanted": raw.get("enchanted") or [],
    }