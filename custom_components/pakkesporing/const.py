"""Constants for Pakkesporing."""

from __future__ import annotations

DOMAIN = "pakkesporing"
NAME = "Pakkesporing"

CONF_POSTNORD_API_KEY = "postnord_api_key"
CONF_BRING_API_UID = "bring_api_uid"
CONF_BRING_API_KEY = "bring_api_key"
CONF_ENABLE_GLS = "enable_gls"
CONF_SCAN_INTERVAL = "scan_interval"
CONF_REMOVE_AFTER_DAYS = "remove_after_days"
CONF_IMAP_ENTRY = "imap_entry"

DEFAULT_SCAN_INTERVAL = 30  # minutes
MIN_SCAN_INTERVAL = 10
DEFAULT_REMOVE_AFTER_DAYS = 3  # 0 = never remove automatically

ATTR_TRACKING_NUMBER = "tracking_number"
ATTR_NAME = "name"
ATTR_CARRIER = "carrier"

SERVICE_ADD_PARCEL = "add_parcel"
SERVICE_REMOVE_PARCEL = "remove_parcel"
SERVICE_REFRESH = "refresh"

EVENT_STATUS_CHANGED = f"{DOMAIN}_status_changed"
EVENT_PARCEL_FOUND = f"{DOMAIN}_parcel_found"
IMAP_DOMAIN = "imap"
IMAP_EVENT = "imap_content"

STORAGE_KEY = f"{DOMAIN}.parcels"
STORAGE_VERSION = 1

# Max simultaneous requests to carriers.
MAX_PARALLEL_REQUESTS = 4
# Number of events kept in the sensor attributes.
MAX_EVENTS_IN_ATTRIBUTES = 10
