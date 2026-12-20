import pytest

from hgmubarak_api.codification import (
    CodificationError,
    EntityType,
    check_child_type,
    child_code,
    code_to_path,
    country_segment,
    expected_child_type,
    is_valid_code,
    lineage_codes,
    next_number,
    numbered_segment,
    segment_number,
)


@pytest.mark.parametrize(
    ("parent", "child"),
    [
        (None, EntityType.SOCIETE_MERE),
        (EntityType.SOCIETE_MERE, EntityType.PAYS),
        (EntityType.PAYS, EntityType.BOUTIQUE_MERE),
        (EntityType.BOUTIQUE_MERE, EntityType.BRANCHE),
        (EntityType.BRANCHE, EntityType.SOUS_BRANCHE),
        (EntityType.SOUS_BRANCHE, EntityType.SOUS_BRANCHE),  # COD-02 : profondeur libre
    ],
)
def test_allowed_child_types(parent: EntityType | None, child: EntityType) -> None:
    assert expected_child_type(parent) is child
    check_child_type(parent, child)


def test_wrong_child_type_message_is_clear_french() -> None:
    with pytest.raises(CodificationError, match="Impossible de créer une branche sous un pays"):
        check_child_type(EntityType.PAYS, EntityType.BRANCHE)
    with pytest.raises(CodificationError, match="à la racine"):
        check_child_type(None, EntityType.PAYS)


@pytest.mark.parametrize(
    ("entity_type", "number", "segment"),
    [
        (EntityType.SOCIETE_MERE, 1, "SM01"),
        (EntityType.BOUTIQUE_MERE, 3, "BM03"),
        (EntityType.BRANCHE, 12, "B12"),
        (EntityType.SOUS_BRANCHE, 120, "S120"),
    ],
)
def test_numbered_segment(entity_type: EntityType, number: int, segment: str) -> None:
    assert numbered_segment(entity_type, number) == segment


@pytest.mark.parametrize("number", [0, 1000])
def test_number_out_of_range(number: int) -> None:
    with pytest.raises(CodificationError):
        numbered_segment(EntityType.BRANCHE, number)


def test_country_is_not_numbered() -> None:
    with pytest.raises(CodificationError):
        numbered_segment(EntityType.PAYS, 1)


@pytest.mark.parametrize(("raw", "expected"), [("SN", "SN"), (" gn ", "GN")])
def test_country_segment(raw: str, expected: str) -> None:
    assert country_segment(raw) == expected


@pytest.mark.parametrize("raw", [None, "", "SEN", "S1"])
def test_country_segment_refuses_invalid(raw: str | None) -> None:
    with pytest.raises(CodificationError, match="2 lettres"):
        country_segment(raw)


def test_next_number_never_reuses_a_number() -> None:
    assert next_number([]) == 1
    assert next_number(["B01", "B02"]) == 3
    # B02 a été désactivée ou n'existe plus : on ne réutilise jamais son numéro.
    assert next_number(["B01", "B03"]) == 4
    assert segment_number("BM12") == 12


def test_segment_without_number_is_refused() -> None:
    with pytest.raises(CodificationError):
        segment_number("SN")


def test_codes_paths_and_lineage() -> None:
    code = child_code("SM01-SN-BM01", "B02")
    assert code == "SM01-SN-BM01-B02"
    assert child_code(None, "SM01") == "SM01"
    assert code_to_path(code) == "SM01.SN.BM01.B02"
    assert lineage_codes(code) == ["SM01", "SM01-SN", "SM01-SN-BM01", "SM01-SN-BM01-B02"]


@pytest.mark.parametrize(
    ("code", "valid"),
    [
        ("SM01", True),
        ("SM01-SN-BM01-B02-S01-S03", True),
        ("SM01-SEN", False),
        ("SM01-SN-B01", False),
        ("sm01", False),
    ],
)
def test_code_format(code: str, valid: bool) -> None:
    assert is_valid_code(code) is valid


def test_overlong_code_is_invalid() -> None:
    assert is_valid_code("SM01-SN-BM01-B01" + "-S01" * 70) is False
