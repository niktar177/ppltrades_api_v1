"""Клиентский ограничитель частоты (token bucket).

Сервер считает запросы сам — это лишь вежливость, чтобы не получать 429
при массовых запросах. Потокобезопасен.
"""

import threading
import time


class RateLimiter:
    """Token bucket: capacity токенов, пополняется со скоростью capacity/60 в секунду."""

    def __init__(self, per_minute: int):
        self.capacity = max(1, per_minute)
        self.tokens = float(self.capacity)
        self.fill_rate = self.capacity / 60.0
        self.last = time.monotonic()
        self.lock = threading.Lock()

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