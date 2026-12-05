"""Shared base entity for Yandex Weather Pro."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import UnifiedWeatherCoordinator


class UnifiedWeatherBaseEntity(CoordinatorEntity[UnifiedWeatherCoordinator]):
    """Base entity: общее устройство и привязка к координатору."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: UnifiedWeatherCoordinator, entry_id: str) -> None:
        super().__init__(coordinator)
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry_id)},
            name="Yandex Weather Pro Station",
            manufacturer="Aggregated (Yandex, NOAA, WAQI, Open-Meteo)",
            model="Custom Integration",
            configuration_url="https://yandex.ru/pogoda",
        )
