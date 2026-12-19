"""In-place migration helpers from legacy rf_entities / rf_devices domains."""

from __future__ import annotations

import copy
import inspect
import logging
from collections.abc import Sequence
from typing import Any

from homeassistant.config_entries import SOURCE_IGNORE, ConfigEntry, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from .const import (
    CONF_BUTTONS,
    CONF_DEVICE_NAME,
    CONF_MIGRATED_FROM_ENTRY_ID,
    CONF_RX_EVENT,
    CONF_SENSORS,
    CONF_TRANSCEIVER_ENTITY,
    CONF_TX_DELAY_MS,
    CONF_TX_RETRIES,
    CONF_TX_SERVICE,
    DEFAULT_DEVICE_NAME,
    DEFAULT_RX_EVENT,
    DEFAULT_TX_DELAY_MS,
    DEFAULT_TX_RETRIES,
    DEFAULT_TX_SERVICE,
    DOMAIN,
    LEGACY_DOMAINS,
    MANUFACTURER,
)

_LOGGER = logging.getLogger(__name__)


def get_legacy_entries(hass: HomeAssistant) -> list[ConfigEntry]:
    """Return all non-ignored config entries belonging to legacy RF domains."""
    legacy_entries: list[ConfigEntry] = []
    for legacy_domain in LEGACY_DOMAINS:
        for entry in hass.config_entries.async_entries(legacy_domain):
            if entry.source == SOURCE_IGNORE:
                continue
            legacy_entries.append(entry)
    return legacy_entries


def format_legacy_entries_summary(entries: Sequence[ConfigEntry]) -> str:
    """Format a human-readable summary of legacy entries for the migration UI."""
    return ", ".join(
        f"{entry.title or entry.data.get(CONF_DEVICE_NAME, DEFAULT_DEVICE_NAME)} ({entry.domain})"
        for entry in entries
    )


def build_migrated_entry_payload(
    legacy_entry: ConfigEntry,
) -> tuple[str, dict[str, Any], dict[str, Any]]:
    """Build normalized (title, data, options) for migrating a legacy config entry."""
    raw_name = legacy_entry.data.get(CONF_DEVICE_NAME) or legacy_entry.title or DEFAULT_DEVICE_NAME
    device_name = str(raw_name).strip() or DEFAULT_DEVICE_NAME
    title = (
        legacy_entry.title.strip()
        if legacy_entry.title and legacy_entry.title.strip()
        else device_name
    )

    buttons = copy.deepcopy(
        dict(
            legacy_entry.options.get(CONF_BUTTONS)
            or legacy_entry.data.get(CONF_BUTTONS)
            or {}
        )
    )
    sensors = copy.deepcopy(
        dict(
            legacy_entry.options.get(CONF_SENSORS)
            or legacy_entry.data.get(CONF_SENSORS)
            or {}
        )
    )

    base_data = {
        key: copy.deepcopy(value)
        for key, value in legacy_entry.data.items()
        if key not in (CONF_BUTTONS, CONF_SENSORS, CONF_MIGRATED_FROM_ENTRY_ID)
    }

    data: dict[str, Any] = {
        **base_data,
        CONF_DEVICE_NAME: device_name,
        CONF_TX_SERVICE: str(
            legacy_entry.data.get(CONF_TX_SERVICE) or DEFAULT_TX_SERVICE
        ).strip(),
        CONF_RX_EVENT: str(
            legacy_entry.data.get(CONF_RX_EVENT) or DEFAULT_RX_EVENT
        ).strip(),
        CONF_TRANSCEIVER_ENTITY: str(
            legacy_entry.data.get(CONF_TRANSCEIVER_ENTITY) or ""
        ).strip(),
        CONF_TX_RETRIES: int(
            legacy_entry.data.get(CONF_TX_RETRIES, DEFAULT_TX_RETRIES)
        ),
        CONF_TX_DELAY_MS: int(
            legacy_entry.data.get(CONF_TX_DELAY_MS, DEFAULT_TX_DELAY_MS)
        ),
        CONF_MIGRATED_FROM_ENTRY_ID: legacy_entry.entry_id,
    }

    options: dict[str, Any] = {
        **copy.deepcopy(dict(legacy_entry.options)),
        CONF_BUTTONS: buttons,
        CONF_SENSORS: sensors,
    }

    return title, data, options


