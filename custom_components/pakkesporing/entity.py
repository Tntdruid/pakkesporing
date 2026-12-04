"""Shared entity helpers."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, NAME
from .coordinator import PakkesporingCoordinator


class PakkesporingEntity(CoordinatorEntity[PakkesporingCoordinator]):
    """Base entity: everything lives on one "Pakkesporing" service device."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: PakkesporingCoordinator, key: str) -> None:
        super().__init__(coordinator)
        entry_id = coordinator.config_entry.entry_id
        self._attr_unique_id = f"{entry_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry_id)},
            name=NAME,
            manufacturer="Pakkesporing",
            model="PostNord · Bring · GLS",
            entry_type=DeviceEntryType.SERVICE,
        )
