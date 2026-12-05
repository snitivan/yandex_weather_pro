"""Data models for weather aggregation."""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any

# Полный маппинг английских статусов погоды на русские
WEATHER_CONDITION_MAP: dict[str, str] = {
    "clear": "Ясно",
    "partly-cloudy": "Малооблачно",
    "cloudy": "Облачно с прояснениями",
    "overcast": "Пасмурно",
    "drizzle": "Морось",
    "light-rain": "Небольшой дождь",
    "rain": "Дождь",
    "moderate-rain": "Умеренный дождь",
    "heavy-rain": "Сильный дождь",
    "continuous-heavy-rain": "Длительный сильный дождь",
    "showers": "Ливень",
    "wet-snow": "Дождь со снегом",
    "light-snow": "Небольшой снег",
    "snow": "Снег",
    "snow-showers": "Снегопад",
    "hail": "Град",
    "thunderstorm": "Гроза",
    "thunderstorm-with-rain": "Дождь с грозой",
    "thunderstorm-with-hail": "Гроза с градом",
}

# Маппинг фаз луны Яндекса: коды 0-15 (цикл ~29.53 дня)
# День лунного цикла рассчитан приблизительно для середины каждой фазы
MOON_PHASE_MAP: dict[int, dict[str, Any]] = {
    0:  {"icon": "mdi:moon-full", "text": "Полнолуние", "day": 15},
    1:  {"icon": "mdi:moon-waning-gibbous", "text": "Убывающая Луна", "day": 17},
    2:  {"icon": "mdi:moon-waning-gibbous", "text": "Убывающая Луна", "day": 19},
    3:  {"icon": "mdi:moon-waning-gibbous", "text": "Убывающая Луна", "day": 21},
    4:  {"icon": "mdi:moon-last-quarter", "text": "Последняя четверть", "day": 22},
    5:  {"icon": "mdi:moon-waning-crescent", "text": "Убывающая Луна", "day": 24},
    6:  {"icon": "mdi:moon-waning-crescent", "text": "Убывающая Луна", "day": 26},
    7:  {"icon": "mdi:moon-waning-crescent", "text": "Убывающая Луна", "day": 28},
    8:  {"icon": "mdi:moon-new", "text": "Новолуние", "day": 1},
    9:  {"icon": "mdi:moon-waxing-crescent", "text": "Растущая Луна", "day": 3},
    10: {"icon": "mdi:moon-waxing-crescent", "text": "Растущая Луна", "day": 5},
    11: {"icon": "mdi:moon-waxing-crescent", "text": "Растущая Луна", "day": 7},
    12: {"icon": "mdi:moon-first-quarter", "text": "Первая четверть", "day": 8},
    13: {"icon": "mdi:moon-waxing-gibbous", "text": "Растущая Луна", "day": 10},
    14: {"icon": "mdi:moon-waxing-gibbous", "text": "Растущая Луна", "day": 12},
    15: {"icon": "mdi:moon-waxing-gibbous", "text": "Растущая Луна", "day": 14},
}

# УФ-индекс уровни и рекомендации
UV_LEVELS: dict[str, dict[str, str]] = {
    "low": {"range": "0-2", "recommendation": "Безопасно. Защита не требуется."},
    "moderate": {"range": "3-5", "recommendation": "Рекомендуется защита в полдень."},
    "high": {"range": "6-7", "recommendation": "Необходима защита: крем, одежда, очки."},
    "very_high": {"range": "8-10", "recommendation": "Избегайте солнца с 10:00 до 16:00."},
    "extreme": {"range": "11+", "recommendation": "Максимальная защита. Оставайтесь в тени."},
}

