"""Tests for RF-Devices button, binary_sensor, and sensor entity platforms."""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from homeassistant.config_entries import ConfigEntry
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError

from custom_components.rf_bridge_devices import async_setup_entry
from custom_components.rf_bridge_devices.binary_sensor import (
    RFBinarySensorEntity,
)
from custom_components.rf_bridge_devices.binary_sensor import (
    async_setup_entry as async_setup_binary_sensor,
)
from custom_components.rf_bridge_devices.button import (
    RFButtonEntity,
)
from custom_components.rf_bridge_devices.button import (
    async_setup_entry as async_setup_button,
)
from custom_components.rf_bridge_devices.const import (
    CONF_BUTTONS,
    CONF_DEVICE_NAME,
    CONF_RX_EVENT,
    CONF_SENSORS,
    CONF_TRANSCEIVER_ENTITY,
    CONF_TX_DELAY_MS,
    CONF_TX_RETRIES,
    CONF_TX_SERVICE,
    DEFAULT_RX_EVENT,
    DOMAIN,
    MANUFACTURER,
    MODEL,
    SENSOR_TYPE_BINARY,
    SENSOR_TYPE_SENSOR,
)
from custom_components.rf_bridge_devices.sensor import (
    RFSensorEntity,
)
from custom_components.rf_bridge_devices.sensor import (
    async_setup_entry as async_setup_sensor,
)


def _device_field(device_info: Any, key: str) -> Any:
    """Read a DeviceInfo field across both dataclass (HA 2026+) and TypedDict (HA 2024)."""
    if hasattr(device_info, key):
        return getattr(device_info, key)
    return device_info[key]


