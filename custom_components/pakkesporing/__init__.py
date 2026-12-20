"""Pakkesporing: track parcels from PostNord, Bring and GLS in Home Assistant."""

from __future__ import annotations

from dataclasses import dataclass

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.typing import ConfigType

from .api import CARRIER_NAMES, build_carriers, normalize
from .const import (
    ATTR_CARRIER,
    ATTR_NAME,
    ATTR_TRACKING_NUMBER,
    CONF_BRING_API_KEY,
    CONF_BRING_API_UID,
    CONF_ENABLE_GLS,
    CONF_IMAP_ENTRY,
    CONF_POSTNORD_API_KEY,
    DOMAIN,
    SERVICE_ADD_PARCEL,
    SERVICE_REFRESH,
    SERVICE_REMOVE_PARCEL,
)
from .coordinator import PakkesporingCoordinator
from .mail_watcher import async_setup_email_watcher
from .store import ParcelStore

PLATFORMS: list[Platform] = [Platform.SENSOR, Platform.TEXT, Platform.BUTTON]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


@dataclass
class PakkesporingData:
    coordinator: PakkesporingCoordinator
    store: ParcelStore


type PakkesporingConfigEntry = ConfigEntry[PakkesporingData]


def carrier_language(hass: HomeAssistant) -> str:
    """Pick the carrier language from Home Assistant's language."""
    lang = (hass.config.language or "en").split("-")[0].lower()
    return lang if lang in ("da", "sv", "no", "en") else "en"


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the services (once, independent of config entries)."""

    def _coordinator() -> PakkesporingCoordinator:
        entries = [
            e for e in hass.config_entries.async_loaded_entries(DOMAIN)
        ]
        if not entries:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="not_loaded"
            )
        return entries[0].runtime_data.coordinator

    async def add_parcel(call: ServiceCall) -> ServiceResponse:
        coordinator = _coordinator()
        number = normalize(call.data[ATTR_TRACKING_NUMBER])
        if len(number) < 6:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="invalid_number",
                translation_placeholders={"number": number},
            )
        carrier = call.data.get(ATTR_CARRIER)
        if carrier and carrier not in coordinator.carriers:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="carrier_not_configured",
                translation_placeholders={"carrier": CARRIER_NAMES.get(carrier, carrier)},
            )
        parcel = await coordinator.async_add_parcel(number, call.data.get(ATTR_NAME), carrier)
        state = (coordinator.data or {}).get(number)
        return {
            "tracking_number": number,
            "name": parcel.display_name,
            "carrier": parcel.carrier,
            "status": state.status.value if state else None,
        }

    async def remove_parcel(call: ServiceCall) -> None:
        number = normalize(call.data[ATTR_TRACKING_NUMBER])
        if not await _coordinator().async_remove_parcel(number):
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="unknown_parcel",
                translation_placeholders={"number": number},
            )

    async def refresh(call: ServiceCall) -> None:
        await _coordinator().async_refresh()

    hass.services.async_register(
        DOMAIN,
        SERVICE_ADD_PARCEL,
        add_parcel,
        schema=vol.Schema(
            {
                vol.Required(ATTR_TRACKING_NUMBER): cv.string,
                vol.Optional(ATTR_NAME): cv.string,
                vol.Optional(ATTR_CARRIER): vol.In(list(CARRIER_NAMES)),
            }
        ),
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_REMOVE_PARCEL,
        remove_parcel,
        schema=vol.Schema({vol.Required(ATTR_TRACKING_NUMBER): cv.string}),
    )
    hass.services.async_register(DOMAIN, SERVICE_REFRESH, refresh)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: PakkesporingConfigEntry) -> bool:
    """Set up Pakkesporing from a config entry."""
    store = ParcelStore(hass, entry.entry_id)
    await store.async_load()

    carriers = build_carriers(
        async_get_clientsession(hass),
        language=carrier_language(hass),
        postnord_api_key=entry.options.get(CONF_POSTNORD_API_KEY),
        bring_api_uid=entry.options.get(CONF_BRING_API_UID),
        bring_api_key=entry.options.get(CONF_BRING_API_KEY),
        enable_gls=entry.options.get(CONF_ENABLE_GLS, True),
    )
    coordinator = PakkesporingCoordinator(hass, entry, store, carriers)
    await coordinator.async_config_entry_first_refresh()

    entry.runtime_data = PakkesporingData(coordinator=coordinator, store=store)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_reload))

    if imap_entry := entry.options.get(CONF_IMAP_ENTRY):
        entry.async_on_unload(
            async_setup_email_watcher(hass, entry, coordinator, imap_entry)
        )
    return True


async def _async_reload(hass: HomeAssistant, entry: PakkesporingConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: PakkesporingConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: PakkesporingConfigEntry) -> None:
    """Delete the parcel list when the integration is removed."""
    await ParcelStore(hass, entry.entry_id).async_remove_storage()