# Шкала качества воздуха (AQI) по стандарту EPA, адаптированная под WAQI
AQI_LEVELS: list[dict[str, Any]] = [
    {
        "max": 50, "level": "good", "text": "Хорошо",
        "color": "green", "emoji": "🟢",
        "recommendation": "Качество воздуха идеальное. Можно заниматься любыми видами активности на улице, включая пробежки и тренировки.",
    },
    {
        "max": 100, "level": "moderate", "text": "Умеренно",
        "color": "yellow", "emoji": "🟡",
        "recommendation": "Допустимо для большинства людей. Людям с астмой или аллергиями стоит снизить интенсивность нагрузок на улице.",
    },
    {
        "max": 150, "level": "sensitive", "text": "Вредно для чувствительных групп",
        "color": "orange1", "emoji": "🟠",
        "recommendation": "Чувствительным группам (дети, пожилые, астматики) лучше ограничить длительные нагрузки на улице.",
    },
    {
        "max": 200, "level": "unhealthy", "text": "Вредно для всех",
        "color": "red", "emoji": "🔴",
        "recommendation": "Снизьте время на улице. Закройте окна, используйте очиститель воздуха. Тренировки лучше перенести в помещение.",
    },
    {
        "max": 300, "level": "very_unhealthy", "text": "Очень вредно",
        "color": "magenta", "emoji": "🟣",
        "recommendation": "Избегайте пребывания на улице. Обязательно используйте маску (FFP2) и очиститель воздуха.",
    },
    {
        "max": 9999, "level": "hazardous", "text": "Опасно",
        "color": "maroon", "emoji": "☠️",
        "recommendation": "Оставайтесь в помещении с закрытыми окнами и работающим очистителем. Выход на улицу — только в респираторе.",
    },
]

# Расшифровка загрязнителей: что это и в каких единицах отдаёт WAQI
POLLUTANT_INFO: dict[str, dict[str, str]] = {
    "pm25": {"name": "PM2.5", "unit": "µg/m³", "desc": "Мелкие частицы (пыль, сажа) — проникают глубоко в лёгкие и кровь"},
    "pm10": {"name": "PM10", "unit": "µg/m³", "desc": "Крупные частицы — пыль, пыльца, споры"},
    "o3":   {"name": "O₃ (озон)", "unit": "µg/m³", "desc": "Приземный озон — раздражает дыхательные пути, особенно летом"},
    "no2":  {"name": "NO₂", "unit": "µg/m³", "desc": "Диоксид азота — выхлопные газы, котельные"},
    "so2":  {"name": "SO₂", "unit": "µg/m³", "desc": "Диоксид серы — промышленные выбросы, ТЭЦ"},
    "co":   {"name": "CO", "unit": "µg/m³", "desc": "Угарный газ — неполное сгорание топлива"},
}


class MagneticStormLevel(Enum):
    """Уровни магнитной активности по шкале NOAA."""
    QUIET = "quiet"
    UNSETTLED = "unsettled"
    MINOR_STORM_G1 = "minor_storm_G1"
    MODERATE_STORM_G2 = "moderate_storm_G2"
    STRONG_STORM_G3 = "strong_storm_G3"
    SEVERE_STORM_G4 = "severe_storm_G4"
    EXTREME_STORM_G5 = "extreme_storm_G5"


@dataclass
class HourlyForecast:
    """Почасовой прогноз."""
    date: str | None = None
    time: str | None = None  # "HH" с ведущим нулём
    temperature: float | None = None
    feels_like: float | None = None
    condition: str | None = None
    condition_ru: str | None = None
    icon: str | None = None
    wind_speed: float | None = None
    wind_gust: float | None = None
    wind_dir: str | None = None
    pressure_mm: float | None = None
    humidity: int | None = None
    prec_prob: int | None = None
    prec_type: int | None = None
    uv_index: int | None = None


@dataclass
class DaypartForecast:
    """Прогноз по части дня (день/ночь)."""
    part: str | None = None  # "day" или "night"
    daytime: str | None = None
    condition: str | None = None
    condition_ru: str | None = None
    icon: str | None = None
    temp_min: float | None = None
    temp_max: float | None = None
    temp_avg: float | None = None
    feels_like: float | None = None
    humidity: int | None = None
    wind_speed: float | None = None
    wind_gust: float | None = None
    wind_dir: str | None = None
    wind_angle: int | None = None
    prec_prob: int | None = None
    prec_strength: float | None = None
    prec_type: int | None = None
    prec_mm: float | None = None
    uv_index: int | None = None
    cloudness: float | None = None


