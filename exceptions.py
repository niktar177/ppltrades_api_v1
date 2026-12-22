"""Иерархия исключений библиотеки.

Все ошибки наследуются от PPLTradesError — можно ловить одним except.
HTTP-ошибки содержат status и body ответа (если удалось разобрать).
"""


class PPLTradesError(Exception):
    """Базовое исключение для всех ошибок библиотеки."""


class HttpError(PPLTradesError):
    """Ошибка HTTP-уровня (неожиданный статус).

    Атрибуты:
        status: HTTP-код ответа.
        body:   разобранное тело ответа (dict) или строка, если не JSON.
    """
    def __init__(self, status: int, message: str, body=None):
        super().__init__(f"HTTP {status}: {message}")
        self.status = status
        self.body = body


class BadRequestError(HttpError):
    """400 / 422 — неверные параметры запроса."""


class AuthenticationError(HttpError):
    """401 — ключ не передан или недействителен."""


class ForbiddenError(HttpError):
    """403 — права ключа не покрывают действие."""


class NotFoundError(HttpError):
    """404 — путь или функция недоступны."""


class ConflictError(HttpError):
    """409 — конфликт состояния (например, активная заявка)."""


class UnsupportedMediaTypeError(HttpError):
    """415 — сервер ожидал Content-Type: application/json."""


class RateLimitError(HttpError):
    """429 — превышен лимит запросов.

    Атрибут retry_after — секунды из заголовка Retry-After, если он был.
    """
    def __init__(self, status: int, message: str, retry_after=None, body=None):
        super().__init__(status, message, body)
        self.retry_after = retry_after


class ServerError(HttpError):
    """5xx — проблема на стороне сервера."""


class NetworkError(PPLTradesError):
    """Сетевая ошибка / таймаут. Можно безопасно повторять."""


class RetryExhaustedError(PPLTradesError):
    """Повторы исчерпаны (max_retries)."""


class ObservationError(PPLTradesError):
    """Ошибка формирования/отправки наблюдений."""


class WalletError(PPLTradesError):
    """Ошибка операции кошелька."""