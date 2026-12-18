"""Tests for RF-Devices config entry diagnostics."""

from __future__ import annotations

from collections.abc import Callable
from unittest.mock import MagicMock

from homeassistant.components.diagnostics import REDACTED
from homeassistant.config_entries import ConfigEntry

from custom_components.rf_bridge_devices import async_setup_entry, async_unload_entry
from custom_components.rf_bridge_devices.const import CONF_BUTTONS, CONF_SENSORS
from custom_components.rf_bridge_devices.diagnostics import async_get_config_entry_diagnostics


async def test_config_entry_diagnostics_loaded_and_unloaded(
    hass: MagicMock,
    config_entry_factory: Callable[..., ConfigEntry],
) -> None:
    """Verify diagnostics redacts RF codes while keeping metadata and counts intact."""
    entry = config_entry_factory(
        entry_id="entry_diag",
        title="Patio Blinds",
        options={
            CONF_BUTTONS: {
                "up": {"name": "Up", "code": "111"},
                "down": {"name": "Down", "code": "222"},
                "blank": {"name": "Blank", "code": ""},
            },
            CONF_SENSORS: {
                "wind": {
                    "name": "Wind Alert",
                    "type": "binary",
                    "state_on_code": "999",
                    "state_off_code": "000",
                }
            },
        },
    )

    diag_unloaded = await async_get_config_entry_diagnostics(hass, entry)
    assert diag_unloaded["summary"] == {
        "loaded": False,
        "button_count": 3,
        "sensor_count": 1,
    }

    await async_setup_entry(hass, entry)
    diag_loaded = await async_get_config_entry_diagnostics(hass, entry)
    assert diag_loaded["entry"]["entry_id"] == "entry_diag"
    assert diag_loaded["entry"]["title"] == "Patio Blinds"
    assert diag_loaded["entry"]["data"]["device_name"] == "Patio Blinds"
    buttons = diag_loaded["entry"]["options"][CONF_BUTTONS]
    assert set(buttons) == {"up", "down", "blank"}
    assert buttons["up"]["name"] == "Up"
    assert buttons["up"]["code"] == REDACTED
    assert buttons["down"]["code"] == REDACTED
    assert buttons["blank"]["code"] == ""
    wind = diag_loaded["entry"]["options"][CONF_SENSORS]["wind"]
    assert wind["name"] == "Wind Alert"
    assert wind["state_on_code"] == REDACTED
    assert wind["state_off_code"] == REDACTED
    assert diag_loaded["summary"] == {
        "loaded": True,
        "button_count": 3,
        "sensor_count": 1,
    }

    await async_unload_entry(hass, entry)
