"""Button to refresh all parcels now."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import PakkesporingConfigEntry
from .entity import PakkesporingEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PakkesporingConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities([RefreshButton(entry.runtime_data.coordinator)])


class RefreshButton(PakkesporingEntity, ButtonEntity):
    _attr_translation_key = "refresh"

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "refresh")

    async def async_press(self) -> None:
        await self.coordinator.async_refresh()
