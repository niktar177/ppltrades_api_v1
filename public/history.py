"""Публичные /v1/history и /v1/analysis."""

from typing import Optional

from ..http import HttpClient


def get_history(
    http: HttpClient,
    key: str,
    range_: str = "week",
    resolution: Optional[str] = None,
) -> dict:
    """История цен. range_: day / week / month.

    resolution='updates' — вернуть отдельные обновления, а не агрегат.
    """
    params = {"key": key, "range": range_}
    if resolution:
        params["resolution"] = resolution
    return http.request("GET", "/v1/history", params=params)


def get_analysis(http: HttpClient, key: str) -> dict:
    """Готовая аналитика по товару от сервера."""
    return http.request("GET", "/v1/analysis", params={"key": key})