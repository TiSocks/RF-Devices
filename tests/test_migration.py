"""Tests for in-place legacy rf_entities / rf_devices -> rf_bridge_devices migration."""

from __future__ import annotations

from collections.abc import Callable
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock, patch

from homeassistant.config_entries import (
    SOURCE_IGNORE,
    SOURCE_IMPORT,
    SOURCE_INTEGRATION_DISCOVERY,
    ConfigEntry,
    ConfigEntryState,
)
from homeassistant.const import Platform
from homeassistant.data_entry_flow import FlowResultType

from custom_components.rf_bridge_devices import async_setup, async_setup_entry
from custom_components.rf_bridge_devices.config_flow import RFDevicesConfigFlow
from custom_components.rf_bridge_devices.const import (
    CONF_BUTTONS,
    CONF_DEVICE_NAME,
    CONF_MIGRATED_FROM_ENTRY_ID,
    CONF_RX_EVENT,
    CONF_SENSORS,
    CONF_TRANSCEIVER_ENTITY,
    CONF_TX_DELAY_MS,
    CONF_TX_RETRIES,
    CONF_TX_SERVICE,
    DEFAULT_RX_EVENT,
    DEFAULT_TX_DELAY_MS,
    DEFAULT_TX_RETRIES,
    DOMAIN,
    MANUFACTURER,
    MIGRATE_ACTION_ALL,
    MIGRATE_ACTION_CREATE_NEW,
)
from custom_components.rf_bridge_devices.migration import (
    async_adopt_legacy_registries,
    build_migrated_entry_payload,
    get_legacy_entries,
)

from .conftest import FakeDeviceRegistry, FakeEntityRegistry


