"""Shared building blocks for carrier clients."""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

import aiohttp

from .models import ParcelStatus, TrackingResult

DEFAULT_TZ = ZoneInfo("Europe/Copenhagen")
REQUEST_TIMEOUT = aiohttp.ClientTimeout(total=30)


class TrackingError(Exception):
    """Generic error while talking to a carrier."""


class AuthenticationError(TrackingError):
    """The carrier rejected our credentials."""


class NotConfiguredError(TrackingError):
    """The carrier needs credentials that are not configured."""


def parse_time(value: Any) -> datetime | None:
    """Parse an ISO-ish timestamp; naive values are assumed to be Danish time."""
    if not value or not isinstance(value, str):
        return None
    text = value.strip().replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=DEFAULT_TZ)
    return parsed


def newest_first(events: list) -> list:
    """Sort events newest first; events without a time go last (stable)."""
    return sorted(
        events,
        key=lambda e: (e.time is not None, e.time.timestamp() if e.time else 0.0),
        reverse=True,
    )


def status_from_keywords(text: str | None) -> ParcelStatus:
    """Best-effort status from a free-text description (da/en/no/sv).

    Used as a fallback when a carrier gives no structured status code.
    """
    if not text:
        return ParcelStatus.UNKNOWN
    t = text.lower()
    rules: list[tuple[tuple[str, ...], ParcelStatus]] = [
        (("returned", "retur", "return to sender", "returneret"), ParcelStatus.RETURNED),
        # Negations must be checked before "delivered"/"leveret".
        (("not delivered", "ikke leveret", "ikke levert", "kunne ikke", "could not", "failed", "forsinket", "delayed", "exception"), ParcelStatus.EXCEPTION),
        (("delivered", "leveret", "udleveret", "levert", "utlevert", "utlämnad", "afhentet"), ParcelStatus.DELIVERED),
        (("ready for pickup", "klar til afhentning", "kan afhentes", "pakkeshop", "parcelshop", "pakkeboks", "klar til henting"), ParcelStatus.READY_FOR_PICKUP),
        (("out for delivery", "ude til levering", "på vej ud", "under udbringning", "ute for levering", "lastet for levering"), ParcelStatus.OUT_FOR_DELIVERY),
        (("in transit", "undervejs", "på vej", "transport", "sorteret", "sorted", "terminal", "hub", "ankommet", "arrived", "afsendt", "departed"), ParcelStatus.IN_TRANSIT),
        (("registered", "registreret", "info received", "electronic", "elektronisk", "oprettet", "data received", "forhåndsmeldt"), ParcelStatus.REGISTERED),
    ]
    for words, status in rules:
        if any(w in t for w in words):
            return status
    return ParcelStatus.UNKNOWN


class Carrier(ABC):
    """Base class for a carrier client."""

    #: Short machine name, e.g. ``"postnord"``.
    key: str
    #: Human readable name.
    name: str
    #: Public tracking page; ``{number}`` is replaced with the tracking number.
    tracking_url: str

    def __init__(self, session: aiohttp.ClientSession, language: str = "da") -> None:
        self._session = session
        self._language = language

    @property
    def is_configured(self) -> bool:
        """Return True when the carrier has what it needs to make requests."""
        return True

    def public_url(self, tracking_number: str) -> str:
        return self.tracking_url.format(number=tracking_number)

    async def track(self, tracking_number: str) -> TrackingResult:
        """Look up a parcel. Raises :class:`TrackingError` on failure."""
        if not self.is_configured:
            raise NotConfiguredError(f"{self.name} mangler API-nøgle")
        try:
            data = await self._fetch(tracking_number)
        except aiohttp.ClientError as err:
            raise TrackingError(f"{self.name}: {err}") from err
        except TimeoutError as err:
            raise TrackingError(f"{self.name}: timeout") from err
        except ValueError as err:  # invalid JSON (e.g. an HTML error page)
            raise TrackingError(f"{self.name}: uventet svar") from err
        return self.parse(tracking_number, data)

    async def _get_json(
        self,
        url: str,
        *,
        params: dict[str, str] | None = None,
        headers: dict[str, str] | None = None,
        not_found_status: tuple[int, ...] = (404,),
        allow_redirects: bool = True,
    ) -> Any:
        async with self._session.get(
            url,
            params=params,
            headers=headers,
            timeout=REQUEST_TIMEOUT,
            allow_redirects=allow_redirects,
        ) as resp:
            if resp.status in (401, 403):
                raise AuthenticationError(f"{self.name}: adgang nægtet ({resp.status})")
            if resp.status in not_found_status:
                return None
            if 300 <= resp.status < 400:
                raise TrackingError(
                    f"{self.name}: omdirigeret ({resp.status}) - API'et kræver muligvis registrering"
                )
            if resp.status >= 400:
                raise TrackingError(f"{self.name}: HTTP {resp.status}")
            return await resp.json(content_type=None)

    @abstractmethod
    async def _fetch(self, tracking_number: str) -> Any:
        """Fetch raw data for a tracking number (``None`` if not found)."""

    @abstractmethod
    def parse(self, tracking_number: str, data: Any) -> TrackingResult:
        """Turn raw carrier data into a :class:`TrackingResult`."""

    def not_found(self, tracking_number: str) -> TrackingResult:
        return TrackingResult(
            tracking_number=tracking_number,
            carrier=self.key,
            status=ParcelStatus.NOT_FOUND,
            status_text="Ikke fundet endnu",
        )
