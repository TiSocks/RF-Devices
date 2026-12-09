"""Diagnostics support for RF-Devices."""

from __future__ import annotations

from typing import Any, Final

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import (
    CONF_BUTTON_CODE,
    CONF_BUTTONS,
    CONF_SENSOR_STATE_OFF_CODE,
    CONF_SENSOR_STATE_ON_CODE,
    CONF_SENSORS,
    DOMAIN,
)

TO_REDACT: Final = {
    CONF_BUTTON_CODE,
    CONF_SENSOR_STATE_ON_CODE,
    CONF_SENSOR_STATE_OFF_CODE,
}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for an RF-Devices config entry."""
    runtime_entry = hass.data.get(DOMAIN, {}).get(entry.entry_id, {})
    buttons: dict[str, Any] = entry.options.get(CONF_BUTTONS, {})
    sensors: dict[str, Any] = entry.options.get(CONF_SENSORS, {})

    return {
        "entry": {
            "entry_id": entry.entry_id,
            "title": entry.title,
            "version": entry.version,
            "data": async_redact_data(entry.data, TO_REDACT),
            "options": async_redact_data(entry.options, TO_REDACT),
        },
        "summary": {
            "loaded": bool(runtime_entry),
            "button_count": len(buttons),
            "sensor_count": len(sensors),
        },
    }
