"""Find tracking numbers in the text of an e-mail.

A candidate is accepted when it is *strong* evidence on its own:

* a UPU S10 number (``RR123456785DK``) with a valid check digit,
* a GS1 SSCC (20 digits starting with ``00``, or 18 digits) with a valid check digit,
* a number in a tracking link on a carrier's own site (links elsewhere count
  as weak: shops' click-tracking links also contain "track"),

or when it is a *weak* candidate (a long run of digits, e.g. a GLS number)
that has a tracking word close by and no order/invoice word right before it.
No sender or shop lists are involved, so it works for any web shop.
"""

from __future__ import annotations

from dataclasses import dataclass
import re
from urllib.parse import parse_qsl, unquote, urlsplit

from .detect import normalize

TRACKING_WORDS = (
    "track", "spor", "pakke", "forsendelse", "shipment", "parcel", "package",
    "kolli", "colli", "sending", "försändelse", "paket", "sendung", "consignment",
    "levering", "delivery", "fragt", "postnord", "bring", "gls", "dao",
)
# Words that, right before a number, mean it is *not* a tracking number.
OTHER_NUMBER_WORDS = (
    "ordre", "order", "bestilling", "faktura", "invoice", "kunde", "customer",
    "konto", "account", "telefon", "phone", "tlf", "cvr", "reference", "booking",
    "kvittering", "receipt", "betaling", "payment", "transaktion", "transaction",
)

KEYWORD_WINDOW = 120  # characters before/after a weak candidate
BLOCK_WINDOW = 30  # characters before a candidate checked for OTHER_NUMBER_WORDS

_URL = re.compile(r"https?://[^\s<>\"')\]]+", re.IGNORECASE)
# Hosts of the carriers this integration talks to.
_CARRIER_HOSTS = ("postnord.", "bring.", "posten.", "gls-group.", "gls-", "dao.")
_URL_HINTS = ("track", "spor", "find-pakke", "findpakke", "sendung", "parcel", "shipment")
_URL_PARAMS = (
    "id", "match", "q", "query", "trackingnumber", "tracking", "trackingid", "tracknr",
    "parcelnumber", "parcelno", "shipmentid", "shipmentnumber", "consignmentid", "search",
)

_S10 = re.compile(r"\b([A-Z]{2})\s?(\d{3})\s?(\d{3})\s?(\d{3})\s?([A-Z]{2})\b")
# Digit runs, allowing single spaces between groups ("00370 71234 56789 01234").
# A trailing "." or "," is fine (end of sentence) unless a digit follows (amounts).
_DIGITS = re.compile(r"(?<![\d.,/-])\d(?:\s?\d){9,21}(?![\d/-]|[.,]\d|\s\d)")


@dataclass(frozen=True, slots=True)
class FoundNumber:
    tracking_number: str
    strong: bool


def s10_valid(number: str) -> bool:
    """Check digit of a UPU S10 number like ``RR123456785DK``."""
    if not re.fullmatch(r"[A-Z]{2}\d{9}[A-Z]{2}", number):
        return False
    digits = [int(d) for d in number[2:10]]
    total = sum(d * w for d, w in zip(digits, (8, 6, 4, 2, 3, 5, 9, 7)))
    check = 11 - total % 11
    check = {10: 0, 11: 5}.get(check, check)
    return check == int(number[10])


def gs1_valid(number: str) -> bool:
    """GS1 mod-10 check digit (SSCC, GTIN ...)."""
    if not number.isdigit() or len(number) < 2:
        return False
    body, check = number[:-1], int(number[-1])
    total = sum(int(d) * (3 if i % 2 == 0 else 1) for i, d in enumerate(reversed(body)))
    return (10 - total % 10) % 10 == check


def _is_sscc(number: str) -> bool:
    return (len(number) == 20 and number.startswith("00") or len(number) == 18) and gs1_valid(number)


def _looks_like_tracking(value: str) -> bool:
    value = normalize(value)
    return 8 <= len(value) <= 35 and value.isalnum() and sum(c.isdigit() for c in value) >= 6


