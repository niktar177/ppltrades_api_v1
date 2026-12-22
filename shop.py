"""Приватный API магазина: /v1/api/shop и события."""

from typing import Any, Dict, Iterator, Optional

from .exceptions import AuthenticationError
from .http import HttpClient
from .models import Event, EventsResponse


def _to_event(raw: dict) -> Event:
    return Event(
        id=raw.get("id", 0),
        ts=raw.get("ts", 0),
        kind=raw.get("kind", ""),
        key=raw.get("key", ""),
        world=raw.get("world", ""),
        dimension=raw.get("dimension", ""),
        x=int(raw.get("x", 0)),
        y=int(raw.get("y", 0)),
        z=int(raw.get("z", 0)),
        quantity=raw.get("quantity"),
        revenue=raw.get("revenue"),
        estimated=raw.get("estimated"),
        delivered=raw.get("delivered"),
        remaining=raw.get("remaining"),
        raw=raw,
    )


class ShopAPI:
    """Обёртка над /v1/api/shop, /shop/events, /shop/events/ack, /shop/barrels/remove.

    Требует право shop:read (или events:read / events:ack / barrels:remove
    для соответствующих методов).
    """

    def __init__(self, http: HttpClient, key: Optional[str]):
        self.http = http
        self.key = key

    def _auth(self) -> str:
        if not self.key:
            raise AuthenticationError(0, "Требуется api_key с правом shop:read")
        return self.key

    def get_shop(self) -> Dict[str, Any]:
        """Свои бочки, totals, history (<=5000 продаж за 30 дней), unread.

        Внимание: поле barrel в history — это индекс в barrels ЭТОГО ответа.
        Не используйте его между запросами; сохраняйте координаты.
        """
        return self.http.request("GET", "/v1/api/shop", auth=True, bearer=self._auth())

    def get_events(
        self,
        after: int = 0,
        limit: int = 50,
        unread: bool = False,
    ) -> EventsResponse:
        """События магазина. after — исключительная нижняя граница id.

        unread=True: сначала старые непрочитанные (удобно для пагинации).
        unread=False: сначала новые (включая уже прочитанные).
        """
        params: Dict[str, Any] = {"after": after, "limit": limit}
        if unread:
            params["unread"] = "true"
        data = self.http.request(
            "GET", "/v1/api/shop/events",
            params=params, auth=True, bearer=self._auth(),
        )
        return EventsResponse(
            events=[_to_event(e) for e in (data.get("events") or [])],
            tracked=data.get("tracked"),
            unread=data.get("unread"),
        )

    def iter_events(
        self,
        unread: bool = True,
        limit: int = 200,
    ) -> Iterator[Event]:
        """Итератор событий с автопагинацией.

        Для корректной пагинации рекомендуется unread=True (сервер
        отдаёт старые непрочитанные первыми, id растёт). При unread=False
        возвращается только одна страница (новые первыми).
        """
        after = 0
        while True:
            page = self.get_events(after=after, limit=limit, unread=unread)
            if not page.events:
                break
            for ev in page.events:
                yield ev
            if not unread:
                break
            after = page.events[-1].id
            if len(page.events) < limit:
                break

    def ack(self, up_to: int) -> int:
        """Подтвердить ВСЕ события аккаунта с id <= up_to.

        ВНИМАНИЕ: подтверждает чужие для вашего бота события тоже —
        это общая очередь аккаунта. Если вы бот, не мешайте моду:
        храните обработанные id сами и не вызывайте ack.
        """
        data = self.http.request(
            "POST", "/v1/api/shop/events/ack",
            body={"upTo": up_to},
            auth=True, bearer=self._auth(),
        )
        return int(data.get("acked", 0))

    def remove_barrel(
        self, world: str, dimension: str, x: int, y: int, z: int,
    ) -> bool:
        """Снять бочку с отслеживания (блок в мире не меняется)."""
        data = self.http.request(
            "POST", "/v1/api/shop/barrels/remove",
            body={"world": world, "dimension": dimension, "x": x, "y": y, "z": z},
            auth=True, bearer=self._auth(),
        )
        return bool(data.get("removed"))