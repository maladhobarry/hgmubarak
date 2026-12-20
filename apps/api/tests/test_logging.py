import json

import pytest

from hgmubarak_api.logging import MASK, configure_logging, get_logger, redact_sensitive


def test_sensitive_keys_are_masked() -> None:
    event = {"event": "connexion", "password": "x", "user_pin": "1234", "amount": 500}
    assert redact_sensitive(None, "", event) == {
        "event": "connexion",
        "password": MASK,
        "user_pin": MASK,
        "amount": 500,
    }


def test_nested_secrets_are_masked() -> None:
    event = {"headers": {"Authorization": "Bearer abc", "accept": "json"}}
    assert redact_sensitive(None, "", event)["headers"] == {"Authorization": MASK, "accept": "json"}


def test_json_log_line_never_contains_secret(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging("info", json_output=True)
    get_logger("test").info("connexion", token="secret-value", user="awa")
    line = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert line["token"] == MASK
    assert "secret-value" not in json.dumps(line)


def test_debug_is_filtered_at_info_level(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging("info", json_output=True)
    get_logger("test").debug("detail")
    assert "detail" not in capsys.readouterr().out


def test_console_renderer_for_development(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging("debug", json_output=False)
    get_logger("test").debug("lisible")
    assert "lisible" in capsys.readouterr().out
