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
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import EventBus, HassJobType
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


class FakeEntityRegistry:
    """Lightweight in-memory EntityRegistry compatible with er.async_get(hass)."""

    def __init__(self) -> None:
        """Initialize registry storage."""
        self.entities: dict[str, SimpleNamespace] = {}
        self.removed_entity_ids: list[str] = []

    def register(
        self,
        platform: Platform | str,
        domain: str,
        unique_id: str,
        entity_id: str,
    ) -> None:
        """Seed a registered entity."""
        self.entities[entity_id] = SimpleNamespace(
            platform=domain,
            domain=str(platform),
            unique_id=unique_id,
            entity_id=entity_id,
        )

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

    def async_remove(self, entity_id: str) -> None:
        """Remove an entity from the registry."""
        self.entities.pop(entity_id, None)
        self.removed_entity_ids.append(entity_id)


def build_config_entry(
    *,
    entry_id: str = "entry_rf_1",
    title: str = "Lounge RF Device",
    data: dict[str, Any] | None = None,
    options: dict[str, Any] | None = None,
) -> ConfigEntry:
    """Construct a real Home Assistant ConfigEntry across HA 2024.8+ signatures."""
    entry_data = data or {
        CONF_DEVICE_NAME: title,
        CONF_TX_SERVICE: "esphome.rfbridge433_send_raw_rf",
        CONF_RX_EVENT: DEFAULT_RX_EVENT,
        CONF_TRANSCEIVER_ENTITY: "",
        CONF_TX_RETRIES: 3,
        CONF_TX_DELAY_MS: 15,
    }
    entry_options = options if options is not None else {"buttons": {}, "sensors": {}}

    sig = inspect.signature(ConfigEntry)
    kwargs: dict[str, Any] = {
        "version": 1,
        "domain": DOMAIN,
        "title": title,
        "data": entry_data,
        "source": "user",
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

    return ConfigEntry(**kwargs)


@pytest.fixture
def entity_registry() -> FakeEntityRegistry:
    """Provide an in-memory entity registry wired into er.DATA_REGISTRY."""
    return FakeEntityRegistry()


@pytest.fixture
async def hass(entity_registry: FakeEntityRegistry) -> AsyncGenerator[MagicMock]:
    """Provide a lightweight Home Assistant mock with a real EventBus and task loop."""
    loop = asyncio.get_running_loop()
    created_tasks: list[asyncio.Task[Any]] = []

    mock_hass = MagicMock()
    mock_hass.loop = loop
    mock_hass.loop_thread_id = threading.get_ident()
    mock_hass.data = {er.DATA_REGISTRY: entity_registry}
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

    mock_hass.config_entries = MagicMock()
    mock_hass.config_entries.async_forward_entry_setups = AsyncMock(return_value=True)
    mock_hass.config_entries.async_unload_platforms = AsyncMock(return_value=True)
    mock_hass.config_entries.async_reload = AsyncMock(return_value=True)
    mock_hass.config_entries.async_update_entry = MagicMock(side_effect=_update_entry)
    mock_hass.config_entries.async_get_entry = MagicMock(
        side_effect=lambda entry_id: entries_by_id.get(entry_id)
    )
    mock_hass.config_entries.async_get_known_entry = MagicMock(
        side_effect=lambda entry_id: entries_by_id[entry_id]
    )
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
