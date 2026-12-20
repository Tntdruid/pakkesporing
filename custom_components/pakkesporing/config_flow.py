"""Config and options flow for Pakkesporing."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    BooleanSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .api import AuthenticationError, TrackingError, build_carriers
from .const import (
    CONF_BRING_API_KEY,
    CONF_BRING_API_UID,
    CONF_ENABLE_GLS,
    CONF_IMAP_ENTRY,
    CONF_POSTNORD_API_KEY,
    CONF_REMOVE_AFTER_DAYS,
    CONF_SCAN_INTERVAL,
    DEFAULT_REMOVE_AFTER_DAYS,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    IMAP_DOMAIN,
    MIN_SCAN_INTERVAL,
    NAME,
)

# Numbers used only to check that the API keys are accepted.
_VALIDATION_NUMBERS = {
    "postnord": "00370000000000000000",
    "bring": "TESTPACKAGEDELIVERED",
}

_SECRET = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))
_EMAIL = TextSelector(TextSelectorConfig(type=TextSelectorType.EMAIL))


_NO_EMAIL = "none"


def _imap_selector(hass: HomeAssistant) -> SelectSelector:
    options = [SelectOptionDict(value=_NO_EMAIL, label="-")] + [
        SelectOptionDict(value=e.entry_id, label=e.title)
        for e in hass.config_entries.async_entries(IMAP_DOMAIN)
    ]
    return SelectSelector(
        SelectSelectorConfig(
            options=options, mode=SelectSelectorMode.DROPDOWN
        )
    )


def _schema(hass: HomeAssistant, defaults: dict[str, Any]) -> vol.Schema:
    def opt(key: str) -> vol.Optional:
        value = defaults.get(key)
        return vol.Optional(key, description={"suggested_value": value} if value else None)

    return vol.Schema(
        {
            opt(CONF_POSTNORD_API_KEY): _SECRET,
            opt(CONF_BRING_API_UID): _EMAIL,
            opt(CONF_BRING_API_KEY): _SECRET,
            vol.Optional(CONF_ENABLE_GLS, default=defaults.get(CONF_ENABLE_GLS, True)): BooleanSelector(),
            vol.Optional(
                CONF_SCAN_INTERVAL,
                default=defaults.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
            ): NumberSelector(
                NumberSelectorConfig(
                    min=MIN_SCAN_INTERVAL, max=720, step=5, unit_of_measurement="min",
                    mode=NumberSelectorMode.BOX,
                )
            ),
            vol.Optional(
                CONF_REMOVE_AFTER_DAYS,
                default=defaults.get(CONF_REMOVE_AFTER_DAYS, DEFAULT_REMOVE_AFTER_DAYS),
            ): NumberSelector(
                NumberSelectorConfig(min=0, max=60, step=1, unit_of_measurement="d", mode=NumberSelectorMode.BOX)
            ),
            vol.Optional(
                CONF_IMAP_ENTRY, default=defaults.get(CONF_IMAP_ENTRY) or _NO_EMAIL
            ): _imap_selector(hass),
        }
    )


def _clean(user_input: dict[str, Any]) -> dict[str, Any]:
    data = {k: v.strip() if isinstance(v, str) else v for k, v in user_input.items()}
    data = {k: v for k, v in data.items() if v not in ("", None, _NO_EMAIL)}
    for key in (CONF_SCAN_INTERVAL, CONF_REMOVE_AFTER_DAYS):
        if key in data:
            data[key] = int(data[key])
    return data


async def _validate(hass: HomeAssistant, data: dict[str, Any]) -> dict[str, str]:
    """Check the credentials. Returns a form error dict (empty when OK)."""
    errors: dict[str, str] = {}
    if bool(data.get(CONF_BRING_API_UID)) != bool(data.get(CONF_BRING_API_KEY)):
        errors[CONF_BRING_API_KEY] = "bring_incomplete"
        return errors

    carriers = build_carriers(
        async_get_clientsession(hass),
        postnord_api_key=data.get(CONF_POSTNORD_API_KEY),
        bring_api_uid=data.get(CONF_BRING_API_UID),
        bring_api_key=data.get(CONF_BRING_API_KEY),
        enable_gls=data.get(CONF_ENABLE_GLS, True),
    )
    if not carriers:
        errors["base"] = "no_carrier"
        return errors

    fields = {"postnord": CONF_POSTNORD_API_KEY, "bring": CONF_BRING_API_KEY}
    for key, number in _VALIDATION_NUMBERS.items():
        if key not in carriers:
            continue
        try:
            await carriers[key].track(number)
        except AuthenticationError:
            errors[fields[key]] = "invalid_auth"
        except TrackingError:
            errors[fields[key]] = "cannot_connect"
    return errors


class PakkesporingConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle the initial setup."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")

        errors: dict[str, str] = {}
        if user_input is not None:
            data = _clean(user_input)
            errors = await _validate(self.hass, data)
            if not errors:
                return self.async_create_entry(title=NAME, data={}, options=data)

        return self.async_show_form(
            step_id="user",
            data_schema=_schema(self.hass, user_input or {}),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return PakkesporingOptionsFlow()


class PakkesporingOptionsFlow(OptionsFlow):
    """Change API keys and settings later."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            data = _clean(user_input)
            errors = await _validate(self.hass, data)
            if not errors:
                return self.async_create_entry(data=data)

        return self.async_show_form(
            step_id="init",
            data_schema=_schema(self.hass, user_input or dict(self.config_entry.options)),
            errors=errors,
        )
