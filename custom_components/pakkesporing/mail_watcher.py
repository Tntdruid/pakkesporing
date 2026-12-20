"""Add parcels automatically from e-mails received by the IMAP integration.

Listens to ``imap_content`` events from the IMAP account chosen in the options,
fetches the full plain-text body with ``imap.fetch`` (the event itself holds
at most the first 2048 bytes, and only if text is enabled) and adds every
tracking number found that is not already tracked or previously removed.
"""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import CALLBACK_TYPE, Event, HomeAssistant
from homeassistant.exceptions import HomeAssistantError

from .api.email_extract import extract_tracking_numbers, name_from_email
from .const import EVENT_PARCEL_FOUND, IMAP_DOMAIN, IMAP_EVENT
from .coordinator import PakkesporingCoordinator

_LOGGER = logging.getLogger(__name__)


async def _fetch_mail(hass: HomeAssistant, imap_entry: str, uid: str) -> dict[str, Any] | None:
    try:
        response = await hass.services.async_call(
            IMAP_DOMAIN,
            "fetch",
            {"entry": imap_entry, "uid": uid},
            blocking=True,
            return_response=True,
        )
    except (HomeAssistantError, ValueError) as err:
        _LOGGER.debug("imap.fetch fejlede for uid %s: %s", uid, err)
        return None
    return response if isinstance(response, dict) else None


def async_setup_email_watcher(
    hass: HomeAssistant,
    entry: ConfigEntry,
    coordinator: PakkesporingCoordinator,
    imap_entry: str,
) -> CALLBACK_TYPE:
    """Start listening; returns the function that stops it."""
    store = coordinator.store

    async def _handle(event: Event) -> None:
        data = event.data
        if data.get("entry_id") != imap_entry:
            return
        uid = data.get("uid")
        if not uid:
            return
        key = f"{imap_entry}:{data.get('folder', '')}:{uid}"
        if store.mail_seen(key):
            return
        store.mark_mail_seen(key)

        text, subject, sender = data.get("text"), data.get("subject"), data.get("sender")
        mail = await _fetch_mail(hass, imap_entry, str(uid))
        if mail:
            text = mail.get("text") or text
            subject = mail.get("subject") or subject
            sender = mail.get("sender") or sender

        numbers = [
            n
            for n in extract_tracking_numbers(text, subject)
            if n not in store.parcels and not store.is_ignored(n)
        ]
        if not numbers:
            await store.async_save()
            return

        name = name_from_email(sender, subject)
        _LOGGER.info("Fandt %s i e-mail fra %s", ", ".join(numbers), sender)
        await coordinator.async_add_parcels([(n, name) for n in numbers], source="email")
        for number in numbers:
            hass.bus.async_fire(
                EVENT_PARCEL_FOUND,
                {
                    "tracking_number": number,
                    "name": store.parcels[number].display_name if number in store.parcels else name,
                    "sender": sender,
                    "subject": subject,
                },
            )

    return hass.bus.async_listen(IMAP_EVENT, _handle)
