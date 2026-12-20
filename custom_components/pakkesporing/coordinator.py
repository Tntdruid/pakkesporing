"""Polling coordinator for Pakkesporing."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import datetime, timedelta
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from .api import (
    CARRIER_NAMES,
    Carrier,
    ParcelStatus,
    TrackingError,
    TrackingResult,
    candidate_order,
)
from .const import (
    CONF_REMOVE_AFTER_DAYS,
    CONF_SCAN_INTERVAL,
    DEFAULT_REMOVE_AFTER_DAYS,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    EVENT_STATUS_CHANGED,
    MAX_PARALLEL_REQUESTS,
)
from .store import ParcelStore, TrackedParcel

_LOGGER = logging.getLogger(__name__)


@dataclass
class ParcelState:
    """What we currently know about one parcel."""

    parcel: TrackedParcel
    result: TrackingResult | None = None
    error: str | None = None
    last_checked: datetime | None = None

    @property
    def status(self) -> ParcelStatus:
        return self.result.status if self.result else ParcelStatus.UNKNOWN


type ParcelData = dict[str, ParcelState]


class PakkesporingCoordinator(DataUpdateCoordinator[ParcelData]):
    """Fetches all tracked parcels from their carriers."""

    config_entry: ConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        store: ParcelStore,
        carriers: dict[str, Carrier],
    ) -> None:
        minutes = entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(minutes=minutes),
        )
        self.store = store
        self.carriers = carriers
        self._remove_after = timedelta(
            days=entry.options.get(CONF_REMOVE_AFTER_DAYS, DEFAULT_REMOVE_AFTER_DAYS)
        )

    # ------------------------------------------------------------------ lookup

    async def _lookup(self, parcel: TrackedParcel) -> tuple[TrackingResult | None, str | None]:
        """Ask the right carrier(s) about a parcel. Returns (result, error)."""
        number = parcel.tracking_number
        if parcel.carrier and not parcel.carrier_locked and parcel.carrier not in self.carriers:
            parcel.carrier = None  # auto-detected carrier no longer configured: search again
        if parcel.carrier:
            carrier = self.carriers.get(parcel.carrier)
            if carrier is None:
                name = CARRIER_NAMES.get(parcel.carrier, parcel.carrier)
                return None, f"{name} er ikke sat op"
            try:
                return await carrier.track(number), None
            except TrackingError as err:
                return None, str(err)

        errors: list[str] = []
        for key in candidate_order(number, list(self.carriers)):
            try:
                result = await self.carriers[key].track(number)
            except TrackingError as err:
                _LOGGER.debug("%s kunne ikke slå %s op: %s", key, number, err)
                errors.append(str(err))
                continue
            if result.status is not ParcelStatus.NOT_FOUND:
                parcel.carrier = key  # remember, so we only ask this carrier next time
                return result, None
        if errors and len(errors) == len(self.carriers):
            return None, "; ".join(errors)
        return (
            TrackingResult(
                tracking_number=number,
                carrier="",
                status=ParcelStatus.NOT_FOUND,
                status_text="Ikke fundet endnu",
            ),
            None,
        )

    async def _update_one(self, parcel: TrackedParcel, sem: asyncio.Semaphore) -> ParcelState:
        previous = (self.data or {}).get(parcel.tracking_number)
        # Delivered/returned parcels do not change: don't keep asking.
        if (
            previous
            and previous.result
            and previous.result.status.is_final
            and parcel.final_since
        ):
            previous.parcel = parcel
            return previous

        async with sem:
            result, error = await self._lookup(parcel)

        if result is None and previous is not None:
            # Keep the last known data on a temporary error.
            result = previous.result
        return ParcelState(parcel=parcel, result=result, error=error, last_checked=dt_util.utcnow())

    # ------------------------------------------------------------------ update

    async def _async_update_data(self) -> ParcelData:
        parcels = list(self.store.parcels.values())
        sem = asyncio.Semaphore(MAX_PARALLEL_REQUESTS)
        states = await asyncio.gather(*(self._update_one(p, sem) for p in parcels))
        data: ParcelData = {s.parcel.tracking_number: s for s in states}

        now = dt_util.utcnow()
        for state in data.values():
            self._handle_status(state, now)

        for number in self._expired(data, now):
            _LOGGER.info("Fjerner %s automatisk (afsluttet for over %s)", number, self._remove_after)
            self.store.remove(number)
            del data[number]

        await self.store.async_save()
        return data

    def _handle_status(self, state: ParcelState, now: datetime) -> None:
        if state.result is None:
            return
        parcel = state.parcel
        new = state.result.status
        if new.is_final:
            parcel.final_since = parcel.final_since or now.isoformat()
        else:
            parcel.final_since = None

        if parcel.last_status != new.value:
            if parcel.last_status is not None:
                self.hass.bus.async_fire(
                    EVENT_STATUS_CHANGED,
                    {
                        "tracking_number": parcel.tracking_number,
                        "name": parcel.display_name,
                        "carrier": parcel.carrier,
                        "old_status": parcel.last_status,
                        "new_status": new.value,
                        "status_text": state.result.status_text,
                    },
                )
            parcel.last_status = new.value

    def _expired(self, data: ParcelData, now: datetime) -> list[str]:
        if self._remove_after <= timedelta(0):
            return []
        expired = []
        for number, state in data.items():
            since = dt_util.parse_datetime(state.parcel.final_since or "")
            if since and now - since >= self._remove_after:
                expired.append(number)
        return expired

    # ------------------------------------------------------------- mutations

    async def async_add_parcel(
        self, tracking_number: str, name: str | None, carrier: str | None
    ) -> TrackedParcel:
        parcel = self.store.add(tracking_number, name, carrier)
        await self.store.async_save()
        await self.async_refresh()
        return parcel

    async def async_add_parcels(
        self, parcels: list[tuple[str, str | None]], source: str
    ) -> None:
        """Add several parcels (number, name) and refresh once."""
        for number, name in parcels:
            self.store.add(number, name, None, source=source)
        await self.store.async_save()
        await self.async_refresh()

    async def async_remove_parcel(self, tracking_number: str) -> bool:
        if not self.store.remove(tracking_number):
            return False
        await self.store.async_save()
        data = dict(self.data or {})
        data.pop(tracking_number, None)
        self.async_set_updated_data(data)
        return True
