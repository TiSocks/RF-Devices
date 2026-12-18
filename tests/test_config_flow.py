"""Tests for RF-Devices ConfigFlow and OptionsFlow (including FlowManager progress_task)."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from typing import Any
from unittest.mock import MagicMock, patch

from homeassistant import data_entry_flow
from homeassistant.config_entries import ConfigEntry, ConfigFlowResult
from homeassistant.const import Platform
from homeassistant.core import Event, callback
from homeassistant.data_entry_flow import FlowResultType

from custom_components.rf_bridge_devices.config_flow import (
    ACTION_ADD_ANOTHER,
    ACTION_FINISH,
    RFDevicesConfigFlow,
    RFDevicesOptionsFlow,
)
from custom_components.rf_bridge_devices.const import (
    CONF_BRIDGE_SERVICE,
    CONF_BUTTON_CODE,
    CONF_BUTTON_NAME,
    CONF_BUTTONS,
    CONF_DEVICE_NAME,
    CONF_LEARN_CODE_NOW,
    CONF_RX_EVENT,
    CONF_SENSOR_AUTO_OFF_SEC,
    CONF_SENSOR_NAME,
    CONF_SENSOR_STATE_OFF_CODE,
    CONF_SENSOR_STATE_ON_CODE,
    CONF_SENSOR_TYPE,
    CONF_SENSORS,
    CONF_TRANSCEIVER_ENTITY,
    CONF_TX_DELAY_MS,
    CONF_TX_RETRIES,
    CONF_TX_SERVICE,
    CUSTOM_BRIDGE_OPTION,
    DEFAULT_DEVICE_NAME,
    DEFAULT_RX_EVENT,
    DEFAULT_TX_SERVICE,
    DOMAIN,
    EVENT_LEARNED_CODE,
    SENSOR_TYPE_BINARY,
    SENSOR_TYPE_SENSOR,
)

from .conftest import FakeEntityRegistry


class _TestOptionsFlowManager(data_entry_flow.FlowManager):
    """Real Home Assistant FlowManager driving RFDevicesOptionsFlow end-to-end."""

    def __init__(self, hass: MagicMock, entry: ConfigEntry) -> None:
        """Initialize flow manager bound to a ConfigEntry."""
        super().__init__(hass)
        self._entry = entry

    async def async_create_flow(
        self,
        handler_key: Any,
        *,
        context: dict[str, Any] | None = None,
        data: dict[str, Any] | None = None,
    ) -> RFDevicesOptionsFlow:
        """Create an options flow bound to the config entry."""
        flow = RFDevicesOptionsFlow()
        flow.handler = self._entry.entry_id
        return flow

    async def async_finish_flow(
        self,
        flow: data_entry_flow.FlowHandler,
        result: ConfigFlowResult,
    ) -> ConfigFlowResult:
        """Persist options onto ConfigEntry when the options flow finishes."""
        if result["type"] is FlowResultType.CREATE_ENTRY:
            self.hass.config_entries.async_update_entry(
                self._entry, options=result["data"]
            )
        return result


async def test_config_flow_user_auto_detects_esphome_and_defaults_name(
    hass: MagicMock,
) -> None:
    """Verify user step defaults device_name to 'RF Device' and detects *_send_raw_rf."""
    flow = RFDevicesConfigFlow()
    flow.hass = hass

    form_result = await flow.async_step_user()
    assert form_result["type"] is FlowResultType.FORM
    assert form_result["step_id"] == "user"

    # Validate default values in schema
    defaults = form_result["data_schema"]({})
    assert defaults[CONF_DEVICE_NAME] == DEFAULT_DEVICE_NAME == "RF Device"
    assert defaults[CONF_BRIDGE_SERVICE] == "esphome.rfbridge433_send_raw_rf"

    create_result = await flow.async_step_user(
        {
            CONF_DEVICE_NAME: "Bedroom Fan",
            CONF_BRIDGE_SERVICE: "esphome.rfbridge433_send_raw_rf",
            CONF_TX_RETRIES: 5,
            CONF_TX_DELAY_MS: 25,
        }
    )
    assert create_result["type"] is FlowResultType.CREATE_ENTRY
    assert create_result["title"] == "Bedroom Fan"
    assert create_result["data"] == {
        CONF_DEVICE_NAME: "Bedroom Fan",
        CONF_TX_SERVICE: "esphome.rfbridge433_send_raw_rf",
        CONF_RX_EVENT: DEFAULT_RX_EVENT,
        "transceiver_entity": "",
        CONF_TX_RETRIES: 5,
        CONF_TX_DELAY_MS: 25,
    }
    assert create_result["options"] == {CONF_BUTTONS: {}, CONF_SENSORS: {}}


async def test_config_flow_custom_transceiver_and_service_validation(
    hass: MagicMock,
) -> None:
    """Verify custom bridge step validates domain.service and remote entity selection."""
    flow = RFDevicesConfigFlow()
    flow.hass = hass

    step1 = await flow.async_step_user(
        {
            CONF_DEVICE_NAME: "Garage Door",
            CONF_BRIDGE_SERVICE: CUSTOM_BRIDGE_OPTION,
            CONF_TX_RETRIES: 4,
            CONF_TX_DELAY_MS: 10,
        }
    )
    assert step1["type"] is FlowResultType.FORM
    assert step1["step_id"] == "custom"

    invalid = await flow.async_step_custom(
        {CONF_TX_SERVICE: "invalid_service_without_dot", CONF_RX_EVENT: "custom.rf"}
    )
    assert invalid["type"] is FlowResultType.FORM
    assert invalid["errors"] == {CONF_TX_SERVICE: "invalid_service"}

    missing_remote = await flow.async_step_custom(
        {CONF_TX_SERVICE: DEFAULT_TX_SERVICE, CONF_RX_EVENT: "custom.rf"}
    )
    assert missing_remote["type"] is FlowResultType.FORM
    assert missing_remote["errors"] == {CONF_TRANSCEIVER_ENTITY: "missing_transceiver"}

    valid_remote = await flow.async_step_custom(
        {
            CONF_TX_SERVICE: DEFAULT_TX_SERVICE,
            CONF_TRANSCEIVER_ENTITY: "remote.living_room",
            CONF_RX_EVENT: "custom.rf_rx",
        }
    )
    assert valid_remote["type"] is FlowResultType.CREATE_ENTRY
    assert valid_remote["title"] == "Garage Door"
    assert valid_remote["data"][CONF_TX_SERVICE] == DEFAULT_TX_SERVICE
    assert valid_remote["data"][CONF_TRANSCEIVER_ENTITY] == "remote.living_room"
    assert valid_remote["data"][CONF_RX_EVENT] == "custom.rf_rx"
    assert valid_remote["data"][CONF_TX_RETRIES] == 4
    assert valid_remote["data"][CONF_TX_DELAY_MS] == 10

    flow2 = RFDevicesConfigFlow()
    flow2.hass = hass
    await flow2.async_step_user(
        {
            CONF_DEVICE_NAME: "Script Gate",
            CONF_BRIDGE_SERVICE: CUSTOM_BRIDGE_OPTION,
        }
    )
    valid_script = await flow2.async_step_custom(
        {CONF_TX_SERVICE: "script.send_garage_rf", CONF_RX_EVENT: "custom.rf_rx"}
    )
    assert valid_script["type"] is FlowResultType.CREATE_ENTRY
    assert valid_script["data"][CONF_TX_SERVICE] == "script.send_garage_rf"
    assert valid_script["data"][CONF_TRANSCEIVER_ENTITY] == ""


async def test_options_rapid_fire_learn_progress_task_with_real_flow_manager(
    hass: MagicMock,
    config_entry_factory: Callable[..., ConfigEntry],
) -> None:
    """Verify real HA FlowManager advances progress_task cleanly with zero deprecation."""
    entry = config_entry_factory(entry_id="entry_progress")
    manager = _TestOptionsFlowManager(hass, entry)

    progressed_evt = asyncio.Event()
    learned_events: list[dict[str, Any]] = []

    @callback
    def _on_progressed(_event: Event[Any]) -> None:
        progressed_evt.set()

    @callback
    def _on_learned(event: Event[dict[str, Any]]) -> None:
        learned_events.append(event.data)

    hass.bus.async_listen(
        data_entry_flow.EVENT_DATA_ENTRY_FLOW_PROGRESSED, _on_progressed
    )
    hass.bus.async_listen(EVENT_LEARNED_CODE, _on_learned)

    init_res = await manager.async_init(entry.entry_id)
    flow_id = init_res["flow_id"]
    assert init_res["step_id"] == "init"

    add_btn_res = await manager.async_configure(flow_id, {"action": "add_button"})
    assert add_btn_res["step_id"] == "add_button"

    progress_res = await manager.async_configure(
        flow_id,
        {CONF_BUTTON_NAME: "Light Toggle", CONF_LEARN_CODE_NOW: True},
    )
    assert progress_res["type"] is FlowResultType.SHOW_PROGRESS
    assert progress_res["step_id"] == "learn_progress"
    assert progress_res["progress_action"] == "listening_for_rf"

    # Confirm HA 2024.8+ progress_task was registered and deprecated_show_progress is False
    active_flow = manager._progress[flow_id]
    assert active_flow.deprecated_show_progress is False
    assert active_flow.async_get_progress_task() is not None

    # Fire incoming RF signal on the event bus; FlowManager's done_callback advances step
    hass.bus.async_fire(
        DEFAULT_RX_EVENT,
        {"code": "[320, -640, 320]", "protocol": "raw", "pulse_length": "320"},
    )
    await asyncio.wait_for(progressed_evt.wait(), timeout=2.0)

    success_form = await manager.async_configure(flow_id)
    assert success_form["type"] is FlowResultType.FORM
    assert success_form["step_id"] == "learn_success"
    assert success_form["description_placeholders"] == {
        "code": "[320, -640, 320]",
        "protocol": "raw",
    }
    assert learned_events == [
        {
            "code": "[320, -640, 320]",
            "protocol": "raw",
            "pulse_length": "320",
        }
    ]

    add_another_form = await manager.async_configure(flow_id, {})
    assert add_another_form["step_id"] == "add_another"

    # Loop once more without learning to verify slug deduplication ('light_toggle_2')
    second_btn_form = await manager.async_configure(
        flow_id, {"next_action": ACTION_ADD_ANOTHER}
    )
    assert second_btn_form["step_id"] == "add_button"

    after_second = await manager.async_configure(
        flow_id,
        {
            CONF_BUTTON_NAME: "Light Toggle",
            CONF_BUTTON_CODE: "998877",
            CONF_LEARN_CODE_NOW: False,
        },
    )
    assert after_second["step_id"] == "add_another"

    done_res = await manager.async_configure(flow_id, {"next_action": ACTION_FINISH})
    assert done_res["type"] is FlowResultType.CREATE_ENTRY
    assert set(entry.options[CONF_BUTTONS]) == {"light_toggle", "light_toggle_2"}
    assert entry.options[CONF_BUTTONS]["light_toggle"]["code"] == "[320, -640, 320]"
    assert entry.options[CONF_BUTTONS]["light_toggle_2"]["code"] == "998877"


async def test_options_learn_timeout_recovers_to_init(
    hass: MagicMock,
    config_entry_factory: Callable[..., ConfigEntry],
) -> None:
    """Verify RF learning timeout transitions cleanly to learn_timeout and back to init."""
    entry = config_entry_factory(
        entry_id="entry_timeout",
        options={CONF_BUTTONS: {"fan_off": {"name": "Fan Off", "code": ""}}, CONF_SENSORS: {}},
    )
    manager = _TestOptionsFlowManager(hass, entry)

    progressed_evt = asyncio.Event()
    hass.bus.async_listen(
        data_entry_flow.EVENT_DATA_ENTRY_FLOW_PROGRESSED,
        callback(lambda _e: progressed_evt.set()),
    )

    with patch("custom_components.rf_bridge_devices.config_flow.LEARNING_TIMEOUT", 0.02):
        init_res = await manager.async_init(entry.entry_id)
        flow_id = init_res["flow_id"]
        learn_menu = await manager.async_configure(flow_id, {"action": "learn_command"})
        assert learn_menu["step_id"] == "learn_command"

        progress_res = await manager.async_configure(
            flow_id, {"entity_id": "btn_fan_off"}
        )
        assert progress_res["type"] is FlowResultType.SHOW_PROGRESS

        await asyncio.wait_for(progressed_evt.wait(), timeout=2.0)

        timeout_form = await manager.async_configure(flow_id)
        assert timeout_form["type"] is FlowResultType.FORM
        assert timeout_form["step_id"] == "learn_timeout"

        back_to_init = await manager.async_configure(flow_id, {})
        assert back_to_init["step_id"] == "init"


async def test_options_add_sensor_learn_existing_and_delete_cleans_entity_registry(
    hass: MagicMock,
    config_entry_factory: Callable[..., ConfigEntry],
    entity_registry: FakeEntityRegistry,
) -> None:
    """Verify add_sensor, learn_command on sensor, and entity_registry removal on delete."""
    entry = config_entry_factory(entry_id="entry_lifecycle")
    manager = _TestOptionsFlowManager(hass, entry)

    # Empty device returns no_entities_to_delete while keeping init schema usable
    init_res = await manager.async_init(entry.entry_id)
    empty_del = await manager.async_configure(
        init_res["flow_id"], {"action": "delete_entity"}
    )
    assert empty_del["step_id"] == "init"
    assert empty_del["errors"] == {"base": "no_entities_to_delete"}
    # Schema is still valid so user can immediately pick add_sensor!
    add_sens_form = await manager.async_configure(
        init_res["flow_id"], {"action": "add_sensor"}
    )
    assert add_sens_form["step_id"] == "add_sensor"

    created = await manager.async_configure(
        init_res["flow_id"],
        {
            CONF_SENSOR_NAME: "Front Doorbell",
            CONF_SENSOR_TYPE: SENSOR_TYPE_BINARY,
            CONF_SENSOR_STATE_ON_CODE: "111222",
            CONF_SENSOR_STATE_OFF_CODE: "",
            CONF_SENSOR_AUTO_OFF_SEC: 5,
        },
    )
    assert created["type"] is FlowResultType.CREATE_ENTRY
    assert "front_doorbell" in entry.options[CONF_SENSORS]

    # Add a second sensor with the same name to verify slug deduplication ('front_doorbell_2')
    init2 = await manager.async_init(entry.entry_id)
    await manager.async_configure(init2["flow_id"], {"action": "add_sensor"})
    await manager.async_configure(
        init2["flow_id"],
        {
            CONF_SENSOR_NAME: "Front Doorbell",
            CONF_SENSOR_TYPE: SENSOR_TYPE_SENSOR,
        },
    )
    assert set(entry.options[CONF_SENSORS]) == {"front_doorbell", "front_doorbell_2"}

    # Re-learn code onto existing sensor 'front_doorbell_2'
    progressed_evt = asyncio.Event()
    hass.bus.async_listen(
        data_entry_flow.EVENT_DATA_ENTRY_FLOW_PROGRESSED,
        callback(lambda _e: progressed_evt.set()),
    )
    init3 = await manager.async_init(entry.entry_id)
    await manager.async_configure(init3["flow_id"], {"action": "learn_command"})
    await manager.async_configure(
        init3["flow_id"], {"entity_id": "sens_front_doorbell_2"}
    )
    hass.bus.async_fire(DEFAULT_RX_EVENT, {"value": "555666"})
    await asyncio.wait_for(progressed_evt.wait(), timeout=2.0)
    await manager.async_configure(init3["flow_id"])
    await manager.async_configure(init3["flow_id"], {})
    assert (
        entry.options[CONF_SENSORS]["front_doorbell_2"][CONF_SENSOR_STATE_ON_CODE]
        == "555666"
    )

    # Seed entity_registry entries for a button and both sensors, then delete them
    entry.options[CONF_BUTTONS] = {"chime": {"name": "Chime", "code": "777"}}
    entity_registry.register(
        Platform.BUTTON,
        DOMAIN,
        "entry_lifecycle_button_chime",
        "button.lounge_rf_device_chime",
    )
    entity_registry.register(
        Platform.BINARY_SENSOR,
        DOMAIN,
        "entry_lifecycle_binary_front_doorbell",
        "binary_sensor.lounge_rf_device_front_doorbell",
    )
    entity_registry.register(
        Platform.SENSOR,
        DOMAIN,
        "entry_lifecycle_sensor_front_doorbell_2",
        "sensor.lounge_rf_device_front_doorbell_2",
    )

    for target_key in ("btn_chime", "sens_front_doorbell", "sens_front_doorbell_2"):
        del_init = await manager.async_init(entry.entry_id)
        await manager.async_configure(del_init["flow_id"], {"action": "delete_entity"})
        await manager.async_configure(del_init["flow_id"], {"entity_id": target_key})

    assert entry.options[CONF_BUTTONS] == {}
    assert entry.options[CONF_SENSORS] == {}
    assert entity_registry.entities == {}
    assert entity_registry.removed_entity_ids == [
        "button.lounge_rf_device_chime",
        "binary_sensor.lounge_rf_device_front_doorbell",
        "sensor.lounge_rf_device_front_doorbell_2",
    ]


async def test_options_edit_transceiver_standard_and_custom(
    hass: MagicMock,
    config_entry_factory: Callable[..., ConfigEntry],
) -> None:
    """Verify editing transceiver settings for both ESPHome and Custom services."""
    entry = config_entry_factory(entry_id="entry_edit_tx")
    manager = _TestOptionsFlowManager(hass, entry)

    init1 = await manager.async_init(entry.entry_id)
    edit_form = await manager.async_configure(
        init1["flow_id"], {"action": "edit_transceiver"}
    )
    assert edit_form["step_id"] == "edit_transceiver"

    custom_form = await manager.async_configure(
        init1["flow_id"],
        {
            CONF_BRIDGE_SERVICE: CUSTOM_BRIDGE_OPTION,
            CONF_TX_RETRIES: 6,
            CONF_TX_DELAY_MS: 30,
        },
    )
    assert custom_form["step_id"] == "custom_options"

    bad_res = await manager.async_configure(
        init1["flow_id"],
        {CONF_TX_SERVICE: "badservice", CONF_RX_EVENT: "custom.event"},
    )
    assert bad_res["errors"] == {CONF_TX_SERVICE: "invalid_service"}

    missing_remote_res = await manager.async_configure(
        init1["flow_id"],
        {CONF_TX_SERVICE: DEFAULT_TX_SERVICE, CONF_RX_EVENT: "custom.rf_event"},
    )
    assert missing_remote_res["errors"] == {
        CONF_TRANSCEIVER_ENTITY: "missing_transceiver"
    }

    ok_res = await manager.async_configure(
        init1["flow_id"],
        {
            CONF_TX_SERVICE: DEFAULT_TX_SERVICE,
            CONF_TRANSCEIVER_ENTITY: "remote.living_room",
            CONF_RX_EVENT: "custom.rf_event",
        },
    )
    assert ok_res["type"] is FlowResultType.CREATE_ENTRY
    assert entry.data[CONF_TX_SERVICE] == DEFAULT_TX_SERVICE
    assert entry.data[CONF_TRANSCEIVER_ENTITY] == "remote.living_room"
    assert entry.data[CONF_RX_EVENT] == "custom.rf_event"
    assert entry.data[CONF_TX_RETRIES] == 6
    assert entry.data[CONF_TX_DELAY_MS] == 30

    # Switching back to an auto-detected ESPHome bridge clears stale transceiver_entity
    init2 = await manager.async_init(entry.entry_id)
    await manager.async_configure(init2["flow_id"], {"action": "edit_transceiver"})
    reset_res = await manager.async_configure(
        init2["flow_id"],
        {
            CONF_BRIDGE_SERVICE: "esphome.rfbridge433_send_raw_rf",
            CONF_TX_RETRIES: 3,
            CONF_TX_DELAY_MS: 15,
        },
    )
    assert reset_res["type"] is FlowResultType.CREATE_ENTRY
    assert entry.data[CONF_TX_SERVICE] == "esphome.rfbridge433_send_raw_rf"
    assert entry.data[CONF_TRANSCEIVER_ENTITY] == ""
