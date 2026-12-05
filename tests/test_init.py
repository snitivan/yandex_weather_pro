"""Тест слияния данных записи и опций (опции имеют приоритет)."""

from types import SimpleNamespace

from custom_components.yandex_weather_pro import _merged_config


def test_options_override_data():
    entry = SimpleNamespace(
        data={"timezone_offset": 8, "waqi_token": "", "latitude": 52.3},
        options={"timezone_offset": 3},
    )
    config = _merged_config(entry)
    assert config["timezone_offset"] == 3
    assert config["waqi_token"] == ""
    assert config["latitude"] == 52.3


def test_empty_options():
    entry = SimpleNamespace(data={"timezone_offset": 8}, options={})
    assert _merged_config(entry)["timezone_offset"] == 8
