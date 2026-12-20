"""Persistent list of tracked parcels."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import STORAGE_KEY, STORAGE_VERSION

# Bounded memory of removed numbers and handled e-mails.
MAX_IGNORED = 300
MAX_SEEN_MAIL = 500


@dataclass
class TrackedParcel:
    """A parcel the user asked us to follow."""

    tracking_number: str
    name: str | None = None
    #: Carrier key; ``None`` until a carrier has recognised the number.
    carrier: str | None = None
    #: True when the user picked the carrier (never auto-switched).
    carrier_locked: bool = False
    added: str | None = None
    #: When we first saw the parcel in a final state (ISO time).
    final_since: str | None = None
    #: Last status we reported; survives restarts so no change is missed.
    last_status: str | None = None
    #: Where the parcel came from: "manual" or "email".
    source: str | None = None

    @property
    def display_name(self) -> str:
        return self.name or f"Pakke {self.tracking_number}"


class ParcelStore:
    """Load/save :class:`TrackedParcel` objects in ``.storage``."""

    def __init__(self, hass: HomeAssistant, entry_id: str) -> None:
        self._store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, f"{STORAGE_KEY}.{entry_id}"
        )
        self.parcels: dict[str, TrackedParcel] = {}
        #: Numbers that were removed; never re-added automatically (from e-mail).
        self.ignored: list[str] = []
        #: Keys of e-mails already scanned, so a mail is only handled once.
        self.seen_mail: list[str] = []

    async def async_load(self) -> None:
        data = await self._store.async_load() or {}
        self.parcels = {
            number: TrackedParcel(**raw) for number, raw in (data.get("parcels") or {}).items()
        }
        self.ignored = list(data.get("ignored") or [])
        self.seen_mail = list(data.get("seen_mail") or [])

    async def async_save(self) -> None:
        await self._store.async_save(
            {
                "parcels": {n: asdict(p) for n, p in self.parcels.items()},
                "ignored": self.ignored[-MAX_IGNORED:],
                "seen_mail": self.seen_mail[-MAX_SEEN_MAIL:],
            }
        )

    async def async_remove_storage(self) -> None:
        await self._store.async_remove()

    def add(
        self,
        tracking_number: str,
        name: str | None,
        carrier: str | None,
        source: str = "manual",
    ) -> TrackedParcel:
        if source == "manual" and tracking_number in self.ignored:
            self.ignored.remove(tracking_number)  # the user wants it back
        existing = self.parcels.get(tracking_number)
        if existing:
            if name:
                existing.name = name
            if carrier:
                existing.carrier, existing.carrier_locked = carrier, True
            return existing
        parcel = TrackedParcel(
            tracking_number=tracking_number,
            name=name or None,
            carrier=carrier,
            carrier_locked=bool(carrier),
            added=dt_util.utcnow().isoformat(),
            source=source,
        )
        self.parcels[tracking_number] = parcel
        return parcel

    def remove(self, tracking_number: str) -> bool:
        if self.parcels.pop(tracking_number, None) is None:
            return False
        if tracking_number not in self.ignored:
            self.ignored.append(tracking_number)
            del self.ignored[:-MAX_IGNORED]
        return True

    def is_ignored(self, tracking_number: str) -> bool:
        return tracking_number in self.ignored

    def mail_seen(self, key: str) -> bool:
        return key in self.seen_mail

    def mark_mail_seen(self, key: str) -> None:
        self.seen_mail.append(key)
        del self.seen_mail[:-MAX_SEEN_MAIL]
