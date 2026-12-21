"""Messages du serveur en français et en anglais."""

import pytest
from fastapi.testclient import TestClient

from hgmubarak_api.config import Environment, Settings
from hgmubarak_api.i18n import MESSAGES, Lang, set_language, tr
from hgmubarak_api.main import create_app
from hgmubarak_api.security import RuleError, check_pin


def test_every_message_exists_in_every_language() -> None:
    missing = [
        (key, lang) for key, texts in MESSAGES.items() for lang in Lang if not texts.get(lang)
    ]
    assert missing == []


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        (None, Lang.FR),
        ("en-US,en;q=0.9", Lang.EN),
        ("fr-SN", Lang.FR),
        ("wo, en;q=0.8", Lang.EN),
        ("de", Lang.FR),
    ],
)
def test_language_comes_from_accept_language(header: str | None, expected: Lang) -> None:
    assert set_language(header) is expected


def test_rule_errors_are_translated_when_shown() -> None:
    with pytest.raises(RuleError) as caught:
        check_pin("1234")
    set_language("en")
    assert str(caught.value) == "This PIN is too simple. Please choose another one."
    set_language("fr")
    assert str(caught.value) == "Ce code PIN est trop simple. Choisissez-en un autre."
    assert tr("entity_not_found", code="SM09") == "Entité introuvable : SM09"


def test_api_answers_in_the_requested_language() -> None:
    client = TestClient(create_app(Settings(environment=Environment.TEST)))
    english = client.get("/auth/moi", headers={"Accept-Language": "en"})
    assert english.json()["detail"] == "You are not signed in. Sign in to continue."
    assert english.headers["Content-Language"] == "en"
    french = client.get("/auth/moi")
    assert french.json()["detail"].startswith("Vous n'êtes pas connecté")
    assert french.headers["Content-Language"] == "fr"


def test_field_errors_name_the_field() -> None:
    client = TestClient(create_app(Settings(environment=Environment.TEST)))
    response = client.post(
        "/auth/connexion",
        json={"phone": "abcdefg", "password": "x"},
        headers={"X-HGM-Client": "test", "Accept-Language": "en"},
    )
    assert response.status_code == 422
    assert response.json() == {"detail": "This phone number is not valid.", "field": "phone"}
