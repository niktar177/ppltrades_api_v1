"""Кошелёк: /v1/api/wallet, deposit-notices, withdrawals.

Требует соответствующих прав: wallet:read, wallet:deposit, wallet:withdraw.
"""

from typing import Any, Dict, Optional

from .exceptions import AuthenticationError, WalletError
from .http import HttpClient
from .idempotency import RequestIdStore, new_request_id
from .models import WalletDiamonds, WalletResponse, Withdrawal


class WalletAPI:
    """Обёртка над кошельком.

    id_store (опционально): RequestIdStore, который хранит requestId до
    подтверждения. Если передан, повторный вызов с теми же (path, diamonds)
    после сбоя использует тот же requestId — дубля не возникнет.
    """

    def __init__(
        self,
        http: HttpClient,
        key: Optional[str],
        id_store: Optional[RequestIdStore] = None,
    ):
        self.http = http
        self.key = key
        self.id_store = id_store

    def _auth(self) -> str:
        if not self.key:
            raise AuthenticationError(0, "Требуется api_key с правом wallet:read")
        return self.key

    def get_wallet(self) -> WalletResponse:
        """Баланс, заявки, история. Делите available/reserved на units_per_diamond."""
        data = self.http.request("GET", "/v1/api/wallet", auth=True, bearer=self._auth())
        d = data.get("diamonds") or {}
        diamonds = WalletDiamonds(
            available=d.get("available", 0),
            reserved=d.get("reserved", 0),
            withdrawable_diamonds=d.get("withdrawableDiamonds", 0),
        )
        withdrawals = [
            Withdrawal(
                id=w.get("id", ""),
                request_id=w.get("requestId", ""),
                diamonds=w.get("diamonds", 0),
                status=w.get("status", ""),
            )
            for w in (data.get("withdrawals") or [])
        ]
        active_raw = data.get("withdrawal")
        active = None
        if active_raw:
            active = Withdrawal(
                id=active_raw.get("id", ""),
                request_id=active_raw.get("requestId", ""),
                diamonds=active_raw.get("diamonds", 0),
                status=active_raw.get("status", ""),
            )
        return WalletResponse(
            uuid=data.get("uuid", ""),
            units_per_diamond=data.get("unitsPerDiamond", 1),
            diamonds=diamonds,
            withdrawals=withdrawals,
            withdrawal=active,
            history=list(data.get("history") or []),
            history_cursor=data.get("historyCursor"),
        )

    def notice_deposit(self, diamonds: int, request_id: Optional[str] = None) -> Dict[str, Any]:
        """Сообщить офису о внесении алмазов. НЕ пополняет баланс."""
        return self._post_wallet("/v1/api/wallet/deposit-notices", diamonds, request_id)

    def request_withdrawal(self, diamonds: int, request_id: Optional[str] = None) -> Dict[str, Any]:
        """Создать заявку на выдачу (резерв средств). Пока активна — вторая невозможна."""
        return self._post_wallet("/v1/api/wallet/withdrawals", diamonds, request_id)

    def _post_wallet(
        self, path: str, diamonds: int, request_id: Optional[str],
    ) -> Dict[str, Any]:
        if not isinstance(diamonds, int) or diamonds <= 0:
            raise WalletError("diamonds должно быть положительным целым числом")
        store_key = f"{path}:{diamonds}"
        if request_id is None:
            if self.id_store is not None:
                request_id = self.id_store.begin(store_key)
            else:
                request_id = new_request_id()
        body = {"requestId": request_id, "diamonds": diamonds}
        data = self.http.request("POST", path, body=body, auth=True, bearer=self._auth())
        if self.id_store is not None:
            self.id_store.finish(store_key)
        return data