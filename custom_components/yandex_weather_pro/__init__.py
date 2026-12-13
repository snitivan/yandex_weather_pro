"""Init for Yandex Weather Pro integration."""

from __future__ import annotations

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .const import (
    CONF_LATITUDE, CONF_LONGITUDE, CONF_YANDEX_API_KEY,
    CONF_TIMEZONE_OFFSET, CONF_WAQI_TOKEN, DEFAULT_TIMEZONE_OFFSET,
    CONF_ENABLE_NOAA, CONF_ENABLE_WAQI, CONF_ENABLE_OPEN_METEO,
)
from .coordinator import UnifiedWeatherCoordinator

_LOGGER = logging.getLogger(__name__)

PLATFORMS = [Platform.SENSOR, Platform.WEATHER]

type UnifiedWeatherConfigEntry = ConfigEntry[UnifiedWeatherCoordinator]


def _merged_config(entry: UnifiedWeatherConfigEntry) -> dict:
    """Опции имеют приоритет над исходными данными записи."""
    return {**entry.data, **entry.options}


async def async_setup_entry(hass: HomeAssistant, entry: UnifiedWeatherConfigEntry) -> bool:
    """Set up integration from config entry."""
    config = _merged_config(entry)

    coordinator = UnifiedWeatherCoordinator(
        hass,
        lat=config[CONF_LATITUDE],
        lon=config[CONF_LONGITUDE],
        yandex_api_key=config.get(CONF_YANDEX_API_KEY) or None,
        tz_offset=config.get(CONF_TIMEZONE_OFFSET, DEFAULT_TIMEZONE_OFFSET),
        waqi_token=config.get(CONF_WAQI_TOKEN) or None,
        enable_noaa=config.get(CONF_ENABLE_NOAA, True),
        enable_waqi=config.get(CONF_ENABLE_WAQI, True),
        enable_open_meteo=config.get(CONF_ENABLE_OPEN_METEO, True),
    )
    await coordinator.async_setup()
    await coordinator.async_config_entry_first_refresh()

    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    entry.async_on_unload(entry.add_update_listener(_async_update_listener))

    return True


async def _async_update_listener(hass: HomeAssistant, entry: UnifiedWeatherConfigEntry) -> None:
    """Handle options update."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: UnifiedWeatherConfigEntry) -> bool:
    """Unload integration."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
