"""Briques de sécurité de la connexion (ADR 0007) : mots de passe, codes PIN, jetons, numéros.

- Mots de passe et codes PIN : Argon2id (argon2-cffi), jamais stockés en clair.
- Jetons de session et secrets d'appareil : 256 bits aléatoires ; seule leur empreinte SHA-256
  est en base, une fuite de la base ne permet donc pas d'ouvrir une session.
"""

import hashlib
import hmac
import itertools
import re
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

_hasher = PasswordHasher()

# Empreinte calculée une fois : vérifiée quand le numéro est inconnu, pour que la réponse
# prenne le même temps et ne révèle pas si un compte existe.
_DUMMY_HASH = _hasher.hash(secrets.token_urlsafe(16))

PASSWORD_MIN = 8
PASSWORD_MAX = 128
PIN_LENGTH = 4

# Mots de passe parmi les plus utilisés (liste courte, complétée par la règle du numéro).
COMMON_PASSWORDS = frozenset(
    {
        "12345678",
        "123456789",
        "1234567890",
        "87654321",
        "00000000",
        "11111111",
        "password",
        "password1",
        "motdepasse",
        "azertyuiop",
        "azerty123",
        "qwertyuiop",
        "qwerty123",
        "senegal1",
        "senegal123",
        "dakar123",
        "bonjour1",
        "iloveyou",
        "abcd1234",
        "admin123",
        "hgmubarak",
    }
)


class RuleError(ValueError):
    """Valeur refusée : le message est affiché tel quel à l'utilisateur."""


# ---------- mots de passe et codes PIN ----------


def hash_secret(value: str) -> str:
    return _hasher.hash(value)


def verify_secret(stored_hash: str | None, value: str) -> bool:
    """Vérifie un mot de passe ou un PIN ; prend le même temps si `stored_hash` est absent."""
    try:
        return _hasher.verify(stored_hash or _DUMMY_HASH, value) and stored_hash is not None
    except (VerificationError, InvalidHashError):
        return False


def needs_rehash(stored_hash: str) -> bool:
    return _hasher.check_needs_rehash(stored_hash)


def check_password(password: str, *, phone: str | None = None) -> None:
    """Règles ASVS 5.0 (V6.2) : longueur, mots courants interdits, aucune règle de composition."""
    if len(password) < PASSWORD_MIN:
        raise RuleError(f"Le mot de passe doit avoir au moins {PASSWORD_MIN} caractères.")
    if len(password) > PASSWORD_MAX:
        raise RuleError(f"Le mot de passe doit avoir au plus {PASSWORD_MAX} caractères.")
    if password.lower() in COMMON_PASSWORDS or len(set(password)) < 3:
        raise RuleError("Ce mot de passe est trop facile à deviner. Choisissez-en un autre.")
    if phone:
        national = national_number(phone)
        if national and national in re.sub(r"\D", "", password):
            raise RuleError("Le mot de passe ne doit pas contenir votre numéro de téléphone.")


def check_pin(pin: str) -> None:
    """Code PIN de 4 chiffres, en refusant les suites trop simples (0000, 1234, 9876…)."""
    if not re.fullmatch(rf"\d{{{PIN_LENGTH}}}", pin):
        raise RuleError(f"Le code PIN doit avoir exactement {PIN_LENGTH} chiffres.")
    digits = [int(c) for c in pin]
    steps = {b - a for a, b in itertools.pairwise(digits)}
    if steps in ({0}, {1}, {-1}) or pin in {"1212", "2580", "0852", "1122", "6969"}:
        raise RuleError("Ce code PIN est trop simple. Choisissez-en un autre.")


_UNAMBIGUOUS = "abcdefghjkmnpqrstuvwxyz23456789"


def temporary_password() -> str:
    """Mot de passe provisoire lisible (sans 0/O, 1/l/i), à changer à la première connexion."""
    return "-".join("".join(secrets.choice(_UNAMBIGUOUS) for _ in range(4)) for _ in range(3))


# ---------- jetons ----------


def new_token() -> str:
    return secrets.token_urlsafe(32)


def token_digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def same_digest(a: str, b: str) -> bool:
    return hmac.compare_digest(a, b)


# ---------- numéros de téléphone ----------

DEFAULT_COUNTRY_PREFIX = "+221"  # Sénégal ; un numéro saisi sans indicatif est sénégalais.
_E164 = re.compile(r"\+[1-9]\d{7,14}")
_COUNTRY_PREFIXES = ("+221", "+224", "+223", "+225", "+222", "+220", "+245")


def normalize_phone(raw: str) -> str:
    """« 77 123 45 67 », « 00221771234567 » ou « +221 77-123-45-67 » -> « +221771234567 »."""
    compact = re.sub(r"[\s.\-()]", "", raw.strip())
    if compact.startswith("00"):
        compact = "+" + compact[2:]
    if not compact.startswith("+"):
        compact = DEFAULT_COUNTRY_PREFIX + compact
    if not _E164.fullmatch(compact):
        raise RuleError("Ce numéro de téléphone n'est pas valide.")
    return compact


def national_number(phone: str) -> str:
    """Partie nationale d'un numéro normalisé (sans indicatif pays)."""
    for prefix in _COUNTRY_PREFIXES:
        if phone.startswith(prefix):
            return phone[len(prefix) :]
    return phone.lstrip("+")
