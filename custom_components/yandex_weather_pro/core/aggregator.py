"""Weather data aggregator with multi-rate polling."""

import asyncio
import logging
from datetime import datetime, timedelta, timezone
from typing import Any

import aiohttp

from .models import (
    AggregatedWeather, YandexWeatherData, GeomagneticData, OpenMeteoData,
    MagneticStormLevel, SunMoonData, AirQualityData, HourlyForecast,
    DaypartForecast, DailyForecast,
    MOON_PHASE_MAP, UV_LEVELS, ApiLimits, WEATHER_CONDITION_MAP, AQI_LEVELS,
)
from .cache import WeatherCache

_LOGGER = logging.getLogger(__name__)


class WeatherAggregator:
    """Агрегирует данные из нескольких источников с разными интервалами обновления."""

    NOAA_KP_URL = "https://services.swpc.noaa.gov/products/noaa-planetary-k-index.json"
    NOAA_KP_FORECAST_URL = "https://services.swpc.noaa.gov/products/noaa-planetary-k-index-forecast.json"

    WAQI_URL_TEMPLATE = "https://api.waqi.info/feed/geo:{lat};{lon}/?token={token}"
    OPEN_METEO_TEMPLATE = (
        "https://api.open-meteo.com/v1/forecast?"
        "latitude={lat}&longitude={lon}"
        "&current=soil_temperature_0_to_7cm,soil_moisture_0_to_7cm,dew_point_2m"
        "&timezone=auto"
    )
    YANDEX_FORECAST_URL = "https://api.weather.yandex.ru/v2/forecast"

    YANDEX_DAILY_LIMIT = 30
    YANDEX_MONTHLY_LIMIT = 1000

    def __init__(
        self,
        lat: float,
        lon: float,
        yandex_api_key: str | None = None,
        cache_dir: str = "/tmp",
        yandex_interval: int = 60,
        noaa_interval: int = 180,
        waqi_interval: int = 60,
        openmeteo_interval: int = 60,
        tz_offset: int = 0,
        waqi_token: str | None = None,
        enable_noaa: bool = True,
        enable_waqi: bool = True,
        enable_openmeteo: bool = True,
    ):
        self.lat = lat
        self.lon = lon
        self.yandex_api_key = yandex_api_key
        self.waqi_token = waqi_token or "demo"
        self.tz_offset = tz_offset
        self.enable_noaa = enable_noaa
        self.enable_waqi = enable_waqi
        self.enable_openmeteo = enable_openmeteo
        self.cache = WeatherCache(cache_dir, cache_ttl_hours=2)

        self.yandex_interval = timedelta(minutes=yandex_interval)
        self.noaa_interval = timedelta(minutes=noaa_interval)
        self.waqi_interval = timedelta(minutes=waqi_interval)
        self.openmeteo_interval = timedelta(minutes=openmeteo_interval)

        # Время последнего запроса переживает рестарты HA, чтобы не превышать 24 запроса/сутки
        self._last_yandex_update: datetime | None = self.cache.get_last_request_time()
        self._last_noaa_update: datetime | None = None
        self._last_waqi_update: datetime | None = None
        self._last_openmeteo_update: datetime | None = None

        self._cached_yandex: tuple[YandexWeatherData, SunMoonData | None, list[DailyForecast]] | None = None
        self._cached_noaa: GeomagneticData | None = None
        self._cached_waqi: AirQualityData | None = None
        self._cached_openmeteo: OpenMeteoData | None = None

    async def _fetch_with_timeout(
        self, session: aiohttp.ClientSession, url: str,
        headers: dict | None = None,
    ) -> dict[str, Any] | None:
        """Выполняет HTTP-запрос с таймаутом."""
        timeout = aiohttp.ClientTimeout(total=10)
        try:
            async with session.get(url, headers=headers, timeout=timeout) as resp:
                resp.raise_for_status()
                return await resp.json()
        except asyncio.TimeoutError:
            _LOGGER.error("Timeout fetching %s", url)
            return None
        except aiohttp.ClientError as e:
            _LOGGER.error("Network error fetching %s: %s", url, e)
            return None
        except Exception as e:
            _LOGGER.error("Unexpected error fetching %s: %s", url, e)
            return None

    def _should_update(self, last_update: datetime | None, interval: timedelta) -> bool:
        """Проверяет, нужно ли обновить источник."""
        if last_update is None:
            return True
        return datetime.now(timezone.utc) - last_update >= interval

    def _get_uv_level(self, uv_index: int | None) -> tuple[str | None, str | None]:
        """Определяет уровень УФ-индекса и рекомендации."""
        if uv_index is None:
            return None, None
        if uv_index <= 2:
            level = "low"
        elif uv_index <= 5:
            level = "moderate"
        elif uv_index <= 7:
            level = "high"
        elif uv_index <= 10:
            level = "very_high"
        else:
            level = "extreme"
        return level, UV_LEVELS[level]["recommendation"]

    def _get_aqi_level(self, aqi: int | None) -> tuple[str | None, str | None, str | None]:
        """Определяет уровень, текст и рекомендацию по значению AQI (шкала EPA)."""
        if aqi is None:
            return None, None, None
        for level in AQI_LEVELS:
            if aqi <= level["max"]:
                return level["level"], level["text"], level["recommendation"]
        last = AQI_LEVELS[-1]
        return last["level"], last["text"], last["recommendation"]

    def _calculate_daylight_duration(self, sunrise: str, sunset: str) -> str | None:
        """Вычисляет продолжительность светового дня."""
        try:
            sunrise_dt = datetime.strptime(sunrise, "%H:%M")
            sunset_dt = datetime.strptime(sunset, "%H:%M")
            duration = sunset_dt - sunrise_dt
            hours = int(duration.total_seconds() // 3600)
            minutes = int((duration.total_seconds() % 3600) // 60)
            return f"{hours}ч {minutes}м"
        except (ValueError, TypeError):
            return None

    def _parse_noaa_timestamp(self, time_str: str) -> datetime:
        """Парсит timestamp от NOAA (всегда UTC) в aware datetime."""
        formats = [
            "%Y-%m-%dT%H:%M:%S",
            "%Y-%m-%dT%H:%M:%S.%f",
            "%Y-%m-%d %H:%M:%S",
            "%Y-%m-%d %H:%M:%S.%f",
        ]
        for fmt in formats:
            try:
                return datetime.strptime(time_str, fmt).replace(tzinfo=timezone.utc)
            except ValueError:
                continue
        try:
            parsed = datetime.fromisoformat(time_str)
        except (ValueError, AttributeError) as err:
            raise ValueError(f"Cannot parse timestamp: {time_str}") from err
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed

    # Официальная шкала NOAA из поля noaa_scale (округлённый Kp)
    _NOAA_SCALE_TO_LEVEL = {
        "G1": MagneticStormLevel.MINOR_STORM_G1,
        "G2": MagneticStormLevel.MODERATE_STORM_G2,
        "G3": MagneticStormLevel.STRONG_STORM_G3,
        "G4": MagneticStormLevel.SEVERE_STORM_G4,
        "G5": MagneticStormLevel.EXTREME_STORM_G5,
    }

    @staticmethod
    def _kp_to_storm_level(kp: float) -> MagneticStormLevel:
        """Классифицирует Kp-индекс по шкале NOAA G."""
        if kp < 5:
            return MagneticStormLevel.QUIET
        if kp < 6:
            return MagneticStormLevel.MINOR_STORM_G1
        if kp < 7:
            return MagneticStormLevel.MODERATE_STORM_G2
        if kp < 8:
            return MagneticStormLevel.STRONG_STORM_G3
        if kp < 9:
            return MagneticStormLevel.SEVERE_STORM_G4
        return MagneticStormLevel.EXTREME_STORM_G5

    def _normalize_hour(self, hour_str: str | None) -> str | None:
        """Нормализует час из Яндекса ("0".."23") к формату "HH"."""
        if hour_str is None:
            return None
        try:
            return f"{int(hour_str):02d}"
        except (ValueError, TypeError):
            return hour_str

    async def _fetch_yandex(
        self, session: aiohttp.ClientSession,
    ) -> tuple[YandexWeatherData, SunMoonData | None, list[DailyForecast]]:
        """Получает данные от Яндекс.Погоды с учетом лимитов."""
        if not self.yandex_api_key:
            _LOGGER.warning("Yandex API key not provided, skipping")
            return YandexWeatherData(), None, []

        if not self._should_update(self._last_yandex_update, self.yandex_interval):
            _LOGGER.debug("Yandex: using cached data (interval not reached)")
            if self._cached_yandex:
                return self._cached_yandex
            # После рестарта внутренний кэш пуст — берём файловый,
            # не сдвигая время последнего запроса
            cached = await asyncio.to_thread(self.cache.get_cached_data)
            if cached:
                parsed = self._parse_full_yandex(cached)
                parsed[0].is_cached = True
                self._cached_yandex = parsed
                return parsed
            return YandexWeatherData(), None, []

        can_request = await asyncio.to_thread(
            self.cache.can_make_request, self.YANDEX_DAILY_LIMIT, self.YANDEX_MONTHLY_LIMIT
        )
        if not can_request:
            _LOGGER.warning("Yandex API limit reached, using cached data")
            return await self._yandex_from_file_cache()

        # Считаем каждую попытку до отправки: ошибочные ответы
        # Яндекс тоже может засчитывать в лимит
        counts = await asyncio.to_thread(self.cache.increment_request_count)
        remaining = self.YANDEX_DAILY_LIMIT - counts["daily"]
        _LOGGER.info(
            "Yandex API request STARTED at %s (Daily: %d/%d, Monthly: %d/%d)",
            datetime.now(timezone.utc).strftime("%H:%M:%S"),
            counts["daily"], self.YANDEX_DAILY_LIMIT,
            counts["monthly"], self.YANDEX_MONTHLY_LIMIT,
        )
        if remaining <= 5:
            _LOGGER.warning("Only %d Yandex API requests remaining today!", remaining)

        headers = {"X-Yandex-Weather-Key": self.yandex_api_key}
        url = f"{self.YANDEX_FORECAST_URL}?lat={self.lat}&lon={self.lon}&limit=2&hours=true"

        data = await self._fetch_with_timeout(session, url, headers)
        if not data or "fact" not in data:
            _LOGGER.warning("Yandex API error, trying cache")
            return await self._yandex_from_file_cache()

        await asyncio.to_thread(self.cache.save_cache, data)

        parsed = self._parse_full_yandex(data)
        parsed[0].last_updated = datetime.now(timezone.utc)
        self._cached_yandex = parsed
        self._last_yandex_update = datetime.now(timezone.utc)

        return parsed

    async def _yandex_from_file_cache(
        self,
    ) -> tuple[YandexWeatherData, SunMoonData | None, list[DailyForecast]]:
        """Возвращает данные из файлового кэша при лимите или ошибке API."""
        cached = await asyncio.to_thread(self.cache.get_cached_data)
        if cached:
            parsed = self._parse_full_yandex(cached)
            parsed[0].is_cached = True
            self._cached_yandex = parsed
            self._last_yandex_update = datetime.now(timezone.utc)
            return parsed
        _LOGGER.error("No cached Yandex data available")
        return YandexWeatherData(is_cached=True), None, []

    def _parse_full_yandex(
        self, data: dict[str, Any],
    ) -> tuple[YandexWeatherData, SunMoonData | None, list[DailyForecast]]:
        """Единая точка парсинга полного ответа Яндекса."""
        yandex_data = self._parse_yandex_fact(data)
        daily_forecasts = self._parse_daily_forecasts(data)
        sun_moon = self._parse_sun_moon_data(data)
        yandex_data.hourly_forecast = [h for d in daily_forecasts for h in d.hours]
        return yandex_data, sun_moon, daily_forecasts

    def _parse_yandex_fact(self, data: dict[str, Any]) -> YandexWeatherData:
        """Парсит текущие условия (fact)."""
        fact = data.get("fact", {})
        uv_index = fact.get("uv_index")
        uv_level, uv_recommendation = self._get_uv_level(uv_index)

        condition = fact.get("condition")
        condition_ru = WEATHER_CONDITION_MAP.get(condition, condition)

        return YandexWeatherData(
            temperature=fact.get("temp"),
            feels_like=fact.get("feels_like"),
            condition=condition,
            condition_ru=condition_ru,
            icon=fact.get("icon"),
            wind_speed=fact.get("wind_speed"),
            wind_gust=fact.get("wind_gust"),
            wind_angle=fact.get("wind_angle"),
            wind_dir=fact.get("wind_dir"),
            pressure_mm=fact.get("pressure_mm"),
            pressure_pa=fact.get("pressure_pa"),
            humidity=fact.get("humidity"),
            cloudiness=fact.get("cloudness"),
            visibility=fact.get("visibility"),
            prec_prob=fact.get("prec_prob"),
            prec_strength=fact.get("prec_strength"),
            prec_type=fact.get("prec_type"),
            is_thunder=fact.get("is_thunder"),
            uv_index=uv_index,
            uv_level=uv_level,
            uv_recommendation=uv_recommendation,
            daytime=fact.get("daytime"),
            polar=fact.get("polar"),
            season=fact.get("season"),
            source=fact.get("source"),
            obs_time=fact.get("obs_time"),
            uptime=fact.get("uptime"),
        )

    def _parse_daypart(self, part_name: str, part_data: dict[str, Any]) -> DaypartForecast:
        """Парсит одну часть дня (day/night)."""
        condition = part_data.get("condition")
        return DaypartForecast(
            part=part_name,
            daytime=part_data.get("daytime"),
            condition=condition,
            condition_ru=WEATHER_CONDITION_MAP.get(condition, condition),
            icon=part_data.get("icon"),
            temp_min=part_data.get("temp_min"),
            temp_max=part_data.get("temp_max"),
            temp_avg=part_data.get("temp_avg"),
            feels_like=part_data.get("feels_like"),
            humidity=part_data.get("humidity"),
            wind_speed=part_data.get("wind_speed"),
            wind_gust=part_data.get("wind_gust"),
            wind_dir=part_data.get("wind_dir"),
            wind_angle=part_data.get("wind_angle"),
            prec_prob=part_data.get("prec_prob"),
            prec_strength=part_data.get("prec_strength"),
            prec_type=part_data.get("prec_type"),
            prec_mm=part_data.get("prec_mm"),
            uv_index=part_data.get("uv_index"),
            cloudness=part_data.get("cloudness"),
        )

    def _parse_daily_forecasts(self, data: dict[str, Any]) -> list[DailyForecast]:
        """Парсит ОБА дня прогноза с parts и будущими часами."""
        forecasts = data.get("forecasts", [])
        if not forecasts:
            return []

        now_ts = data.get("now")
        if now_ts is None:
            now_ts = int(datetime.now(timezone.utc).timestamp())

        daily: list[DailyForecast] = []
        for forecast in forecasts:
            date = forecast.get("date")
            sunrise = forecast.get("sunrise")
            sunset = forecast.get("sunset")

            moon_val = forecast.get("moon", forecast.get("moon_code", 0))
            moon_info = MOON_PHASE_MAP.get(
                moon_val, {"icon": "mdi:moon-full", "text": "Неизвестно", "day": 0}
            )

            parts_data = forecast.get("parts", {})
            parts: list[DaypartForecast] = []
            if "day" in parts_data:
                parts.append(self._parse_daypart("day", parts_data["day"]))
            if "night" in parts_data:
                parts.append(self._parse_daypart("night", parts_data["night"]))

            hours: list[HourlyForecast] = []
            for hour_data in forecast.get("hours", []):
                hour_ts = hour_data.get("hour_ts")
                if hour_ts is not None and hour_ts < now_ts:
                    continue
                condition = hour_data.get("condition")
                hours.append(HourlyForecast(
                    date=date,
                    time=self._normalize_hour(hour_data.get("hour")),
                    temperature=hour_data.get("temp"),
                    feels_like=hour_data.get("feels_like"),
                    condition=condition,
                    condition_ru=WEATHER_CONDITION_MAP.get(condition, condition),
                    icon=hour_data.get("icon"),
                    wind_speed=hour_data.get("wind_speed"),
                    wind_gust=hour_data.get("wind_gust"),
                    wind_dir=hour_data.get("wind_dir"),
                    pressure_mm=hour_data.get("pressure_mm"),
                    humidity=hour_data.get("humidity"),
                    prec_prob=hour_data.get("prec_prob"),
                    prec_type=hour_data.get("prec_type"),
                    uv_index=hour_data.get("uv_index"),
                ))

            daily.append(DailyForecast(
                date=date,
                sunrise=sunrise,
                sunset=sunset,
                rise_begin=forecast.get("rise_begin"),
                set_end=forecast.get("set_end"),
                moon_code=moon_val,
                moon_phase_text=moon_info["text"],
                moon_icon=moon_info["icon"],
                moon_day=moon_info["day"],
                daylight_duration=self._calculate_daylight_duration(sunrise, sunset) if sunrise and sunset else None,
                parts=parts,
                hours=hours,
            ))

        return daily

    def _parse_sun_moon_data(self, data: dict[str, Any]) -> SunMoonData | None:
        """Парсит данные о солнце и луне (текущий день = forecasts[0])."""
        forecasts = data.get("forecasts", [])
        if not forecasts:
            return None

        forecast = forecasts[0]
        sunrise = forecast.get("sunrise")
        sunset = forecast.get("sunset")

        moon_val = forecast.get("moon", forecast.get("moon_code", 0))
        moon_info = MOON_PHASE_MAP.get(
            moon_val, {"icon": "mdi:moon-full", "text": "Неизвестно", "day": 0}
        )
        daylight_duration = self._calculate_daylight_duration(sunrise, sunset) if sunrise and sunset else None

        return SunMoonData(
            sunrise=sunrise,
            sunset=sunset,
            rise_begin=forecast.get("rise_begin"),
            set_end=forecast.get("set_end"),
            moon_code=moon_val,
            moon_text=forecast.get("moon_text"),
            moon_icon=moon_info["icon"],
            moon_phase_text=moon_info["text"],
            moon_day=moon_info["day"],
            daylight_duration=daylight_duration,
            date=forecast.get("date"),
        )

    async def _fetch_noaa(self, session: aiohttp.ClientSession) -> GeomagneticData:
        """Получает данные Kp-индекса от NOAA (история + прогноз в одном JSON)."""
        if not self.enable_noaa:
            return GeomagneticData()
        if not self._should_update(self._last_noaa_update, self.noaa_interval):
            _LOGGER.debug("NOAA: using cached data (interval not reached)")
            if self._cached_noaa:
                return self._cached_noaa
            return GeomagneticData()

        data = await self._fetch_with_timeout(session, self.NOAA_KP_FORECAST_URL)

        if not data or not isinstance(data, list) or len(data) == 0:
            _LOGGER.error("Invalid NOAA data format: %s", type(data))
            if self._cached_noaa:
                return self._cached_noaa
            return GeomagneticData()

        # Текущее значение — последняя запись observed/estimated, а не data[-1]:
        # продукт NOAA упорядочен от прошлого к будущему и заканчивается
        # прогнозом на 3 дня вперёд
        current_records = [
            r for r in data
            if isinstance(r, dict) and r.get("observed") in ("observed", "estimated")
        ]
        latest_record = current_records[-1] if current_records else data[-1]
        try:
            kp_value = float(latest_record.get("kp", 0))
            time_str = latest_record.get("time_tag", "").replace("Z", "")
            timestamp = self._parse_noaa_timestamp(time_str)
        except (ValueError, KeyError, TypeError) as e:
            _LOGGER.error("Error parsing NOAA data: %s", e)
            if self._cached_noaa:
                return self._cached_noaa
            return GeomagneticData()

        forecast: list[dict[str, Any]] = []
        for record in data:
            try:
                forecast_kp = float(record.get("kp", 0))
                time_str = record.get("time_tag", "").replace("Z", "")
                forecast_time = self._parse_noaa_timestamp(time_str)
            except (ValueError, KeyError, TypeError):
                continue

            forecast.append({
                "time": forecast_time.isoformat(),
                "kp_index": forecast_kp,
                "storm_level": self._kp_to_storm_level(forecast_kp).value,
                "observed": record.get("observed", "unknown"),
            })

        storm_level = (
            self._NOAA_SCALE_TO_LEVEL.get(latest_record.get("noaa_scale"))
            or self._kp_to_storm_level(kp_value)
        )
        result = GeomagneticData(
            kp_index=kp_value,
            storm_level=storm_level,
            timestamp=timestamp,
            forecast=forecast,
            last_updated=datetime.now(timezone.utc),
        )

        self._cached_noaa = result
        self._last_noaa_update = datetime.now(timezone.utc)

        return result

    async def _fetch_waqi(self, session: aiohttp.ClientSession) -> AirQualityData:
        """Получает данные о качестве воздуха от WAQI."""
        if not self.enable_waqi:
            return AirQualityData()
        if not self._should_update(self._last_waqi_update, self.waqi_interval):
            _LOGGER.debug("WAQI: using cached data (interval not reached)")
            if self._cached_waqi:
                return self._cached_waqi
            return AirQualityData()

        url = self.WAQI_URL_TEMPLATE.format(lat=self.lat, lon=self.lon, token=self.waqi_token)
        data = await self._fetch_with_timeout(session, url)

        if not data or data.get("status") != "ok" or "data" not in data:
            if self._cached_waqi:
                return self._cached_waqi
            return AirQualityData()

        air_data = data["data"]
        aqi = air_data.get("aqi")
        if aqi is None or aqi == "-":
            result = AirQualityData(available=False, last_updated=datetime.now(timezone.utc))
            self._cached_waqi = result
            self._last_waqi_update = datetime.now(timezone.utc)
            return result

        iaqi = air_data.get("iaqi", {})
        aqi_int = int(aqi) if isinstance(aqi, str) else aqi
        level, text, recommendation = self._get_aqi_level(aqi_int)

        result = AirQualityData(
            aqi=aqi_int,
            pm25=iaqi.get("pm25", {}).get("v") if "pm25" in iaqi else None,
            pm10=iaqi.get("pm10", {}).get("v") if "pm10" in iaqi else None,
            o3=iaqi.get("o3", {}).get("v") if "o3" in iaqi else None,
            no2=iaqi.get("no2", {}).get("v") if "no2" in iaqi else None,
            so2=iaqi.get("so2", {}).get("v") if "so2" in iaqi else None,
            co=iaqi.get("co", {}).get("v") if "co" in iaqi else None,
            dominant_pollutant=air_data.get("dominentpol"),
            available=True,
            aqi_level=level,
            aqi_text=text,
            aqi_recommendation=recommendation,
            last_updated=datetime.now(timezone.utc),
        )

        self._cached_waqi = result
        self._last_waqi_update = datetime.now(timezone.utc)
        return result

    async def _fetch_openmeteo(self, session: aiohttp.ClientSession) -> OpenMeteoData:
        """Получает дополнительные метрики от Open-Meteo."""
        if not self.enable_openmeteo:
            return OpenMeteoData()
        if not self._should_update(self._last_openmeteo_update, self.openmeteo_interval):
            _LOGGER.debug("Open-Meteo: using cached data (interval not reached)")
            if self._cached_openmeteo:
                return self._cached_openmeteo
            return OpenMeteoData()

        url = self.OPEN_METEO_TEMPLATE.format(lat=self.lat, lon=self.lon)
        data = await self._fetch_with_timeout(session, url)

        if not data or "current" not in data:
            if self._cached_openmeteo:
                return self._cached_openmeteo
            return OpenMeteoData()

        current = data["current"]
        result = OpenMeteoData(
            soil_temperature=current.get("soil_temperature_0_to_7cm"),
            soil_moisture=current.get("soil_moisture_0_to_7cm"),
            dew_point=current.get("dew_point_2m"),
            last_updated=datetime.now(timezone.utc),
        )

        self._cached_openmeteo = result
        self._last_openmeteo_update = datetime.now(timezone.utc)

        return result

    async def aggregate(self) -> AggregatedWeather:
        """Опрашивает все источники параллельно и собирает общий результат."""
        async with aiohttp.ClientSession() as session:
            (
                (yandex_data, sun_moon_data, daily_forecasts),
                geomagnetic_data,
                air_quality_data,
                openmeteo_data,
            ) = await asyncio.gather(
                self._fetch_yandex(session),
                self._fetch_noaa(session),
                self._fetch_waqi(session),
                self._fetch_openmeteo(session),
            )

        remaining = await asyncio.to_thread(
            self.cache.get_remaining_requests, self.YANDEX_DAILY_LIMIT, self.YANDEX_MONTHLY_LIMIT
        )
        api_limits = ApiLimits(
            daily_remaining=remaining["daily_remaining"],
            monthly_remaining=remaining["monthly_remaining"],
            daily_used=remaining["daily_used"],
            monthly_used=remaining["monthly_used"],
        )

        return AggregatedWeather(
            timestamp=datetime.now(timezone.utc),
            yandex=yandex_data,
            sun_moon=sun_moon_data,
            daily_forecasts=daily_forecasts,
            geomagnetic=geomagnetic_data,
            air_quality=air_quality_data,
            openmeteo=openmeteo_data,
            api_limits=api_limits,
        )
