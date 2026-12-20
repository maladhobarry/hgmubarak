"""Règles de sécurité de la connexion, sans base de données."""

import pytest

from hgmubarak_api.security import (
    RuleError,
    check_password,
    check_pin,
    hash_secret,
    national_number,
    needs_rehash,
    new_token,
    normalize_phone,
    temporary_password,
    token_digest,
    verify_secret,
)


@pytest.mark.parametrize(
    "raw",
    ["77 123 45 67", "771234567", "+221 77 123 45 67", "00221771234567", "+221-77.123(45)67"],
)
def test_phone_is_normalized(raw: str) -> None:
    assert normalize_phone(raw) == "+221771234567"


def test_foreign_phone_is_kept() -> None:
    assert normalize_phone("+224 620 00 00 00") == "+224620000000"
    assert national_number("+224620000000") == "620000000"


@pytest.mark.parametrize("raw", ["", "abc", "+0771234567", "12", "+2217712345678901234"])
def test_invalid_phone_is_refused(raw: str) -> None:
    with pytest.raises(RuleError, match="numéro"):
        normalize_phone(raw)


def test_secret_hash_round_trip() -> None:
    stored = hash_secret("un-mot-de-passe")
    assert stored.startswith("$argon2id$")
    assert verify_secret(stored, "un-mot-de-passe")
    assert not verify_secret(stored, "autre-chose")
    assert not needs_rehash(stored)


def test_missing_or_broken_hash_never_matches() -> None:
    assert not verify_secret(None, "quelque-chose")
    assert not verify_secret("pas-une-empreinte", "quelque-chose")


@pytest.mark.parametrize(
    ("password", "message"),
    [
        ("court", "au moins 8"),
        ("x" * 129, "au plus 128"),
        ("motdepasse", "trop facile"),
        ("AZERTYUIOP", "trop facile"),
        ("aaaaaaaaab", "trop facile"),
        ("moi771234567", "numéro de téléphone"),
    ],
)
def test_weak_passwords_are_refused(password: str, message: str) -> None:
    with pytest.raises(RuleError, match=message):
        check_password(password, phone="+221771234567")


def test_long_passphrase_without_composition_rules_is_accepted() -> None:
    check_password("ma boutique de liberte six", phone="+221771234567")
    check_password("un-mot-de-passe-solide")


@pytest.mark.parametrize("pin", ["123", "12345", "12a4", "    "])
def test_pin_must_have_four_digits(pin: str) -> None:
    with pytest.raises(RuleError, match="4 chiffres"):
        check_pin(pin)


@pytest.mark.parametrize("pin", ["0000", "7777", "1234", "6789", "9876", "3210", "1212", "2580"])
def test_simple_pins_are_refused(pin: str) -> None:
    with pytest.raises(RuleError, match="trop simple"):
        check_pin(pin)


@pytest.mark.parametrize("pin", ["4719", "1357", "8024"])
def test_reasonable_pins_are_accepted(pin: str) -> None:
    check_pin(pin)


def test_temporary_password_is_readable_and_valid() -> None:
    password = temporary_password()
    assert len(password) == 14
    assert not set(password) & set("0O1lI")
    check_password(password)
    assert temporary_password() != password


def test_tokens_are_random_and_stored_as_digest() -> None:
    token = new_token()
    assert len(token) >= 43
    assert new_token() != token
    assert len(token_digest(token)) == 64
    assert token_digest(token) != token
