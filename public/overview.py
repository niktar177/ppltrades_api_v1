"""Публичные сводки и каталог игроков."""

from ..http import HttpClient


def get_overview(http: HttpClient) -> dict:
    """Сводка рынка."""
    return http.request("GET", "/v1/overview")


def get_stats(http: HttpClient) -> dict:
    """Статистика рынка."""
    return http.request("GET", "/v1/stats")


def get_players(http: HttpClient) -> dict:
    """Публичный каталог игроков (если включён сервером)."""
    return http.request("GET", "/v1/players")


def get_player(http: HttpClient, nick: str) -> dict:
    """Профиль игрока (если включён сервером)."""
    return http.request("GET", f"/v1/players/{nick}")