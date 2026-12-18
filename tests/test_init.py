"""Tests for RF-Devices integration setup, unload, and metadata files."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from unittest.mock import MagicMock

from homeassistant.config_entries import ConfigEntry

from custom_components.rf_bridge_devices import (
    PLATFORMS,
    async_setup_entry,
    async_unload_entry,
    async_update_listener,
)
from custom_components.rf_bridge_devices.const import CONF_BUTTONS, DOMAIN

REPO_ROOT = Path(__file__).resolve().parents[1]
INTEGRATION_DIR = REPO_ROOT / "custom_components" / "rf_bridge_devices"


async def test_setup_and_unload_last_entry_cleans_domain_data(
    hass: MagicMock,
    config_entry_factory: Callable[..., ConfigEntry],
) -> None:
    """Verify setup populates hass.data and unloading the last entry pops DOMAIN."""
    entry = config_entry_factory(
        entry_id="entry_1",
        options={CONF_BUTTONS: {"power": {"name": "Power", "code": "12345"}}},
    )

    assert await async_setup_entry(hass, entry) is True
    assert DOMAIN in hass.data
    assert hass.data[DOMAIN]["entry_1"]["config"][CONF_BUTTONS]["power"]["code"] == "12345"
    hass.config_entries.async_forward_entry_setups.assert_awaited_once_with(
        entry, PLATFORMS
    )

    assert await async_unload_entry(hass, entry) is True
    hass.config_entries.async_unload_platforms.assert_awaited_once_with(
        entry, PLATFORMS
    )
    assert DOMAIN not in hass.data


async def test_unload_keeps_domain_data_when_other_entries_remain(
    hass: MagicMock,
    config_entry_factory: Callable[..., ConfigEntry],
) -> None:
    """Verify unloading one entry leaves remaining entries intact."""
    entry_a = config_entry_factory(entry_id="entry_a", title="Fan A")
    entry_b = config_entry_factory(entry_id="entry_b", title="Fan B")

    await async_setup_entry(hass, entry_a)
    await async_setup_entry(hass, entry_b)
    assert set(hass.data[DOMAIN]) == {"entry_a", "entry_b"}

    assert await async_unload_entry(hass, entry_a) is True
    assert list(hass.data[DOMAIN]) == ["entry_b"]

    assert await async_unload_entry(hass, entry_b) is True
    assert DOMAIN not in hass.data


async def test_update_listener_triggers_entry_reload(
    hass: MagicMock,
    config_entry_factory: Callable[..., ConfigEntry],
) -> None:
    """Verify options update listener reloads the config entry."""
    entry = config_entry_factory(entry_id="entry_reload")
    await async_update_listener(hass, entry)
    hass.config_entries.async_reload.assert_awaited_once_with("entry_reload")


def test_manifest_hassfest_key_order_and_strings_parity() -> None:
    """Verify manifest.json key order, hacs.json, icons.json, and translation parity."""
    manifest = json.loads((INTEGRATION_DIR / "manifest.json").read_text(encoding="utf-8"))
    keys = list(manifest.keys())
    assert keys[:2] == ["domain", "name"]
    assert keys[2:] == sorted(keys[2:])
    assert DOMAIN == "rf_bridge_devices"
    assert manifest["domain"] == DOMAIN
    assert manifest["name"] == "RF-Devices"
    for brand_asset in (
        "icon.png",
        "icon@2x.png",
        "dark_icon.png",
        "dark_icon@2x.png",
        "logo.png",
        "logo@2x.png",
        "dark_logo.png",
        "dark_logo@2x.png",
    ):
        assert (INTEGRATION_DIR / "brand" / brand_asset).is_file()
    version = manifest["version"]
    assert f"## [{version}]" in (REPO_ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert f'version = "{version}"' in (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")

    hacs_cfg = json.loads((REPO_ROOT / "hacs.json").read_text(encoding="utf-8"))
    assert hacs_cfg == {
        "name": "RF-Devices",
        "homeassistant": "2024.8.0",
        "render_readme": True,
    }

    strings = json.loads((INTEGRATION_DIR / "strings.json").read_text(encoding="utf-8"))
    en_translations = json.loads(
        (INTEGRATION_DIR / "translations" / "en.json").read_text(encoding="utf-8")
    )
    assert strings == en_translations
    assert "missing_transceiver" in strings["config"]["error"]
    assert "missing_transceiver" in strings["options"]["error"]
    assert "no_entities_to_delete" in strings["options"]["error"]
    assert "listening_for_rf" in strings["options"]["progress"]
    assert set(strings["exceptions"]) == {
        "no_code_configured",
        "invalid_tx_service",
        "missing_transceiver_entity",
        "send_failed",
    }

    icons = json.loads((INTEGRATION_DIR / "icons.json").read_text(encoding="utf-8"))
    assert set(icons["entity"]) == {"binary_sensor", "button", "sensor"}
