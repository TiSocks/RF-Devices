"""Diagnostics support for RF-Devices."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import CONF_BUTTONS, CONF_SENSORS, DOMAIN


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
            "data": dict(entry.data),
            "options": dict(entry.options),
        },
        "summary": {
            "loaded": bool(runtime_entry),
            "button_count": len(buttons),
            "sensor_count": len(sensors),
        },
    }
