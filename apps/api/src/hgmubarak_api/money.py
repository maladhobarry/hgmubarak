"""Règles d'argent communes à tous les modules.

- Un montant est un entier dans la plus petite unité de sa devise (XOF : le franc ; USD : le cent).
- Un taux est un Decimal, jamais un float.
- La conversion arrondit au plus proche, les demis vers le pair (arrondi bancaire),
  une seule fois, à la fin du calcul.
"""

from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Decimal

# Nombre de décimales de chaque devise (ISO 4217). XOF et GNF n'en ont pas.
MINOR_UNITS: dict[str, int] = {
    "XOF": 0,
    "XAF": 0,
    "GNF": 0,
    "USD": 2,
    "EUR": 2,
    "CNY": 2,
    "AED": 2,
}


class MoneyError(ValueError):
    """Montant, devise ou taux invalide."""


def minor_units(currency: str) -> int:
    try:
        return MINOR_UNITS[currency]
    except KeyError as exc:
        raise MoneyError(f"Devise inconnue : {currency}") from exc


@dataclass(frozen=True, slots=True)
class Money:
    amount: int
    currency: str

    def __post_init__(self) -> None:
        if isinstance(self.amount, bool) or not isinstance(self.amount, int):
            raise MoneyError("Le montant doit être un entier en plus petite unité.")
        minor_units(self.currency)

    def __add__(self, other: "Money") -> "Money":
        self._same_currency(other)
        return Money(self.amount + other.amount, self.currency)

    def __sub__(self, other: "Money") -> "Money":
        self._same_currency(other)
        return Money(self.amount - other.amount, self.currency)

    def _same_currency(self, other: "Money") -> None:
        if other.currency != self.currency:
            raise MoneyError(f"Devises différentes : {self.currency} et {other.currency}")

    @classmethod
    def from_decimal(cls, value: Decimal | str, currency: str) -> "Money":
        """Crée un montant à partir d'une saisie (« 12.50 » USD devient 1250)."""
        quantum = Decimal(1).scaleb(-minor_units(currency))
        exact = Decimal(value)
        if exact.quantize(quantum, rounding=ROUND_HALF_EVEN) != exact:
            raise MoneyError(f"Trop de décimales pour {currency} : {value}")
        return cls(int(exact.scaleb(minor_units(currency))), currency)

    def to_decimal(self) -> Decimal:
        return Decimal(self.amount).scaleb(-minor_units(self.currency))


def convert(money: Money, rate: Decimal, target_currency: str) -> Money:
    """Convertit `money` en `target_currency` avec `rate` (1 unité source = rate unités cible)."""
    if not isinstance(rate, Decimal) or rate <= 0:
        raise MoneyError("Le taux doit être un Decimal strictement positif.")
    target_value = money.to_decimal() * rate
    quantum = Decimal(1).scaleb(-minor_units(target_currency))
    rounded = target_value.quantize(quantum, rounding=ROUND_HALF_EVEN)
    return Money.from_decimal(rounded, target_currency)
