"""Carrier clients for Pakkesporing (no Home Assistant imports here)."""

from __future__ import annotations

import aiohttp

from .base import AuthenticationError, Carrier, NotConfiguredError, TrackingError
from .bring import Bring
from .detect import guess_carriers, normalize
from .gls import GLS
from .models import ParcelStatus, TrackingEvent, TrackingResult
from .postnord import PostNord

CARRIER_NAMES: dict[str, str] = {
    PostNord.key: PostNord.name,
    Bring.key: Bring.name,
    GLS.key: GLS.name,
}


def build_carriers(
    session: aiohttp.ClientSession,
    *,
    language: str = "da",
    postnord_api_key: str | None = None,
    bring_api_uid: str | None = None,
    bring_api_key: str | None = None,
    enable_gls: bool = True,
) -> dict[str, Carrier]:
    """Create the carrier clients that are usable with the given settings."""
    carriers: list[Carrier] = [
        PostNord(session, language, api_key=postnord_api_key),
        Bring(session, language, api_uid=bring_api_uid, api_key=bring_api_key),
    ]
    if enable_gls:
        carriers.append(GLS(session, language))
    return {c.key: c for c in carriers if c.is_configured}


def candidate_order(tracking_number: str, available: list[str]) -> list[str]:
    """Carriers to try for a number: best guesses first, then the rest."""
    guesses = [c for c in guess_carriers(tracking_number) if c in available]
    return guesses + [c for c in available if c not in guesses]


__all__ = [
    "AuthenticationError",
    "CARRIER_NAMES",
    "Carrier",
    "NotConfiguredError",
    "ParcelStatus",
    "TrackingError",
    "TrackingEvent",
    "TrackingResult",
    "build_carriers",
    "candidate_order",
    "guess_carriers",
    "normalize",
]
