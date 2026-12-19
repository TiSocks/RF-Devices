"""Shared pytest fixtures for RF-Devices unit tests."""

from __future__ import annotations

import asyncio
import inspect
import threading
from collections.abc import AsyncGenerator, Callable
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.const import Platform
from homeassistant.core import EventBus, HassJobType
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import frame

from custom_components.rf_bridge_devices.const import (
    CONF_DEVICE_NAME,
    CONF_RX_EVENT,
    CONF_TRANSCEIVER_ENTITY,
    CONF_TX_DELAY_MS,
    CONF_TX_RETRIES,
    CONF_TX_SERVICE,
    DEFAULT_RX_EVENT,
    DOMAIN,
)


class _FakeEntityItems(dict[str, SimpleNamespace]):
    """Dict subclass exposing EntityRegistryItems lookup helpers."""

    def get_entries_for_config_entry_id(
        self, config_entry_id: str
    ) -> list[SimpleNamespace]:
        """Return entities linked to a config entry."""
        return [
            entry
            for entry in self.values()
            if getattr(entry, "config_entry_id", None) == config_entry_id
        ]


class FakeEntityRegistry:
    """Lightweight in-memory EntityRegistry compatible with er.async_get(hass)."""

    def __init__(self) -> None:
        """Initialize registry storage."""
        self.entities: _FakeEntityItems = _FakeEntityItems()
        self.removed_entity_ids: list[str] = []

    def register(
        self,
        platform: Platform | str,
        domain: str,
        unique_id: str,
        entity_id: str,
        *,
        config_entry_id: str | None = None,
        device_id: str | None = None,
        area_id: str | None = None,
        icon: str | None = None,
        name: str | None = None,
        labels: set[str] | None = None,
    ) -> SimpleNamespace:
        """Seed a registered entity."""
        entry = SimpleNamespace(
            platform=domain,
            domain=str(platform),
            unique_id=unique_id,
            entity_id=entity_id,
            config_entry_id=config_entry_id,
            device_id=device_id,
            area_id=area_id,
            icon=icon,
            name=name,
            labels=set(labels or ()),
        )
        self.entities[entity_id] = entry
        return entry

    def async_get_entity_id(
        self,
        domain: Platform | str,
        platform: str,
        unique_id: str,
    ) -> str | None:
        """Look up entity_id by (entity_domain, integration_domain, unique_id)."""
        target_domain = str(domain)
        for entity_id, entry in self.entities.items():
            if (
                entry.domain == target_domain
                and entry.platform == platform
                and entry.unique_id == unique_id
            ):
                return entity_id
        return None

    def async_update_entity_platform(
        self,
        entity_id: str,
        new_platform: str,
        *,
        new_config_entry_id: str | None = None,
        new_unique_id: str | None = None,
        new_device_id: str | None = None,
    ) -> SimpleNamespace:
        """Migrate an entity entry to a new integration platform."""
        entry = self.entities[entity_id]
        entry.platform = new_platform
        if new_config_entry_id is not None:
            entry.config_entry_id = new_config_entry_id
        if new_unique_id is not None:
            entry.unique_id = new_unique_id
        if new_device_id is not None:
            entry.device_id = new_device_id
        return entry

    def async_remove(self, entity_id: str) -> None:
        """Remove an entity from the registry."""
        self.entities.pop(entity_id, None)
        self.removed_entity_ids.append(entity_id)

    def async_clear_config_entry(self, config_entry_id: str) -> None:
        """Remove all entities belonging to a config entry."""
        for entry in list(self.entities.get_entries_for_config_entry_id(config_entry_id)):
            self.async_remove(entry.entity_id)


class _FakeDeviceItems(dict[str, SimpleNamespace]):
    """Dict subclass exposing DeviceRegistryItems lookup helpers."""

    def get_devices_for_config_entry_id(
        self, config_entry_id: str
    ) -> list[SimpleNamespace]:
        """Return devices linked to a config entry."""
        return [
            dev
            for dev in self.values()
            if dev.config_entry_id == config_entry_id
            or config_entry_id in dev.config_entries
        ]


