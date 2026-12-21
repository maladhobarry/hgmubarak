"""Règles de codification des entités (cahier des charges, section Organisation, COD-01 à COD-05).

Chaque entité reçoit un code formé du code de son parent et de son propre segment :
SM01, puis SM01-SN, SM01-SN-BM01, SM01-SN-BM01-B02, SM01-SN-BM01-B02-S01.
Ces fonctions sont pures : elles ne touchent pas la base, ce qui les rend simples à tester.
"""

import re
from enum import StrEnum

from hgmubarak_api.i18n import TranslatedError, tr


class EntityType(StrEnum):
    SOCIETE_MERE = "societe_mere"
    PAYS = "pays"
    BOUTIQUE_MERE = "boutique_mere"
    BRANCHE = "branche"
    SOUS_BRANCHE = "sous_branche"


# Libellés avec leur article, pour des messages d'erreur corrects en français.
TYPE_LABELS: dict[EntityType, str] = {
    EntityType.SOCIETE_MERE: "une société mère",
    EntityType.PAYS: "un pays",
    EntityType.BOUTIQUE_MERE: "une boutique mère",
    EntityType.BRANCHE: "une branche",
    EntityType.SOUS_BRANCHE: "une sous-branche",
}

# Type d'entité autorisé sous chaque type de parent (None = racine).
CHILD_TYPE: dict[EntityType | None, EntityType] = {
    None: EntityType.SOCIETE_MERE,
    EntityType.SOCIETE_MERE: EntityType.PAYS,
    EntityType.PAYS: EntityType.BOUTIQUE_MERE,
    EntityType.BOUTIQUE_MERE: EntityType.BRANCHE,
    EntityType.BRANCHE: EntityType.SOUS_BRANCHE,
    EntityType.SOUS_BRANCHE: EntityType.SOUS_BRANCHE,  # profondeur libre (COD-02)
}

# Préfixe du segment numéroté de chaque type ; le pays utilise son code ISO à 2 lettres.
SEGMENT_PREFIX: dict[EntityType, str] = {
    EntityType.SOCIETE_MERE: "SM",
    EntityType.BOUTIQUE_MERE: "BM",
    EntityType.BRANCHE: "B",
    EntityType.SOUS_BRANCHE: "S",
}

COUNTRY_RE = re.compile(r"^[A-Z]{2}$")
# Forme attendue de chaque segment, niveau par niveau (le dernier se répète : sous-branches).
SEGMENT_RES = (
    re.compile(r"SM\d{2,3}"),
    re.compile(r"[A-Z]{2}"),
    re.compile(r"BM\d{2,3}"),
    re.compile(r"B\d{2,3}"),
    re.compile(r"S\d{2,3}"),
)
MAX_NUMBER = 999


class CodificationError(TranslatedError):
    """Règle de codification non respectée ; le message (traduit) s'affiche à l'utilisateur."""


def expected_child_type(parent_type: EntityType | None) -> EntityType:
    return CHILD_TYPE[parent_type]


def check_child_type(parent_type: EntityType | None, child_type: EntityType) -> None:
    expected = expected_child_type(parent_type)
    if child_type is not expected:
        where = (
            tr("entity_where_under", parent=tr(f"type_{parent_type.value}"))
            if parent_type
            else tr("entity_where_root")
        )
        raise CodificationError(
            "entity_wrong_type",
            child=tr(f"type_{child_type.value}"),
            where=where,
            expected=tr(f"type_{expected.value}"),
        )


def numbered_segment(entity_type: EntityType, number: int) -> str:
    if entity_type is EntityType.PAYS:
        raise CodificationError("country_numbered")
    if not 1 <= number <= MAX_NUMBER:
        raise CodificationError("number_out_of_range", max=MAX_NUMBER, number=number)
    return f"{SEGMENT_PREFIX[entity_type]}{number:02d}"


def country_segment(country_code: str | None) -> str:
    code = (country_code or "").strip().upper()
    if not COUNTRY_RE.fullmatch(code):
        raise CodificationError("country_code_invalid")
    return code


def segment_number(segment: str) -> int:
    """Numéro porté par un segment (« B07 » → 7, « BM12 » → 12)."""
    digits = segment.lstrip("SMB")
    if not digits.isdigit():
        raise CodificationError("segment_without_number", segment=segment)
    return int(digits)


def next_number(existing_segments: list[str]) -> int:
    """Prochain numéro libre : le plus grand existant + 1 (un numéro n'est jamais réutilisé)."""
    return max((segment_number(s) for s in existing_segments), default=0) + 1


def child_code(parent_code: str | None, segment: str) -> str:
    return f"{parent_code}-{segment}" if parent_code else segment


def code_to_path(code: str) -> str:
    """Code lisible → chemin ltree (« SM01-SN » → « SM01.SN »)."""
    return code.replace("-", ".")


def is_valid_code(code: str) -> bool:
    """Vérifie un code segment par segment (sans expression régulière imbriquée)."""
    if len(code) > 255:
        return False
    for index, segment in enumerate(code.split("-")):
        pattern = SEGMENT_RES[min(index, len(SEGMENT_RES) - 1)]
        if not pattern.fullmatch(segment):
            return False
    return True


def lineage_codes(code: str) -> list[str]:
    """Codes de toute la lignée, de la racine à l'entité elle-même (COD-04)."""
    parts = code.split("-")
    return ["-".join(parts[: i + 1]) for i in range(len(parts))]
