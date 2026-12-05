"""Тесты извлечения значений сенсоров."""

import json
from datetime import datetime, time, timedelta, timezone
from pathlib import Path

from custom_components.yandex_weather_pro.core.models import (
    AggregatedWeather, YandexWeatherData, GeomagneticData, MagneticStormLevel,
    SunMoonData, AirQualityData, OpenMeteoData, ApiLimits,
    DailyForecast, DaypartForecast,
)
from custom_components.yandex_weather_pro.sensor import (
    SENSORS, _VALUE_GETTERS, KP_DAY_OFFSETS, _TOMORROW_FIELDS, _SUN_COUNTDOWN_FIELDS,
    _max_kp_for_day, _max_kp_next_72h, _tomorrow_value, _time_until_sun_event,
)

PACKAGE_DIR = Path(__file__).resolve().parent.parent / "custom_components" / "yandex_weather_pro"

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
    known = (
        set(_VALUE_GETTERS) | set(KP_DAY_OFFSETS) | set(_TOMORROW_FIELDS)
        | set(_SUN_COUNTDOWN_FIELDS) | {"kp_max_72h"}
    )
    missing = [s.key for s in SENSORS if s.key not in known]
    assert missing == []


def test_all_sensors_enabled_and_translated():
    for description in SENSORS:
        assert description.entity_registry_enabled_default is not False, description.key
        assert description.translation_key == description.key, description.key


def test_translation_files_cover_all_sensors():
    keys = {s.key for s in SENSORS}
    for rel in ("strings.json", "translations/ru.json", "translations/en.json"):
        content = json.loads((PACKAGE_DIR / rel).read_text(encoding="utf-8"))
        translated = set(content["entity"]["sensor"])
        assert translated == keys, f"{rel}: {keys ^ translated}"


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
    assert _VALUE_GETTERS["yandex_is_thunder"](data) == "no"
    data.yandex.is_thunder = True
    assert _VALUE_GETTERS["yandex_is_thunder"](data) == "yes"


def test_enum_sensors_and_state_translations():
    from homeassistant.components.sensor import SensorDeviceClass

    storm = next(d for d in SENSORS if d.key == "storm_level")
    assert storm.device_class == SensorDeviceClass.ENUM
    assert set(storm.options) == {level.value for level in MagneticStormLevel}

    thunder = next(d for d in SENSORS if d.key == "yandex_is_thunder")
    assert thunder.device_class == SensorDeviceClass.ENUM
    assert set(thunder.options) == {"yes", "no"}

    import re
    for rel in ("strings.json", "translations/ru.json", "translations/en.json"):
        content = json.loads((PACKAGE_DIR / rel).read_text(encoding="utf-8"))
        sensors = content["entity"]["sensor"]
        assert set(sensors["storm_level"]["state"]) == set(storm.options), rel
        assert set(sensors["yandex_is_thunder"]["state"]) == {"yes", "no"}, rel
        # Требование hassfest: ключи переводов только [a-z0-9-_]+
        for sensor in sensors.values():
            for state_key in sensor.get("state", {}):
                assert re.fullmatch(r"[a-z0-9-_]+", state_key), (rel, state_key)


def test_aqi_unavailable_returns_none():
    data = make_data(air_quality=AirQualityData(aqi=42, available=False))
    for key in ("aqi", "aqi_level", "pm25", "pm10"):
        assert _VALUE_GETTERS[key](data) is None


def test_sun_moon_missing():
    data = make_data()
    assert _VALUE_GETTERS["moon_phase"](data) is None
    assert _VALUE_GETTERS["sunrise"](data) is None
    assert _VALUE_GETTERS["sunset"](data) is None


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


def test_sunrise_sunset_are_local_time_strings():
    data = make_data(sun_moon=SunMoonData(sunrise="08:24", sunset="16:51"))
    assert _VALUE_GETTERS["sunrise"](data) == "08:24"
    assert _VALUE_GETTERS["sunset"](data) == "16:51"


def test_time_until_sun_events_today(freezer):
    freezer.move_to("2026-12-06T08:00:00+08:00")
    data = make_data(sun_moon=SunMoonData(sunrise="10:30", sunset="19:14"))
    assert _time_until_sun_event(data, TZ_OFFSET, "sunrise") == "2ч 30м"
    assert _time_until_sun_event(data, TZ_OFFSET, "sunset") == "11ч 14м"


def test_time_until_after_event_uses_tomorrow(freezer):
    freezer.move_to("2026-12-06T20:00:00+08:00")
    tomorrow = DailyForecast(date="2026-12-07", sunrise="08:26", sunset="16:50")
    data = make_data(
        sun_moon=SunMoonData(sunrise="08:24", sunset="16:51"),
        daily_forecasts=[DailyForecast(date="2026-12-06"), tomorrow],
    )
    # Оба события сегодня прошли — отсчёт до завтрашних из прогноза
    assert _time_until_sun_event(data, TZ_OFFSET, "sunrise") == "12ч 26м"
    assert _time_until_sun_event(data, TZ_OFFSET, "sunset") == "20ч 50м"


def test_time_until_after_event_without_tomorrow_forecast(freezer):
    freezer.move_to("2026-12-06T20:00:00+08:00")
    data = make_data(sun_moon=SunMoonData(sunrise="08:24", sunset="16:51"))
    # Завтрашнего прогноза нет — используется сегодняшнее время + 1 день
    assert _time_until_sun_event(data, TZ_OFFSET, "sunset") == "20ч 51м"


def test_time_until_missing_data():
    assert _time_until_sun_event(make_data(), TZ_OFFSET, "sunrise") is None
    data = make_data(sun_moon=SunMoonData(sunrise=None, sunset="19:14"))
    assert _time_until_sun_event(data, TZ_OFFSET, "sunrise") is None
    data = make_data(sun_moon=SunMoonData(sunrise="bad", sunset="19:14"))
    assert _time_until_sun_event(data, TZ_OFFSET, "sunrise") is None


def test_max_kp_next_72h():
    now = datetime.now(timezone.utc)
    forecast = [
        {"time": (now - timedelta(hours=5)).isoformat(), "kp_index": 8.0},   # прошлое — не учитывается
        {"time": (now + timedelta(hours=1)).isoformat(), "kp_index": 3.0},
        {"time": (now + timedelta(hours=70)).isoformat(), "kp_index": 6.0},
        {"time": (now + timedelta(hours=80)).isoformat(), "kp_index": 9.0},  # за горизонтом — не учитывается
    ]
    data = make_data(geomagnetic=GeomagneticData(forecast=forecast))
    assert _max_kp_next_72h(data) == 6.0
    assert _max_kp_next_72h(make_data()) is None
