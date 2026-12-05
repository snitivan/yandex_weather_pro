"""Data coordinator for Yandex Weather Pro."""

import logging
from datetime import timedelta
from pathlib import Path

from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .core import WeatherAggregator, AggregatedWeather
from .const import (
    DOMAIN, MAIN_UPDATE_INTERVAL_MINUTES, CACHE_DIR_NAME, LEGACY_CACHE_DIR_NAME,
    YANDEX_UPDATE_INTERVAL_MINUTES, NOAA_UPDATE_INTERVAL_MINUTES,
    WAQI_UPDATE_INTERVAL_MINUTES, OPEN_METEO_UPDATE_INTERVAL_MINUTES,
)

_LOGGER = logging.getLogger(__name__)


class UnifiedWeatherCoordinator(DataUpdateCoordinator[AggregatedWeather]):
    """Coordinator to manage fetching weather data with multi-rate polling.

    Соблюдение интервалов и лимитов по каждому источнику целиком лежит
    на WeatherAggregator; координатор только запускает общий цикл.
    """

    def __init__(
        self,
        hass: HomeAssistant,
        lat: float,
        lon: float,
        yandex_api_key: str | None,
        tz_offset: int = 0,
        waqi_token: str | None = None,
        enable_noaa: bool = True,
        enable_waqi: bool = True,
        enable_open_meteo: bool = True,
    ):
        self.tz_offset = tz_offset
        self.enable_noaa = enable_noaa
        self.enable_waqi = enable_waqi
        self.enable_open_meteo = enable_open_meteo

        config_path = Path(hass.config.config_dir)
        legacy_dir = config_path / LEGACY_CACHE_DIR_NAME
        cache_base = config_path / CACHE_DIR_NAME
        # Переносим старый кэш при переименовании домена, чтобы не потерять
        # счётчики запросов и время последнего запроса к Яндексу
        if legacy_dir.is_dir() and not cache_base.exists():
            legacy_dir.rename(cache_base)

        # Отдельная поддиректория на каждую локацию, чтобы несколько
        # конфигурационных записей не делили кэш и счётчики запросов
        cache_dir = str(cache_base / f"{lat}_{lon}")

        self.aggregator = WeatherAggregator(
            lat, lon, yandex_api_key, cache_dir=cache_dir,
            yandex_interval=YANDEX_UPDATE_INTERVAL_MINUTES,
            noaa_interval=NOAA_UPDATE_INTERVAL_MINUTES,
            waqi_interval=WAQI_UPDATE_INTERVAL_MINUTES,
            openmeteo_interval=OPEN_METEO_UPDATE_INTERVAL_MINUTES,
            tz_offset=tz_offset,
            waqi_token=waqi_token,
            enable_noaa=enable_noaa,
            enable_waqi=enable_waqi,
            enable_openmeteo=enable_open_meteo,
        )

        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(minutes=MAIN_UPDATE_INTERVAL_MINUTES),
        )

    async def _async_update_data(self) -> AggregatedWeather:
        """Fetch data from all sources."""
        try:
            result = await self.aggregator.aggregate()
        except Exception as err:
            raise UpdateFailed(f"Error fetching weather data: {err}") from err

        limits = result.api_limits
        _LOGGER.info(
            "API Limits - Daily: %d/%d, Monthly: %d/%d",
            limits.daily_used,
            limits.daily_used + limits.daily_remaining,
            limits.monthly_used,
            limits.monthly_used + limits.monthly_remaining,
        )

        if result.yandex.is_cached:
            _LOGGER.warning("Using cached Yandex data (API limit, error or restart within interval)")

        return result
