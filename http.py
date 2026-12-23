"""Низкоуровневый HTTP-клиент: отправка, разбор статуса, ретраи.

Единственное место, где используется urllib. Возвращает разобранный JSON.
Порядок: сначала HTTP-статус, потом разбор тела — как требует документация.
"""

import json as _json
import socket
import time
import urllib.error
import urllib.request
from typing import Any, Dict, Optional

from .config import ClientConfig
from .exceptions import (
    BadRequestError, AuthenticationError, ForbiddenError, NotFoundError,
    ConflictError, UnsupportedMediaTypeError, RateLimitError, ServerError,
    NetworkError, RetryExhaustedError,
)
from .ratelimit import RateLimiter
from .retry import compute_delay
from .urls import build_query


# 4xx-статусы -> класс исключения (429 и 5xx обрабатываются отдельно).
_STATUS_MAP = {
    400: BadRequestError,
    401: AuthenticationError,
    403: ForbiddenError,
    404: NotFoundError,
    409: ConflictError,
    415: UnsupportedMediaTypeError,
    422: BadRequestError,
}


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # Не пересылаем ключ или тело запроса по адресу из Location.
        return None


class HttpClient:
    """HTTP-обёртка с ретраями, разбором ошибок и клиентским лимитером."""

    def __init__(self, config: ClientConfig):
        self.config = config
        self._opener = urllib.request.build_opener(_NoRedirect())
        self._limiter = RateLimiter(config.rate_limit_per_minute)

    def request(
        self,
        method: str,
        path: str,
        params: Optional[Dict[str, Any]] = None,
        body: Optional[Dict[str, Any]] = None,
        auth: bool = False,
        bearer: Optional[str] = None,
    ) -> Any:
        """Выполнить запрос. Вернуть разобранный JSON (или строку, если тело не JSON)."""
        url = self.config.url(path) + build_query(params)
        data = None
        headers = {
            "User-Agent": self.config.user_agent,
            "Accept": "application/json",
        }
        if body is not None:
            data = _json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        if auth:
            if not bearer:
                raise AuthenticationError(0, "Требуется Bearer-ключ")
            headers["Authorization"] = f"Bearer {bearer}"

        attempt = 0
        while True:
            self._limiter.acquire()
            try:
                return self._do_once(url, method, data, headers)
            except RateLimitError as exc:
                if attempt >= self.config.max_retries:
                    raise RetryExhaustedError(f"Лимит запросов: {exc}") from exc
                wait = exc.retry_after if exc.retry_after is not None else compute_delay(
                    attempt, self.config.backoff_base, self.config.backoff_max
                )
                time.sleep(wait)
            except ServerError as exc:
                if attempt >= self.config.max_retries:
                    raise RetryExhaustedError(f"Сервер: {exc}") from exc
                time.sleep(compute_delay(
                    attempt, self.config.backoff_base, self.config.backoff_max
                ))
            except NetworkError:
                if attempt >= self.config.max_retries:
                    raise
                time.sleep(compute_delay(
                    attempt, self.config.backoff_base, self.config.backoff_max
                ))
            attempt += 1

    def _do_once(self, url, method, data, headers):
        """Один сетевой вызов без повторов. Поднимает типизированные ошибки."""
        req = urllib.request.Request(url, data=data, method=method, headers=headers)
        try:
            with self._opener.open(req, timeout=self.config.timeout) as resp:
                raw = resp.read()
                if not raw:
                    return None
                try:
                    return _json.loads(raw.decode("utf-8"))
                except _json.JSONDecodeError:
                    return raw.decode("utf-8", errors="replace")
        except urllib.error.HTTPError as e:
            with e:
                if 300 <= e.code < 400:
                    raise BadRequestError(e.code, "Перенаправление запрещено. Проверьте base_url") from e
                self._raise_http_error(e)
        except (socket.timeout, TimeoutError) as e:
            raise NetworkError(f"Таймаут: {e}") from e
        except urllib.error.URLError as e:
            raise NetworkError(f"Сетевая ошибка: {e.reason}") from e

    def _raise_http_error(self, e: urllib.error.HTTPError):
        """Преобразовать HTTPError в наше исключение по коду статуса."""
        status = e.code
        try:
            raw = e.read()
        except Exception:
            raw = b""
        body_str = raw.decode("utf-8", errors="replace") if raw else ""
        body = None
        message = body_str or str(status)
        if body_str:
            try:
                parsed = _json.loads(body_str)
                body = parsed
                if isinstance(parsed, dict):
                    message = parsed.get("message") or parsed.get("error") or message
            except _json.JSONDecodeError:
                pass

        if status == 429:
            retry_after = None
            hdr = e.headers.get("Retry-After") if e.headers else None
            if hdr:
                try:
                    retry_after = float(hdr)
                except ValueError:
                    pass
            raise RateLimitError(status, message or "Rate limited",
                                 retry_after=retry_after, body=body)
        if 500 <= status <= 599:
            raise ServerError(status, message or "Server error", body=body)
        cls = _STATUS_MAP.get(status)
        if cls:
            raise cls(status, message, body=body)
        raise BadRequestError(status, message, body=body)
