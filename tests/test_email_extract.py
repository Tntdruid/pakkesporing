"""Tracking numbers found in e-mail text."""

from api.email_extract import (
    extract_tracking_numbers,
    gs1_valid,
    name_from_email,
    s10_valid,
)


def _sscc(body19: str) -> str:
    """Append a valid GS1 check digit to 19 digits."""
    total = sum(int(d) * (3 if i % 2 == 0 else 1) for i, d in enumerate(reversed(body19)))
    return body19 + str((10 - total % 10) % 10)


SSCC = _sscc("0037071234567890123")


def test_check_digits():
    assert s10_valid("RR123456785DK")
    assert not s10_valid("RR123456784DK")
    assert gs1_valid(SSCC)
    assert not gs1_valid(SSCC[:-1] + str((int(SSCC[-1]) + 1) % 10))


def test_postnord_mail_with_spaced_sscc():
    spaced = " ".join(SSCC[i:i + 5] for i in range(0, 20, 5))
    text = f"Hej! Din pakke er på vej.\nPakkenummer: {spaced}\nMvh PostNord"
    assert extract_tracking_numbers(text) == [SSCC]


def test_s10_in_subject_is_found_without_keywords():
    assert extract_tracking_numbers("", "Shipped: RR123456785DK") == ["RR123456785DK"]


def test_invalid_s10_is_ignored():
    assert extract_tracking_numbers("Ref RR123456784DK") == []


def test_number_from_carrier_tracking_link():
    text = "Følg den her: https://tracking.postnord.com/da/?id=00370712345678901234."
    assert extract_tracking_numbers(text) == ["00370712345678901234"]


def test_gls_number_needs_a_tracking_word():
    assert extract_tracking_numbers("Dit GLS-pakkenummer er 12345678901.") == ["12345678901"]
    assert extract_tracking_numbers("Ring på 12345678901 hvis du har spørgsmål.") == []


def test_order_and_invoice_numbers_are_ignored_even_near_parcel_words():
    text = "Ordrenummer: 100023456789\nDin pakke sendes snart."
    assert extract_tracking_numbers(text) == []
    assert extract_tracking_numbers("Faktura 4400123456789 for din pakke") == []


def test_click_tracking_links_are_not_strong():
    text = "Se vores tilbud https://click.track.shop.dk/l?id=98765432109876 nyhedsbrev"
    assert extract_tracking_numbers(text) == []


def test_digits_inside_links_are_not_bare_candidates():
    text = "Pakke info: https://shop.dk/orders/123456789012345/view"
    assert extract_tracking_numbers(text) == []


def test_multiple_numbers_deduplicated_in_order():
    text = (
        "Forsendelse 1: RR123456785DK\n"
        f"Forsendelse 2: {SSCC}\n"
        "Igen: RR123456785DK"
    )
    assert extract_tracking_numbers(text) == ["RR123456785DK", SSCC]


def test_amounts_and_dates_are_not_numbers():
    text = "Pakke betalt 1.299,00 kr den 2026-12-04, sporing kommer senere"
    assert extract_tracking_numbers(text) == []


def test_name_from_email():
    assert name_from_email('"Zalando" <service@zalando.dk>', "Din ordre") == "Zalando"
    assert name_from_email("noreply <noreply@elgiganten.dk>", None) == "Elgiganten"
    assert name_from_email("info@proshop.dk", None) == "Proshop"
    assert name_from_email(None, "Din pakke er afsendt") == "Din pakke er afsendt"
    assert name_from_email(None, None) is None
