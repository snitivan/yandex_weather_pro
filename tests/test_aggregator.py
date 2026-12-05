"""Тесты парсинга и логики агрегатора (без сетевых запросов)."""

import asyncio
from datetime import datetime, timezone

import pytest

from custom_components.yandex_weather_pro.core.aggregator import WeatherAggregator
from custom_components.yandex_weather_pro.core.models import MagneticStormLevel


@pytest.fixture
def agg(tmp_path):
    return WeatherAggregator(
        lat=52.3, lon=104.3, yandex_api_key="test-key",
        cache_dir=str(tmp_path), tz_offset=8,
    )


YANDEX_PAYLOAD = {
    "now": 1000,
    "fact": {
        "temp": -5,
        "feels_like": -10,
        "condition": "light-snow",
        "cloudness": 0.0,
        "uv_index": 3,
        "pressure_mm": 745,
        "pressure_pa": 993,
        "humidity": 80,
        "is_thunder": False,
    },
    "forecasts": [
        {
            "date": "2026-12-05",
            "sunrise": "08:24",
            "sunset": "16:51",
            "moon": 8,
            "parts": {
                "day": {"temp_min": -8, "temp_max": -3, "condition": "snow", "prec_prob": 70},
                "night": {"temp_min": -12, "temp_max": -9, "condition": "clear"},
            },
            "hours": [
                {"hour": "9", "hour_ts": 900, "temp": -6},
                {"hour": "10", "hour_ts": 1100, "temp": -5, "condition": "cloudy"},
            ],
        },
        {
            "date": "2026-12-06",
            "sunrise": "08:26",
            "sunset": "16:50",
            "moon_code": 0,
            "parts": {"day": {"temp_min": -10, "temp_max": -4}},
            "hours": [],
        },
    ],
}


def test_parse_fact(agg):
    fact = agg._parse_yandex_fact(YANDEX_PAYLOAD)
    assert fact.temperature == -5
    assert fact.condition_ru == "Небольшой снег"
    assert fact.cloudiness == 0.0
    assert fact.uv_level == "moderate"
    assert fact.pressure_pa == 993


def test_parse_daily_forecasts(agg):
    daily = agg._parse_daily_forecasts(YANDEX_PAYLOAD)
    assert len(daily) == 2
    assert [p.part for p in daily[0].parts] == ["day", "night"]
    assert daily[0].parts[0].condition_ru == "Снег"
    # Прошедший час (hour_ts < now) отфильтрован, час нормализован к "HH"
    assert len(daily[0].hours) == 1
    assert daily[0].hours[0].time == "10"
    assert daily[0].moon_phase_text == "Новолуние"
    assert daily[1].moon_phase_text == "Полнолуние"
    assert daily[0].daylight_duration == "8ч 27м"


def test_parse_full_yandex_flattens_hours(agg):
    yandex, sun_moon, daily = agg._parse_full_yandex(YANDEX_PAYLOAD)
    assert yandex.hourly_forecast == [h for d in daily for h in d.hours]
    assert sun_moon.sunrise == "08:24"
    assert sun_moon.moon_day == 1


def test_parse_sun_moon_empty(agg):
    assert agg._parse_sun_moon_data({}) is None


def test_noaa_timestamp_is_utc(agg):
    for value in ("2026-12-05T00:00:00", "2026-12-05 00:00:00", "2026-12-05T00:00:00.000"):
        parsed = agg._parse_noaa_timestamp(value)
        assert parsed.tzinfo == timezone.utc
    with pytest.raises(ValueError):
        agg._parse_noaa_timestamp("not-a-date")


@pytest.mark.parametrize(("kp", "level"), [
    (4.9, MagneticStormLevel.QUIET),
    (5.0, MagneticStormLevel.MINOR_STORM_G1),
    (5.9, MagneticStormLevel.MINOR_STORM_G1),
    (6.0, MagneticStormLevel.MODERATE_STORM_G2),
    (7.0, MagneticStormLevel.STRONG_STORM_G3),
    (8.0, MagneticStormLevel.SEVERE_STORM_G4),
    (9.0, MagneticStormLevel.EXTREME_STORM_G5),
    (9.5, MagneticStormLevel.EXTREME_STORM_G5),
])
def test_kp_to_storm_level(agg, kp, level):
    assert agg._kp_to_storm_level(kp) == level


def test_fetch_noaa(agg, monkeypatch):
    records = [
        {"time_tag": "2026-12-05T00:00:00Z", "kp": 2.0, "observed": "observed"},
        {"time_tag": "bad", "kp": 1.0},
        {"time_tag": "2026-12-05T03:00:00Z", "kp": 5.3, "observed": "estimated"},
        {"time_tag": "2026-12-08T00:00:00Z", "kp": 2.0, "observed": "predicted"},
    ]

    async def fake_fetch(session, url, headers=None):
        return records

    monkeypatch.setattr(agg, "_fetch_with_timeout", fake_fetch)
    result = asyncio.run(agg._fetch_noaa(session=None))

    # Текущее значение — последняя observed/estimated, а не прогноз из будущего
    assert result.kp_index == 5.3
    assert result.storm_level == MagneticStormLevel.MINOR_STORM_G1
    assert result.timestamp == datetime(2026, 12, 5, 3, 0, tzinfo=timezone.utc)
    assert len(result.forecast) == 3  # запись с битым временем пропущена
    assert result.forecast[1]["storm_level"] == "minor_storm_G1"
    assert result.forecast[1]["observed"] == "estimated"
    assert result.forecast[-1]["observed"] == "predicted"