@dataclass
class DailyForecast:
    """Прогноз на один день (солнце/луна + parts + hours)."""
    date: str | None = None
    sunrise: str | None = None
    sunset: str | None = None
    rise_begin: str | None = None
    set_end: str | None = None
    moon_code: int | None = None
    moon_phase_text: str | None = None
    moon_icon: str | None = None
    moon_day: int | None = None
    daylight_duration: str | None = None
    parts: list[DaypartForecast] = field(default_factory=list)
    hours: list[HourlyForecast] = field(default_factory=list)


@dataclass
class YandexWeatherData:
    """Данные от Яндекс.Погоды (REST API v2)."""
    temperature: float | None = None
    feels_like: float | None = None
    condition: str | None = None
    condition_ru: str | None = None
    icon: str | None = None
    wind_speed: float | None = None
    wind_gust: float | None = None
    wind_angle: int | None = None
    wind_dir: str | None = None
    pressure_mm: float | None = None
    pressure_pa: float | None = None
    humidity: int | None = None
    cloudiness: float | None = None
    visibility: int | None = None
    prec_prob: int | None = None
    prec_strength: int | None = None
    prec_type: int | None = None
    is_thunder: bool | None = None
    uv_index: int | None = None
    uv_level: str | None = None
    uv_recommendation: str | None = None
    daytime: str | None = None
    polar: bool | None = None
    season: str | None = None
    source: str | None = None
    obs_time: int | None = None
    uptime: int | None = None
    hourly_forecast: list[HourlyForecast] = field(default_factory=list)
    is_cached: bool = False
    last_updated: datetime | None = None


@dataclass
class SunMoonData:
    """Данные о солнце и луне (текущий день)."""
    sunrise: str | None = None
    sunset: str | None = None
    rise_begin: str | None = None
    set_end: str | None = None
    moon_code: int | None = None
    moon_text: str | None = None
    moon_icon: str | None = None
    moon_phase_text: str | None = None
    moon_day: int | None = None
    daylight_duration: str | None = None
    date: str | None = None


@dataclass
class GeomagneticData:
    """Геомагнитные данные от NOAA."""
    kp_index: float | None = None
    storm_level: MagneticStormLevel = MagneticStormLevel.QUIET
    timestamp: datetime | None = None
    forecast: list[dict[str, Any]] = field(default_factory=list)
    last_updated: datetime | None = None


@dataclass
class AirQualityData:
    """Данные о качестве воздуха от WAQI."""
    aqi: int | None = None
    pm25: float | None = None
    pm10: float | None = None
    o3: float | None = None
    no2: float | None = None
    so2: float | None = None
    co: float | None = None
    dominant_pollutant: str | None = None
    available: bool = False
    aqi_level: str | None = None
    aqi_text: str | None = None
    aqi_recommendation: str | None = None
    last_updated: datetime | None = None


@dataclass
class OpenMeteoData:
    """Дополнительные метрики от Open-Meteo."""
    soil_temperature: float | None = None
    soil_moisture: float | None = None
    dew_point: float | None = None
    last_updated: datetime | None = None


@dataclass
class ApiLimits:
    """Информация о лимитах API."""
    daily_remaining: int = 30
    monthly_remaining: int = 1000
    daily_used: int = 0
    monthly_used: int = 0


@dataclass
class AggregatedWeather:
    """Агрегированные погодные данные."""
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    yandex: YandexWeatherData = field(default_factory=YandexWeatherData)
    sun_moon: SunMoonData | None = None
    daily_forecasts: list[DailyForecast] = field(default_factory=list)
    geomagnetic: GeomagneticData = field(default_factory=GeomagneticData)
    air_quality: AirQualityData = field(default_factory=AirQualityData)
    openmeteo: OpenMeteoData = field(default_factory=OpenMeteoData)
    api_limits: ApiLimits = field(default_factory=ApiLimits)
