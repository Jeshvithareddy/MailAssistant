import pytest

from src.redaction import Redactor, luhn_valid, redact_text


def red(text):
    return redact_text(text)


# ---------- emails ----------

def test_email_local_part_masked_domain_kept():
    r = red("Write to ravi.kumar@gmail.com today")
    assert r.text == "Write to [EMAIL_1]@gmail.com today" and r.counts == {"EMAIL": 1}


def test_spoofed_domain_survives_for_phishing_detection():
    r = red("From: Support <support@northfield-secure-login.example>")
    assert "northfield-secure-login.example" in r.text and "support@" not in r.text


def test_same_address_gets_same_placeholder_different_gets_new():
    r = red("a@x.com then b@x.com then A@x.com")
    assert r.text == "[EMAIL_1]@x.com then [EMAIL_2]@x.com then [EMAIL_1]@x.com"
    assert r.counts["EMAIL"] == 3


# ---------- phones ----------

@pytest.mark.parametrize("raw", [
    "+91 98765 43210", "+91-98765-43210", "98765 43210", "9876543210", "+919876543210",
    "09876543210", "+1 415 555 0132", "+44 20 7946 0958", "022-12345678",
])
def test_phone_formats_redacted(raw):
    r = red(f"Call {raw} now")
    assert "[PHONE_1]" in r.text and r.counts["PHONE"] == 1, r.text


@pytest.mark.parametrize("safe", [
    "Order #QS-55120", "Rs 48,900", "Rs 1,250 due", "2026-11-02 09:00", "on 3 December at 11:59 PM",
    "invoice 7782", "1,200 points", "version 3.14.5", "Room 312", "18 December", "IRCTC 14th",
])
def test_ordinary_numbers_are_left_alone(safe):
    assert red(safe).text == safe


# ---------- cards ----------

def test_valid_card_numbers_redacted_with_any_separator():
    for raw in ("4111 1111 1111 1111", "4111-1111-1111-1111", "4111111111111111", "5500 0000 0000 0004"):
        r = red(f"Card {raw} expires soon")
        assert "[CARD_1]" in r.text and r.counts == {"CARD": 1}, raw


def test_long_numbers_failing_luhn_are_not_cards():
    r = red("Tracking 1234 5678 9012 3456")
    assert "CARD" not in r.counts


def test_luhn():
    assert luhn_valid("4111111111111111") and not luhn_valid("4111111111111112")


def test_masked_card_reference_is_kept():
    assert red("your card ending 8821").text == "your card ending 8821"


# ---------- Indian identifiers ----------

def test_aadhaar_pan_ifsc():
    r = red("Aadhaar 2345 6789 0123, PAN ABCDE1234F, IFSC HDFC0001234")
    assert "[AADHAAR_1]" in r.text and "[PAN_1]" in r.text and "[IFSC_1]" in r.text
    assert "ABCDE1234F" not in r.text and "2345 6789" not in r.text and "HDFC0001234" not in r.text


def test_ssn():
    assert red("SSN 123-45-6789").text == "SSN [SSN_1]"


# ---------- bank accounts, codes, passwords, secrets ----------

@pytest.mark.parametrize("text", ["A/c No: 123456789012", "account number 123456789012", "Acct. # 123456789012"])
def test_bank_account_numbers(text):
    assert "[ACCOUNT_1]" in red(text).text and "123456789012" not in red(text).text


def test_account_ending_digits_not_treated_as_account_number():
    assert red("account ending 4417").text == "account ending 4417"


@pytest.mark.parametrize("text,gone", [
    ("Your OTP is 482913", "482913"),
    ("482913 is your one-time password", "482913"),
    ("Enter PIN: 4321 now", "4321"),
    ("CVV 123", "123"),
    ("cvv: 4567", "4567"),
    ("verification code is 998877", "998877"),
])
def test_one_time_codes(text, gone):
    r = red(text)
    assert gone not in r.text and r.counts.get("CODE") == 1


def test_inline_password_redacted():
    r = red("login with password: Hunter2! please")
    assert "Hunter2" not in r.text and "[PASSWORD_1]" in r.text


def test_api_keys_and_tokens_redacted():
    text = ("keys AIzaSyA1234567890abcdefghijklmnopqrstuv and sk-abcdefghijklmnop1234 "
            "and ghp_abcdefghijklmnopqrstuvwxyz0123456789 and AKIAABCDEFGHIJKLMNOP")
    r = red(text)
    assert r.counts == {"SECRET": 4} and "AIzaSy" not in r.text and "AKIA" not in r.text


def test_url_secrets_masked_but_url_kept():
    r = red("open https://site.example/reset?token=abc123XYZ&lang=en now")
    assert r.text == "open https://site.example/reset?token=[URL_SECRET_1]&lang=en now"


# ---------- general behaviour ----------

def test_empty_and_none():
    assert red("").text == "" and red("").total == 0
    assert red(None).text == ""


def test_text_without_pii_unchanged():
    text = "Hi Aditya, the sprint demo is next Tuesday. Please confirm."
    r = red(text)
    assert r.text == text and r.counts == {} and r.total == 0


def test_redaction_is_idempotent():
    once = red("mail ravi@gmail.com or +91 98765 43210, OTP is 482913").text
    assert red(once).text == once and red(once).total == 0


def test_counts_cover_every_type_in_one_text():
    r = red("ravi@gmail.com +91 98765 43210 4111 1111 1111 1111 PAN ABCDE1234F OTP 482913")
    assert set(r.counts) == {"EMAIL", "PHONE", "CARD", "PAN", "CODE"} and r.total == 5


def test_unicode_text_survives():
    assert red("धन्यवाद ₹500 – thanks, ravi@x.com").text == "धन्यवाद ₹500 – thanks, [EMAIL_1]@x.com"


def test_redactor_instances_are_independent():
    a, b = Redactor(), Redactor()
    assert a.redact("x@y.com").text == b.redact("z@y.com").text == "[EMAIL_1]@y.com"


# ---------- regressions found while testing ----------

def test_phone_with_country_code_is_not_mistaken_for_aadhaar():
    r = red("Call +919876543210 now")
    assert r.text == "Call [PHONE_1] now" and r.counts == {"PHONE": 1}


def test_card_found_even_when_next_to_a_phone_number():
    r = red("+91 98765 43210 4111 1111 1111 1111")
    assert r.counts == {"PHONE": 1, "CARD": 1} and "4111" not in r.text and "98765" not in r.text


def test_card_found_after_unrelated_digit_groups():
    r = red("ref 12 34 card 4111 1111 1111 1111")
    assert r.counts == {"CARD": 1} and r.text.startswith("ref 12 34 card [CARD_1]")
