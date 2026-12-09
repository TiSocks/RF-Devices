"""Button platform for RF-Devices."""

from __future__ import annotations

import json
import logging
from typing import Any

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import (
    CONF_BUTTON_CODE,
    CONF_BUTTON_NAME,
    CONF_BUTTON_PROTOCOL,
    CONF_BUTTON_PULSE_LENGTH,
    CONF_BUTTONS,
    CONF_DEVICE_NAME,
    CONF_TRANSCEIVER_ENTITY,
    CONF_TX_DELAY_MS,
    CONF_TX_RETRIES,
    CONF_TX_SERVICE,
    DEFAULT_DEVICE_NAME,
    DEFAULT_TX_DELAY_MS,
    DEFAULT_TX_RETRIES,
    DEFAULT_TX_SERVICE,
    DOMAIN,
    MANUFACTURER,
    MODEL,
)

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up RF Button entities from a config entry."""
    entry_id = config_entry.entry_id
    config: dict[str, Any] = hass.data[DOMAIN][entry_id]["config"]
    buttons_config: dict[str, dict[str, Any]] = config.get(CONF_BUTTONS, {})

    entities = [
        RFButtonEntity(
            hass=hass,
            entry_id=entry_id,
            device_name=config.get(CONF_DEVICE_NAME, DEFAULT_DEVICE_NAME),
            slug=slug,
            name=btn_config[CONF_BUTTON_NAME],
            code=btn_config.get(CONF_BUTTON_CODE, "") or "",
            protocol=btn_config.get(CONF_BUTTON_PROTOCOL, "") or "",
            pulse_length=btn_config.get(CONF_BUTTON_PULSE_LENGTH, "") or "",
            transceiver_config=config,
        )
        for slug, btn_config in buttons_config.items()
    ]

    async_add_entities(entities)


class RFButtonEntity(ButtonEntity):
    """Representation of an RF transmitter button."""

    _attr_has_entity_name = True
    _attr_translation_key = "rf_button"

    def __init__(
        self,
        hass: HomeAssistant,
        entry_id: str,
        device_name: str,
        slug: str,
        name: str,
        code: str,
        protocol: str,
        pulse_length: str,
        transceiver_config: dict[str, Any],
    ) -> None:
        """Initialize the RF Button."""
        self.hass = hass
        self._entry_id = entry_id
        self._device_name = device_name
        self._slug = slug
        self._attr_name = name
        self._attr_unique_id = f"{entry_id}_button_{slug}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry_id)},
            name=device_name,
            manufacturer=MANUFACTURER,
            model=MODEL,
        )
        self._code = code
        self._protocol = protocol
        self._pulse_length = pulse_length
        self._transceiver_config = transceiver_config

    async def async_press(self) -> None:
        """Press the button to transmit the configured RF command."""
        button_name = str(self._attr_name or self._slug)
        if not self._code:
            raise ServiceValidationError(
                f'Button "{button_name}" has no RF code configured; learn a code in device options first.',
                translation_domain=DOMAIN,
                translation_key="no_code_configured",
                translation_placeholders={"name": button_name},
            )

        tx_service: str = (
            self._transceiver_config.get(CONF_TX_SERVICE) or DEFAULT_TX_SERVICE
        ).strip()
        transceiver_entity: str = (
            self._transceiver_config.get(CONF_TRANSCEIVER_ENTITY) or ""
        ).strip()

        domain, sep, service = tx_service.partition(".")
        domain = domain.strip()
        service = service.strip()
        if not sep or not domain or not service:
            raise ServiceValidationError(
                f"Invalid transmitter service format: {tx_service}.",
                translation_domain=DOMAIN,
                translation_key="invalid_tx_service",
                translation_placeholders={"service": tx_service},
            )

        service_data: dict[str, Any] = {}

        if tx_service == DEFAULT_TX_SERVICE:
            if not transceiver_entity:
                raise ServiceValidationError(
                    f"Cannot call {DEFAULT_TX_SERVICE} without a remote transceiver entity configured.",
                    translation_domain=DOMAIN,
                    translation_key="missing_transceiver_entity",
                    translation_placeholders={"service": DEFAULT_TX_SERVICE},
                )
            service_data["entity_id"] = transceiver_entity

            try:
                parsed_code = (
                    json.loads(self._code)
                    if self._code.strip().startswith("[")
                    else self._code
                )
            except json.JSONDecodeError:
                parsed_code = self._code

            service_data["command"] = (
                [parsed_code] if not isinstance(parsed_code, list) else parsed_code
            )
            if self._protocol:
                service_data["device"] = self._protocol
        else:
            parsed_dict: dict[str, Any] | None = None
            if self._code.strip().startswith("{"):
                try:
                    loaded = json.loads(self._code)
                    if isinstance(loaded, dict):
                        parsed_dict = loaded
                except json.JSONDecodeError:
                    parsed_dict = None

            if parsed_dict is not None:
                service_data = parsed_dict
            else:
                try:
                    service_data["code"] = int(self._code)
                except ValueError:
                    if self._code.strip().startswith("["):
                        try:
                            service_data["code"] = json.loads(self._code)
                        except json.JSONDecodeError:
                            service_data["code"] = self._code
                    else:
                        service_data["code"] = self._code

                if self._protocol and not isinstance(service_data.get("code"), list):
                    try:
                        service_data["protocol"] = int(self._protocol)
                    except ValueError:
                        service_data["protocol"] = self._protocol

                if self._pulse_length and not isinstance(
                    service_data.get("code"), list
                ):
                    try:
                        service_data["pulse_length"] = int(self._pulse_length)
                    except ValueError:
                        service_data["pulse_length"] = self._pulse_length

        if tx_service.startswith("esphome."):
            service_data["retries"] = self._transceiver_config.get(
                CONF_TX_RETRIES, DEFAULT_TX_RETRIES
            )
            service_data["delay_ms"] = self._transceiver_config.get(
                CONF_TX_DELAY_MS, DEFAULT_TX_DELAY_MS
            )

        _LOGGER.debug(
            "Sending RF code for button '%s' using service %s: %s",
            self._attr_name,
            tx_service,
            service_data,
        )

        try:
            await self.hass.services.async_call(
                domain, service, service_data, blocking=True
            )
        except Exception as err:
            raise HomeAssistantError(
                f'Failed to send RF code for button "{button_name}": {err}',
                translation_domain=DOMAIN,
                translation_key="send_failed",
                translation_placeholders={"name": button_name, "error": str(err)},
            ) from err
