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
from .core.models import AggregatedWeather, MagneticStormLevel
from .entity import UnifiedWeatherBaseEntity

_LOGGER = logging.getLogger(__name__)

# Описание всех сенсоров. Имена берутся из переводов (translation_key)
# и отображаются на языке интерфейса HA; все сенсоры включены по умолчанию.
SENSORS: list[SensorEntityDescription] = [
    # === Геомагнитные данные ===
    SensorEntityDescription(
        key="kp_index",
        translation_key="kp_index",
        native_unit_of_measurement="Kp",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:magnet",
    ),
    SensorEntityDescription(
        key="storm_level",
        translation_key="storm_level",
        device_class=SensorDeviceClass.ENUM,
        options=[level.value for level in MagneticStormLevel],
        icon="mdi:alert-circle",
    ),

    # === Яндекс.Погода: основное ===
    SensorEntityDescription(
        key="yandex_temperature",
        translation_key="yandex_temperature",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    SensorEntityDescription(
        key="yandex_feels_like",
        translation_key="yandex_feels_like",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    SensorEntityDescription(
        key="yandex_condition_ru",
        translation_key="yandex_condition_ru",
        icon="mdi:weather-cloudy",
    ),
    SensorEntityDescription(
        key="yandex_uv_index",
        translation_key="yandex_uv_index",
        native_unit_of_measurement="UV",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:weather-sunny-alert",
    ),
    SensorEntityDescription(
        key="yandex_uv_level",
        translation_key="yandex_uv_level",
        icon="mdi:weather-sunny-alert",
    ),

    # === Атмосфера ===
    SensorEntityDescription(
        key="yandex_pressure_mm",
        translation_key="yandex_pressure_mm",
        native_unit_of_measurement="mmHg",
        device_class=SensorDeviceClass.PRESSURE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:gauge",
    ),
    SensorEntityDescription(
        key="yandex_humidity",
        translation_key="yandex_humidity",
        native_unit_of_measurement="%",
        device_class=SensorDeviceClass.HUMIDITY,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    SensorEntityDescription(
        key="yandex_cloudiness",
        translation_key="yandex_cloudiness",
        native_unit_of_measurement="%",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:weather-cloudy",
    ),

    # === Осадки ===
    SensorEntityDescription(
        key="yandex_prec_prob",
        translation_key="yandex_prec_prob",
        native_unit_of_measurement="%",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:weather-rainy",
    ),
    SensorEntityDescription(
        key="yandex_is_thunder",
        translation_key="yandex_is_thunder",
        device_class=SensorDeviceClass.ENUM,
        options=["yes", "no"],
        icon="mdi:weather-lightning",
    ),

    # === Солнце и луна ===
    # Восход/закат — строка "ЧЧ:ММ" в местном времени точки (данные Яндекса)
    SensorEntityDescription(
        key="sunrise",
        translation_key="sunrise",
        icon="mdi:weather-sunset-up",
    ),
    SensorEntityDescription(
        key="sunset",
        translation_key="sunset",
        icon="mdi:weather-sunset-down",
    ),
    SensorEntityDescription(
        key="time_until_sunrise",
        translation_key="time_until_sunrise",
        icon="mdi:weather-sunset-up",
    ),
    SensorEntityDescription(
        key="time_until_sunset",
        translation_key="time_until_sunset",
        icon="mdi:weather-sunset-down",
    ),
    SensorEntityDescription(
        key="daylight_duration",
        translation_key="daylight_duration",
        icon="mdi:clock-outline",
    ),
    SensorEntityDescription(
        key="moon_phase",
        translation_key="moon_phase",
        icon="mdi:moon-waning-crescent",
    ),
    SensorEntityDescription(
        key="moon_day",
        translation_key="moon_day",
        native_unit_of_measurement="day",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:calendar-clock",
    ),

    # === Качество воздуха ===
    SensorEntityDescription(
        key="aqi",
        translation_key="aqi",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:air-filter",
    ),
    SensorEntityDescription(
        key="aqi_level",
        translation_key="aqi_level",
        icon="mdi:air-filter",
    ),
    SensorEntityDescription(
        key="pm25",
        translation_key="pm25",
        native_unit_of_measurement="µg/m³",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:molecule",
    ),
    SensorEntityDescription(
        key="pm10",
        translation_key="pm10",
        native_unit_of_measurement="µg/m³",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:molecule",
    ),

    # === Open-Meteo ===
    SensorEntityDescription(
        key="soil_temperature",
        translation_key="soil_temperature",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:thermometer",
    ),
    SensorEntityDescription(
        key="dew_point",
        translation_key="dew_point",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:water-thermometer",
    ),

    # === Лимиты API ===
    SensorEntityDescription(
        key="api_daily_remaining",
        translation_key="api_daily_remaining",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:api",
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    SensorEntityDescription(
        key="api_monthly_remaining",
        translation_key="api_monthly_remaining",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:api",
        entity_category=EntityCategory.DIAGNOSTIC,
    ),

    # === Kp-прогноз: сегодня, завтра, послезавтра + скользящие 72 часа ===
    SensorEntityDescription(
        key="kp_max_today",
        translation_key="kp_max_today",
        native_unit_of_measurement="Kp",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:magnet",
    ),
    SensorEntityDescription(
        key="kp_max_tomorrow",
        translation_key="kp_max_tomorrow",
        native_unit_of_measurement="Kp",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:magnet",
    ),
    SensorEntityDescription(
        key="kp_max_day_after",
        translation_key="kp_max_day_after",
        native_unit_of_measurement="Kp",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:magnet",
    ),
    SensorEntityDescription(
        key="kp_max_72h",
        translation_key="kp_max_72h",
        native_unit_of_measurement="Kp",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:magnet",
    ),

    # === Прогноз погоды: завтра ===
    SensorEntityDescription(
        key="tomorrow_temp_max_day",
        translation_key="tomorrow_temp_max_day",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:thermometer-chevron-up",
    ),
    SensorEntityDescription(
        key="tomorrow_temp_min_day",
        translation_key="tomorrow_temp_min_day",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:thermometer-chevron-down",
    ),
    SensorEntityDescription(
        key="tomorrow_condition_day",
        translation_key="tomorrow_condition_day",
        icon="mdi:weather-cloudy",
    ),
    SensorEntityDescription(
        key="tomorrow_prec_prob_day",
        translation_key="tomorrow_prec_prob_day",
        native_unit_of_measurement="%",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:weather-rainy",
    ),
    SensorEntityDescription(
        key="tomorrow_wind_speed_day",
        translation_key="tomorrow_wind_speed_day",
        native_unit_of_measurement=UnitOfSpeed.METERS_PER_SECOND,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:weather-windy",
    ),
    SensorEntityDescription(
        key="tomorrow_temp_max_night",
        translation_key="tomorrow_temp_max_night",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:thermometer-chevron-up",
    ),
    SensorEntityDescription(
        key="tomorrow_temp_min_night",
        translation_key="tomorrow_temp_min_night",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:thermometer-chevron-down",
    ),
    SensorEntityDescription(
        key="tomorrow_condition_night",
        translation_key="tomorrow_condition_night",
        icon="mdi:weather-night",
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
    "yandex_prec_prob": lambda d: d.yandex.prec_prob,
    "yandex_is_thunder": lambda d: "yes" if d.yandex.is_thunder else "no",
    # Солнце и луна (время "ЧЧ:ММ" в местном времени точки)
    "sunrise": lambda d: d.sun_moon.sunrise if d.sun_moon else None,
    "sunset": lambda d: d.sun_moon.sunset if d.sun_moon else None,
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
}

# Ключ -> поле sun_moon для сенсоров обратного отсчёта до восхода/заката
_SUN_COUNTDOWN_FIELDS: dict[str, str] = {
    "time_until_sunrise": "sunrise",
    "time_until_sunset": "sunset",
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
NOAA_SENSOR_KEYS = {"kp_index", "storm_level", "kp_max_72h"} | set(KP_DAY_OFFSETS)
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


def _max_kp_next_72h(data: AggregatedWeather) -> float | None:
    """Максимальный Kp за ближайшие 72 часа (скользящее окно от текущего момента).

    В отличие от календарных дней, окно всегда покрыто данными NOAA
    независимо от часового пояса пользователя.
    """
    forecast = data.geomagnetic.forecast
    if not forecast:
        return None

    now = datetime.now(timezone.utc)
    horizon = now + timedelta(hours=72)
    values = [
        r["kp_index"] for r in forecast
        if now <= datetime.fromisoformat(r["time"]) <= horizon
    ]
    return max(values) if values else None


def _parse_hh_mm(value: str | None) -> tuple[int, int] | None:
    if not value:
        return None
    try:
        hour, minute = map(int, value.split(":"))
        return hour, minute
    except (ValueError, AttributeError):
        return None


def _time_until_sun_event(data: AggregatedWeather, tz_offset: int, field: str) -> str | None:
    """Время до ближайшего восхода/заката в формате «Чч ММм».

    Если сегодняшнее событие уже прошло, отсчёт идёт до завтрашнего;
    время завтрашнего события берётся из второго дня прогноза Яндекса.
    """
    if not data.sun_moon:
        return None
    today_hm = _parse_hh_mm(getattr(data.sun_moon, field, None))
    if today_hm is None:
        return None

    tz = _user_tz(tz_offset)
    now = datetime.now(tz)
    event = now.replace(hour=today_hm[0], minute=today_hm[1], second=0, microsecond=0)

    if event <= now:
        tomorrow = now + timedelta(days=1)
        tomorrow_hm = None
        if len(data.daily_forecasts) > 1:
            tomorrow_hm = _parse_hh_mm(getattr(data.daily_forecasts[1], field, None))
        hour, minute = tomorrow_hm or today_hm
        event = tomorrow.replace(hour=hour, minute=minute, second=0, microsecond=0)

    total_minutes = int((event - now).total_seconds() // 60)
    hours, minutes = divmod(total_minutes, 60)
    return f"{hours}ч {minutes}м"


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

        if key == "kp_max_72h":
            return _max_kp_next_72h(data)
        if key in _SUN_COUNTDOWN_FIELDS:
            return _time_until_sun_event(data, self.coordinator.tz_offset, _SUN_COUNTDOWN_FIELDS[key])
        if key in KP_DAY_OFFSETS:
            return _max_kp_for_day(data, self.coordinator.tz_offset, KP_DAY_OFFSETS[key])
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
