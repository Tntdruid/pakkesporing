"""Carrier-neutral data models for Pakkesporing.

This module (and the rest of the ``api`` package) has no Home Assistant
dependencies so it can be unit tested on its own.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum


class ParcelStatus(StrEnum):
    """Normalised parcel status shared by all carriers."""

    UNKNOWN = "unknown"
    REGISTERED = "registered"
    IN_TRANSIT = "in_transit"
    OUT_FOR_DELIVERY = "out_for_delivery"
    READY_FOR_PICKUP = "ready_for_pickup"
    DELIVERED = "delivered"
    RETURNED = "returned"
    EXCEPTION = "exception"
    NOT_FOUND = "not_found"

    @property
    def is_final(self) -> bool:
        """Return True when the parcel will not change any more."""
        return self in (ParcelStatus.DELIVERED, ParcelStatus.RETURNED)


@dataclass(slots=True)
class TrackingEvent:
    """A single scan/event in the parcel history."""

    time: datetime | None
    description: str
    location: str | None = None

    def as_dict(self) -> dict[str, str | None]:
        return {
            "time": self.time.isoformat() if self.time else None,
            "description": self.description,
            "location": self.location,
        }


@dataclass(slots=True)
class TrackingResult:
    """The result of looking up one parcel at a carrier."""

    tracking_number: str
    carrier: str
    status: ParcelStatus
    status_text: str | None = None
    sender: str | None = None
    estimated_delivery: datetime | None = None
    delivered_at: datetime | None = None
    pickup_location: str | None = None
    events: list[TrackingEvent] = field(default_factory=list)

    @property
    def latest_event(self) -> TrackingEvent | None:
        """Return the newest event, if any."""
        dated = [e for e in self.events if e.time is not None]
        if dated:
            return max(dated, key=lambda e: e.time)  # type: ignore[arg-type,return-value]
        return self.events[0] if self.events else None
