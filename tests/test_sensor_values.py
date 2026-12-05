"""Тесты извлечения значений сенсоров."""

from datetime import datetime, time, timedelta, timezone

from custom_components.yandex_weather_pro.core.models import (
    AggregatedWeather, YandexWeatherData, GeomagneticData, MagneticStormLevel,
    SunMoonData, AirQualityData, OpenMeteoData, ApiLimits,
    DailyForecast, DaypartForecast,
)
from custom_components.yandex_weather_pro.sensor import (
    SENSORS, _VALUE_GETTERS, KP_DAY_OFFSETS, _TOMORROW_FIELDS,
    _max_kp_for_day, _tomorrow_value, _build_sun_time,
)

TZ_OFFSET = 8
TZ = timezone(timedelta(hours=TZ_OFFSET))


def make_data(**overrides) -> AggregatedWeather:
    data = AggregatedWeather(
        yandex=YandexWeatherData(temperature=-5, cloudiness=0.0, is_thunder=False),
        geomagnetic=GeomagneticData(kp_index=3.0, storm_level=MagneticStormLevel.QUIET),
        air_quality=AirQualityData(aqi=42, available=True),
        openmeteo=OpenMeteoData(soil_temperature=-1.5, dew_point=-7.0),
        api_limits=ApiLimits(daily_remaining=25, monthly_remaining=990),
    )
    for key, value in overrides.items():
        setattr(data, key, value)
    return data


def test_every_sensor_key_has_extractor():
    known = set(_VALUE_GETTERS) | set(KP_DAY_OFFSETS) | set(_TOMORROW_FIELDS) | {"sunrise", "sunset"}
    missing = [s.key for s in SENSORS if s.key not in known]
    assert missing == []


def test_simple_getters():
    data = make_data()
    assert _VALUE_GETTERS["yandex_temperature"](data) == -5
    assert _VALUE_GETTERS["kp_index"](data) == 3.0
    assert _VALUE_GETTERS["storm_level"](data) == "quiet"
    assert _VALUE_GETTERS["soil_temperature"](data) == -1.5
    assert _VALUE_GETTERS["api_daily_remaining"](data) == 25


def test_zero_cloudiness_is_not_none():
    data = make_data()
    assert _VALUE_GETTERS["yandex_cloudiness"](data) == 0
    data.yandex.cloudiness = 0.75
    assert _VALUE_GETTERS["yandex_cloudiness"](data) == 75
    data.yandex.cloudiness = None
    assert _VALUE_GETTERS["yandex_cloudiness"](data) is None


def test_thunder_states():
    data = make_data()
    assert _VALUE_GETTERS["yandex_is_thunder"](data) == "off"
    data.yandex.is_thunder = True
    assert _VALUE_GETTERS["yandex_is_thunder"](data) == "on"


def test_aqi_unavailable_returns_none():
    data = make_data(air_quality=AirQualityData(aqi=42, available=False))
    for key in ("aqi", "aqi_level", "pm25", "pm10"):
        assert _VALUE_GETTERS[key](data) is None


def test_sun_moon_missing():
    data = make_data()
    assert _VALUE_GETTERS["moon_phase"](data) is None
    assert _build_sun_time(data, TZ_OFFSET, "sunrise") is None


def test_max_kp_per_day():
    today = datetime.now(TZ).date()
    forecast = []
    for day_offset in range(3):
        day = today + timedelta(days=day_offset)
        for hour, kp in ((3, 2.0 + day_offset), (15, 4.0 + day_offset)):
            dt = datetime.combine(day, time(hour), tzinfo=TZ).astimezone(timezone.utc)
            forecast.append({"time": dt.isoformat(), "kp_index": kp})
    data = make_data(geomagnetic=GeomagneticData(forecast=forecast))

    assert _max_kp_for_day(data, TZ_OFFSET, 0) == 4.0
    assert _max_kp_for_day(data, TZ_OFFSET, 1) == 5.0
    assert _max_kp_for_day(data, TZ_OFFSET, 2) == 6.0
    assert _max_kp_for_day(data, TZ_OFFSET, 6) is None
    assert _max_kp_for_day(make_data(), TZ_OFFSET, 0) is None


def test_tomorrow_values():
    tomorrow = DailyForecast(
        date="2026-12-06",
        parts=[
            DaypartForecast(part="day", temp_max=-3, temp_min=-8, condition_ru="Снег", prec_prob=70, wind_speed=4.0),
            DaypartForecast(part="night", temp_max=-9, temp_min=-12, condition_ru="Ясно"),
        ],
    )
    data = make_data(daily_forecasts=[DailyForecast(date="2026-12-05"), tomorrow])

    assert _tomorrow_value(data, "tomorrow_temp_max_day") == -3
    assert _tomorrow_value(data, "tomorrow_temp_min_day") == -8
    assert _tomorrow_value(data, "tomorrow_condition_day") == "Снег"
    assert _tomorrow_value(data, "tomorrow_prec_prob_day") == 70
    assert _tomorrow_value(data, "tomorrow_wind_speed_day") == 4.0
    assert _tomorrow_value(data, "tomorrow_temp_max_night") == -9
    assert _tomorrow_value(data, "tomorrow_condition_night") == "Ясно"
    assert _tomorrow_value(data, "tomorrow_unknown") is None
    assert _tomorrow_value(make_data(), "tomorrow_temp_max_day") is None


def test_tomorrow_missing_part():
    tomorrow = DailyForecast(date="2026-12-06", parts=[DaypartForecast(part="day", temp_max=-3)])
    data = make_data(daily_forecasts=[DailyForecast(date="2026-12-05"), tomorrow])
    assert _tomorrow_value(data, "tomorrow_temp_max_night") is None


def test_build_sun_time():
    today = datetime.now(TZ).date().isoformat()
    data = make_data(
        sun_moon=SunMoonData(sunrise="08:24", sunset="16:51"),
        daily_forecasts=[DailyForecast(date=today)],
    )
    sunrise = _build_sun_time(data, TZ_OFFSET, "sunrise")
    assert sunrise == datetime.fromisoformat(f"{today}T08:24:00+08:00")
    assert sunrise.tzinfo is not None

    data.sun_moon.sunrise = "bad"
    assert _build_sun_time(data, TZ_OFFSET, "sunrise") is None
