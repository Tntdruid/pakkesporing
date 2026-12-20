"""Text entity: type a tracking number on the dashboard to start tracking it.

Accepted formats: ``<nummer>`` or ``<nummer>;<navn>``. Spaces inside the
number are ignored, so numbers copied as "00370 71234 ..." work.
"""

from __future__ import annotations

from homeassistant.components.text import TextEntity
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import PakkesporingConfigEntry
from .api import normalize
from .const import DOMAIN
from .entity import PakkesporingEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PakkesporingConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities([AddParcelText(entry.runtime_data.coordinator)])


def split_input(value: str) -> tuple[str, str | None]:
    """Split user input into (tracking number, optional name)."""
    value = value.strip()
    number, _, name = value.partition(";")
    return normalize(number), (name.strip() or None)


class AddParcelText(PakkesporingEntity, TextEntity):
    """Write a tracking number here to add the parcel."""

    _attr_translation_key = "add_parcel"
    _attr_native_max = 120
    _attr_native_value = ""

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "add_parcel")

    async def async_set_value(self, value: str) -> None:
        if not value.strip():
            return
        number, name = split_input(value)
        if len(number) < 6:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="invalid_number",
                translation_placeholders={"number": number},
            )
        await self.coordinator.async_add_parcel(number, name, None)
        # Always show an empty field, ready for the next number.
        self._attr_native_value = ""
        self.async_write_ha_state()
