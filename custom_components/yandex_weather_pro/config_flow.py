"""Config flow for Yandex Weather Pro."""

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback

from .const import (
    DOMAIN, CONF_LATITUDE, CONF_LONGITUDE,
    CONF_YANDEX_API_KEY, CONF_TIMEZONE_OFFSET, CONF_WAQI_TOKEN,
    CONF_ENABLE_NOAA, CONF_ENABLE_WAQI, CONF_ENABLE_OPEN_METEO,
    DEFAULT_TIMEZONE_OFFSET,
)

TZ_OFFSET_SCHEMA = vol.All(vol.Coerce(int), vol.Range(min=-12, max=14))


class UnifiedWeatherConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Config flow for Yandex Weather Pro."""

    VERSION = 1

    async def async_step_user(self, user_input=None):
        """Handle user step."""
        if user_input is not None:
            await self.async_set_unique_id(
                f"{user_input[CONF_LATITUDE]}_{user_input[CONF_LONGITUDE]}"
            )
            self._abort_if_unique_id_configured()

            return self.async_create_entry(
                title=f"Yandex Weather Pro ({user_input[CONF_LATITUDE]}, {user_input[CONF_LONGITUDE]})",
                data=user_input,
            )

        data_schema = vol.Schema({
            vol.Required(CONF_LATITUDE, default=self.hass.config.latitude): vol.Coerce(float),
            vol.Required(CONF_LONGITUDE, default=self.hass.config.longitude): vol.Coerce(float),
            vol.Optional(CONF_YANDEX_API_KEY, default=""): str,
            vol.Optional(CONF_WAQI_TOKEN, default=""): str,
            vol.Required(CONF_TIMEZONE_OFFSET, default=DEFAULT_TIMEZONE_OFFSET): TZ_OFFSET_SCHEMA,
            vol.Required(CONF_ENABLE_NOAA, default=True): bool,
            vol.Required(CONF_ENABLE_WAQI, default=True): bool,
            vol.Required(CONF_ENABLE_OPEN_METEO, default=True): bool,
        })

        return self.async_show_form(step_id="user", data_schema=data_schema)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        """Get options flow."""
        return UnifiedWeatherOptionsFlow()


class UnifiedWeatherOptionsFlow(config_entries.OptionsFlow):
    """Options flow for Yandex Weather Pro."""

    async def async_step_init(self, user_input=None):
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)

        config = {**self.config_entry.data, **self.config_entry.options}

        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema({
                vol.Required(
                    CONF_TIMEZONE_OFFSET,
                    default=config.get(CONF_TIMEZONE_OFFSET, DEFAULT_TIMEZONE_OFFSET),
                ): TZ_OFFSET_SCHEMA,
                vol.Optional(
                    CONF_WAQI_TOKEN,
                    default=config.get(CONF_WAQI_TOKEN, ""),
                ): str,
                vol.Required(
                    CONF_ENABLE_NOAA,
                    default=config.get(CONF_ENABLE_NOAA, True),
                ): bool,
                vol.Required(
                    CONF_ENABLE_WAQI,
                    default=config.get(CONF_ENABLE_WAQI, True),
                ): bool,
                vol.Required(
                    CONF_ENABLE_OPEN_METEO,
                    default=config.get(CONF_ENABLE_OPEN_METEO, True),
                ): bool,
            }),
        )
