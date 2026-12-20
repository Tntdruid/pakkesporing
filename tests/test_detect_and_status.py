"""Carrier detection, candidate ordering and keyword status."""

import pytest

from api import build_carriers, candidate_order
from api.base import newest_first, status_from_keywords
from api.detect import guess_carriers, normalize
from api.models import ParcelStatus, TrackingEvent


@pytest.mark.parametrize(
    ("number", "expected"),
    [
        ("RR123456785DK", ["postnord"]),
        ("RR123456785SE", ["postnord"]),
        ("CS123456785NO", ["bring"]),
        ("12345678901", ["gls"]),
        ("00370712345678901234", ["postnord", "bring"]),
        ("70438101234567890", ["bring", "postnord"]),
        ("TESTPACKAGEDELIVERED", ["bring"]),
        ("RR123456785DE", []),
        ("XYZ", []),
    ],
)
def test_guess_carriers(number, expected):
    assert guess_carriers(number) == expected


def test_normalize_strips_spaces_and_dashes():
    assert normalize(" 00370 7123-4567 ") == "0037071234567"
    assert normalize("rr123456785dk") == "RR123456785DK"


def test_candidate_order_guesses_first_then_rest():
    assert candidate_order("12345678901", ["postnord", "bring", "gls"]) == ["gls", "postnord", "bring"]
    # Guessed carrier not configured -> just try what we have.
    assert candidate_order("12345678901", ["postnord"]) == ["postnord"]
    assert candidate_order("unknownformat", ["postnord", "gls"]) == ["postnord", "gls"]


def test_build_carriers_only_includes_configured():
    assert set(build_carriers(None)) == {"gls"}
    assert set(build_carriers(None, enable_gls=False)) == set()
    assert set(build_carriers(None, postnord_api_key="k", bring_api_uid="u")) == {"postnord", "gls"}
    assert set(build_carriers(None, postnord_api_key="k", bring_api_uid="u", bring_api_key="b")) == {
        "postnord", "bring", "gls"
    }


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Pakken er leveret", ParcelStatus.DELIVERED),
        ("Pakken kunne ikke leveres", ParcelStatus.EXCEPTION),
        ("Not delivered - nobody home", ParcelStatus.EXCEPTION),
        ("Pakken er ikke leveret", ParcelStatus.EXCEPTION),
        ("Klar til afhentning i pakkeshop", ParcelStatus.READY_FOR_PICKUP),
        ("Out for delivery", ParcelStatus.OUT_FOR_DELIVERY),
        ("Returneret til afsender", ParcelStatus.RETURNED),
        ("Sorteret på terminal", ParcelStatus.IN_TRANSIT),
        ("Elektronisk forhåndsmeldt", ParcelStatus.REGISTERED),
        ("Noget helt andet", ParcelStatus.UNKNOWN),
        (None, ParcelStatus.UNKNOWN),
    ],
)
def test_status_from_keywords(text, expected):
    assert status_from_keywords(text) is expected


def test_newest_first_handles_missing_times():
    from datetime import datetime, timezone

    a = TrackingEvent(time=None, description="a")
    b = TrackingEvent(time=datetime(2026, 1, 1, tzinfo=timezone.utc), description="b")
    c = TrackingEvent(time=None, description="c")
    d = TrackingEvent(time=datetime(2026, 1, 2, tzinfo=timezone.utc), description="d")
    assert [e.description for e in newest_first([a, b, c, d])] == ["d", "b", "a", "c"]


def test_final_statuses():
    assert ParcelStatus.DELIVERED.is_final
    assert ParcelStatus.RETURNED.is_final
    assert not ParcelStatus.READY_FOR_PICKUP.is_final