class FakeDeviceRegistry:
    """Lightweight in-memory DeviceRegistry compatible with dr.async_get(hass)."""

    def __init__(self, entity_registry: FakeEntityRegistry) -> None:
        """Initialize device registry storage."""
        self._entity_registry = entity_registry
        self._devices: _FakeDeviceItems = _FakeDeviceItems()
        self.devices: _FakeDeviceItems = self._devices
        self.removed_device_ids: list[str] = []

    def register(
        self,
        device_id: str,
        *,
        config_entry_id: str,
        identifiers: set[tuple[str, str]],
        name: str = "RF Device",
        name_by_user: str | None = None,
        area_id: str | None = None,
        labels: set[str] | None = None,
        manufacturer: str | None = None,
    ) -> SimpleNamespace:
        """Seed a registered device."""
        device = SimpleNamespace(
            id=device_id,
            config_entry_id=config_entry_id,
            config_entries={config_entry_id},
            identifiers=set(identifiers),
            name=name,
            name_by_user=name_by_user,
            area_id=area_id,
            labels=set(labels or ()),
            manufacturer=manufacturer,
        )
        self._devices[device_id] = device
        return device

    def async_update_device(
        self,
        device_id: str,
        *,
        new_config_entry_id: str | None = None,
        new_identifiers: set[tuple[str, str]] | None = None,
        manufacturer: str | None = None,
    ) -> SimpleNamespace:
        """Update a device entry, enforcing HA 2026.8+ entity-before-device move rule."""
        device = self._devices[device_id]
        old_config_entry_id = device.config_entry_id
        if new_config_entry_id is not None and new_config_entry_id != old_config_entry_id:
            device.config_entry_id = new_config_entry_id
            device.config_entries = {new_config_entry_id}
            # Mirror HA 2026.8+ EntityRegistry.async_device_modified: entities still
            # attached to old_config_entry_id on a moved device are removed.
            for ent in list(self._entity_registry.entities.values()):
                if (
                    ent.device_id == device_id
                    and ent.config_entry_id == old_config_entry_id
                ):
                    self._entity_registry.async_remove(ent.entity_id)
        if new_identifiers is not None:
            device.identifiers = set(new_identifiers)
        if manufacturer is not None:
            device.manufacturer = manufacturer
        return device

    def async_clear_config_entry(self, config_entry_id: str) -> None:
        """Remove all devices belonging to a config entry."""
        for dev in list(self._devices.get_devices_for_config_entry_id(config_entry_id)):
            self._devices.pop(dev.id, None)
            self.removed_device_ids.append(dev.id)


def build_config_entry(
    *,
    entry_id: str = "entry_rf_1",
    domain: str = DOMAIN,
    title: str = "Lounge RF Device",
    data: dict[str, Any] | None = None,
    options: dict[str, Any] | None = None,
    source: str = "user",
    state: ConfigEntryState | None = None,
) -> ConfigEntry:
    """Construct a real Home Assistant ConfigEntry across HA 2024.8+ signatures."""
    entry_data = (
        data
        if data is not None
        else {
            CONF_DEVICE_NAME: title,
            CONF_TX_SERVICE: "esphome.rfbridge433_send_raw_rf",
            CONF_RX_EVENT: DEFAULT_RX_EVENT,
            CONF_TRANSCEIVER_ENTITY: "",
            CONF_TX_RETRIES: 3,
            CONF_TX_DELAY_MS: 15,
        }
    )
    entry_options = options if options is not None else {"buttons": {}, "sensors": {}}

    sig = inspect.signature(ConfigEntry)
    kwargs: dict[str, Any] = {
        "version": 1,
        "domain": domain,
        "title": title,
        "data": entry_data,
        "source": source,
        "options": entry_options,
        "entry_id": entry_id,
    }
    if "minor_version" in sig.parameters:
        kwargs["minor_version"] = 1
    if "unique_id" in sig.parameters:
        kwargs["unique_id"] = None
    if "discovery_keys" in sig.parameters:
        kwargs["discovery_keys"] = {}
    if "subentries_data" in sig.parameters:
        kwargs["subentries_data"] = None

    entry = ConfigEntry(**kwargs)
    if state is not None:
        object.__setattr__(entry, "state", state)
    return entry


@pytest.fixture
def entity_registry() -> FakeEntityRegistry:
    """Provide an in-memory entity registry wired into er.DATA_REGISTRY."""
    return FakeEntityRegistry()


@pytest.fixture
def device_registry(entity_registry: FakeEntityRegistry) -> FakeDeviceRegistry:
    """Provide an in-memory device registry wired into dr.DATA_REGISTRY."""
    return FakeDeviceRegistry(entity_registry)


