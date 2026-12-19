"""Core setup for the RF-Devices integration."""

from __future__ import annotations

from typing import Any, Final

from homeassistant.config_entries import SOURCE_INTEGRATION_DISCOVERY, ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import discovery_flow
from homeassistant.helpers.typing import ConfigType

from .const import DOMAIN
from .migration import async_adopt_legacy_registries, get_legacy_entries

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

PLATFORMS: Final[list[Platform]] = [
    Platform.BUTTON,
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
]


def _async_trigger_legacy_discovery(hass: HomeAssistant) -> None:
    """Create a discovery flow when unmigrated legacy RF entries exist."""
    if get_legacy_entries(hass):
        discovery_flow.async_create_flow(
            hass,
            DOMAIN,
            context={"source": SOURCE_INTEGRATION_DISCOVERY},
            data={},
        )


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Set up the RF-Devices integration."""
    _async_trigger_legacy_discovery(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up RF-Devices from a config entry."""
    await async_adopt_legacy_registries(hass, entry)
    _async_trigger_legacy_discovery(hass)

    hass.data.setdefault(DOMAIN, {})

    config: dict[str, Any] = {**entry.data, **entry.options}
    hass.data[DOMAIN][entry.entry_id] = {
        "config": config,
    }

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(async_update_listener))

    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        domain_data: dict[str, Any] = hass.data.get(DOMAIN, {})
        domain_data.pop(entry.entry_id, None)
        if not domain_data:
            hass.data.pop(DOMAIN, None)

    return unload_ok


async def async_update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload the config entry when options are updated."""
    await hass.config_entries.async_reload(entry.entry_id)
