import pytest

from snowfare.config import ConfigError, build_config, parse_env_file


def test_parse_env_file_ignores_comments_and_quotes(tmp_path):
    f = tmp_path / "x.env"
    f.write_text('# comentário\nORIGIN=GYN\nCURRENCY="BRL"\nexport MODE=fixed\n\n', encoding="utf-8")
    assert parse_env_file(f) == {"ORIGIN": "GYN", "CURRENCY": "BRL", "MODE": "fixed"}


def test_build_config_parses_fields(cfg):
    assert cfg.origin == "GYN"
    assert cfg.destination_airports == ["SCL", "YVR"]
    assert (cfg.trip_min, cfg.trip_max) == (7, 14)
    assert cfg.target_price == 2500


@pytest.mark.parametrize("key,value", [
    ("ORIGIN", "GO1"), ("TRAVEL_FROM", "01/06/2027"), ("MODE", "tudo"),
    ("TRIP_LENGTH_DAYS", "14-7"), ("TARGET_PRICE", "-1"), ("DESTINATION_AIRPORTS", "SCL,XX"),
])
def test_invalid_values_raise(raw, tmp_path, key, value):
    raw[key] = value
    with pytest.raises(ConfigError):
        build_config(raw, tmp_path)
