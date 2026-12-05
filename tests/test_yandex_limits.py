"""Гарантии лимитов Яндекс: почасовой опрос, ≤24 запросов/сутки, потолок 30."""

import asyncio
from datetime import datetime, timedelta, timezone

import pytest

from custom_components.yandex_weather_pro.core.aggregator import WeatherAggregator

PAYLOAD = {"now": 1000, "fact": {"temp": -5}, "forecasts": []}


def make_agg(cache_dir: str) -> WeatherAggregator:
    return WeatherAggregator(52.3, 104.3, yandex_api_key="key", cache_dir=cache_dir)


def age_last_request(agg: WeatherAggregator) -> None:
    """Имитирует, что с последнего запроса прошёл 61 минут."""
    agg._last_yandex_update = datetime.now(timezone.utc) - timedelta(minutes=61)


def test_24_hourly_ticks_make_exactly_24_requests(tmp_path, monkeypatch):
    agg = make_agg(str(tmp_path))
    calls = []

    async def fake_fetch(session, url, headers=None):
        calls.append(url)
        return PAYLOAD

    monkeypatch.setattr(agg, "_fetch_with_timeout", fake_fetch)

    for _ in range(24):
        age_last_request(agg)
        asyncio.run(agg._fetch_yandex(session=None))
    assert len(calls) == 24
    assert agg.cache.get_request_count()["daily"] == 24

    # Внеплановый тик внутри часа (ручной refresh) — без запроса
    asyncio.run(agg._fetch_yandex(session=None))
    assert len(calls) == 24


def test_restart_within_hour_makes_no_request(tmp_path, monkeypatch):
    agg1 = make_agg(str(tmp_path))

    async def ok_fetch(session, url, headers=None):
        return PAYLOAD

    monkeypatch.setattr(agg1, "_fetch_with_timeout", ok_fetch)
    asyncio.run(agg1._fetch_yandex(session=None))

    # Новый агрегатор после "рестарта HA" с тем же кэшем
    agg2 = make_agg(str(tmp_path))
    calls = []

    async def counting_fetch(session, url, headers=None):
        calls.append(url)
        return PAYLOAD

    monkeypatch.setattr(agg2, "_fetch_with_timeout", counting_fetch)
    yandex, _, _ = asyncio.run(agg2._fetch_yandex(session=None))

    assert calls == []
    assert yandex.temperature == -5  # данные из файлового кэша, не пустые
    assert yandex.is_cached


def test_restart_after_hour_resumes_polling(tmp_path, monkeypatch):
    agg1 = make_agg(str(tmp_path))

    async def ok_fetch(session, url, headers=None):
        return PAYLOAD

    monkeypatch.setattr(agg1, "_fetch_with_timeout", ok_fetch)
    asyncio.run(agg1._fetch_yandex(session=None))

    agg2 = make_agg(str(tmp_path))
    calls = []

    async def counting_fetch(session, url, headers=None):
        calls.append(url)
        return PAYLOAD

    monkeypatch.setattr(agg2, "_fetch_with_timeout", counting_fetch)
    age_last_request(agg2)
    asyncio.run(agg2._fetch_yandex(session=None))
    assert len(calls) == 1


def test_daily_cap_blocks_31st_request(tmp_path, monkeypatch):
    agg = make_agg(str(tmp_path))
    agg.cache.save_cache(PAYLOAD)
    for _ in range(agg.YANDEX_DAILY_LIMIT):
        agg.cache.increment_request_count()
    age_last_request(agg)

    calls = []

    async def counting_fetch(session, url, headers=None):
        calls.append(url)
        return PAYLOAD

    monkeypatch.setattr(agg, "_fetch_with_timeout", counting_fetch)
    yandex, _, _ = asyncio.run(agg._fetch_yandex(session=None))

    assert calls == []
    assert yandex.is_cached
    assert yandex.temperature == -5


def test_failed_attempt_is_counted(tmp_path, monkeypatch):
    agg = make_agg(str(tmp_path))
    agg.cache.save_cache(PAYLOAD)

    async def fail_fetch(session, url, headers=None):
        return None

    monkeypatch.setattr(agg, "_fetch_with_timeout", fail_fetch)
    age_last_request(agg)
    before = agg.cache.get_request_count()["daily"]

    yandex, _, _ = asyncio.run(agg._fetch_yandex(session=None))

    assert agg.cache.get_request_count()["daily"] == before + 1
    assert yandex.is_cached


def test_last_request_time_persisted(tmp_path):
    agg = make_agg(str(tmp_path))
    assert agg.cache.get_last_request_time() is None
    agg.cache.increment_request_count()

    restored = make_agg(str(tmp_path))
    assert restored._last_yandex_update is not None
    assert restored._last_yandex_update.tzinfo is not None
