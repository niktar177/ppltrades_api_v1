"""Отправка наблюдений: /v1/api/observations и /v1/api/observation-window.

Требует право observations:write. Каждый игрок создаёт СВОЙ ключ;
общий секрет в мод встраивать нельзя.
"""

from typing import Any, Dict, List, Optional

from .exceptions import AuthenticationError, ObservationError
from .http import HttpClient
from .models import ObservationOutcome, ObservationReport, ObservationResponse


class ObservationsAPI:
    """Приватный API наблюдений."""

    MAX_REPORTS_PER_REQUEST = 50  # по документации 1..50

    def __init__(self, http: HttpClient, key: Optional[str]):
        self.http = http
        self.key = key

    def _auth(self) -> str:
        if not self.key:
            raise AuthenticationError(0, "Требуется api_key с правом observations:write")
        return self.key

    def get_window(self) -> Dict[str, Any]:
        """Окно для протокола v3: {'ackVersion': 1, 'window': '...'}.

        Окно привязано к игроку и живёт 7 дней. Используйте его для
        new_observation_id_v3(window).
        """
        return self.http.request(
            "GET", "/v1/api/observation-window",
            auth=True, bearer=self._auth(),
        )

    def submit(
        self,
        reports: List[ObservationReport],
        server: Optional[str] = None,
        mod_version: str = "ppltrades-python/0.2",
    ) -> ObservationResponse:
        """Отправить 1–50 отчётов. Вернуть счётчики и outcomes по каждому ID."""
        if not 1 <= len(reports) <= self.MAX_REPORTS_PER_REQUEST:
            raise ObservationError(
                f"reports должен содержать от 1 до {self.MAX_REPORTS_PER_REQUEST} элементов"
            )
        for r in reports:
            if r.capture_clock is not None:
                if r.capture_ms is None:
                    raise ObservationError(
                        f"v3: {r.observation_id} требует capture_ms вместе с capture_clock"
                    )
                if r.age_ms is None and r.captured_at is None:
                    raise ObservationError(
                        f"v3: {r.observation_id} требует age_ms или captured_at"
                    )
            else:
                if r.capture_ms is not None:
                    raise ObservationError(
                        f"{r.observation_id}: capture_ms задан без capture_clock"
                    )
                if r.age_ms is not None:
                    raise ObservationError(
                        f"{r.observation_id}: age_ms задан без capture_clock"
                    )
        body: Dict[str, Any] = {
            "modVersion": mod_version,
            "reports": [r.to_dict() for r in reports],
        }
        if server:
            body["server"] = server
        data = self.http.request(
            "POST", "/v1/api/observations",
            body=body, auth=True, bearer=self._auth(),
        )
        outcomes = [
            ObservationOutcome(
                observation_id=o.get("observationId", ""),
                outcome=o.get("outcome", ""),
                reason=o.get("reason"),
                raw=o,
            )
            for o in (data.get("outcomes") or [])
        ]
        return ObservationResponse(
            accepted=data.get("accepted", 0),
            duplicates=data.get("duplicates", 0),
            unparsed=data.get("unparsed", 0),
            ignored=data.get("ignored", 0),
            ack_version=data.get("ackVersion", 1),
            outcomes=outcomes,
        )


class ObservationQueue:
    """Офлайн-очередь наблюдений с корректной обработкой outcomes.

    Поведение:
      processed/duplicate — удалить из очереди;
      rejected            — удалить (не повторять);
      retry / нет в outcomes — оставить для следующего flush().

    Если у отчёта задан captured_at, возраст (age/ageMs) пересчитается
    автоматически при отправке и каждом повторе.
    """

    def __init__(self, api: ObservationsAPI, server: Optional[str] = None):
        self.api = api
        self.server = server
        self._pending: List[ObservationReport] = []

    def add(self, report: ObservationReport) -> None:
        """Положить отчёт в очередь. ID должен быть уже сгенерирован."""
        self._pending.append(report)

    def __len__(self) -> int:
        return len(self._pending)

    def flush(self) -> List[ObservationOutcome]:
        """Отправить всё, что есть (пачками до 50). Retry-элементы остаются."""
        outcomes: List[ObservationOutcome] = []
        while self._pending:
            batch = self._pending[: self.api.MAX_REPORTS_PER_REQUEST]
            resp = self.api.submit(batch, server=self.server)
            outcomes.extend(resp.outcomes)
            by_id = {o.observation_id: o for o in resp.outcomes}
            retry_present = any(o.outcome == "retry" for o in resp.outcomes)

            before = len(self._pending)
            kept: List[ObservationReport] = []
            for r in self._pending:
                o = by_id.get(r.observation_id)
                if o is None:
                    kept.append(r)              # не в этом батче
                elif o.outcome in ("processed", "duplicate", "rejected"):
                    continue                    # снимаем с очереди
                else:
                    kept.append(r)              # retry — оставляем
            self._pending = kept

            # Нет прогресса (пустые outcomes, всё осталось в очереди) — выходим,
            # иначе цикл уйдёт в бесконечный повторный submit.
            if retry_present or len(self._pending) == before:
                break
        return outcomes