async def async_adopt_legacy_registries(
    hass: HomeAssistant, entry: ConfigEntry
) -> bool:
    """Adopt entities and devices from a legacy config entry before platform setup.

    Ordering is strict:
      1. Unload the legacy entry if currently loaded so entities leave entity_sources.
      2. Migrate EntityRegistry entries FIRST (before moving the DeviceRegistry entry,
         so HA 2026.8+ EntityRegistry.async_device_modified does not delete entities
         still referencing the old config_entry_id).
      3. Migrate DeviceRegistry entries SECOND (supporting both HA 2026.8+
         new_config_entry_id and HA 2024.8-2026.7 add/remove_config_entry_id).
      4. Remove the legacy ConfigEntry THIRD (with zero remaining linked devices/entities).
      5. Strip the transient _migrated_from_entry_id key from entry.data.
    """
    legacy_entry_id = entry.data.get(CONF_MIGRATED_FROM_ENTRY_ID)
    if not legacy_entry_id:
        return False

    legacy_entry = hass.config_entries.async_get_entry(legacy_entry_id)
    if legacy_entry is not None:
        if (
            legacy_entry.state is not ConfigEntryState.NOT_LOADED
            and legacy_entry.state.recoverable
        ):
            await hass.config_entries.async_unload(legacy_entry_id)

        ent_reg = er.async_get(hass)
        legacy_prefix = f"{legacy_entry_id}_"
        for reg_entry in list(
            er.async_entries_for_config_entry(ent_reg, legacy_entry_id)
        ):
            if reg_entry.unique_id.startswith(legacy_prefix):
                suffix = reg_entry.unique_id[len(legacy_prefix) :]
                new_unique_id = f"{entry.entry_id}_{suffix}"
            else:
                new_unique_id = reg_entry.unique_id

            ent_reg.async_update_entity_platform(
                reg_entry.entity_id,
                DOMAIN,
                new_config_entry_id=entry.entry_id,
                new_unique_id=new_unique_id,
            )

        dev_reg = dr.async_get(hass)
        supports_new_config_entry_id = (
            "new_config_entry_id"
            in inspect.signature(dev_reg.async_update_device).parameters
        )
        for dev_entry in list(
            dr.async_entries_for_config_entry(dev_reg, legacy_entry_id)
        ):
            new_identifiers = {
                (DOMAIN, entry.entry_id)
                if ident[0] in LEGACY_DOMAINS or ident[1] == legacy_entry_id
                else ident
                for ident in dev_entry.identifiers
            } or {(DOMAIN, entry.entry_id)}

            if supports_new_config_entry_id:
                dev_reg.async_update_device(
                    dev_entry.id,
                    new_config_entry_id=entry.entry_id,
                    new_identifiers=new_identifiers,
                    manufacturer=MANUFACTURER,
                )
            else:
                dev_reg.async_update_device(
                    dev_entry.id,
                    add_config_entry_id=entry.entry_id,
                    remove_config_entry_id=legacy_entry_id,
                    new_identifiers=new_identifiers,
                    manufacturer=MANUFACTURER,
                )

        await hass.config_entries.async_remove(legacy_entry_id)
        _LOGGER.info(
            "Migrated legacy %s device '%s' (%s -> %s)",
            legacy_entry.domain,
            entry.title,
            legacy_entry_id,
            entry.entry_id,
        )

    clean_data = {
        key: value
        for key, value in entry.data.items()
        if key != CONF_MIGRATED_FROM_ENTRY_ID
    }
    hass.config_entries.async_update_entry(entry, data=clean_data)
    return True
