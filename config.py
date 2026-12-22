"""Конфигурация клиента: хост, таймауты, ретраи, лимит частоты."""

from dataclasses import dataclass


DEFAULT_BASE_URL = "https://ppltrades.pages.dev"


@dataclass
class ClientConfig:
    """Настройки одного PPLTradesClient.

    base_url       — адрес сервера без завершающего '/'.
    timeout        — таймаут HTTP-запроса в секундах.
    max_retries    — сколько раз повторить при 429/5xx/сети.
    backoff_*      — параметры экспоненциальной задержки между повторами.
    rate_limit_per_minute — клиентский token-bucket (не заменяет серверный лимит).
    """
    base_url: str = DEFAULT_BASE_URL
    timeout: float = 30.0
    user_agent: str = "ppltrades-python/0.2"
    max_retries: int = 5
    backoff_base: float = 1.0
    backoff_max: float = 60.0
    rate_limit_per_minute: int = 120

    def url(self, path: str) -> str:
        """Склеить базовый адрес и путь, не допустив двойного '/'."""
        return self.base_url.rstrip("/") + path