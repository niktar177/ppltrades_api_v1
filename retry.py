"""Логика повторов с экспоненциальной задержкой и джиттером.

Джиттер нужен, чтобы несколько клиентов не долбили сервер синхронно.
"""

import random


def compute_delay(attempt: int, base: float, maximum: float) -> float:
    """Задержка перед повтором номер attempt (0-based).

    Формула: min(max, base * 2^attempt) * случайный коэффициент 0.5–1.0.
    """
    delay = min(maximum, base * (2 ** attempt))
    return delay * (0.5 + random.random() * 0.5)