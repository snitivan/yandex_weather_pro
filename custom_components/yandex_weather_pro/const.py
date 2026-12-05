"""Constants for Yandex Weather Pro integration."""

DOMAIN = "yandex_weather_pro"
DEFAULT_NAME = "Yandex Weather Pro"

# Интервалы обновления (минуты)
YANDEX_UPDATE_INTERVAL_MINUTES = 60
NOAA_UPDATE_INTERVAL_MINUTES = 180
WAQI_UPDATE_INTERVAL_MINUTES = 60
OPEN_METEO_UPDATE_INTERVAL_MINUTES = 60

# Основной интервал координатора
MAIN_UPDATE_INTERVAL_MINUTES = 60

# Кэш
CACHE_DIR_NAME = "yandex_weather_pro_cache"
# Старое имя кэша до переименования домена; мигрируется координатором,
# чтобы сохранить счётчики запросов и время последнего запроса
LEGACY_CACHE_DIR_NAME = "unified_weather_cache"

# Ключи конфигурации
CONF_LATITUDE = "latitude"
CONF_LONGITUDE = "longitude"
CONF_YANDEX_API_KEY = "yandex_api_key"
CONF_TIMEZONE_OFFSET = "timezone_offset"
CONF_WAQI_TOKEN = "waqi_token"
CONF_ENABLE_NOAA = "enable_noaa"
CONF_ENABLE_WAQI = "enable_waqi"
CONF_ENABLE_OPEN_METEO = "enable_open_meteo"

DEFAULT_TIMEZONE_OFFSET = 8
WAQI_DEMO_TOKEN = "demo"