async def test_button_entity_metadata_and_esphome_raw_press(
    hass: MagicMock,
    config_entry_factory: Callable[..., ConfigEntry],
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Verify deterministic unique_id, DeviceInfo, DEBUG logging, and raw array TX."""
    entry = config_entry_factory(
        entry_id="entry_btn",
        title="Study Fan",
        options={
            CONF_BUTTONS: {
                "speed_1": {
                    "name": "Speed 1",
                    "code": "[350, -700, 350]",
                    "protocol": "raw",
                    "pulse_length": "350",
                }
            },
            CONF_SENSORS: {},
        },
    )
    await async_setup_entry(hass, entry)

    added: list[RFButtonEntity] = []
    await async_setup_button(hass, entry, added.extend)
    assert len(added) == 1
    button = added[0]

    assert button.unique_id == "entry_btn_button_speed_1"
    assert button.has_entity_name is True
    assert button.device_info is not None
    assert _device_field(button.device_info, "identifiers") == {(DOMAIN, "entry_btn")}
    assert _device_field(button.device_info, "manufacturer") == MANUFACTURER == "RF-Devices"
    assert _device_field(button.device_info, "model") == MODEL == "Virtual RF Device"

    with caplog.at_level(logging.DEBUG):
        await button.async_press()

    hass.services.async_call.assert_awaited_once_with(
        "esphome",
        "rfbridge433_send_raw_rf",
        {"code": [350, -700, 350], "retries": 3, "delay_ms": 15},
        blocking=True,
    )
    # Ensure button press logs at DEBUG, never noisy INFO
    info_records = [r for r in caplog.records if r.levelno == logging.INFO]
    assert info_records == []


async def test_button_entity_integer_dict_and_remote_send_command_modes(
    hass: MagicMock,
) -> None:
    """Verify integer codes, JSON dict payloads, and remote.send_command execution."""
    int_btn = RFButtonEntity(
        hass=hass,
        entry_id="e1",
        device_name="Gate",
        slug="open",
        name="Open",
        code="123456",
        protocol="1",
        pulse_length="320",
        transceiver_config={
            CONF_TX_SERVICE: "esphome.rfbridge433_send_rc_switch",
            CONF_TX_RETRIES: 4,
            CONF_TX_DELAY_MS: 20,
        },
    )
    await int_btn.async_press()
    hass.services.async_call.assert_awaited_with(
        "esphome",
        "rfbridge433_send_rc_switch",
        {
            "code": 123456,
            "protocol": 1,
            "pulse_length": 320,
            "retries": 4,
            "delay_ms": 20,
        },
        blocking=True,
    )

    dict_btn = RFButtonEntity(
        hass=hass,
        entry_id="e1",
        device_name="Gate",
        slug="chime",
        name="Chime",
        code='{"address": 42, "command": 7}',
        protocol="",
        pulse_length="",
        transceiver_config={CONF_TX_SERVICE: "script.custom_rf"},
    )
    await dict_btn.async_press()
    hass.services.async_call.assert_awaited_with(
        "script",
        "custom_rf",
        {"address": 42, "command": 7},
        blocking=True,
    )

    remote_btn = RFButtonEntity(
        hass=hass,
        entry_id="e1",
        device_name="Broadlink",
        slug="power",
        name="Power",
        code="b64payload==",
        protocol="tv",
        pulse_length="",
        transceiver_config={
            CONF_TX_SERVICE: "remote.send_command",
            CONF_TRANSCEIVER_ENTITY: "remote.living_room",
        },
    )
    await remote_btn.async_press()
    hass.services.async_call.assert_awaited_with(
        "remote",
        "send_command",
        {
            "entity_id": "remote.living_room",
            "command": ["b64payload=="],
            "device": "tv",
        },
        blocking=True,
    )


async def test_button_entity_raises_on_invalid_config_and_call_failure(
    hass: MagicMock,
) -> None:
    """Verify button press raises ServiceValidationError / HomeAssistantError on failure."""
    empty_btn = RFButtonEntity(
        hass=hass,
        entry_id="e1",
        device_name="Gate",
        slug="unlearned",
        name="Unlearned",
        code="",
        protocol="",
        pulse_length="",
        transceiver_config={CONF_TX_SERVICE: "esphome.rfbridge433_send_raw_rf"},
    )
    with pytest.raises(ServiceValidationError) as exc_no_code:
        await empty_btn.async_press()
    assert exc_no_code.value.translation_domain == DOMAIN
    assert exc_no_code.value.translation_key == "no_code_configured"

    for bad_service in ("invalid_service", "esphome."):
        bad_svc_btn = RFButtonEntity(
            hass=hass,
            entry_id="e1",
            device_name="Gate",
            slug="bad_svc",
            name="Bad Service",
            code="12345",
            protocol="",
            pulse_length="",
            transceiver_config={CONF_TX_SERVICE: bad_service},
        )
        with pytest.raises(ServiceValidationError) as exc_bad_svc:
            await bad_svc_btn.async_press()
        assert exc_bad_svc.value.translation_domain == DOMAIN
        assert exc_bad_svc.value.translation_key == "invalid_tx_service"

    missing_entity_btn = RFButtonEntity(
        hass=hass,
        entry_id="e1",
        device_name="Broadlink",
        slug="power",
        name="Power",
        code="b64payload==",
        protocol="",
        pulse_length="",
        transceiver_config={
            CONF_TX_SERVICE: "remote.send_command",
            CONF_TRANSCEIVER_ENTITY: "",
        },
    )
    with pytest.raises(ServiceValidationError) as exc_missing_entity:
        await missing_entity_btn.async_press()
    assert exc_missing_entity.value.translation_domain == DOMAIN
    assert exc_missing_entity.value.translation_key == "missing_transceiver_entity"

    hass.services.async_call.side_effect = RuntimeError("bridge offline")
    failing_btn = RFButtonEntity(
        hass=hass,
        entry_id="e1",
        device_name="Gate",
        slug="open",
        name="Open",
        code="[350, -700]",
        protocol="",
        pulse_length="",
        transceiver_config={CONF_TX_SERVICE: "esphome.rfbridge433_send_raw_rf"},
    )
    with pytest.raises(HomeAssistantError) as exc_send_failed:
        await failing_btn.async_press()
    assert exc_send_failed.value.translation_domain == DOMAIN
    assert exc_send_failed.value.translation_key == "send_failed"
    assert isinstance(exc_send_failed.value.__cause__, RuntimeError)


async def test_binary_sensor_events_auto_off_and_unload_timer_cancellation(
    hass: MagicMock,
    config_entry_factory: Callable[..., ConfigEntry],
) -> None:
    """Verify binary sensor ON/OFF matching, auto-off timer, and clean teardown cancel."""
    entry = config_entry_factory(
        entry_id="entry_bin",
        title="Hallway Motion",
        data={
            CONF_DEVICE_NAME: "Hallway Motion",
            CONF_TX_SERVICE: "esphome.rfbridge433_send_raw_rf",
            CONF_RX_EVENT: DEFAULT_RX_EVENT,
            CONF_TRANSCEIVER_ENTITY: "",
        },
        options={
            CONF_BUTTONS: {},
            CONF_SENSORS: {
                "pir": {
                    "name": "PIR",
                    "type": SENSOR_TYPE_BINARY,
                    "state_on_code": "AA11",
                    "state_off_code": "AA00",
                    "auto_off_sec": 10,
                }
            },
        },
    )
    await async_setup_entry(hass, entry)

    added: list[RFBinarySensorEntity] = []
    await async_setup_binary_sensor(hass, entry, added.extend)
    assert len(added) == 1
    sensor = added[0]
    sensor.async_write_ha_state = MagicMock()

    assert sensor.unique_id == "entry_bin_binary_pir"
    assert sensor.is_on is False
    assert sensor.device_info is not None
    assert _device_field(sensor.device_info, "manufacturer") == "RF-Devices"

    scheduled_callbacks: list[Callable[[datetime], None]] = []
    cancel_mock = MagicMock()

    def _fake_call_later(
        _hass: Any, _delay: float, action: Callable[[datetime], None]
    ) -> MagicMock:
        scheduled_callbacks.append(action)
        return cancel_mock

    with patch(
        "custom_components.rf_bridge_devices.binary_sensor.async_call_later",
        side_effect=_fake_call_later,
    ):
        await sensor.async_added_to_hass()

        hass.bus.async_fire(
            DEFAULT_RX_EVENT,
            {"code": "AA11", "protocol": "1", "pulse_length": "350"},
        )
        assert sensor.is_on is True
        assert sensor.extra_state_attributes == {
            "last_code": "AA11",
            "last_protocol": "1",
            "last_pulse_length": "350",
        }
        assert len(scheduled_callbacks) == 1

        # Verify unloading cancels pending _cancel_auto_off timer so no dangling callback fires
        await sensor.async_will_remove_from_hass()
        cancel_mock.assert_called_once()

        # Re-trigger ON and fire the auto-off callback directly to verify state reset
        hass.bus.async_fire(DEFAULT_RX_EVENT, {"code": "AA11"})
        assert sensor.is_on is True
        scheduled_callbacks[-1](datetime.now(UTC))
        assert sensor.is_on is False

        # Trigger explicit OFF code
        hass.bus.async_fire(DEFAULT_RX_EVENT, {"code": "AA11"})
        assert sensor.is_on is True
        hass.bus.async_fire(DEFAULT_RX_EVENT, {"code": "AA00"})
        assert sensor.is_on is False


async def test_state_sensor_mapped_and_raw_codes(
    hass: MagicMock,
    config_entry_factory: Callable[..., ConfigEntry],
) -> None:
    """Verify state sensor unique_id, mapped ON/OFF states, and raw fallback values."""
    entry = config_entry_factory(
        entry_id="entry_sens",
        title="Weather Receiver",
        options={
            CONF_BUTTONS: {},
            CONF_SENSORS: {
                "status": {
                    "name": "Status",
                    "type": SENSOR_TYPE_SENSOR,
                    "state_on_code": "1001",
                    "state_off_code": "1000",
                }
            },
        },
    )
    await async_setup_entry(hass, entry)

    added: list[RFSensorEntity] = []
    await async_setup_sensor(hass, entry, added.extend)
    assert len(added) == 1
    sensor = added[0]
    sensor.async_write_ha_state = MagicMock()

    assert sensor.unique_id == "entry_sens_sensor_status"
    assert sensor.native_value is None
    assert sensor.device_info is not None
    assert _device_field(sensor.device_info, "manufacturer") == "RF-Devices"

    await sensor.async_added_to_hass()

    hass.bus.async_fire(DEFAULT_RX_EVENT, {"code": "1001", "proto": "2"})
    assert sensor.native_value == "on"
    assert sensor.extra_state_attributes["last_protocol"] == "2"

    hass.bus.async_fire(DEFAULT_RX_EVENT, {"code": "1000"})
    assert sensor.native_value == "off"

    hass.bus.async_fire(DEFAULT_RX_EVENT, {"raw": "999999", "pulse": "410"})
    assert sensor.native_value == "999999"
    assert sensor.extra_state_attributes == {
        "last_code": "999999",
        "last_protocol": None,
        "last_pulse_length": "410",
    }
