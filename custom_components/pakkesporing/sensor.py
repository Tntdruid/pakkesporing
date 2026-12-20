"""Sensors: one per parcel plus an overview sensor."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import PakkesporingConfigEntry
from .api import CARRIER_NAMES, ParcelStatus
from .const import DOMAIN, MAX_EVENTS_IN_ATTRIBUTES
from .coordinator import PakkesporingCoordinator, ParcelState
from .entity import PakkesporingEntity

PARCEL_KEY_PREFIX = "parcel_"


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PakkesporingConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data.coordinator
    known: set[str] = set()

    async_add_entities([ParcelOverviewSensor(coordinator)])

    @callback
    def _sync_entities() -> None:
        current = set(coordinator.data or {})
        new = current - known
        if new:
            known.update(new)
            async_add_entities(ParcelSensor(coordinator, number) for number in sorted(new))
        gone = known - current
        if gone:
            registry = er.async_get(hass)
            for number in gone:
                known.discard(number)
                unique_id = f"{entry.entry_id}_{PARCEL_KEY_PREFIX}{number}"
                if entity_id := registry.async_get_entity_id("sensor", DOMAIN, unique_id):
                    registry.async_remove(entity_id)

    _sync_entities()
    entry.async_on_unload(coordinator.async_add_listener(_sync_entities))

    # Clean up sensors for parcels that were removed while HA was stopped.
    registry = er.async_get(hass)
    for reg_entry in er.async_entries_for_config_entry(registry, entry.entry_id):
        prefix = f"{entry.entry_id}_{PARCEL_KEY_PREFIX}"
        if reg_entry.unique_id.startswith(prefix):
            number = reg_entry.unique_id.removeprefix(prefix)
            if number not in (coordinator.data or {}):
                registry.async_remove(reg_entry.entity_id)


class ParcelSensor(PakkesporingEntity, SensorEntity):
    """Status of a single parcel."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = [s.value for s in ParcelStatus]
    _attr_translation_key = "parcel"

    def __init__(self, coordinator: PakkesporingCoordinator, tracking_number: str) -> None:
        super().__init__(coordinator, f"{PARCEL_KEY_PREFIX}{tracking_number}")
        self._number = tracking_number

    @property
    def _state(self) -> ParcelState | None:
        return (self.coordinator.data or {}).get(self._number)

    @property
    def available(self) -> bool:
        return super().available and self._state is not None

    @property
    def name(self) -> str:
        state = self._state
        return state.parcel.display_name if state else self._number

    @property
    def native_value(self) -> str | None:
        state = self._state
        return state.status.value if state else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        state = self._state
        if state is None:
            return {}
        parcel, result = state.parcel, state.result
        carrier_key = (result.carrier if result and result.carrier else None) or parcel.carrier
        carrier = self.coordinator.carriers.get(carrier_key or "")
        latest = result.latest_event if result else None
        attrs: dict[str, Any] = {
            "tracking_number": parcel.tracking_number,
            "carrier": carrier_key,
            "carrier_name": CARRIER_NAMES.get(carrier_key or "", None),
            "status_text": result.status_text if result else None,
            "sender": result.sender if result else None,
            "estimated_delivery": _iso(result.estimated_delivery) if result else None,
            "delivered_at": _iso(result.delivered_at) if result else None,
            "pickup_location": result.pickup_location if result else None,
            "latest_event": latest.description if latest else None,
            "latest_event_time": _iso(latest.time) if latest else None,
            "latest_event_location": latest.location if latest else None,
            "events": [e.as_dict() for e in result.events[:MAX_EVENTS_IN_ATTRIBUTES]] if result else [],
            "tracking_url": carrier.public_url(parcel.tracking_number) if carrier else None,
            "added": parcel.added,
            "source": parcel.source,
            "last_checked": _iso(state.last_checked),
            "error": state.error,
        }
        return attrs


class ParcelOverviewSensor(PakkesporingEntity, SensorEntity):
    """Number of parcels on their way (not delivered/returned)."""

    # Unit ("pakker"/"parcels") comes from the translations.
    _attr_translation_key = "active_parcels"

    def __init__(self, coordinator: PakkesporingCoordinator) -> None:
        super().__init__(coordinator, "active_parcels")

    @property
    def _active(self) -> list[ParcelState]:
        return [s for s in (self.coordinator.data or {}).values() if not s.status.is_final]

    @property
    def native_value(self) -> int:
        return len(self._active)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        data = self.coordinator.data or {}
        counts: dict[str, int] = {s.value: 0 for s in ParcelStatus}
        for state in data.values():
            counts[state.status.value] += 1
        return {
            "parcels": [
                {
                    "name": s.parcel.display_name,
                    "tracking_number": s.parcel.tracking_number,
                    "carrier": s.parcel.carrier,
                    "status": s.status.value,
                    "status_text": s.result.status_text if s.result else None,
                    "estimated_delivery": _iso(s.result.estimated_delivery) if s.result else None,
                }
                for s in data.values()
            ],
            **counts,
        }


def _iso(value) -> str | None:
    return value.isoformat() if value else None
