"""File-based caching for weather data."""

import json
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

_LOGGER = logging.getLogger(__name__)


class WeatherCache:
    """Manages file-based caching for weather data.

    Методы синхронные (файловый I/O); вызывающая сторона оборачивает их
    в asyncio.to_thread, чтобы не блокировать event loop.
    """

    def __init__(self, cache_dir: str, cache_ttl_hours: int = 2):
        self.cache_dir = Path(cache_dir)
        self.cache_ttl = timedelta(hours=cache_ttl_hours)
        self.cache_file = self.cache_dir / "weather_cache.json"
        self.request_count_file = self.cache_dir / "request_count.json"

        self.cache_dir.mkdir(parents=True, exist_ok=True)

    def get_cached_data(self) -> dict[str, Any] | None:
        """Retrieve cached weather data if not expired."""
        try:
            if not self.cache_file.exists():
                return None

            with open(self.cache_file, encoding="utf-8") as f:
                cache_data = json.load(f)

            cached_time = datetime.fromisoformat(cache_data["timestamp"])
            if datetime.now(timezone.utc) - cached_time > self.cache_ttl:
                _LOGGER.info("Cache expired")
                return None

            _LOGGER.info("Using cached data")
            return cache_data["data"]
        except Exception as e:
            _LOGGER.error("Error reading cache: %s", e)
            return None

    def save_cache(self, data: dict[str, Any]) -> None:
        """Save weather data to cache."""
        try:
            cache_data = {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "data": data,
            }
            with open(self.cache_file, "w", encoding="utf-8") as f:
                json.dump(cache_data, f, ensure_ascii=False, indent=2)
            _LOGGER.info("Cache saved")
        except Exception as e:
            _LOGGER.error("Error saving cache: %s", e)

    def get_request_count(self) -> dict[str, int]:
        """Get current request counts, resetting stale daily/monthly counters."""
        today = datetime.now(timezone.utc)
        try:
            if not self.request_count_file.exists():
                return {
                    "daily": 0,
                    "monthly": 0,
                    "last_reset_day": today.day,
                    "last_reset_month": today.month,
                }

            with open(self.request_count_file, encoding="utf-8") as f:
                counts = json.load(f)

            old_month = counts.get("last_reset_month")
            if today.month != old_month:
                counts["monthly"] = 0
                counts["last_reset_month"] = today.month

            # Смена месяца тоже обнуляет дневной счётчик, даже если число совпало
            if today.day != counts.get("last_reset_day") or today.month != old_month:
                counts["daily"] = 0
                counts["last_reset_day"] = today.day

            return counts
        except Exception as e:
            _LOGGER.error("Error reading request count: %s", e)
            return {
                "daily": 0,
                "monthly": 0,
                "last_reset_day": today.day,
                "last_reset_month": today.month,
            }

    def increment_request_count(self) -> dict[str, int]:
        """Increment request counter and return current counts."""
        counts = self.get_request_count()
        counts["daily"] += 1
        counts["monthly"] += 1
        counts["last_request_ts"] = datetime.now(timezone.utc).isoformat()

        try:
            with open(self.request_count_file, "w", encoding="utf-8") as f:
                json.dump(counts, f, indent=2)
        except Exception as e:
            _LOGGER.error("Error saving request count: %s", e)

        return counts

    def get_last_request_time(self) -> datetime | None:
        """Время последнего запроса к Яндексу; переживает рестарты HA."""
        try:
            if not self.request_count_file.exists():
                return None
            with open(self.request_count_file, encoding="utf-8") as f:
                counts = json.load(f)
            ts = counts.get("last_request_ts")
            return datetime.fromisoformat(ts) if ts else None
        except Exception as e:
            _LOGGER.error("Error reading last request time: %s", e)
            return None

    def can_make_request(self, daily_limit: int = 30, monthly_limit: int = 1000) -> bool:
        """Check if we can make another request without exceeding limits."""
        counts = self.get_request_count()
        return counts["daily"] < daily_limit and counts["monthly"] < monthly_limit

    def get_remaining_requests(self, daily_limit: int = 30, monthly_limit: int = 1000) -> dict[str, int]:
        """Get remaining requests for today and this month."""
        counts = self.get_request_count()
        return {
            "daily_remaining": max(0, daily_limit - counts["daily"]),
            "monthly_remaining": max(0, monthly_limit - counts["monthly"]),
            "daily_used": counts["daily"],
            "monthly_used": counts["monthly"],
        }
