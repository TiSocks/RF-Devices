# Changelog

All notable changes to **RF-Devices** are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [2.1.0] - 2026-12-19

### Added
- **In-Place Legacy Migration Wizard (`rf_entities` & `rf_devices` -> `rf_bridge_devices`)**: Added one-click lossless migration in `ConfigFlow` (`async_step_migrate` + `async_step_import`) and automatic discovery (`async_setup` + `async_step_integration_discovery`) when existing `rf_entities` (`v1.x`) or `rf_devices` (`v2.0.0`–`v2.0.2`) config entries are present.
- Preserves existing `entity_id`s, learned RF codes, protocols, pulse lengths, transceiver settings, `device_id`s, areas, icons, labels, custom names, and recorder history across both Home Assistant `2024.8`–`2026.7` and `2026.8+`, unloads any still-loaded legacy entries safely before migrating entities and devices, and removes stale legacy config entries automatically.

## [2.0.3] - 2026-12-18

### Changed
- **Breaking (Domain & Folder Rename)**: Renamed integration domain and directory from `rf_devices` (`custom_components/rf_devices/`) to `rf_bridge_devices` (`custom_components/rf_bridge_devices/`) and updated the learned-code bus event to `rf_bridge_devices_learned_code` to avoid a folder collision with another HACS submission (`hacs/default#11347`).
- **Upgrade Note for Existing v2.0.x Installs**: Existing `v2.0.0`–`v2.0.2` installations using the `rf_devices` domain will need to remove the old `rf_devices` integration entry (and `<config>/custom_components/rf_devices/` directory if present) and re-add their devices after upgrading to `v2.0.3`. Entity `unique_id` formats (`<entry_id>_button_<slug>`, `<entry_id>_binary_<slug>`, `<entry_id>_sensor_<slug>`) are unchanged.

## [2.0.2] - 2026-12-09

### Fixed
- Added a `remote` domain `EntitySelector` (`transceiver_entity`) to both the `Custom` config flow step and the `custom_options` options flow step, with `missing_transceiver` validation when `remote.send_command` is selected and automatic cleanup when switching back to an ESPHome bridge.
- Raised `ServiceValidationError` (for missing learned code, invalid `tx_service` format, or missing `remote` transceiver entity) and `HomeAssistantError` (for failed transmit service calls) in `RFButtonEntity.async_press` instead of logging and silently returning, with full translated exception messages in `strings.json` and `translations/en.json`.

### Security
- Redacted `code`, `state_on_code`, and `state_off_code` values in `async_get_config_entry_diagnostics` using Home Assistant's `async_redact_data` helper so fixed RF codes are not exposed in downloaded diagnostics.

## [2.0.1] - 2026-11-30

### Documentation
- Expanded `README.md` with a complete DIY ESP32 + TI CC1101 RF Bridge hardware guide, parts list (Bill of Materials), 3.3V safety warning, pin-by-pin wiring table, inline sanitized ESPHome configuration + `secrets.yaml` template, and half-duplex RMT/noise-gate architecture notes.
- Updated `examples/esphome_rfbridge433.yaml` comments and made ESP32 rev 3.1 IRAM settings opt-in so standard ESP32 DevKit v1 boards boot out-of-the-box, with zero personal or sensitive data.

## [2.0.0] - 2026-11-30

### Added
- Renamed and restructured integration into **RF-Devices** (`custom_components/rf_devices/`) for HACS Default Store compatibility.
- Added MIT `LICENSE` (`Copyright (c) 2026 TiSocks`).
- Added `diagnostics.py` (`async_get_config_entry_diagnostics`) to export structured config entry data, options, and entity counts from the Home Assistant UI.
- Added `strings.json`, synchronized `translations/en.json` (including `options.error` and entity `state_attributes` translations), and `icons.json` (`mdi:remote`, `mdi:access-point`, `mdi:access-point-off`, `mdi:radio-tower`).
- Added automated GitHub Actions workflows:
  - `.github/workflows/validate.yml` running `hassfest`, `hacs/action`, `ruff`, version/translation sync checks, and `pytest`.
  - `.github/workflows/release.yml` enforcing strict pre-tag parity across the Git tag, `manifest.json`, and `CHANGELOG.md` before publishing GitHub Releases.
- Added unit test suite (`tests/test_init.py`, `tests/test_config_flow.py`, `tests/test_entities.py`, `tests/test_diagnostics.py`) and `pyproject.toml`.

### Changed
- **Breaking (Domain Rename)**: Integration domain changed from `rf_entities` to `rf_devices`, learned code event renamed to `rf_devices_learned_code`, default device name updated to `"RF Device"`, and device manufacturer updated to `"RF-Devices"`. Deterministic entity unique IDs (`<entry_id>_button_<slug>`, `<entry_id>_binary_<slug>`, `<entry_id>_sensor_<slug>`) are preserved.
- Updated `DeviceInfo` imports across `button.py`, `binary_sensor.py`, and `sensor.py` to `homeassistant.helpers.device_registry.DeviceInfo`.
- Updated `hacs.json` minimum Home Assistant version to `2024.8.0`.
- Lowered per-press button transmission log verbosity from `INFO` to `DEBUG` and moved `json` imports to module top.

### Fixed
- Fixed Home Assistant 2024.8+ `async_show_progress` compliance in `OptionsFlow` by passing `progress_task=self._learn_task` and letting Home Assistant's `FlowManager` `done_callback` advance the flow cleanly without duplicate `async_configure` calls.
- Fixed entity deletion in `OptionsFlow` (`delete_entity`) so removed buttons and sensors are immediately purged from Home Assistant's `entity_registry` instead of remaining as orphaned `unavailable` entities.
- Unified slug generation across `add_button` and `add_sensor` using `homeassistant.util.slugify` with automatic suffix deduplication (`_2`, `_3`, ...).
- Fixed `RFBinarySensorEntity` teardown to cancel pending `_cancel_auto_off` timers inside `async_will_remove_from_hass`.
- Fixed empty-entity options menu fallback so the action selector remains interactive when displaying `no_entities_to_delete`.

### Removed
- Removed `.github/workflows/update_version.yml` post-release commit mutation workflow that caused tag archives to ship with stale `manifest.json` versions.
- Removed legacy root development scratch scripts and invalid JPEG-disguised-as-PNG icon files.
- Removed unused imports and dead service schemas from `__init__.py` and `const.py`, and ensured `hass.data[DOMAIN]` is popped cleanly when the last config entry unloads.

## [1.4.4] - 2026-06-26

### Fixed
- Updated GitHub Actions permissions and `manifest.json` version synchronization for `v1.4.4`.
- Added `.gitignore` for Python caches and local virtual environments.

## [1.4.3] - 2026-06-26

### Changed
- Updated `manifest.json` metadata, documentation README, and rapid-fire button learning workflow from the `v1.4.x` series.
- Added ESPHome CC1101 raw RF bridge example configuration (`examples/esphome_rfbridge433.yaml`).

## [1.0.0] - 2026-06-26

### Added
- Initial release of Universal RF Entities (`rf_entities`) with UI `ConfigFlow`/`OptionsFlow`, virtual RF buttons, binary sensors, and state sensors for ESPHome and `remote.send_command` RF bridges.
