"""Sensor platform for RF-Devices."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import (
    CONF_DEVICE_NAME,
    CONF_RX_EVENT,
    CONF_SENSOR_NAME,
    CONF_SENSOR_STATE_OFF_CODE,
    CONF_SENSOR_STATE_ON_CODE,
    CONF_SENSOR_TYPE,
    CONF_SENSORS,
    DEFAULT_DEVICE_NAME,
    DEFAULT_RX_EVENT,
    DOMAIN,
    MANUFACTURER,
    MODEL,
    SENSOR_TYPE_SENSOR,
)


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up RF Sensor entities from a config entry."""
    entry_id = config_entry.entry_id
    config: dict[str, Any] = hass.data[DOMAIN][entry_id]["config"]
    sensors_config: dict[str, dict[str, Any]] = config.get(CONF_SENSORS, {})

    entities = [
        RFSensorEntity(
            hass=hass,
            entry_id=entry_id,
            device_name=config.get(CONF_DEVICE_NAME, DEFAULT_DEVICE_NAME),
            slug=slug,
            name=sens_config[CONF_SENSOR_NAME],
            state_on_code=sens_config.get(CONF_SENSOR_STATE_ON_CODE, "") or "",
            state_off_code=sens_config.get(CONF_SENSOR_STATE_OFF_CODE, "") or "",
            rx_event=config.get(CONF_RX_EVENT) or DEFAULT_RX_EVENT,
        )
        for slug, sens_config in sensors_config.items()
        if sens_config.get(CONF_SENSOR_TYPE) == SENSOR_TYPE_SENSOR
    ]

    async_add_entities(entities)


class RFSensorEntity(SensorEntity):
    """Representation of an RF state sensor."""

    _attr_has_entity_name = True
    _attr_translation_key = "rf_sensor"

    def __init__(
        self,
        hass: HomeAssistant,
        entry_id: str,
        device_name: str,
        slug: str,
        name: str,
        state_on_code: str,
        state_off_code: str,
        rx_event: str,
    ) -> None:
        """Initialize the RF Sensor."""
        self.hass = hass
        self._entry_id = entry_id
        self._device_name = device_name
        self._slug = slug
        self._attr_name = name
        self._attr_unique_id = f"{entry_id}_sensor_{slug}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry_id)},
            name=device_name,
            manufacturer=MANUFACTURER,
            model=MODEL,
        )
        self._state_on_code = state_on_code
        self._state_off_code = state_off_code
        self._rx_event = rx_event
        self._attr_native_value: str | None = None
        self._attr_extra_state_attributes: dict[str, Any] = {}

    async def async_added_to_hass(self) -> None:
        """Register event listener for incoming RF signals."""
        await super().async_added_to_hass()
        self.async_on_remove(
            self.hass.bus.async_listen(self._rx_event, self._handle_rf_event)
        )

    @callback
    def _handle_rf_event(self, event: Event[dict[str, Any]]) -> None:
        """Handle incoming transceiver RF event."""
        data = event.data

        code: str | None = None
        for key in ("code", "value", "raw", "data", "key"):
            if key in data and data[key] is not None:
                code = str(data[key])
                break

        if not code:
            return

        if self._state_on_code and code == self._state_on_code:
            self._attr_native_value = "on"
        elif self._state_off_code and code == self._state_off_code:
            self._attr_native_value = "off"
        else:
            self._attr_native_value = code

        self._attr_extra_state_attributes = {
            "last_code": code,
            "last_protocol": data.get("protocol") or data.get("proto"),
            "last_pulse_length": data.get("pulse_length") or data.get("pulse"),
        }

        self.async_write_ha_state()
