"""Core weather aggregation library."""

from .aggregator import WeatherAggregator
from .models import (
    AggregatedWeather, YandexWeatherData, GeomagneticData, 
    OpenMeteoData, AirQualityData, SunMoonData, HourlyForecast, ApiLimits
)
from .cache import WeatherCache

__all__ = [
    "WeatherAggregator",
    "AggregatedWeather", 
    "YandexWeatherData", 
    "GeomagneticData", 
    "OpenMeteoData",
    "AirQualityData",
    "SunMoonData",
    "HourlyForecast",
    "ApiLimits",
    "WeatherCache"
]