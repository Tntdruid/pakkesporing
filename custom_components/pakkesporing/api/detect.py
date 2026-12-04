"""Guess which carrier a tracking number belongs to.

The guess only decides the *order* in which carriers are asked; the
coordinator falls back to every other configured carrier when the first
candidates do not know the number. So a wrong guess costs a request, never
a missing parcel.
"""

from __future__ import annotations

import re

# UPU S10 format: two letters, 8 digits + check digit, ISO country code.
_S10 = re.compile(r"^[A-Z]{2}\d{9}([A-Z]{2})$")

# Country code in an S10 number -> carrier
_S10_COUNTRY = {
    "DK": "postnord",
    "SE": "postnord",
    "FI": "postnord",
    "NO": "bring",
}


def normalize(tracking_number: str) -> str:
    """Upper-case and strip spaces/dashes."""
    return re.sub(r"[\s\-]", "", tracking_number).upper()


def guess_carriers(tracking_number: str) -> list[str]:
    """Return carrier keys, most likely first (may be empty)."""
    number = normalize(tracking_number)

    if match := _S10.match(number):
        carrier = _S10_COUNTRY.get(match.group(1))
        return [carrier] if carrier else []

    if number.isdigit():
        length = len(number)
        if length in (11, 12):
            return ["gls"]
        if length == 20 and number.startswith("00"):
            # SSCC: PostNord DK/SE uses 00370..., Bring uses 00370 too.
            return ["postnord", "bring"]
        if length == 17 and number.startswith("70"):
            return ["bring", "postnord"]
        if length in (13, 14):
            return ["gls", "postnord"]
        if length == 18:
            return ["postnord", "bring"]

    if number.startswith(("TESTPACKAGE", "CS")) or number.endswith("NO"):
        return ["bring"]

    return []
