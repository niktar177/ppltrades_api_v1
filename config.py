"""Конфигурация клиента: хост, таймауты, ретраи, лимит частоты."""

from dataclasses import dataclass
from urllib.parse import urlsplit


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

    def __post_init__(self) -> None:
        self._checked_base_url()

    def _checked_base_url(self) -> str:
        base = self.base_url
        if not isinstance(base, str) or any(c.isspace() or ord(c) < 32 for c in base):
            raise ValueError("Некорректный base_url")
        parsed = urlsplit(base)
        if (parsed.scheme != "https" or not parsed.hostname or parsed.username is not None
                or "\\" in base or "?" in base or "#" in base or parsed.port == 0):
            raise ValueError("Некорректный base_url: укажите https://хост[:порт][/путь]")
        return base.rstrip("/")

    def url(self, path: str) -> str:
        """Склеить базовый адрес и путь, не допустив двойного '/'."""
        # Конфигурацию можно изменить после создания клиента.
        if not path.startswith("/") or path.startswith("//"):
            raise ValueError("Путь API должен начинаться с одного '/'")
        return self._checked_base_url() + path