@pytest.fixture
async def hass(
    entity_registry: FakeEntityRegistry,
    device_registry: FakeDeviceRegistry,
) -> AsyncGenerator[MagicMock]:
    """Provide a lightweight Home Assistant mock with a real EventBus and task loop."""
    loop = asyncio.get_running_loop()
    created_tasks: list[asyncio.Task[Any]] = []

    mock_hass = MagicMock()
    mock_hass.loop = loop
    mock_hass.loop_thread_id = threading.get_ident()
    mock_hass.data = {
        er.DATA_REGISTRY: entity_registry,
        dr.DATA_REGISTRY: device_registry,
    }
    frame.async_setup(mock_hass)
    mock_hass.bus = EventBus(mock_hass)

    entries_by_id: dict[str, ConfigEntry] = {}

    def _create_task(coro: Any, *args: Any, **kwargs: Any) -> asyncio.Task[Any]:
        task = loop.create_task(coro, eager_start=True)
        created_tasks.append(task)
        return task

    def _run_hass_job(hassjob: Any, *args: Any, **kwargs: Any) -> asyncio.Future[Any] | None:
        if hassjob.job_type is HassJobType.Callback:
            hassjob.target(*args)
            return None
        if hassjob.job_type is HassJobType.Coroutinefunction:
            return _create_task(hassjob.target(*args))
        res = hassjob.target(*args)
        if inspect.isawaitable(res):
            return _create_task(res)
        return None

    mock_hass.async_create_task = MagicMock(side_effect=_create_task)
    mock_hass.async_run_hass_job = MagicMock(side_effect=_run_hass_job)

    # Services mock supporting async_services() and async_call()
    registered_services: dict[str, dict[str, Any]] = {
        "esphome": {"rfbridge433_send_raw_rf": object()}
    }
    mock_hass.services = MagicMock()
    mock_hass.services.async_services = MagicMock(return_value=registered_services)
    mock_hass.services.async_call = AsyncMock()

    # Config entries mock mutating entry data/options in place like HA Core
    def _register_entry(entry: ConfigEntry) -> None:
        entries_by_id[entry.entry_id] = entry

    def _update_entry(
        entry: ConfigEntry,
        *,
        data: dict[str, Any] | None = None,
        options: dict[str, Any] | None = None,
        title: str | None = None,
    ) -> bool:
        if data is not None:
            object.__setattr__(entry, "data", dict(data))
        if options is not None:
            object.__setattr__(entry, "options", dict(options))
        if title is not None:
            object.__setattr__(entry, "title", title)
        entries_by_id[entry.entry_id] = entry
        return True

    def _list_entries(domain: str | None = None) -> list[ConfigEntry]:
        if domain is None:
            return list(entries_by_id.values())
        return [e for e in entries_by_id.values() if e.domain == domain]

    async def _unload_entry(entry_id: str) -> bool:
        if entry := entries_by_id.get(entry_id):
            object.__setattr__(entry, "state", ConfigEntryState.NOT_LOADED)
        return True

    async def _remove_entry(entry_id: str) -> dict[str, Any]:
        entries_by_id.pop(entry_id, None)
        device_registry.async_clear_config_entry(entry_id)
        entity_registry.async_clear_config_entry(entry_id)
        return {"require_restart": False}

    mock_hass.config_entries = MagicMock()
    mock_hass.config_entries.async_forward_entry_setups = AsyncMock(return_value=True)
    mock_hass.config_entries.async_unload_platforms = AsyncMock(return_value=True)
    mock_hass.config_entries.async_reload = AsyncMock(return_value=True)
    mock_hass.config_entries.async_update_entry = MagicMock(side_effect=_update_entry)
    mock_hass.config_entries.async_entries = MagicMock(side_effect=_list_entries)
    mock_hass.config_entries.async_unload = AsyncMock(side_effect=_unload_entry)
    mock_hass.config_entries.async_remove = AsyncMock(side_effect=_remove_entry)
    mock_hass.config_entries.async_get_entry = MagicMock(
        side_effect=lambda entry_id: entries_by_id.get(entry_id)
    )
    mock_hass.config_entries.async_get_known_entry = MagicMock(
        side_effect=lambda entry_id: entries_by_id[entry_id]
    )
    mock_hass.config_entries.flow = MagicMock()
    mock_hass.config_entries.flow.async_init = AsyncMock()
    mock_hass.config_entries.flow.async_progress_by_handler = MagicMock(return_value=[])
    mock_hass.register_entry = _register_entry

    yield mock_hass

    for task in created_tasks:
        if not task.done():
            task.cancel()
    if created_tasks:
        await asyncio.gather(*created_tasks, return_exceptions=True)


@pytest.fixture
def config_entry_factory(hass: MagicMock) -> Callable[..., ConfigEntry]:
    """Create and register a ConfigEntry on the test hass instance."""

    def _factory(**kwargs: Any) -> ConfigEntry:
        entry = build_config_entry(**kwargs)
        hass.register_entry(entry)
        return entry

    return _factory