async def test_multi_device_migration_preserves_entities_devices_and_cleans_legacy_entries(
    hass: MagicMock,
    config_entry_factory: Callable[..., ConfigEntry],
    entity_registry: FakeEntityRegistry,
    device_registry: FakeDeviceRegistry,
) -> None:
    """Verify one-click migration of both rf_entities (v1.x) and rf_devices (v2.0.x)."""
    # Legacy v1.0 entry: buttons stored in data, missing retries/delay/transceiver_entity, still LOADED
    legacy_v1 = config_entry_factory(
        entry_id="legacy_v1_id",
        domain="rf_entities",
        title="Lounge Fan",
        data={
            CONF_DEVICE_NAME: "Lounge Fan",
            CONF_TX_SERVICE: "esphome.rfbridge433_send_raw_rf",
            CONF_RX_EVENT: DEFAULT_RX_EVENT,
            CONF_BUTTONS: {"light": {"name": "Light", "code": "[350, -700]"}},
        },
        options={},
        state=ConfigEntryState.LOADED,
    )
    # Legacy v2.0.2 entry: NOT_LOADED (old folder already removed by HACS)
    legacy_v2 = config_entry_factory(
        entry_id="legacy_v2_id",
        domain="rf_devices",
        title="Garage Gate",
        data={
            CONF_DEVICE_NAME: "Garage Gate",
            CONF_TX_SERVICE: "remote.send_command",
            CONF_TRANSCEIVER_ENTITY: "remote.broadlink",
            CONF_RX_EVENT: "custom.rf",
            CONF_TX_RETRIES: 5,
            CONF_TX_DELAY_MS: 25,
        },
        options={
            CONF_BUTTONS: {"open": {"name": "Open", "code": "123456"}},
            CONF_SENSORS: {
                "reed": {
                    "name": "Reed",
                    "type": "binary",
                    "state_on_code": "AA11",
                    "state_off_code": "AA00",
                    "auto_off_sec": 0,
                }
            },
        },
        state=ConfigEntryState.NOT_LOADED,
    )
    # Ignored legacy entry should be skipped
    config_entry_factory(
        entry_id="ignored_id",
        domain="rf_entities",
        title="Ignored",
        source=SOURCE_IGNORE,
    )

    # Seed legacy DeviceRegistry & EntityRegistry records with user customisations
    dev_v1 = device_registry.register(
        "dev_v1",
        config_entry_id="legacy_v1_id",
        identifiers={("rf_entities", "legacy_v1_id")},
        name="Lounge Fan",
        name_by_user="Living Room Fan",
        area_id="lounge",
        labels={"rf", "climate"},
        manufacturer="Universal RF Entities",
    )
    ent_v1 = entity_registry.register(
        Platform.BUTTON,
        "rf_entities",
        "legacy_v1_id_button_light",
        "button.lounge_fan_light",
        config_entry_id="legacy_v1_id",
        device_id=dev_v1.id,
        area_id="lounge",
        icon="mdi:ceiling-fan-light",
        name="Fan Light",
        labels={"lighting"},
    )

    dev_v2 = device_registry.register(
        "dev_v2",
        config_entry_id="legacy_v2_id",
        identifiers={("rf_devices", "legacy_v2_id")},
        name="Garage Gate",
        area_id="garage",
        manufacturer="RF-Devices",
    )
    ent_v2_btn = entity_registry.register(
        Platform.BUTTON,
        "rf_devices",
        "legacy_v2_id_button_open",
        "button.garage_gate_open",
        config_entry_id="legacy_v2_id",
        device_id=dev_v2.id,
    )
    ent_v2_bin = entity_registry.register(
        Platform.BINARY_SENSOR,
        "rf_devices",
        "legacy_v2_id_binary_reed",
        "binary_sensor.garage_gate_reed",
        config_entry_id="legacy_v2_id",
        device_id=dev_v2.id,
    )

    assert [e.entry_id for e in get_legacy_entries(hass)] == [
        "legacy_v1_id",
        "legacy_v2_id",
    ]

    # Opening Add Integration -> RF-Devices presents the migrate step automatically
    flow = RFDevicesConfigFlow()
    flow.hass = hass
    migrate_form = await flow.async_step_user()
    assert migrate_form["type"] is FlowResultType.FORM
    assert migrate_form["step_id"] == "migrate"
    assert migrate_form["description_placeholders"] == {
        "count": "2",
        "devices": "Lounge Fan (rf_entities), Garage Gate (rf_devices)",
    }

    # Submitting migrate_all imports legacy_v1 via SOURCE_IMPORT and returns CREATE_ENTRY for legacy_v2
    result = await flow.async_step_migrate({"migrate_action": MIGRATE_ACTION_ALL})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Garage Gate"
    assert result["data"][CONF_MIGRATED_FROM_ENTRY_ID] == legacy_v2.entry_id

    hass.config_entries.flow.async_init.assert_awaited_once_with(
        DOMAIN,
        context={"source": SOURCE_IMPORT},
        data={CONF_MIGRATED_FROM_ENTRY_ID: legacy_v1.entry_id},
    )

    # Simulate Home Assistant running async_step_import + async_setup_entry for legacy_v1
    import_flow = RFDevicesConfigFlow()
    import_flow.hass = hass
    import_res = await import_flow.async_step_import(
        {CONF_MIGRATED_FROM_ENTRY_ID: legacy_v1.entry_id}
    )
    assert import_res["type"] is FlowResultType.CREATE_ENTRY
    assert import_res["title"] == "Lounge Fan"
    assert import_res["data"][CONF_TX_RETRIES] == DEFAULT_TX_RETRIES
    assert import_res["data"][CONF_TX_DELAY_MS] == DEFAULT_TX_DELAY_MS
    assert import_res["data"][CONF_TRANSCEIVER_ENTITY] == ""
    assert import_res["options"][CONF_BUTTONS] == {
        "light": {"name": "Light", "code": "[350, -700]"}
    }

    new_v1 = config_entry_factory(
        entry_id="new_v1_id",
        domain=DOMAIN,
        title=import_res["title"],
        data=dict(import_res["data"]),
        options=dict(import_res["options"]),
    )
    new_v2 = config_entry_factory(
        entry_id="new_v2_id",
        domain=DOMAIN,
        title=result["title"],
        data=dict(result["data"]),
        options=dict(result["options"]),
    )

    assert await async_setup_entry(hass, new_v1) is True
    assert await async_setup_entry(hass, new_v2) is True

    # Loaded legacy_v1 was unloaded before migration; NOT_LOADED legacy_v2 was not
    hass.config_entries.async_unload.assert_awaited_once_with("legacy_v1_id")

    # Old legacy entries were removed, while migrated devices and entities survived intact
    assert hass.config_entries.async_get_entry("legacy_v1_id") is None
    assert hass.config_entries.async_get_entry("legacy_v2_id") is None
    assert entity_registry.removed_entity_ids == []
    assert device_registry.removed_device_ids == []

    # Transient migration pointer was stripped from new entry data
    assert CONF_MIGRATED_FROM_ENTRY_ID not in new_v1.data
    assert CONF_MIGRATED_FROM_ENTRY_ID not in new_v2.data

    # Entity IDs, user customisations, device links, and rewritten unique_ids are preserved
    assert ent_v1.entity_id == "button.lounge_fan_light"
    assert ent_v1.platform == DOMAIN
    assert ent_v1.config_entry_id == "new_v1_id"
    assert ent_v1.unique_id == "new_v1_id_button_light"
    assert ent_v1.area_id == "lounge"
    assert ent_v1.icon == "mdi:ceiling-fan-light"
    assert ent_v1.name == "Fan Light"
    assert ent_v1.labels == {"lighting"}

    assert ent_v2_btn.platform == DOMAIN
    assert ent_v2_btn.config_entry_id == "new_v2_id"
    assert ent_v2_btn.unique_id == "new_v2_id_button_open"
    assert ent_v2_bin.platform == DOMAIN
    assert ent_v2_bin.config_entry_id == "new_v2_id"
    assert ent_v2_bin.unique_id == "new_v2_id_binary_reed"

    # Device IDs, identifiers, user names, areas, labels, and manufacturer are preserved
    assert dev_v1.id == "dev_v1"
    assert dev_v1.config_entry_id == "new_v1_id"
    assert dev_v1.identifiers == {(DOMAIN, "new_v1_id")}
    assert dev_v1.name_by_user == "Living Room Fan"
    assert dev_v1.area_id == "lounge"
    assert dev_v1.labels == {"rf", "climate"}
    assert dev_v1.manufacturer == MANUFACTURER

    assert dev_v2.id == "dev_v2"
    assert dev_v2.config_entry_id == "new_v2_id"
    assert dev_v2.identifiers == {(DOMAIN, "new_v2_id")}


