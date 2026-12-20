"""Bring Tracking API v2.

Requires a free Mybring account. Create an API key at
https://www.mybring.com/useradmin/account/settings/api and use the account
e-mail as "API user". Docs: https://developer.bring.com/api/tracking/
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from .base import DEFAULT_TZ, Carrier, newest_first, parse_time, status_from_keywords
from .models import ParcelStatus, TrackingEvent, TrackingResult

API_URL = "https://api.bring.com/tracking/api/v2/tracking.json"
CLIENT_URL = "http://homeassistant.local"

STATUS_MAP: dict[str, ParcelStatus] = {
    "PRE_NOTIFIED": ParcelStatus.REGISTERED,
    "NOTIFICATION_SENT": ParcelStatus.REGISTERED,
    "IN_TRANSIT": ParcelStatus.IN_TRANSIT,
    "HANDED_IN": ParcelStatus.IN_TRANSIT,
    "TRANSPORT_TO_RECIPIENT": ParcelStatus.OUT_FOR_DELIVERY,
    "READY_FOR_PICKUP": ParcelStatus.READY_FOR_PICKUP,
    "DELIVERED": ParcelStatus.DELIVERED,
    "DELIVERED_SENDER": ParcelStatus.RETURNED,
    "RETURN": ParcelStatus.RETURNED,
    "ATTEMPTED_DELIVERY": ParcelStatus.EXCEPTION,
    "DEVIATION": ParcelStatus.EXCEPTION,
}


class _Pair:
    __slots__ = ("event", "status")

    def __init__(self, event: TrackingEvent, status: str) -> None:
        self.event, self.status = event, status

    @property
    def time(self) -> datetime | None:
        return self.event.time


def _event_time(ev: dict[str, Any]) -> datetime | None:
    parsed = parse_time(ev.get("dateIso"))
    if parsed:
        return parsed
    date, time = ev.get("displayDate"), ev.get("displayTime")
    if date:
        for fmt in ("%d.%m.%Y %H:%M", "%d.%m.%Y"):
            try:
                return datetime.strptime(f"{date} {time}".strip() if time else date, fmt).replace(tzinfo=DEFAULT_TZ)
            except ValueError:
                continue
    return None


class Bring(Carrier):
    key = "bring"
    name = "Bring"
    tracking_url = "https://tracking.bring.dk/tracking/{number}"

    def __init__(
        self,
        session,
        language: str = "da",
        api_uid: str | None = None,
        api_key: str | None = None,
    ) -> None:
        super().__init__(session, language)
        self._api_uid = api_uid
        self._api_key = api_key

    @property
    def is_configured(self) -> bool:
        return bool(self._api_uid and self._api_key)

    async def _fetch(self, tracking_number: str) -> Any:
        return await self._get_json(
            API_URL,
            params={"q": tracking_number, "lang": self._language},
            headers={
                "X-Mybring-API-Uid": self._api_uid or "",
                "X-Mybring-API-Key": self._api_key or "",
                "X-Bring-Client-URL": CLIENT_URL,
                "Accept": "application/json",
            },
        )

    def parse(self, tracking_number: str, data: Any) -> TrackingResult:
        consignments = (data or {}).get("consignmentSet") or []
        if not consignments or consignments[0].get("error"):
            return self.not_found(tracking_number)
        consignment = consignments[0]
        packages = consignment.get("packageSet") or []
        package = next(
            (p for p in packages if p.get("packageNumber") == tracking_number),
            packages[0] if packages else {},
        )

        events: list[TrackingEvent] = []
        raw_statuses: list[str] = []
        for ev in package.get("eventSet") or []:
            if ev.get("insignificant"):
                continue
            location = ", ".join(x for x in (ev.get("postalCode"), ev.get("city")) if x) or None
            events.append(
                TrackingEvent(
                    time=_event_time(ev),
                    description=(ev.get("description") or "").strip(),
                    location=location,
                )
            )
            raw_statuses.append((ev.get("status") or "").upper())
        # Bring returns newest first; keep that but make sure.
        pairs = newest_first([_Pair(e, s) for e, s in zip(events, raw_statuses)])
        events = [p.event for p in pairs]
        raw_statuses = [p.status for p in pairs]

        status = STATUS_MAP.get(raw_statuses[0]) if raw_statuses else None
        status_text = package.get("statusDescription") or (events[0].description if events else None)
        if status is None:
            status = status_from_keywords(status_text)

        estimated = parse_time(package.get("dateOfEstimatedDelivery"))
        span = package.get("estimatedTimeSpanOfDelivery") or {}
        if not estimated:
            estimated = parse_time(span.get("startTime"))

        delivered_at = events[0].time if status is ParcelStatus.DELIVERED and events else None

        return TrackingResult(
            tracking_number=tracking_number,
            carrier=self.key,
            status=status,
            status_text=status_text or None,
            sender=consignment.get("senderName"),
            estimated_delivery=estimated,
            delivered_at=delivered_at,
            pickup_location=package.get("expectedPickupUnitName"),
            events=events,
        )
