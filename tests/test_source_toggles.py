"""Отключение источников NOAA / WAQI / Open-Meteo в настройках."""

import asyncio
from types import SimpleNamespace

from custom_components.yandex_weather_pro import _merged_config
from custom_components.yandex_weather_pro.core.aggregator import WeatherAggregator
from custom_components.yandex_weather_pro.core.models import AggregatedWeather
from custom_components.yandex_weather_pro.sensor import (
    SENSORS, _VALUE_GETTERS, _enabled_descriptions,
    NOAA_SENSOR_KEYS, WAQI_SENSOR_KEYS, OPEN_METEO_SENSOR_KEYS,
)


def make_agg(tmp_path, **flags) -> WeatherAggregator:
    return WeatherAggregator(52.3, 104.3, cache_dir=str(tmp_path), **flags)


def run_coro(coro):
    # aiohttp/aiodns при создании ClientSession требует SelectorEventLoop на Windows
    with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop) as runner:
        return runner.run(coro)


def test_disabled_sources_make_no_requests(tmp_path, monkeypatch):
    agg = make_agg(tmp_path, enable_noaa=False, enable_waqi=False, enable_openmeteo=False)
    calls = []

    async def counting_fetch(session, url, headers=None):
        calls.append(url)
        return None

    monkeypatch.setattr(agg, "_fetch_with_timeout", counting_fetch)
    result = run_coro(agg.aggregate())

    assert calls == []  # Яндекс тоже пропущен (ключ не задан)
    assert result.geomagnetic.kp_index is None
    assert result.air_quality.available is False
    assert result.openmeteo.soil_temperature is None


def test_only_enabled_source_is_fetched(tmp_path, monkeypatch):
    agg = make_agg(tmp_path, enable_noaa=True, enable_waqi=False, enable_openmeteo=False)
    calls = []

    async def counting_fetch(session, url, headers=None):
        calls.append(url)
        return []

    monkeypatch.setattr(agg, "_fetch_with_timeout", counting_fetch)
    run_coro(agg.aggregate())

    assert len(calls) == 1
    assert "noaa" in calls[0]


def test_sources_enabled_by_default(tmp_path, monkeypatch):
    agg = make_agg(tmp_path)
    calls = []

    async def counting_fetch(session, url, headers=None):
        calls.append(url)
        return None

    monkeypatch.setattr(agg, "_fetch_with_timeout", counting_fetch)
    run_coro(agg.aggregate())

    assert len(calls) == 3  # NOAA + WAQI + Open-Meteo


def test_sensor_filtering_by_source():
    coord = SimpleNamespace(enable_noaa=False, enable_waqi=True, enable_open_meteo=False)
    keys = {d.key for d in _enabled_descriptions(coord)}
    assert not (keys & NOAA_SENSOR_KEYS)
    assert not (keys & OPEN_METEO_SENSOR_KEYS)
    assert WAQI_SENSOR_KEYS <= keys
    assert "yandex_temperature" in keys
    assert "sunrise" in keys

    all_on = SimpleNamespace(enable_noaa=True, enable_waqi=True, enable_open_meteo=True)
    assert {d.key for d in _enabled_descriptions(all_on)} == {d.key for d in SENSORS}


def test_source_key_sets_do_not_overlap():
    assert NOAA_SENSOR_KEYS.isdisjoint(WAQI_SENSOR_KEYS)
    assert NOAA_SENSOR_KEYS.isdisjoint(OPEN_METEO_SENSOR_KEYS)
    assert WAQI_SENSOR_KEYS.isdisjoint(OPEN_METEO_SENSOR_KEYS)


def test_storm_level_none_without_kp():
    data = AggregatedWeather()
    assert _VALUE_GETTERS["kp_index"](data) is None
    assert _VALUE_GETTERS["storm_level"](data) is None


def test_options_override_toggles():
    entry = SimpleNamespace(
        data={"enable_noaa": True, "enable_waqi": True},
        options={"enable_noaa": False},
    )
    config = _merged_config(entry)
    assert config["enable_noaa"] is False
    assert config["enable_waqi"] is True