async def test_adopt_legacy_registries_supports_pre_2026_8_device_registry_signature(
    hass: MagicMock,
    config_entry_factory: Callable[..., ConfigEntry],
    entity_registry: FakeEntityRegistry,
) -> None:
    """Verify fallback to add_config_entry_id/remove_config_entry_id on HA 2024.8-2026.7."""
    legacy_entry = config_entry_factory(
        entry_id="old_id",
        domain="rf_devices",
        title="Patio Blind",
        state=ConfigEntryState.NOT_LOADED,
    )
    title, data, options = build_migrated_entry_payload(legacy_entry)
    new_entry = config_entry_factory(
        entry_id="new_id",
        domain=DOMAIN,
        title=title,
        data=data,
        options=options,
    )

    update_calls: list[dict[str, Any]] = []

    class _LegacyDeviceItems(dict[str, SimpleNamespace]):
        def get_devices_for_config_entry_id(
            self, config_entry_id: str
        ) -> list[SimpleNamespace]:
            return [d for d in self.values() if config_entry_id in d.config_entries]

    class _Pre2026DeviceRegistry:
        def __init__(self) -> None:
            dev = SimpleNamespace(
                id="dev_legacy",
                config_entries={"old_id"},
                identifiers={("rf_devices", "old_id")},
            )
            self._devices = _LegacyDeviceItems({"dev_legacy": dev})
            self.devices = self._devices

        def async_update_device(
            self,
            device_id: str,
            *,
            add_config_entry_id: str | None = None,
            remove_config_entry_id: str | None = None,
            new_identifiers: set[tuple[str, str]] | None = None,
            manufacturer: str | None = None,
        ) -> None:
            update_calls.append(
                {
                    "device_id": device_id,
                    "add_config_entry_id": add_config_entry_id,
                    "remove_config_entry_id": remove_config_entry_id,
                    "new_identifiers": new_identifiers,
                    "manufacturer": manufacturer,
                }
            )

    from homeassistant.helpers import device_registry as dr

    hass.data[dr.DATA_REGISTRY] = _Pre2026DeviceRegistry()

    assert await async_adopt_legacy_registries(hass, new_entry) is True
    assert update_calls == [
        {
            "device_id": "dev_legacy",
            "add_config_entry_id": "new_id",
            "remove_config_entry_id": "old_id",
            "new_identifiers": {(DOMAIN, "new_id")},
            "manufacturer": MANUFACTURER,
        }
    ]
    assert CONF_MIGRATED_FROM_ENTRY_ID not in new_entry.data


async def test_migrate_skip_falls_through_to_create_new_device(
    hass: MagicMock,
    config_entry_factory: Callable[..., ConfigEntry],
) -> None:
    """Verify choosing 'Skip and create a new RF device' opens the normal user form."""
    config_entry_factory(entry_id="legacy_1", domain="rf_entities", title="Old Fan")

    flow = RFDevicesConfigFlow()
    flow.hass = hass

    first = await flow.async_step_user()
    assert first["step_id"] == "migrate"

    skipped = await flow.async_step_migrate(
        {"migrate_action": MIGRATE_ACTION_CREATE_NEW}
    )
    assert skipped["type"] is FlowResultType.FORM
    assert skipped["step_id"] == "user"


async def test_async_setup_triggers_discovery_and_discovery_step_deduplicates(
    hass: MagicMock,
    config_entry_factory: Callable[..., ConfigEntry],
) -> None:
    """Verify async_setup creates a discovery flow for legacy entries and deduplicates."""
    with patch(
        "custom_components.rf_bridge_devices.discovery_flow.async_create_flow"
    ) as mock_create_flow:
        assert await async_setup(hass, {}) is True
        mock_create_flow.assert_not_called()

        config_entry_factory(
            entry_id="legacy_disc",
            domain="rf_devices",
            title="Study Fan",
        )
        assert await async_setup(hass, {}) is True
        mock_create_flow.assert_called_once_with(
            hass,
            DOMAIN,
            context={"source": SOURCE_INTEGRATION_DISCOVERY},
            data={},
        )

    flow = RFDevicesConfigFlow()
    flow.hass = hass
    flow.handler = DOMAIN
    flow.flow_id = "flow_1"

    # When another flow is already in progress, discovery aborts cleanly
    hass.config_entries.flow.async_progress_by_handler.return_value = [
        {"flow_id": "other_flow", "context": {"source": "user"}}
    ]
    aborted = await flow.async_step_integration_discovery({})
    assert aborted["type"] is FlowResultType.ABORT
    assert aborted["reason"] == "already_in_progress"

    # When no other flow is in progress, discovery opens the migrate form
    hass.config_entries.flow.async_progress_by_handler.return_value = []
    discovered = await flow.async_step_integration_discovery({})
    assert discovered["type"] is FlowResultType.FORM
    assert discovered["step_id"] == "migrate"
