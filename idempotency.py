"""Идемпотентные идентификаторы и их хранилище.

Принцип: ID сохраняется ДО отправки и не меняется при повторе.
Сервер помнит requestId кошелька и observationId (7 дней) — поэтому
повтор с тем же ID безопасен и не создаёт дубль.
"""

import json
import os
import uuid
from typing import Dict, Optional


def new_request_id() -> str:
    """32 lowercase hex — для POST кошелька."""
    return uuid.uuid4().hex


def new_observation_id_simple() -> str:
    """Простой observationId: UUID без дефисов (32 hex)."""
    return uuid.uuid4().hex


def new_observation_id_v3(window: str, nonce: Optional[str] = None) -> str:
    """ID по протоколу v3: 'v3-' + window[:8] + nonce + window[8:].

    nonce — 32 случайных lowercase hex (генерируется, если не передан).
    """
    if nonce is None:
        nonce = uuid.uuid4().hex
    return f"v3-{window[:8]}{nonce}{window[8:]}"


def new_capture_clock() -> str:
    """captureClock — 32 hex, случайный на запуск клиента (для v3)."""
    return uuid.uuid4().hex


class RequestIdStore:
    """Хранит requestId до подтверждения операции.

    Использование:
        store = RequestIdStore(path="~/.ppltrades_ops.json")
        c.wallet.id_store = store
        c.wallet.request_withdrawal(2)
        # при обрыве повторите вызов — ID будет тот же, дубля не возникнет
    """

    def __init__(self, path: Optional[str] = None):
        self.path = os.path.expanduser(path) if path else None
        self._pending: Dict[str, str] = {}
        if self.path and os.path.exists(self.path):
            try:
                with open(self.path, "r", encoding="utf-8") as f:
                    self._pending = json.load(f)
            except Exception:
                self._pending = {}

    def begin(self, key: str) -> str:
        """Вернуть существующий ID для key или сгенерировать новый."""
        if key in self._pending:
            return self._pending[key]
        rid = new_request_id()
        self._pending[key] = rid
        self._flush()
        return rid

    def finish(self, key: str) -> None:
        """Успешная операция — забыть ID, чтобы следующая получила новый."""
        if key in self._pending:
            del self._pending[key]
            self._flush()

    def _flush(self) -> None:
        if not self.path:
            return
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(self._pending, f)