def test_fetch_noaa_current_not_from_future(agg, monkeypatch):
    """Регрессия: data[-1] — прогноз на 3 дня вперёд, текущий Kp берётся из observed/estimated."""
    records = [
        {"time_tag": "2026-12-05T12:00:00Z", "kp": 1.67, "observed": "observed"},
        {"time_tag": "2026-12-05T15:00:00Z", "kp": 4.67, "observed": "estimated"},
        {"time_tag": "2026-12-08T00:00:00Z", "kp": 2.0, "observed": "predicted"},
    ]

    async def fake_fetch(session, url, headers=None):
        return records

    monkeypatch.setattr(agg, "_fetch_with_timeout", fake_fetch)
    result = asyncio.run(agg._fetch_noaa(session=None))

    assert result.kp_index == 4.67
    assert result.timestamp == datetime(2026, 12, 5, 15, 0, tzinfo=timezone.utc)


def test_fetch_noaa_uses_noaa_scale(agg, monkeypatch):
    """Уровень бури берётся из официальной шкалы noaa_scale (Kp 4.67 -> G1)."""
    records = [
        {"time_tag": "2026-12-05T21:00:00Z", "kp": 4.67, "observed": "estimated", "noaa_scale": "G1"},
    ]

    async def fake_fetch(session, url, headers=None):
        return records

    monkeypatch.setattr(agg, "_fetch_with_timeout", fake_fetch)
    result = asyncio.run(agg._fetch_noaa(session=None))

    assert result.kp_index == 4.67
    assert result.storm_level == MagneticStormLevel.MINOR_STORM_G1


def test_fetch_noaa_invalid_data(agg, monkeypatch):
    async def fake_fetch(session, url, headers=None):
        return {"unexpected": "dict"}

    monkeypatch.setattr(agg, "_fetch_with_timeout", fake_fetch)
    result = asyncio.run(agg._fetch_noaa(session=None))
    assert result.kp_index is None


@pytest.mark.parametrize(("uv", "level"), [
    (None, None), (0, "low"), (2, "low"), (3, "moderate"),
    (5, "moderate"), (6, "high"), (7, "high"), (8, "very_high"),
    (10, "very_high"), (11, "extreme"),
])
def test_uv_levels(agg, uv, level):
    assert agg._get_uv_level(uv)[0] == level


@pytest.mark.parametrize(("aqi", "level"), [
    (None, None), (50, "good"), (51, "moderate"), (100, "moderate"),
    (150, "sensitive"), (200, "unhealthy"), (300, "very_unhealthy"),
    (500, "hazardous"),
])
def test_aqi_levels(agg, aqi, level):
    assert agg._get_aqi_level(aqi)[0] == level


def test_waqi_uses_custom_token(tmp_path, monkeypatch):
    agg = WeatherAggregator(52.3, 104.3, cache_dir=str(tmp_path), waqi_token="my-token")
    captured = {}

    async def fake_fetch(session, url, headers=None):
        captured["url"] = url
        return {"status": "ok", "data": {"aqi": 42, "iaqi": {"pm25": {"v": 12}}}}

    monkeypatch.setattr(agg, "_fetch_with_timeout", fake_fetch)
    result = asyncio.run(agg._fetch_waqi(session=None))

    assert "token=my-token" in captured["url"]
    assert result.available
    assert result.aqi == 42
    assert result.pm25 == 12
    assert result.aqi_level == "good"


def test_waqi_defaults_to_demo_token(agg, monkeypatch):
    captured = {}

    async def fake_fetch(session, url, headers=None):
        captured["url"] = url
        return {"status": "error"}

    monkeypatch.setattr(agg, "_fetch_with_timeout", fake_fetch)
    asyncio.run(agg._fetch_waqi(session=None))
    assert "token=demo" in captured["url"]


def test_yandex_skipped_without_key(tmp_path):
    agg = WeatherAggregator(52.3, 104.3, cache_dir=str(tmp_path))
    yandex, sun_moon, daily = asyncio.run(agg._fetch_yandex(session=None))
    assert yandex.temperature is None
    assert sun_moon is None
    assert daily == []


def test_yandex_limit_falls_back_to_cache(agg):
    agg.cache.save_cache(YANDEX_PAYLOAD)
    for _ in range(agg.YANDEX_DAILY_LIMIT):
        agg.cache.increment_request_count()

    yandex, sun_moon, daily = asyncio.run(agg._fetch_yandex(session=None))
    assert yandex.is_cached
    assert yandex.temperature == -5
    assert len(daily) == 2


def test_yandex_interval_skips_request(agg, monkeypatch):
    calls = []

    async def fake_fetch(session, url, headers=None):
        calls.append(url)
        return YANDEX_PAYLOAD

    monkeypatch.setattr(agg, "_fetch_with_timeout", fake_fetch)
    asyncio.run(agg._fetch_yandex(session=None))
    asyncio.run(agg._fetch_yandex(session=None))
    assert len(calls) == 1  # второй вызов взят из внутреннего кэша по интервалу


def test_normalize_hour(agg):
    assert agg._normalize_hour("9") == "09"
    assert agg._normalize_hour("23") == "23"
    assert agg._normalize_hour(None) is None
    assert agg._normalize_hour("bad") == "bad"
