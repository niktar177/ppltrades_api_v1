"""Сборка URL: кодирование параметров и query-строки.

По документации значения параметров нужно URL-кодировать — иначе
символы вроде '@' или кириллицы сломают запрос.
"""

from typing import Any, Dict, Optional
from urllib.parse import quote


def encode_param(value: Any) -> str:
    """URL-кодировать значение параметра (включая '/', '@', пробелы)."""
    return quote(str(value), safe="")


def build_query(params: Optional[Dict[str, Any]]) -> str:
    """Собрать '?a=1&b=2' из словаря. None-значения пропускаются.

    bool превращаются в 'true'/'false' — как ждёт сервер.
    """
    if not params:
        return ""
    parts = []
    for k, v in params.items():
        if v is None:
            continue
        if isinstance(v, bool):
            v = "true" if v else "false"
        parts.append(f"{quote(str(k))}={encode_param(v)}")
    return "?" + "&".join(parts) if parts else ""