def _from_urls(text: str) -> list[tuple[str, bool, int, int]]:
    """(number, on carrier site, url start, url end) for numbers in tracking-like links."""
    found: list[tuple[str, bool, int, int]] = []
    for match in _URL.finditer(text):
        url = match.group(0).rstrip(".,;:")
        parts = urlsplit(url)
        if not any(h in (parts.netloc + parts.path).lower() for h in _URL_HINTS):
            continue
        carrier_site = any(h in parts.netloc.lower() for h in _CARRIER_HOSTS)
        for key, value in parse_qsl(parts.query):
            if key.lower() in _URL_PARAMS and _looks_like_tracking(value):
                found.append((normalize(value), carrier_site, match.start(), match.end()))
        last = unquote(parts.path.rstrip("/").rsplit("/", 1)[-1])
        if _looks_like_tracking(last):
            found.append((normalize(last), carrier_site, match.start(), match.end()))
    return found


def _context(text: str, start: int, end: int) -> tuple[str, str]:
    before = text[max(0, start - KEYWORD_WINDOW):start].lower()
    after = text[end:end + KEYWORD_WINDOW].lower()
    return before, after


def _word_near(text: str, start: int, end: int) -> bool:
    before, after = _context(text, start, end)
    return any(w in before or w in after for w in TRACKING_WORDS)


def _blocked(before: str) -> bool:
    near = before[-BLOCK_WINDOW:]
    return any(w in near for w in OTHER_NUMBER_WORDS) and not any(
        w in near for w in ("track", "spor", "pakke", "forsendelse", "shipment", "parcel")
    )


def extract_tracking_numbers(text: str | None, subject: str | None = None) -> list[str]:
    """Return tracking numbers found in an e-mail, in order of appearance."""
    full = f"{subject or ''}\n{text or ''}"
    results: dict[str, FoundNumber] = {}

    def add(number: str, strong: bool) -> None:
        if number not in results or (strong and not results[number].strong):
            results[number] = FoundNumber(number, strong)

    # Text with links blanked out, so words/IDs inside links don't count as context.
    no_urls = _URL.sub(lambda m: " " * len(m.group(0)), full)

    for number, carrier_site, start, end in _from_urls(full):
        if carrier_site or s10_valid(number) or _is_sscc(number):
            add(number, True)
        elif number.isdigit() and _word_near(no_urls, start, end):
            add(number, False)

    upper = full.upper()
    for match in _S10.finditer(upper):
        number = "".join(match.groups())
        if s10_valid(number) and not _blocked(full[: match.start()].lower()):
            add(number, True)

    has_tracking_word_anywhere = any(w in full.lower() for w in TRACKING_WORDS)
    for match in _DIGITS.finditer(no_urls):
        number = re.sub(r"\s", "", match.group(0))
        before, _ = _context(no_urls, match.start(), match.end())
        if _blocked(before):
            continue
        if _is_sscc(number) and has_tracking_word_anywhere:
            add(number, True)
            continue
        if not 11 <= len(number) <= 20:
            continue
        if _word_near(no_urls, match.start(), match.end()):
            add(number, False)

    return list(results)


_SENDER = re.compile(r'^\s*"?([^"<]+?)"?\s*<[^>]+>\s*$')
_GENERIC_SENDERS = ("noreply", "no-reply", "no reply", "donotreply", "info", "kundeservice", "service")


def name_from_email(sender: str | None, subject: str | None) -> str | None:
    """A short parcel name: the sender's display name, else the subject."""
    if sender:
        match = _SENDER.match(sender)
        if match:
            display = match.group(1).strip()
            if display and display.lower() not in _GENERIC_SENDERS:
                return display[:60]
        domain = sender.rsplit("@", 1)[-1].strip(" >").split(".")
        if len(domain) >= 2 and domain[-2]:
            return domain[-2].capitalize()[:60]
    if subject:
        return subject.strip()[:60] or None
    return None
