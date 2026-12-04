"""PostNord Track & Trace (shipment v5).

API key: free from https://developer.postnord.com (create an app, subscribe to
"Track and Trace"). Docs: developer.postnord.com -> Shipment -> Track and Trace.
"""

from __future__ import annotations

from typing import Any

from .base import Carrier, newest_first, parse_time, status_from_keywords
from .models import ParcelStatus, TrackingEvent, TrackingResult

API_URL = "https://api2.postnord.com/rest/shipment/v5/trackandtrace/findByIdentifier.json"

STATUS_MAP: dict[str, ParcelStatus] = {
    "CREATED": ParcelStatus.REGISTERED,
    "INFORMED": ParcelStatus.REGISTERED,
    "EN_ROUTE": ParcelStatus.IN_TRANSIT,
    "AVAILABLE_FOR_DELIVERY": ParcelStatus.READY_FOR_PICKUP,
    "DELIVERED": ParcelStatus.DELIVERED,
    "RETURNED": ParcelStatus.RETURNED,
    "DELAYED": ParcelStatus.EXCEPTION,
    "EXPECTED_DELAY": ParcelStatus.EXCEPTION,
    "DELIVERY_IMPOSSIBLE": ParcelStatus.EXCEPTION,
    "DELIVERY_REFUSED": ParcelStatus.EXCEPTION,
    "STOPPED": ParcelStatus.EXCEPTION,
}


class PostNord(Carrier):
    key = "postnord"
    name = "PostNord"
    tracking_url = "https://tracking.postnord.com/da/?id={number}"

    def __init__(self, session, language: str = "da", api_key: str | None = None) -> None:
        super().__init__(session, language)
        self._api_key = api_key

    @property
    def is_configured(self) -> bool:
        return bool(self._api_key)

    async def _fetch(self, tracking_number: str) -> Any:
        return await self._get_json(
            API_URL,
            params={
                "apikey": self._api_key or "",
                "id": tracking_number,
                "locale": self._language,
            },
        )

    def parse(self, tracking_number: str, data: Any) -> TrackingResult:
        shipments = ((data or {}).get("TrackingInformationResponse") or {}).get("shipments") or []
        if not shipments:
            return self.not_found(tracking_number)
        shipment: dict[str, Any] = shipments[0]

        events: list[TrackingEvent] = []
        for item in shipment.get("items") or []:
            for ev in item.get("events") or []:
                loc = ev.get("location") or {}
                events.append(
                    TrackingEvent(
                        time=parse_time(ev.get("eventTime")),
                        description=(ev.get("eventDescription") or "").strip(),
                        location=loc.get("displayName") or loc.get("name") or loc.get("city"),
                    )
                )
        events = newest_first(events)

        status_text_obj = shipment.get("statusText") or {}
        status_text = status_text_obj.get("header") or status_text_obj.get("body")
        raw_status = (shipment.get("status") or "").upper()
        status = STATUS_MAP.get(raw_status)
        if status is None or status is ParcelStatus.IN_TRANSIT:
            # EN_ROUTE covers "out for delivery" too; look at the text for detail.
            latest = events[0].description if events else None
            guessed = status_from_keywords(latest) if latest else ParcelStatus.UNKNOWN
            if status is None:
                status = guessed if guessed is not ParcelStatus.UNKNOWN else status_from_keywords(status_text)
            elif guessed is ParcelStatus.OUT_FOR_DELIVERY:
                status = guessed

        delivery_point = shipment.get("deliveryPoint") or {}
        estimated = (
            parse_time(shipment.get("estimatedTimeOfArrival"))
            or parse_time(status_text_obj.get("estimatedTimeOfArrival"))
        )

        return TrackingResult(
            tracking_number=tracking_number,
            carrier=self.key,
            status=status or ParcelStatus.UNKNOWN,
            status_text=status_text,
            sender=(shipment.get("consignor") or {}).get("name"),
            estimated_delivery=estimated,
            delivered_at=parse_time(shipment.get("deliveryDate")) if status is ParcelStatus.DELIVERED else None,
            pickup_location=delivery_point.get("displayName") or delivery_point.get("name"),
            events=events,
        )
