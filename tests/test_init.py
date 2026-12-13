"""Тест слияния данных записи и опций (опции имеют приоритет)."""

import json
from pathlib import Path
from types import SimpleNamespace

from custom_components.yandex_weather_pro import _merged_config

MANIFEST_PATH = (
    Path(__file__).resolve().parent.parent
    / "custom_components" / "yandex_weather_pro" / "manifest.json"
)


def test_manifest_key_order():
    """Требование hassfest: domain, name, затем остальные ключи по алфавиту."""
    keys = list(json.loads(MANIFEST_PATH.read_text(encoding="utf-8")))
    assert keys[:2] == ["domain", "name"]
    assert keys[2:] == sorted(keys[2:])


def _make_coordinator_for_io(tmp_path):
    """Координатор без __init__ (DataUpdateCoordinator требует настоящий hass)."""
    from custom_components.yandex_weather_pro.coordinator import UnifiedWeatherCoordinator
    from custom_components.yandex_weather_pro.const import CACHE_DIR_NAME, LEGACY_CACHE_DIR_NAME

    coord = object.__new__(UnifiedWeatherCoordinator)
    coord._legacy_dir = tmp_path / LEGACY_CACHE_DIR_NAME
    coord._cache_base = tmp_path / CACHE_DIR_NAME
    coord._aggregator_kwargs = {
        "lat": 52.3,
        "lon": 104.3,
        "cache_dir": str(coord._cache_base / "52.3_104.3"),
    }
    return coord


def test_create_aggregator_migrates_legacy_cache(tmp_path):
    coord = _make_coordinator_for_io(tmp_path)
    legacy_location = coord._legacy_dir / "52.3_104.3"
    legacy_location.mkdir(parents=True)
    (legacy_location / "request_count.json").write_text("{}", encoding="utf-8")

    agg = coord._create_aggregator()

    assert not coord._legacy_dir.exists()
    assert (coord._cache_base / "52.3_104.3" / "request_count.json").exists()
    assert agg.cache.cache_dir == coord._cache_base / "52.3_104.3"


def test_create_aggregator_keeps_legacy_when_new_cache_exists(tmp_path):
    coord = _make_coordinator_for_io(tmp_path)
    coord._legacy_dir.mkdir()
    coord._cache_base.mkdir()

    coord._create_aggregator()

    assert coord._legacy_dir.is_dir()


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
