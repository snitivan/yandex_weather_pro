"""Weather platform for Yandex Weather Pro."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from homeassistant.components.weather import (
    WeatherEntity,
    WeatherEntityFeature,
    Forecast,
)
from homeassistant.const import UnitOfPressure, UnitOfSpeed, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import UnifiedWeatherConfigEntry, _merged_config
from .const import CONF_TIMEZONE_OFFSET, DEFAULT_TIMEZONE_OFFSET
from .coordinator import UnifiedWeatherCoordinator
from .core.models import DaypartForecast
from .entity import UnifiedWeatherBaseEntity

_LOGGER = logging.getLogger(__name__)

# Маппинг условий Яндекса в стандарт HA weather
YANDEX_TO_HA_CONDITION = {
    "clear": "sunny",
    "partly-cloudy": "partlycloudy",
    "cloudy": "cloudy",
    "overcast": "cloudy",
    "drizzle": "rainy",
    "light-rain": "rainy",
    "rain": "rainy",
    "moderate-rain": "rainy",
    "heavy-rain": "pouring",
    "continuous-heavy-rain": "pouring",
    "showers": "pouring",
    "wet-snow": "snowy-rainy",
    "light-snow": "snowy",
    "snow": "snowy",
    "snow-showers": "snowy",
    "hail": "hail",
    "thunderstorm": "lightning",
    "thunderstorm-with-rain": "lightning-rainy",
    "thunderstorm-with-hail": "lightning-rainy",
}


def _ha_condition(condition: str | None) -> str | None:
    if not condition:
        return None
    return YANDEX_TO_HA_CONDITION.get(condition, "cloudy")


async def async_setup_entry(
    hass: HomeAssistant,
    entry: UnifiedWeatherConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up weather entity."""
    config = _merged_config(entry)
    tz_offset = config.get(CONF_TIMEZONE_OFFSET, DEFAULT_TIMEZONE_OFFSET)

    async_add_entities([
        UnifiedWeatherEntity(entry.runtime_data, entry.entry_id, tz_offset)
    ])


class UnifiedWeatherEntity(UnifiedWeatherBaseEntity, WeatherEntity):
    """Representation of Yandex Weather Pro."""

    _attr_supported_features = (
        WeatherEntityFeature.FORECAST_DAILY | WeatherEntityFeature.FORECAST_HOURLY
    )
    _attr_native_pressure_unit = UnitOfPressure.HPA
    _attr_native_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_native_wind_speed_unit = UnitOfSpeed.METERS_PER_SECOND

    def __init__(
        self,
        coordinator: UnifiedWeatherCoordinator,
        entry_id: str,
        tz_offset: int,
    ):
        super().__init__(coordinator, entry_id)
        self._tz_offset = tz_offset
        self._attr_unique_id = f"{entry_id}_weather"

    @property
    def native_temperature(self) -> float | None:
        return self.coordinator.data.yandex.temperature

    @property
    def native_apparent_temperature(self) -> float | None:
        return self.coordinator.data.yandex.feels_like

    @property
    def humidity(self) -> int | None:
        return self.coordinator.data.yandex.humidity

    @property
    def native_pressure(self) -> float | None:
        # Яндекс отдаёт pressure_pa в гектопаскалях, что совпадает с native_pressure_unit
        return self.coordinator.data.yandex.pressure_pa

    @property
    def native_wind_speed(self) -> float | None:
        return self.coordinator.data.yandex.wind_speed

    @property
    def native_wind_gust_speed(self) -> float | None:
        return self.coordinator.data.yandex.wind_gust

    @property
    def wind_bearing(self) -> float | None:
        return self.coordinator.data.yandex.wind_angle

    @property
    def condition(self) -> str | None:
        return _ha_condition(self.coordinator.data.yandex.condition)

    @property
    def native_visibility(self) -> float | None:
        return self.coordinator.data.yandex.visibility

    @property
    def uv_index(self) -> float | None:
        return self.coordinator.data.yandex.uv_index

    def _get_local_tz(self) -> timezone:
        """Фиксированный часовой пояс пользователя."""
        return timezone(timedelta(hours=self._tz_offset))

    def _forecast_from_part(
        self, part: DaypartForecast, dt: datetime, is_daytime: bool,
    ) -> Forecast:
        return {
            "datetime": dt.isoformat(),
            "temperature": part.temp_max,
            "templow": part.temp_min,
            "condition": _ha_condition(part.condition),
            "precipitation": part.prec_mm or 0,
            "precipitation_probability": part.prec_prob or 0,
            "wind_speed": part.wind_speed,
            "wind_bearing": part.wind_angle,
            "is_daytime": is_daytime,
        }

    async def async_forecast_daily(self) -> list[Forecast] | None:
        """Возвращает прогноз на 2 дня (день + ночь для каждого)."""
        data = self.coordinator.data
        tz = self._get_local_tz()
        forecasts: list[Forecast] = []

        for day in data.daily_forecasts:
            if not day.date:
                continue
            try:
                date_part = datetime.fromisoformat(day.date)
            except ValueError:
                continue

            for part in day.parts:
                if part.part == "day":
                    # Полдень как репрезентативное время дневной части
                    dt = date_part.replace(hour=12, minute=0, second=0, microsecond=0, tzinfo=tz)
                    forecasts.append(self._forecast_from_part(part, dt, True))
                elif part.part == "night":
                    dt = date_part.replace(hour=0, minute=0, second=0, microsecond=0, tzinfo=tz)
                    forecasts.append(self._forecast_from_part(part, dt, False))

        return forecasts

    async def async_forecast_hourly(self) -> list[Forecast] | None:
        """Возвращает почасовой прогноз на 48 часов."""
        data = self.coordinator.data
        tz = self._get_local_tz()
        forecasts: list[Forecast] = []

        for hour in data.yandex.hourly_forecast:
            if hour.time is None or hour.date is None:
                continue
            try:
                date_part = datetime.fromisoformat(hour.date)
                hour_int = int(hour.time)
                local_dt = date_part.replace(
                    hour=hour_int, minute=0, second=0, microsecond=0, tzinfo=tz,
                )
            except (ValueError, TypeError):
                continue

            forecasts.append({
                "datetime": local_dt.isoformat(),
                "temperature": hour.temperature,
                "condition": _ha_condition(hour.condition),
                "precipitation_probability": hour.prec_prob or 0,
                "wind_speed": hour.wind_speed,
                "wind_bearing": None,  # в HourlyForecast нет wind_angle
                "is_daytime": 6 <= hour_int < 21,
            })

        forecasts.sort(key=lambda x: x["datetime"])
        return forecasts[:48]
