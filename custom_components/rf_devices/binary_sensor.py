"""Binary Sensor platform for RF-Devices."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import CALLBACK_TYPE, Event, HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import async_call_later

from .const import (
    CONF_DEVICE_NAME,
    CONF_RX_EVENT,
    CONF_SENSOR_AUTO_OFF_SEC,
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
    SENSOR_TYPE_BINARY,
)


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up RF Binary Sensor entities from a config entry."""
    entry_id = config_entry.entry_id
    config: dict[str, Any] = hass.data[DOMAIN][entry_id]["config"]
    sensors_config: dict[str, dict[str, Any]] = config.get(CONF_SENSORS, {})

    entities = [
        RFBinarySensorEntity(
            hass=hass,
            entry_id=entry_id,
            device_name=config.get(CONF_DEVICE_NAME, DEFAULT_DEVICE_NAME),
            slug=slug,
            name=sens_config[CONF_SENSOR_NAME],
            state_on_code=sens_config.get(CONF_SENSOR_STATE_ON_CODE, "") or "",
            state_off_code=sens_config.get(CONF_SENSOR_STATE_OFF_CODE, "") or "",
            auto_off_sec=int(sens_config.get(CONF_SENSOR_AUTO_OFF_SEC, 0) or 0),
            rx_event=config.get(CONF_RX_EVENT) or DEFAULT_RX_EVENT,
        )
        for slug, sens_config in sensors_config.items()
        if sens_config.get(CONF_SENSOR_TYPE) == SENSOR_TYPE_BINARY
    ]

    async_add_entities(entities)


class RFBinarySensorEntity(BinarySensorEntity):
    """Representation of an RF binary sensor."""

    _attr_has_entity_name = True
    _attr_translation_key = "rf_binary_sensor"

    def __init__(
        self,
        hass: HomeAssistant,
        entry_id: str,
        device_name: str,
        slug: str,
        name: str,
        state_on_code: str,
        state_off_code: str,
        auto_off_sec: int,
        rx_event: str,
    ) -> None:
        """Initialize the RF Binary Sensor."""
        self.hass = hass
        self._entry_id = entry_id
        self._device_name = device_name
        self._slug = slug
        self._attr_name = name
        self._attr_unique_id = f"{entry_id}_binary_{slug}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry_id)},
            name=device_name,
            manufacturer=MANUFACTURER,
            model=MODEL,
        )
        self._state_on_code = state_on_code
        self._state_off_code = state_off_code
        self._auto_off_sec = auto_off_sec
        self._rx_event = rx_event
        self._attr_is_on = False
        self._cancel_auto_off: CALLBACK_TYPE | None = None
        self._attr_extra_state_attributes: dict[str, Any] = {}

    async def async_added_to_hass(self) -> None:
        """Register event listener for incoming RF signals."""
        await super().async_added_to_hass()
        self.async_on_remove(
            self.hass.bus.async_listen(self._rx_event, self._handle_rf_event)
        )

    async def async_will_remove_from_hass(self) -> None:
        """Cancel any pending auto-off timer before removal."""
        if self._cancel_auto_off is not None:
            self._cancel_auto_off()
            self._cancel_auto_off = None
        await super().async_will_remove_from_hass()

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
            self._attr_is_on = True
            self._update_event_attributes(data, code)
            self.async_write_ha_state()

            if self._cancel_auto_off is not None:
                self._cancel_auto_off()
                self._cancel_auto_off = None

            if self._auto_off_sec > 0:

                @callback
                def _handle_auto_off(_now: datetime) -> None:
                    self._attr_is_on = False
                    self._cancel_auto_off = None
                    self.async_write_ha_state()

                self._cancel_auto_off = async_call_later(
                    self.hass, self._auto_off_sec, _handle_auto_off
                )

        elif self._state_off_code and code == self._state_off_code:
            self._attr_is_on = False
            self._update_event_attributes(data, code)
            self.async_write_ha_state()

            if self._cancel_auto_off is not None:
                self._cancel_auto_off()
                self._cancel_auto_off = None

    def _update_event_attributes(self, data: dict[str, Any], code: str) -> None:
        """Update sensor attributes with event metadata."""
        self._attr_extra_state_attributes = {
            "last_code": data.get("code") or data.get("value") or code,
            "last_protocol": data.get("protocol") or data.get("proto"),
            "last_pulse_length": data.get("pulse_length") or data.get("pulse"),
        }
