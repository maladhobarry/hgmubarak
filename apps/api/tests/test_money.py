from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from hgmubarak_api.money import Money, MoneyError, convert, minor_units

amounts = st.integers(min_value=-(10**15), max_value=10**15)


def test_xof_has_no_decimals() -> None:
    assert minor_units("XOF") == 0
    assert Money.from_decimal("1250000", "XOF") == Money(1_250_000, "XOF")


def test_usd_is_stored_in_cents() -> None:
    assert Money.from_decimal("12.50", "USD") == Money(1250, "USD")
    assert Money(1250, "USD").to_decimal() == Decimal("12.50")


def test_too_many_decimals_is_refused() -> None:
    with pytest.raises(MoneyError):
        Money.from_decimal("10.5", "XOF")


@pytest.mark.parametrize("bad", [1.5, True, "100"])
def test_amount_must_be_an_integer(bad: object) -> None:
    with pytest.raises(MoneyError):
        Money(bad, "XOF")  # type: ignore[arg-type]


def test_unknown_currency_is_refused() -> None:
    with pytest.raises(MoneyError):
        Money(1, "ZZZ")


def test_cannot_mix_currencies() -> None:
    with pytest.raises(MoneyError):
        _ = Money(1, "XOF") + Money(1, "USD")


def test_convert_cny_invoice_to_xof() -> None:
    # Exigence DEV-03 : 10 000 CNY au taux convenu 84.3215 XOF donnent 843 215 XOF.
    invoice = Money.from_decimal("10000", "CNY")
    assert convert(invoice, Decimal("84.3215"), "XOF") == Money(843_215, "XOF")


def test_convert_rounds_half_to_even_once() -> None:
    # 1 USD (100 cents) : 650,5 s'arrondit à 650 (pair), 651,5 à 652 (pair).
    assert convert(Money(100, "USD"), Decimal("650.5"), "XOF") == Money(650, "XOF")
    assert convert(Money(100, "USD"), Decimal("651.5"), "XOF") == Money(652, "XOF")


@pytest.mark.parametrize("rate", [Decimal(0), Decimal(-1), 1.5])
def test_rate_must_be_positive_decimal(rate: object) -> None:
    with pytest.raises(MoneyError):
        convert(Money(100, "USD"), rate, "XOF")  # type: ignore[arg-type]


@given(amounts, amounts, amounts)
def test_addition_is_exact_and_associative(a: int, b: int, c: int) -> None:
    x, y, z = Money(a, "XOF"), Money(b, "XOF"), Money(c, "XOF")
    assert (x + y) + z == x + (y + z) == Money(a + b + c, "XOF")


@given(amounts, amounts)
def test_subtraction_undoes_addition(a: int, b: int) -> None:
    assert (Money(a, "XOF") + Money(b, "XOF")) - Money(b, "XOF") == Money(a, "XOF")


@given(st.lists(amounts, max_size=50))
def test_consolidated_total_equals_sum_of_cashboxes(balances: list[int]) -> None:
    # Invariant : la somme des caisses est égale au total consolidé, sans perte.
    total = Money(0, "XOF")
    for balance in balances:
        total = total + Money(balance, "XOF")
    assert total.amount == sum(balances)


@given(st.integers(min_value=0, max_value=10**12))
def test_conversion_with_rate_one_is_identity(amount: int) -> None:
    assert convert(Money(amount, "XOF"), Decimal(1), "GNF") == Money(amount, "GNF")
