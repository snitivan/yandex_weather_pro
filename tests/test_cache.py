"""Тесты файлового кэша и счётчиков запросов."""

import json
from datetime import datetime, timedelta, timezone

from custom_components.yandex_weather_pro.core.cache import WeatherCache


def test_save_and_get(tmp_path):
    cache = WeatherCache(str(tmp_path))
    payload = {"fact": {"temp": -5}}
    cache.save_cache(payload)
    assert cache.get_cached_data() == payload


def test_expired_cache(tmp_path):
    cache = WeatherCache(str(tmp_path), cache_ttl_hours=2)
    old = datetime.now(timezone.utc) - timedelta(hours=3)
    cache.cache_file.write_text(
        json.dumps({"timestamp": old.isoformat(), "data": {"fact": {}}}),
        encoding="utf-8",
    )
    assert cache.get_cached_data() is None


def test_missing_cache(tmp_path):
    cache = WeatherCache(str(tmp_path))
    assert cache.get_cached_data() is None


def test_increment_and_limits(tmp_path):
    cache = WeatherCache(str(tmp_path))
    assert cache.can_make_request(daily_limit=2, monthly_limit=100)
    cache.increment_request_count()
    cache.increment_request_count()
    assert not cache.can_make_request(daily_limit=2, monthly_limit=100)
    remaining = cache.get_remaining_requests(daily_limit=2, monthly_limit=100)
    assert remaining["daily_remaining"] == 0
    assert remaining["daily_used"] == 2
    assert remaining["monthly_used"] == 2


def test_daily_reset(tmp_path):
    cache = WeatherCache(str(tmp_path))
    yesterday = datetime.now(timezone.utc) - timedelta(days=1)
    cache.request_count_file.write_text(json.dumps({
        "daily": 5, "monthly": 5,
        "last_reset_day": yesterday.day,
        "last_reset_month": yesterday.month,
    }), encoding="utf-8")
    counts = cache.get_request_count()
    assert counts["daily"] == 0
    assert counts["last_reset_day"] == datetime.now(timezone.utc).day


def test_month_change_resets_both_counters(tmp_path):
    cache = WeatherCache(str(tmp_path))
    today = datetime.now(timezone.utc)
    other_month = today.month % 12 + 1
    cache.request_count_file.write_text(json.dumps({
        "daily": 5, "monthly": 40,
        "last_reset_day": today.day,
        "last_reset_month": other_month,
    }), encoding="utf-8")
    counts = cache.get_request_count()
    assert counts["daily"] == 0
    assert counts["monthly"] == 0


def test_corrupted_count_file(tmp_path):
    cache = WeatherCache(str(tmp_path))
    cache.request_count_file.write_text("{not json", encoding="utf-8")
    counts = cache.get_request_count()
    assert counts["daily"] == 0
    assert "last_reset_day" in counts
