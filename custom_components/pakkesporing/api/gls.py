"""GLS (experimental).

Uses the JSON endpoint behind GLS' public track & trace page. It is not an
official API: GLS has started redirecting some of these requests to an API
registration page, so it may stop working without notice. Failures are
reported as errors on the parcel instead of crashing the integration.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from .base import DEFAULT_TZ, Carrier, newest_first, status_from_keywords
from .models import ParcelStatus, TrackingEvent, TrackingResult

API_URL = "https://gls-group.eu/app/service/open/rest/{country}/{language}/rstt001"

STATUS_MAP: dict[str, ParcelStatus] = {
    "PREADVICE": ParcelStatus.REGISTERED,
    "INTRANSIT": ParcelStatus.IN_TRANSIT,
    "INWAREHOUSE": ParcelStatus.IN_TRANSIT,
    "INDELIVERY": ParcelStatus.OUT_FOR_DELIVERY,
    "DELIVEREDPS": ParcelStatus.READY_FOR_PICKUP,
    "DELIVERED": ParcelStatus.DELIVERED,
    "NOTDELIVERED": ParcelStatus.EXCEPTION,
    "CANCELED": ParcelStatus.EXCEPTION,
    "FINAL": ParcelStatus.DELIVERED,
}


def _gls_time(date: str | None, time: str | None) -> datetime | None:
    if not date:
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d", "%d.%m.%Y %H:%M:%S", "%d.%m.%Y"):
        try:
            text = f"{date} {time}".strip() if time and " " in fmt else date
            return datetime.strptime(text, fmt).replace(tzinfo=DEFAULT_TZ)
        except ValueError:
            continue
    return None


class GLS(Carrier):
    key = "gls"
    name = "GLS"
    tracking_url = "https://gls-group.com/DK/da/find-pakke?match={number}"

    def __init__(self, session, language: str = "da", country: str = "DK") -> None:
        super().__init__(session, language)
        self._country = country

    async def _fetch(self, tracking_number: str) -> Any:
        return await self._get_json(
            API_URL.format(country=self._country, language=self._language),
            params={"match": tracking_number},
            headers={"Accept": "application/json"},
            # A redirect means GLS wants API registration: report, don't follow.
            allow_redirects=False,
        )

    def parse(self, tracking_number: str, data: Any) -> TrackingResult:
        units = (data or {}).get("tuStatus") or []
        if not units:
            return self.not_found(tracking_number)
        unit: dict[str, Any] = units[0]

        events: list[TrackingEvent] = []
        for ev in unit.get("history") or []:
            addr = ev.get("address") or {}
            location = ", ".join(x for x in (addr.get("city"), addr.get("countryName")) if x) or None
            events.append(
                TrackingEvent(
                    time=_gls_time(ev.get("date"), ev.get("time")),
                    description=(ev.get("evtDscr") or "").strip(),
                    location=location,
                )
            )
        events = newest_first(events)

        progress = unit.get("progressBar") or {}
        raw = (progress.get("statusInfo") or "").upper()
        status_text = progress.get("statusText") or (events[0].description if events else None)
        status = STATUS_MAP.get(raw) or status_from_keywords(status_text)

        delivered_at = events[0].time if status is ParcelStatus.DELIVERED and events else None

        return TrackingResult(
            tracking_number=tracking_number,
            carrier=self.key,
            status=status,
            status_text=status_text,
            sender=None,
            estimated_delivery=None,
            delivered_at=delivered_at,
            pickup_location=None,
            events=events,
        )
