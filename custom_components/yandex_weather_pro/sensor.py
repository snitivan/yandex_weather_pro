"""Sensors for Yandex Weather Pro."""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from typing import Any

from homeassistant.components.sensor import (
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
    SensorDeviceClass,
)
from homeassistant.const import UnitOfTemperature, UnitOfSpeed
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import UnifiedWeatherConfigEntry
from .coordinator import UnifiedWeatherCoordinator
from .core.models import AggregatedWeather
from .entity import UnifiedWeatherBaseEntity

_LOGGER = logging.getLogger(__name__)

# Описание всех сенсоров
SENSORS: list[SensorEntityDescription] = [
    # === Геомагнитные данные ===
    SensorEntityDescription(
        key="kp_index",
        name="Kp Index",
        native_unit_of_measurement="Kp",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:magnet",
    ),
    SensorEntityDescription(
        key="storm_level",
        name="Magnetic Storm Level",
        icon="mdi:alert-circle",
    ),

    # === Яндекс.Погода: основное ===
    SensorEntityDescription(
        key="yandex_temperature",
        name="Temperature",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    SensorEntityDescription(
        key="yandex_feels_like",
        name="Feels Like Temperature",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        entity_registry_enabled_default=False,
    ),
    SensorEntityDescription(
        key="yandex_condition_ru",
        name="Weather Condition",
        icon="mdi:weather-cloudy",
    ),
    SensorEntityDescription(
        key="yandex_uv_index",
        name="UV Index",
        native_unit_of_measurement="UV",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:weather-sunny-alert",
    ),
    SensorEntityDescription(
        key="yandex_uv_level",
        name="UV Level",
        icon="mdi:weather-sunny-alert",
        entity_registry_enabled_default=False,
    ),

    # === Атмосфера ===
    SensorEntityDescription(
        key="yandex_pressure_mm",
        name="Pressure",
        native_unit_of_measurement="mmHg",
        device_class=SensorDeviceClass.PRESSURE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:gauge",
    ),
    SensorEntityDescription(
        key="yandex_humidity",
        name="Humidity",
        native_unit_of_measurement="%",
        device_class=SensorDeviceClass.HUMIDITY,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    SensorEntityDescription(
        key="yandex_cloudiness",
        name="Cloudiness",
        native_unit_of_measurement="%",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:weather-cloudy",
        entity_registry_enabled_default=False,
    ),
    SensorEntityDescription(
        key="yandex_visibility",
        name="Visibility",
        native_unit_of_measurement="m",
        device_class=SensorDeviceClass.DISTANCE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:eye",
        entity_registry_enabled_default=False,
    ),

    # === Осадки ===
    SensorEntityDescription(
        key="yandex_prec_prob",
        name="Precipitation Probability",
        native_unit_of_measurement="%",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:weather-rainy",
    ),
    SensorEntityDescription(
        key="yandex_is_thunder",
        name="Thunderstorm",
        icon="mdi:weather-lightning",
        entity_registry_enabled_default=False,
    ),

    # === Солнце и луна ===
    SensorEntityDescription(
        key="sunrise",
        name="Sunrise",
        device_class=SensorDeviceClass.TIMESTAMP,
        icon="mdi:weather-sunset-up",
    ),
    SensorEntityDescription(
        key="sunset",
        name="Sunset",
        device_class=SensorDeviceClass.TIMESTAMP,
        icon="mdi:weather-sunset-down",
    ),
    SensorEntityDescription(
        key="daylight_duration",
        name="Daylight Duration",
        icon="mdi:clock-outline",
    ),
    SensorEntityDescription(
        key="moon_phase",
        name="Moon Phase",
        icon="mdi:moon-waning-crescent",
    ),
    SensorEntityDescription(
        key="moon_day",
        name="Moon Day",
        native_unit_of_measurement="day",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:calendar-clock",
        entity_registry_enabled_default=False,
    ),

    # === Качество воздуха ===
    SensorEntityDescription(
        key="aqi",
        name="Air Quality Index",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:air-filter",
    ),
    SensorEntityDescription(
        key="aqi_level",
        name="Air Quality Level",
        icon="mdi:air-filter",
    ),
    SensorEntityDescription(
        key="pm25",
        name="PM2.5",
        native_unit_of_measurement="µg/m³",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:molecule",
        entity_registry_enabled_default=False,
    ),
    SensorEntityDescription(
        key="pm10",
        name="PM10",
        native_unit_of_measurement="µg/m³",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:molecule",
        entity_registry_enabled_default=False,
    ),

    # === Open-Meteo ===
    SensorEntityDescription(
        key="soil_temperature",
        name="Soil Temperature",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:thermometer",
        entity_registry_enabled_default=False,
    ),
    SensorEntityDescription(
        key="dew_point",
        name="Dew Point",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:water-thermometer",
        entity_registry_enabled_default=False,
    ),

    # === Лимиты API ===
    SensorEntityDescription(
        key="api_daily_remaining",
        name="Yandex API Daily Remaining",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:api",
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    SensorEntityDescription(
        key="api_monthly_remaining",
        name="Yandex API Monthly Remaining",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:api",
        entity_category=EntityCategory.DIAGNOSTIC,
    ),

    # === Kp-прогноз на 7 дней ===
    SensorEntityDescription(
        key="kp_max_today",
        name="Max Kp Today",
        native_unit_of_measurement="Kp",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:magnet",
    ),
    SensorEntityDescription(
        key="kp_max_tomorrow",
        name="Max Kp Tomorrow",
        native_unit_of_measurement="Kp",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:magnet",
    ),
    SensorEntityDescription(
        key="kp_max_day_after",
        name="Max Kp Day After Tomorrow",
        native_unit_of_measurement="Kp",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:magnet",
    ),
    SensorEntityDescription(
        key="kp_max_in_3_days",
        name="Max Kp in 3 Days",
        native_unit_of_measurement="Kp",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:magnet",
        entity_registry_enabled_default=False,
    ),
    SensorEntityDescription(
        key="kp_max_in_4_days",
        name="Max Kp in 4 Days",
        native_unit_of_measurement="Kp",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:magnet",
        entity_registry_enabled_default=False,
    ),
    SensorEntityDescription(
        key="kp_max_in_5_days",
        name="Max Kp in 5 Days",
        native_unit_of_measurement="Kp",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:magnet",
        entity_registry_enabled_default=False,
    ),
    SensorEntityDescription(
        key="kp_max_in_6_days",
        name="Max Kp in 6 Days",
        native_unit_of_measurement="Kp",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:magnet",
        entity_registry_enabled_default=False,
    ),

    # === Прогноз погоды: завтра ===
    SensorEntityDescription(
        key="tomorrow_temp_max_day",
        name="Tomorrow Max Temp (Day)",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:thermometer-chevron-up",
    ),
    SensorEntityDescription(
        key="tomorrow_temp_min_day",
        name="Tomorrow Min Temp (Day)",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:thermometer-chevron-down",
    ),
    SensorEntityDescription(
        key="tomorrow_condition_day",
        name="Tomorrow Condition (Day)",
        icon="mdi:weather-cloudy",
    ),
    SensorEntityDescription(
        key="tomorrow_prec_prob_day",
        name="Tomorrow Precipitation Probability (Day)",
        native_unit_of_measurement="%",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:weather-rainy",
    ),
    SensorEntityDescription(
        key="tomorrow_wind_speed_day",
        name="Tomorrow Wind Speed (Day)",
        native_unit_of_measurement=UnitOfSpeed.METERS_PER_SECOND,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:weather-windy",
    ),
    SensorEntityDescription(
        key="tomorrow_temp_max_night",
        name="Tomorrow Max Temp (Night)",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:thermometer-chevron-up",
        entity_registry_enabled_default=False,
    ),
    SensorEntityDescription(
        key="tomorrow_temp_min_night",
        name="Tomorrow Min Temp (Night)",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:thermometer-chevron-down",
        entity_registry_enabled_default=False,
    ),
    SensorEntityDescription(
        key="tomorrow_condition_night",
        name="Tomorrow Condition (Night)",
        icon="mdi:weather-night",
        entity_registry_enabled_default=False,
    ),
]

# Извлечение значений для "простых" ключей: ключ -> функция от агрегированных данных
_VALUE_GETTERS: dict[str, Callable[[AggregatedWeather], Any]] = {
    # Геомагнитные данные
    "kp_index": lambda d: d.geomagnetic.kp_index,
    "storm_level": lambda d: d.geomagnetic.storm_level.value if d.geomagnetic.kp_index is not None else None,
    # Яндекс.Погода
    "yandex_temperature": lambda d: d.yandex.temperature,
    "yandex_feels_like": lambda d: d.yandex.feels_like,
    "yandex_condition_ru": lambda d: d.yandex.condition_ru,
    "yandex_uv_index": lambda d: d.yandex.uv_index,
    "yandex_uv_level": lambda d: d.yandex.uv_level,
    "yandex_pressure_mm": lambda d: d.yandex.pressure_mm,
    "yandex_humidity": lambda d: d.yandex.humidity,
    "yandex_cloudiness": lambda d: d.yandex.cloudiness * 100 if d.yandex.cloudiness is not None else None,
    "yandex_visibility": lambda d: d.yandex.visibility,
    "yandex_prec_prob": lambda d: d.yandex.prec_prob,
    "yandex_is_thunder": lambda d: "on" if d.yandex.is_thunder else "off",
    # Солнце и луна
    "daylight_duration": lambda d: d.sun_moon.daylight_duration if d.sun_moon else None,
    "moon_phase": lambda d: d.sun_moon.moon_phase_text if d.sun_moon else None,
    "moon_day": lambda d: d.sun_moon.moon_day if d.sun_moon else None,
    # Качество воздуха
    "aqi": lambda d: d.air_quality.aqi if d.air_quality.available else None,
    "aqi_level": lambda d: d.air_quality.aqi_text if d.air_quality.available else None,
    "pm25": lambda d: d.air_quality.pm25 if d.air_quality.available else None,
    "pm10": lambda d: d.air_quality.pm10 if d.air_quality.available else None,
    # Open-Meteo
    "soil_temperature": lambda d: d.openmeteo.soil_temperature,
    "dew_point": lambda d: d.openmeteo.dew_point,
    # Лимиты API
    "api_daily_remaining": lambda d: d.api_limits.daily_remaining,
    "api_monthly_remaining": lambda d: d.api_limits.monthly_remaining,
}

# Смещение в днях от сегодня для сенсоров Kp-прогноза
KP_DAY_OFFSETS: dict[str, int] = {
    "kp_max_today": 0,
    "kp_max_tomorrow": 1,
    "kp_max_day_after": 2,
    "kp_max_in_3_days": 3,
    "kp_max_in_4_days": 4,
    "kp_max_in_5_days": 5,
    "kp_max_in_6_days": 6,
}

# Ключ -> (часть дня, атрибут) для прогноза на завтра
_TOMORROW_FIELDS: dict[str, tuple[str, str]] = {
    "tomorrow_temp_max_day": ("day", "temp_max"),
    "tomorrow_temp_min_day": ("day", "temp_min"),
    "tomorrow_condition_day": ("day", "condition_ru"),
    "tomorrow_prec_prob_day": ("day", "prec_prob"),
    "tomorrow_wind_speed_day": ("day", "wind_speed"),
    "tomorrow_temp_max_night": ("night", "temp_max"),
    "tomorrow_temp_min_night": ("night", "temp_min"),
    "tomorrow_condition_night": ("night", "condition_ru"),
}


# Ключи сенсоров по источникам данных (для отключения источников в настройках)
NOAA_SENSOR_KEYS = {"kp_index", "storm_level"} | set(KP_DAY_OFFSETS)
WAQI_SENSOR_KEYS = {"aqi", "aqi_level", "pm25", "pm10"}
OPEN_METEO_SENSOR_KEYS = {"soil_temperature", "dew_point"}


def _enabled_descriptions(coordinator: UnifiedWeatherCoordinator) -> list[SensorEntityDescription]:
    """Описания сенсоров только для включённых источников."""
    disabled: set[str] = set()
    if not coordinator.enable_noaa:
        disabled |= NOAA_SENSOR_KEYS
    if not coordinator.enable_waqi:
        disabled |= WAQI_SENSOR_KEYS
    if not coordinator.enable_open_meteo:
        disabled |= OPEN_METEO_SENSOR_KEYS
    return [d for d in SENSORS if d.key not in disabled]


def _user_tz(tz_offset: int) -> timezone:
    return timezone(timedelta(hours=tz_offset))


def _max_kp_for_day(data: AggregatedWeather, tz_offset: int, days_ahead: int) -> float | None:
    """Максимальный Kp для заданного дня относительно сегодня (в TZ пользователя)."""
    forecast = data.geomagnetic.forecast
    if not forecast:
        return None

    tz = _user_tz(tz_offset)
    target_date = datetime.now(tz).date() + timedelta(days=days_ahead)

    day_records = [
        r for r in forecast
        if datetime.fromisoformat(r["time"]).astimezone(tz).date() == target_date
    ]
    if not day_records:
        return None

    return max(r["kp_index"] for r in day_records)


def _tomorrow_value(data: AggregatedWeather, key: str) -> Any:
    """Значение прогноза на завтра (второй день списка)."""
    field = _TOMORROW_FIELDS.get(key)
    if field is None or len(data.daily_forecasts) < 2:
        return None

    part_name, attr = field
    tomorrow = data.daily_forecasts[1]
    part = next((p for p in tomorrow.parts if p.part == part_name), None)
    if part is None:
        return None
    return getattr(part, attr, None)


def _build_sun_time(data: AggregatedWeather, tz_offset: int, field: str) -> datetime | None:
    """Строит aware datetime для sunrise/sunset: дата из сегодняшнего прогноза, время из sun_moon."""
    if not data.sun_moon:
        return None
    time_str = getattr(data.sun_moon, field, None)
    if not time_str:
        return None

    forecasts = data.daily_forecasts
    if not forecasts or not forecasts[0].date:
        return None

    try:
        hour, minute = map(int, time_str.split(":"))
        date_part = datetime.fromisoformat(forecasts[0].date)
        return date_part.replace(
            hour=hour, minute=minute, second=0, microsecond=0,
            tzinfo=_user_tz(tz_offset),
        )
    except (ValueError, AttributeError) as e:
        _LOGGER.warning("Failed to build %s datetime: %s", field, e)
        return None


async def async_setup_entry(
    hass: HomeAssistant,
    entry: UnifiedWeatherConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up sensors from config entry."""
    coordinator = entry.runtime_data

    async_add_entities(
        [
            UnifiedWeatherSensor(coordinator, description, entry.entry_id)
            for description in _enabled_descriptions(coordinator)
        ],
        True,
    )


class UnifiedWeatherSensor(UnifiedWeatherBaseEntity, SensorEntity):
    """Representation of a Yandex Weather Pro Sensor."""

    def __init__(
        self,
        coordinator: UnifiedWeatherCoordinator,
        description: SensorEntityDescription,
        entry_id: str,
    ):
        super().__init__(coordinator, entry_id)
        self.entity_description = description
        self._attr_unique_id = f"{entry_id}_{description.key}"

    @property
    def native_value(self) -> Any:
        """Return the state of the sensor."""
        data = self.coordinator.data
        if data is None:
            return None

        key = self.entity_description.key
        getter = _VALUE_GETTERS.get(key)
        if getter is not None:
            return getter(data)

        tz_offset = self.coordinator.tz_offset
        if key in ("sunrise", "sunset"):
            return _build_sun_time(data, tz_offset, key)
        if key in KP_DAY_OFFSETS:
            return _max_kp_for_day(data, tz_offset, KP_DAY_OFFSETS[key])
        if key in _TOMORROW_FIELDS:
            return _tomorrow_value(data, key)

        return None

    @property
    def icon(self) -> str | None:
        """Return dynamic icon for moon phase."""
        if self.entity_description.key == "moon_phase":
            data = self.coordinator.data
            if data and data.sun_moon and data.sun_moon.moon_icon:
                return data.sun_moon.moon_icon
        return self.entity_description.icon
