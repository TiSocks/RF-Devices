"""Constants for the RF-Devices integration."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "rf_bridge_devices"

# Device metadata
MANUFACTURER: Final = "RF-Devices"
MODEL: Final = "Virtual RF Device"

# Configuration keys
CONF_TRANSCEIVER_ENTITY: Final = "transceiver_entity"
CONF_TX_SERVICE: Final = "tx_service"
CONF_RX_EVENT: Final = "rx_event"
CONF_TX_RETRIES: Final = "tx_retries"
CONF_TX_DELAY_MS: Final = "tx_delay_ms"
CONF_BRIDGE_SERVICE: Final = "bridge_service"

CONF_DEVICE_NAME: Final = "device_name"
CONF_BUTTONS: Final = "buttons"
CONF_SENSORS: Final = "sensors"

# Button sub-config keys
CONF_BUTTON_NAME: Final = "name"
CONF_BUTTON_CODE: Final = "code"
CONF_BUTTON_PROTOCOL: Final = "protocol"
CONF_BUTTON_PULSE_LENGTH: Final = "pulse_length"
CONF_LEARN_CODE_NOW: Final = "learn_code_now"

# Sensor sub-config keys
CONF_SENSOR_NAME: Final = "name"
CONF_SENSOR_TYPE: Final = "type"
CONF_SENSOR_STATE_ON_CODE: Final = "state_on_code"
CONF_SENSOR_STATE_OFF_CODE: Final = "state_off_code"
CONF_SENSOR_AUTO_OFF_SEC: Final = "auto_off_sec"

SENSOR_TYPE_BINARY: Final = "binary"
SENSOR_TYPE_SENSOR: Final = "sensor"

# Defaults
DEFAULT_DEVICE_NAME: Final = "RF Device"
DEFAULT_RX_EVENT: Final = "esphome.rf_code_received"
DEFAULT_TX_SERVICE: Final = "remote.send_command"
DEFAULT_TX_RETRIES: Final = 3
DEFAULT_TX_DELAY_MS: Final = 15
CUSTOM_BRIDGE_OPTION: Final = "Custom"

# Learning & internal events
LEARNING_TIMEOUT: Final = 30
EVENT_LEARNED_CODE: Final = "rf_bridge_devices_learned_code"

# Legacy domain migration
LEGACY_DOMAINS: Final[tuple[str, ...]] = ("rf_entities", "rf_devices")
CONF_MIGRATED_FROM_ENTRY_ID: Final = "_migrated_from_entry_id"
MIGRATE_ACTION_ALL: Final = "migrate_all"
MIGRATE_ACTION_CREATE_NEW: Final = "create_new"
