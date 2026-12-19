"""Config flow and options flow for the RF-Devices integration."""

from __future__ import annotations

import asyncio
from collections.abc import Mapping
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import (
    SOURCE_IMPORT,
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.const import Platform
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.selector import (
    EntitySelector,
    EntitySelectorConfig,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)
from homeassistant.util import slugify

from .const import (
    CONF_BRIDGE_SERVICE,
    CONF_BUTTON_CODE,
    CONF_BUTTON_NAME,
    CONF_BUTTON_PROTOCOL,
    CONF_BUTTON_PULSE_LENGTH,
    CONF_BUTTONS,
    CONF_DEVICE_NAME,
    CONF_LEARN_CODE_NOW,
    CONF_MIGRATED_FROM_ENTRY_ID,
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
    DEFAULT_TX_DELAY_MS,
    DEFAULT_TX_RETRIES,
    DEFAULT_TX_SERVICE,
    DOMAIN,
    EVENT_LEARNED_CODE,
    LEARNING_TIMEOUT,
    LEGACY_DOMAINS,
    MIGRATE_ACTION_ALL,
    MIGRATE_ACTION_CREATE_NEW,
    SENSOR_TYPE_BINARY,
    SENSOR_TYPE_SENSOR,
)
from .migration import (
    build_migrated_entry_payload,
    format_legacy_entries_summary,
    get_legacy_entries,
)

ACTION_ADD_ANOTHER = "Add Another Button"
ACTION_FINISH = "Finish and Close"


def _build_unique_slug(name: str, existing: Mapping[str, Any]) -> str:
    """Generate a deterministic unique slug using Home Assistant's slugify."""
    base_slug = slugify(name) or "entity"
    if base_slug not in existing:
        return base_slug
    counter = 2
    while f"{base_slug}_{counter}" in existing:
        counter += 1
    return f"{base_slug}_{counter}"


def _is_valid_service_name(service_name: str) -> bool:
    """Validate that a service name follows domain.service syntax."""
    if "." not in service_name:
        return False
    domain, service = service_name.split(".", 1)
    return bool(domain.strip() and service.strip())


def _discover_esphome_bridges(hass: HomeAssistant) -> list[str]:
    """Discover registered ESPHome raw RF transmit services."""
    esphome_services = hass.services.async_services().get("esphome", {})
    bridges = [
        f"esphome.{service_name}"
        for service_name in sorted(esphome_services)
        if service_name.endswith("_send_raw_rf")
    ]
    bridges.append(CUSTOM_BRIDGE_OPTION)
    return bridges


def _build_custom_transceiver_schema(
    tx_service: str = "",
    rx_event: str = DEFAULT_RX_EVENT,
    transceiver_entity: str = "",
) -> vol.Schema:
    """Build the custom transceiver schema with an optional remote entity selector."""
    tx_key = (
        vol.Required(CONF_TX_SERVICE, default=tx_service)
        if tx_service
        else vol.Required(CONF_TX_SERVICE)
    )
    entity_key = (
        vol.Optional(
            CONF_TRANSCEIVER_ENTITY,
            description={"suggested_value": transceiver_entity},
        )
        if transceiver_entity
        else vol.Optional(CONF_TRANSCEIVER_ENTITY)
    )
    return vol.Schema(
        {
            tx_key: str,
            entity_key: EntitySelector(EntitySelectorConfig(domain="remote")),
            vol.Required(CONF_RX_EVENT, default=rx_event): str,
        }
    )


class RFDevicesConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for RF-Devices."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize the config flow."""
        self._new_device_name: str = DEFAULT_DEVICE_NAME
        self._new_device_retries: int = DEFAULT_TX_RETRIES
        self._new_device_delay: int = DEFAULT_TX_DELAY_MS
        self._skip_migration: bool = False

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the initial step."""
        if (
            user_input is None
            and not self._skip_migration
            and get_legacy_entries(self.hass)
        ):
            return await self.async_step_migrate()

        if user_input is not None:
            self._new_device_name = user_input[CONF_DEVICE_NAME].strip() or DEFAULT_DEVICE_NAME
            self._new_device_retries = user_input.get(
                CONF_TX_RETRIES, DEFAULT_TX_RETRIES
            )
            self._new_device_delay = user_input.get(
                CONF_TX_DELAY_MS, DEFAULT_TX_DELAY_MS
            )

            if user_input[CONF_BRIDGE_SERVICE] == CUSTOM_BRIDGE_OPTION:
                return await self.async_step_custom()

            return self.async_create_entry(
                title=self._new_device_name,
                data={
                    CONF_DEVICE_NAME: self._new_device_name,
                    CONF_TX_SERVICE: user_input[CONF_BRIDGE_SERVICE],
                    CONF_RX_EVENT: DEFAULT_RX_EVENT,
                    CONF_TRANSCEIVER_ENTITY: "",
                    CONF_TX_RETRIES: self._new_device_retries,
                    CONF_TX_DELAY_MS: self._new_device_delay,
                },
                options={CONF_BUTTONS: {}, CONF_SENSORS: {}},
            )

        bridges = _discover_esphome_bridges(self.hass)
        schema = vol.Schema(
            {
                vol.Required(CONF_DEVICE_NAME, default=DEFAULT_DEVICE_NAME): str,
                vol.Required(CONF_BRIDGE_SERVICE, default=bridges[0]): vol.In(bridges),
                vol.Optional(
                    CONF_TX_RETRIES, default=DEFAULT_TX_RETRIES
                ): vol.All(vol.Coerce(int), vol.Range(min=1, max=20)),
                vol.Optional(
                    CONF_TX_DELAY_MS, default=DEFAULT_TX_DELAY_MS
                ): vol.All(vol.Coerce(int), vol.Range(min=0, max=2000)),
            }
        )

        return self.async_show_form(step_id="user", data_schema=schema)

    async def async_step_custom(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle custom transceiver service and event configuration."""
        errors: dict[str, str] = {}
        tx_service = ""
        rx_event = DEFAULT_RX_EVENT
        transceiver_entity = ""

        if user_input is not None:
            tx_service = user_input[CONF_TX_SERVICE].strip()
            rx_event = user_input[CONF_RX_EVENT].strip() or DEFAULT_RX_EVENT
            transceiver_entity = (user_input.get(CONF_TRANSCEIVER_ENTITY) or "").strip()

            if not _is_valid_service_name(tx_service):
                errors[CONF_TX_SERVICE] = "invalid_service"
            elif tx_service == DEFAULT_TX_SERVICE and not transceiver_entity:
                errors[CONF_TRANSCEIVER_ENTITY] = "missing_transceiver"
            else:
                return self.async_create_entry(
                    title=self._new_device_name,
                    data={
                        CONF_DEVICE_NAME: self._new_device_name,
                        CONF_TX_SERVICE: tx_service,
                        CONF_RX_EVENT: rx_event,
                        CONF_TRANSCEIVER_ENTITY: (
                            transceiver_entity
                            if tx_service == DEFAULT_TX_SERVICE
                            else ""
                        ),
                        CONF_TX_RETRIES: self._new_device_retries,
                        CONF_TX_DELAY_MS: self._new_device_delay,
                    },
                    options={CONF_BUTTONS: {}, CONF_SENSORS: {}},
                )

        return self.async_show_form(
            step_id="custom",
            data_schema=_build_custom_transceiver_schema(
                tx_service=tx_service,
                rx_event=rx_event,
                transceiver_entity=transceiver_entity,
            ),
            errors=errors,
        )

    async def async_step_integration_discovery(
        self, discovery_info: dict[str, Any]
    ) -> ConfigFlowResult:
        """Handle automatic discovery of legacy rf_entities / rf_devices entries."""
        if self._async_in_progress():
            return self.async_abort(reason="already_in_progress")
        if not get_legacy_entries(self.hass):
            return self.async_abort(reason="no_legacy_entries")
        return await self.async_step_migrate()

    async def async_step_import(
        self, import_data: dict[str, Any]
    ) -> ConfigFlowResult:
        """Import a single legacy config entry into rf_bridge_devices."""
        legacy_entry_id = import_data.get(CONF_MIGRATED_FROM_ENTRY_ID)
        if not legacy_entry_id:
            return self.async_abort(reason="no_legacy_entries")

        legacy_entry = self.hass.config_entries.async_get_entry(str(legacy_entry_id))
        if legacy_entry is None or legacy_entry.domain not in LEGACY_DOMAINS:
            return self.async_abort(reason="no_legacy_entries")

        title, data, options = build_migrated_entry_payload(legacy_entry)
        return self.async_create_entry(title=title, data=data, options=options)

    async def async_step_migrate(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Offer one-click in-place migration of legacy RF devices."""
        legacy_entries = get_legacy_entries(self.hass)
        if not legacy_entries:
            return self.async_abort(reason="no_legacy_entries")

        if user_input is not None:
            if user_input["migrate_action"] == MIGRATE_ACTION_CREATE_NEW:
                self._skip_migration = True
                return await self.async_step_user()

            for extra_entry in legacy_entries[:-1]:
                await self.hass.config_entries.flow.async_init(
                    DOMAIN,
                    context={"source": SOURCE_IMPORT},
                    data={CONF_MIGRATED_FROM_ENTRY_ID: extra_entry.entry_id},
                )

            title, data, options = build_migrated_entry_payload(legacy_entries[-1])
            return self.async_create_entry(title=title, data=data, options=options)

        migrate_actions = [
            SelectOptionDict(
                value=MIGRATE_ACTION_ALL,
                label="Migrate all existing RF devices (Recommended)",
            ),
            SelectOptionDict(
                value=MIGRATE_ACTION_CREATE_NEW,
                label="Skip and create a new RF device",
            ),
        ]
        schema = vol.Schema(
            {
                vol.Required("migrate_action", default=MIGRATE_ACTION_ALL): SelectSelector(
                    SelectSelectorConfig(
                        options=migrate_actions, mode=SelectSelectorMode.LIST
                    )
                )
            }
        )
        return self.async_show_form(
            step_id="migrate",
            data_schema=schema,
            description_placeholders={
                "count": str(len(legacy_entries)),
                "devices": format_legacy_entries_summary(legacy_entries),
            },
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Get the options flow handler."""
        return RFDevicesOptionsFlow()


class RFDevicesOptionsFlow(OptionsFlow):
    """Handle options flow for RF-Devices configuration."""

    def __init__(self) -> None:
        """Initialize options flow state."""
        self._learn_entity: str | None = None
        self._learn_task: asyncio.Task[None] | None = None
        self._learn_error: bool = False
        self._learned_data: dict[str, str] = {}
        self._new_button_name: str | None = None
        self._edit_retries: int = DEFAULT_TX_RETRIES
        self._edit_delay: int = DEFAULT_TX_DELAY_MS

    @callback
    def async_remove(self) -> None:
        """Clean up reference when flow is removed or aborted."""
        self._learn_task = None

    @staticmethod
    def _get_init_schema() -> vol.Schema:
        """Build the options root menu schema."""
        actions = [
            SelectOptionDict(value="add_button", label="Add Button Entity"),
            SelectOptionDict(value="add_sensor", label="Add Sensor Entity"),
            SelectOptionDict(value="delete_entity", label="Remove Entity"),
            SelectOptionDict(
                value="learn_command", label="Learn RF Code (Recommended)"
            ),
            SelectOptionDict(
                value="edit_transceiver", label="Edit Transceiver Settings"
            ),
        ]
        return vol.Schema(
            {
                vol.Required("action", default="add_button"): SelectSelector(
                    SelectSelectorConfig(options=actions, mode=SelectSelectorMode.LIST)
                )
            }
        )

    def _get_selectable_entities(self) -> dict[str, str]:
        """Return map of selectable button and sensor keys to display labels."""
        buttons: dict[str, dict[str, Any]] = self.config_entry.options.get(
            CONF_BUTTONS, {}
        )
        sensors: dict[str, dict[str, Any]] = self.config_entry.options.get(
            CONF_SENSORS, {}
        )

        entities: dict[str, str] = {}
        for slug, config in buttons.items():
            entities[f"btn_{slug}"] = f"Button: {config.get(CONF_BUTTON_NAME, slug)}"
        for slug, config in sensors.items():
            sens_type = config.get(CONF_SENSOR_TYPE, SENSOR_TYPE_SENSOR)
            entities[f"sens_{slug}"] = (
                f"Sensor: {config.get(CONF_SENSOR_NAME, slug)} ({sens_type})"
            )
        return entities

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Manage RF device options."""
        if user_input is not None:
            action = user_input["action"]
            if action == "add_button":
                return await self.async_step_add_button()
            if action == "add_sensor":
                return await self.async_step_add_sensor()
            if action == "delete_entity":
                return await self.async_step_delete_entity()
            if action == "learn_command":
                return await self.async_step_learn_command()
            if action == "edit_transceiver":
                return await self.async_step_edit_transceiver()

        return self.async_show_form(
            step_id="init",
            data_schema=self._get_init_schema(),
        )

    async def async_step_learn_command(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Select an existing entity to learn an RF code for."""
        entities = self._get_selectable_entities()

        if not entities:
            return self.async_show_form(
                step_id="init",
                data_schema=self._get_init_schema(),
                errors={"base": "no_entities_to_delete"},
            )

        if user_input is not None:
            self._learn_entity = user_input["entity_id"]
            self._new_button_name = None
            self._learn_task = None
            return await self.async_step_learn_progress()

        return self.async_show_form(
            step_id="learn_command",
            data_schema=vol.Schema(
                {
                    vol.Required("entity_id"): vol.In(entities),
                }
            ),
        )

    async def _async_listen_for_rf_code(self) -> None:
        """Listen for an incoming RF code event on the Home Assistant bus.

        Note: Home Assistant's FlowManager automatically registers a done callback
        on `progress_task` passed to `async_show_progress(...)` that re-invokes
        `_async_configure(flow_id)` once this task completes. Do NOT call
        `options.async_configure` manually here.
        """
        learned_event = asyncio.Event()
        self._learned_data = {}
        self._learn_error = False

        rx_event: str = self.config_entry.data.get(CONF_RX_EVENT, DEFAULT_RX_EVENT)

        @callback
        def handle_event(event: Event[dict[str, Any]]) -> None:
            data = event.data
            code: str | None = None
            for key in ("code", "value", "raw", "data", "key"):
                if key in data and data[key] is not None:
                    code = str(data[key])
                    break

            if code:
                self._learned_data[CONF_BUTTON_CODE] = code
                if "protocol" in data or "proto" in data:
                    proto = data.get("protocol") or data.get("proto")
                    if proto is not None:
                        self._learned_data[CONF_BUTTON_PROTOCOL] = str(proto)
                if "pulse_length" in data or "pulse" in data:
                    pulse = data.get("pulse_length") or data.get("pulse")
                    if pulse is not None:
                        self._learned_data[CONF_BUTTON_PULSE_LENGTH] = str(pulse)
                self.hass.bus.async_fire(EVENT_LEARNED_CODE, dict(self._learned_data))
                learned_event.set()

        remove_listener = self.hass.bus.async_listen(rx_event, handle_event)
        try:
            await asyncio.wait_for(learned_event.wait(), timeout=LEARNING_TIMEOUT)
        except TimeoutError:
            self._learn_error = True
        finally:
            remove_listener()

    async def async_step_learn_progress(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show progress spinner while listening, then advance on completion."""
        if self._learn_task is None:
            self._learn_task = self.hass.async_create_task(
                self._async_listen_for_rf_code()
            )

        if not self._learn_task.done():
            return self.async_show_progress(
                step_id="learn_progress",
                progress_action="listening_for_rf",
                progress_task=self._learn_task,
            )

        task = self._learn_task
        self._learn_task = None
        if task.cancelled() or self._learn_error:
            return self.async_show_progress_done(next_step_id="learn_timeout")
        return self.async_show_progress_done(next_step_id="learn_success")

    async def async_step_learn_timeout(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Display timeout message and return to main options menu."""
        if user_input is not None:
            return await self.async_step_init()

        return self.async_show_form(
            step_id="learn_timeout",
            data_schema=vol.Schema({}),
            description_placeholders={
                "error": f"No RF code received within {LEARNING_TIMEOUT} seconds."
            },
        )

    async def async_step_learn_success(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Confirm learned RF code and persist entity configuration."""
        if user_input is not None:
            new_options = dict(self.config_entry.options)

            if self._learn_entity is None and self._new_button_name is not None:
                buttons = dict(new_options.get(CONF_BUTTONS, {}))
                slug = _build_unique_slug(self._new_button_name, buttons)
                buttons[slug] = {
                    CONF_BUTTON_NAME: self._new_button_name,
                    CONF_BUTTON_CODE: self._learned_data.get(CONF_BUTTON_CODE, ""),
                    CONF_BUTTON_PROTOCOL: self._learned_data.get(
                        CONF_BUTTON_PROTOCOL, ""
                    ),
                    CONF_BUTTON_PULSE_LENGTH: self._learned_data.get(
                        CONF_BUTTON_PULSE_LENGTH, ""
                    ),
                }
                new_options[CONF_BUTTONS] = buttons
                self._new_button_name = None
                self.hass.config_entries.async_update_entry(
                    self.config_entry, options=new_options
                )
                return await self.async_step_add_another()

            if self._learn_entity:
                prefix, _, slug = self._learn_entity.partition("_")
                if prefix == "btn":
                    buttons = dict(new_options.get(CONF_BUTTONS, {}))
                    if slug in buttons:
                        updated_btn = dict(buttons[slug])
                        updated_btn[CONF_BUTTON_CODE] = self._learned_data.get(
                            CONF_BUTTON_CODE, ""
                        )
                        updated_btn[CONF_BUTTON_PROTOCOL] = self._learned_data.get(
                            CONF_BUTTON_PROTOCOL, ""
                        )
                        updated_btn[CONF_BUTTON_PULSE_LENGTH] = self._learned_data.get(
                            CONF_BUTTON_PULSE_LENGTH, ""
                        )
                        buttons[slug] = updated_btn
                    new_options[CONF_BUTTONS] = buttons
                elif prefix == "sens":
                    sensors = dict(new_options.get(CONF_SENSORS, {}))
                    if slug in sensors:
                        updated_sens = dict(sensors[slug])
                        updated_sens[CONF_SENSOR_STATE_ON_CODE] = (
                            self._learned_data.get(CONF_BUTTON_CODE, "")
                        )
                        sensors[slug] = updated_sens
                    new_options[CONF_SENSORS] = sensors

            self._learn_entity = None
            return self.async_create_entry(title="", data=new_options)

        code_str = self._learned_data.get(CONF_BUTTON_CODE, "Unknown")
        protocol_str = self._learned_data.get(CONF_BUTTON_PROTOCOL) or "raw"
        return self.async_show_form(
            step_id="learn_success",
            data_schema=vol.Schema({}),
            description_placeholders={"code": code_str, "protocol": protocol_str},
        )

    async def async_step_add_button(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Add a new RF button entity."""
        if user_input is not None:
            name = user_input[CONF_BUTTON_NAME].strip()
            code = (user_input.get(CONF_BUTTON_CODE) or "").strip()
            learn_now = user_input.get(CONF_LEARN_CODE_NOW, not bool(code))

            if learn_now:
                self._new_button_name = name
                self._learn_entity = None
                self._learn_task = None
                return await self.async_step_learn_progress()

            new_options = dict(self.config_entry.options)
            buttons = dict(new_options.get(CONF_BUTTONS, {}))
            slug = _build_unique_slug(name, buttons)
            buttons[slug] = {
                CONF_BUTTON_NAME: name,
                CONF_BUTTON_CODE: code,
                CONF_BUTTON_PROTOCOL: "",
                CONF_BUTTON_PULSE_LENGTH: "",
            }
            new_options[CONF_BUTTONS] = buttons
            self.hass.config_entries.async_update_entry(
                self.config_entry, options=new_options
            )
            return await self.async_step_add_another()

        return self.async_show_form(
            step_id="add_button",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_BUTTON_NAME): str,
                    vol.Optional(CONF_BUTTON_CODE): str,
                    vol.Optional(CONF_LEARN_CODE_NOW, default=True): bool,
                }
            ),
        )

    async def async_step_add_another(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Prompt user to rapidly add another button or finish."""
        if user_input is not None:
            if user_input["next_action"] == ACTION_ADD_ANOTHER:
                return await self.async_step_add_button()
            return self.async_create_entry(
                title="", data=dict(self.config_entry.options)
            )

        return self.async_show_form(
            step_id="add_another",
            data_schema=vol.Schema(
                {
                    vol.Required("next_action", default=ACTION_ADD_ANOTHER): vol.In(
                        [ACTION_ADD_ANOTHER, ACTION_FINISH]
                    )
                }
            ),
        )

    async def async_step_add_sensor(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Add a new RF sensor or binary sensor entity."""
        if user_input is not None:
            name = user_input[CONF_SENSOR_NAME].strip()
            sensors = dict(self.config_entry.options.get(CONF_SENSORS, {}))
            slug = _build_unique_slug(name, sensors)

            sensors[slug] = {
                CONF_SENSOR_NAME: name,
                CONF_SENSOR_TYPE: user_input[CONF_SENSOR_TYPE],
                CONF_SENSOR_STATE_ON_CODE: (
                    user_input.get(CONF_SENSOR_STATE_ON_CODE) or ""
                ).strip(),
                CONF_SENSOR_STATE_OFF_CODE: (
                    user_input.get(CONF_SENSOR_STATE_OFF_CODE) or ""
                ).strip(),
                CONF_SENSOR_AUTO_OFF_SEC: user_input.get(CONF_SENSOR_AUTO_OFF_SEC, 0),
            }

            new_options = dict(self.config_entry.options)
            new_options[CONF_SENSORS] = sensors
            return self.async_create_entry(title="", data=new_options)

        sensor_types = {
            SENSOR_TYPE_BINARY: "Binary Sensor (ON/OFF)",
            SENSOR_TYPE_SENSOR: "State Sensor (Receives RF value/state)",
        }

        schema = vol.Schema(
            {
                vol.Required(CONF_SENSOR_NAME): str,
                vol.Required(CONF_SENSOR_TYPE, default=SENSOR_TYPE_BINARY): vol.In(
                    sensor_types
                ),
                vol.Optional(CONF_SENSOR_STATE_ON_CODE): str,
                vol.Optional(CONF_SENSOR_STATE_OFF_CODE): str,
                vol.Optional(CONF_SENSOR_AUTO_OFF_SEC, default=0): vol.All(
                    vol.Coerce(int), vol.Range(min=0)
                ),
            }
        )

        return self.async_show_form(step_id="add_sensor", data_schema=schema)

    async def async_step_delete_entity(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Remove a button or sensor entity from options and the entity registry."""
        entities = self._get_selectable_entities()

        if not entities:
            return self.async_show_form(
                step_id="init",
                data_schema=self._get_init_schema(),
                errors={"base": "no_entities_to_delete"},
            )

        if user_input is not None:
            selected: str = user_input["entity_id"]
            new_options = dict(self.config_entry.options)
            entity_reg = er.async_get(self.hass)
            entry_id = self.config_entry.entry_id

            if selected.startswith("btn_"):
                slug = selected[4:]
                btn_dict = dict(new_options.get(CONF_BUTTONS, {}))
                btn_dict.pop(slug, None)
                new_options[CONF_BUTTONS] = btn_dict

                unique_id = f"{entry_id}_button_{slug}"
                if reg_entity_id := entity_reg.async_get_entity_id(
                    Platform.BUTTON, DOMAIN, unique_id
                ):
                    entity_reg.async_remove(reg_entity_id)

            elif selected.startswith("sens_"):
                slug = selected[5:]
                sens_dict = dict(new_options.get(CONF_SENSORS, {}))
                sens_dict.pop(slug, None)
                new_options[CONF_SENSORS] = sens_dict

                for platform, prefix in (
                    (Platform.BINARY_SENSOR, "binary"),
                    (Platform.SENSOR, "sensor"),
                ):
                    unique_id = f"{entry_id}_{prefix}_{slug}"
                    if reg_entity_id := entity_reg.async_get_entity_id(
                        platform, DOMAIN, unique_id
                    ):
                        entity_reg.async_remove(reg_entity_id)

            return self.async_create_entry(title="", data=new_options)

        return self.async_show_form(
            step_id="delete_entity",
            data_schema=vol.Schema(
                {
                    vol.Required("entity_id"): vol.In(entities),
                }
            ),
        )

    async def async_step_edit_transceiver(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Modify transceiver bridge and retry parameters."""
        if user_input is not None:
            self._edit_retries = user_input.get(CONF_TX_RETRIES, DEFAULT_TX_RETRIES)
            self._edit_delay = user_input.get(CONF_TX_DELAY_MS, DEFAULT_TX_DELAY_MS)

            if user_input[CONF_BRIDGE_SERVICE] == CUSTOM_BRIDGE_OPTION:
                return await self.async_step_custom_options()

            new_data = dict(self.config_entry.data)
            new_data.update(
                {
                    CONF_TX_SERVICE: user_input[CONF_BRIDGE_SERVICE],
                    CONF_RX_EVENT: DEFAULT_RX_EVENT,
                    CONF_TRANSCEIVER_ENTITY: "",
                    CONF_TX_RETRIES: self._edit_retries,
                    CONF_TX_DELAY_MS: self._edit_delay,
                }
            )
            self.hass.config_entries.async_update_entry(
                self.config_entry, data=new_data
            )
            return self.async_create_entry(
                title="", data=dict(self.config_entry.options)
            )

        bridges = _discover_esphome_bridges(self.hass)

        current_tx = self.config_entry.data.get(CONF_TX_SERVICE)
        default_bridge = current_tx if current_tx in bridges else CUSTOM_BRIDGE_OPTION

        return self.async_show_form(
            step_id="edit_transceiver",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_BRIDGE_SERVICE, default=default_bridge
                    ): vol.In(bridges),
                    vol.Optional(
                        CONF_TX_RETRIES,
                        default=self.config_entry.data.get(
                            CONF_TX_RETRIES, DEFAULT_TX_RETRIES
                        ),
                    ): vol.All(vol.Coerce(int), vol.Range(min=1, max=20)),
                    vol.Optional(
                        CONF_TX_DELAY_MS,
                        default=self.config_entry.data.get(
                            CONF_TX_DELAY_MS, DEFAULT_TX_DELAY_MS
                        ),
                    ): vol.All(vol.Coerce(int), vol.Range(min=0, max=2000)),
                }
            ),
        )

    async def async_step_custom_options(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle custom transceiver service and receiver event in options."""
        errors: dict[str, str] = {}
        tx_service = str(self.config_entry.data.get(CONF_TX_SERVICE, "") or "")
        rx_event = str(
            self.config_entry.data.get(CONF_RX_EVENT, DEFAULT_RX_EVENT)
            or DEFAULT_RX_EVENT
        )
        transceiver_entity = str(
            self.config_entry.data.get(CONF_TRANSCEIVER_ENTITY, "") or ""
        )

        if user_input is not None:
            tx_service = user_input[CONF_TX_SERVICE].strip()
            rx_event = user_input[CONF_RX_EVENT].strip() or DEFAULT_RX_EVENT
            transceiver_entity = (user_input.get(CONF_TRANSCEIVER_ENTITY) or "").strip()

            if not _is_valid_service_name(tx_service):
                errors[CONF_TX_SERVICE] = "invalid_service"
            elif tx_service == DEFAULT_TX_SERVICE and not transceiver_entity:
                errors[CONF_TRANSCEIVER_ENTITY] = "missing_transceiver"
            else:
                new_data = dict(self.config_entry.data)
                new_data.update(
                    {
                        CONF_TX_SERVICE: tx_service,
                        CONF_RX_EVENT: rx_event,
                        CONF_TRANSCEIVER_ENTITY: (
                            transceiver_entity
                            if tx_service == DEFAULT_TX_SERVICE
                            else ""
                        ),
                        CONF_TX_RETRIES: self._edit_retries,
                        CONF_TX_DELAY_MS: self._edit_delay,
                    }
                )
                self.hass.config_entries.async_update_entry(
                    self.config_entry, data=new_data
                )
                return self.async_create_entry(
                    title="", data=dict(self.config_entry.options)
                )

        return self.async_show_form(
            step_id="custom_options",
            data_schema=_build_custom_transceiver_schema(
                tx_service=tx_service,
                rx_event=rx_event,
                transceiver_entity=transceiver_entity,
            ),
            errors=errors,
        )
