"""Тесты weather-платформы: прогнозы и маппинг условий."""

import asyncio
from types import SimpleNamespace

from custom_components.yandex_weather_pro.core.models import (
    AggregatedWeather, YandexWeatherData, DailyForecast, DaypartForecast, HourlyForecast,
)
from custom_components.yandex_weather_pro.weather import UnifiedWeatherEntity, _ha_condition


def make_entity(data: AggregatedWeather, tz_offset: int = 8) -> UnifiedWeatherEntity:
    coordinator = SimpleNamespace(data=data, tz_offset=tz_offset)
    return UnifiedWeatherEntity(coordinator, "test-entry", tz_offset)


def make_data() -> AggregatedWeather:
    return AggregatedWeather(
        yandex=YandexWeatherData(
            temperature=-5,
            hourly_forecast=[
                HourlyForecast(date="2026-12-05", time="14", temperature=-4, condition="snow", prec_prob=60),
                HourlyForecast(date="2026-12-05", time="02", temperature=-8, condition="clear"),
            ],
        ),
        daily_forecasts=[
            DailyForecast(
                date="2026-12-05",
                parts=[
                    DaypartForecast(part="day", temp_max=-3, temp_min=-8, condition="snow", prec_mm=2.0, prec_prob=70, wind_speed=4.0),
                    DaypartForecast(part="night", temp_max=-9, temp_min=-12, condition="clear"),
                ],
            ),
        ],
    )


def test_ha_condition_mapping():
    assert _ha_condition("clear") == "sunny"
    assert _ha_condition("heavy-rain") == "pouring"
    assert _ha_condition("unknown-condition") == "cloudy"
    assert _ha_condition(None) is None
    assert _ha_condition("") is None


def test_daily_forecast_uses_user_tz_not_server_tz():
    entity = make_entity(make_data(), tz_offset=8)
    forecasts = asyncio.run(entity.async_forecast_daily())

    assert len(forecasts) == 2
    day, night = forecasts
    # Время должно быть в TZ пользователя независимо от TZ сервера
    assert day["datetime"] == "2026-12-05T12:00:00+08:00"
    assert night["datetime"] == "2026-12-05T00:00:00+08:00"
    assert day["is_daytime"] is True
    assert night["is_daytime"] is False
    assert day["temperature"] == -3
    assert day["templow"] == -8
    assert day["condition"] == "snowy"
    assert day["precipitation"] == 2.0
    assert night["condition"] == "sunny"


def test_daily_forecast_other_tz():
    entity = make_entity(make_data(), tz_offset=-5)
    forecasts = asyncio.run(entity.async_forecast_daily())
    assert forecasts[0]["datetime"] == "2026-12-05T12:00:00-05:00"


def test_hourly_forecast_sorted_and_tz():
    entity = make_entity(make_data(), tz_offset=8)
    forecasts = asyncio.run(entity.async_forecast_hourly())

    assert len(forecasts) == 2
    assert forecasts[0]["datetime"] == "2026-12-05T02:00:00+08:00"
    assert forecasts[1]["datetime"] == "2026-12-05T14:00:00+08:00"
    assert forecasts[0]["is_daytime"] is False
    assert forecasts[1]["is_daytime"] is True
    assert forecasts[1]["condition"] == "snowy"


def test_hourly_skips_invalid_entries():
    data = make_data()
    data.yandex.hourly_forecast.append(HourlyForecast(date="2026-12-05", time=None))
    data.yandex.hourly_forecast.append(HourlyForecast(date="bad-date", time="10"))
    entity = make_entity(data)
    forecasts = asyncio.run(entity.async_forecast_hourly())
    assert len(forecasts) == 2


def test_current_conditions():
    data = make_data()
    data.yandex.condition = "partly-cloudy"
    data.yandex.pressure_pa = 993
    entity = make_entity(data)
    assert entity.condition == "partlycloudy"
    assert entity.native_temperature == -5
    assert entity.native_pressure == 993
