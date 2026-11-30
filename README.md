<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="custom_components/rf_devices/brand/dark_logo.png">
    <img alt="RF-Devices Logo" src="custom_components/rf_devices/brand/logo.png" width="380">
  </picture>
</p>

<h1 align="center">RF-Devices for Home Assistant</h1>

<p align="center">
  Turn any ESPHome 433/315/868 MHz RF transceiver (Sonoff RF Bridge, ESP32 + CC1101, or custom receiver/transmitter) into clean, UI-managed virtual Home Assistant devices with rapid-fire remote learning.
</p>

<p align="center">
  <a href="https://github.com/hacs/integration"><img src="https://img.shields.io/badge/HACS-Default-41BDF5.svg" alt="HACS Default"></a>
  <a href="https://github.com/TiSocks/RF-Devices/actions/workflows/validate.yml"><img src="https://github.com/TiSocks/RF-Devices/actions/workflows/validate.yml/badge.svg" alt="Validate (Hassfest & HACS)"></a>
  <a href="https://github.com/TiSocks/RF-Devices/releases"><img src="https://img.shields.io/github/v/release/TiSocks/RF-Devices" alt="GitHub Release"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/TiSocks/RF-Devices" alt="MIT License"></a>
</p>

<p align="center">
  <a href="https://my.home-assistant.io/redirect/hacs_repository/?owner=TiSocks&repository=RF-Devices&category=integration">
    <img src="https://my.home-assistant.io/badges/hacs_repository.svg" alt="Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.">
  </a>
</p>

---

## Overview

**RF-Devices** (`rf_devices`) lets you organise 433 MHz / Sub-GHz RF remotes, ceiling fans, blinds, garage doors, doorbells, contact sensors, and motion detectors as structured **Devices** in Home Assistant — completely from the UI, with **zero YAML** required in Home Assistant.

Instead of scattering raw pulse arrays across scripts and automations, each physical appliance (for example, *Bedroom Ceiling Fan* or *Driveway Gate*) becomes its own Home Assistant Device with dedicated UI-manageable entities (`button`, `binary_sensor`, and `sensor`), deterministic `unique_id`s, icons, areas, labels, and diagnostics.

## Key Features

- **Automatic ESPHome Bridge Discovery**: Automatically detects any ESPHome node exposing a `*_send_raw_rf` service (such as `esphome.rfbridge433_send_raw_rf`) while also supporting custom TX services (`remote.send_command`, MQTT/script wrappers) and custom RX event topics.
- **Rapid-Fire Remote Cloning Wizard**: Add a button, leave **Learn RF Code Now** ticked, press your physical remote button once, and immediately loop into **Add Another Button** to clone an entire multi-button remote in under a minute.
- **Three Native Entity Platforms**:
  - **Buttons (`button`)**: Transmit raw pulse arrays (`[350, -700, ...]`), integer codes, protocol/pulse-length tuples, or arbitrary JSON service payloads with configurable retry count and inter-frame delay (`ms`).
  - **Binary Sensors (`binary_sensor`)**: Match separate `ON` and `OFF` RF codes, or configure an **Auto-Off Delay** (seconds) for single-code motion detectors and doorbells.
  - **State Sensors (`sensor`)**: Track mapped `on`/`off` codes or expose incoming RF payloads directly with `last_code`, `last_protocol`, and `last_pulse_length` state attributes.
- **Clean Entity Lifecycle & Diagnostics**: Deleting a button or sensor from **Configure** automatically removes its entry from Home Assistant's Entity Registry (no orphaned `unavailable` entities), and built-in **Download Diagnostics** exports your device configuration for easy backup or troubleshooting.

---

## Hardware & ESPHome Setup

RF-Devices works with any RF bridge that fires Home Assistant events on receive and exposes a service call on transmit, including:
- **ESP32 + TI CC1101 Sub-GHz Transceiver** *(recommended for superior sensitivity, configurable frequency, and long range)*
- **Sonoff RF Bridge (R1 / R2)** flashed with ESPHome
- **ESP8266 / ESP32 + generic SYN115 / SYN480R / FS1000A / SRX882** 433.92 MHz modules
- **Broadlink / `remote.send_command`** transceivers (via Custom Transceiver mode)

### Ready-to-Flash ESPHome Configuration

A complete, noise-filtered ESP32 + CC1101 configuration is included in [`examples/esphome_rfbridge433.yaml`](examples/esphome_rfbridge433.yaml):

1. Create a new device in **ESPHome Device Builder** (for example, `rfbridge433`).
2. Copy the contents of [`examples/esphome_rfbridge433.yaml`](examples/esphome_rfbridge433.yaml) and set your GPIO pins (`SPI` + `GDO0` TX / `GDO2` RX).
3. The example configuration automatically:
   - Exposes `esphome.<node_name>_send_raw_rf` accepting `code` (`int[]`), `retries` (`int`), and `delay_ms` (`int`).
   - Filters out short 433 MHz static bursts (`x.size() > 20`) and publishes clean raw pulse arrays to `esphome.rf_code_received`.
4. Flash your ESPHome device and ensure it is connected in **Settings -> Devices & Services -> ESPHome**.

---

## Installation

### Option 1: HACS (Recommended)

1. Click the badge above or open **HACS** in Home Assistant.
2. Search for **RF-Devices** under **Integrations** and click **Download**.
3. Restart Home Assistant.

### Option 2: Manual Installation

1. Download the latest release archive from [GitHub Releases](https://github.com/TiSocks/RF-Devices/releases).
2. Copy the `custom_components/rf_devices` folder into your Home Assistant `<config>/custom_components/rf_devices` directory.
3. Restart Home Assistant.

---

## UI Configuration & Rapid-Fire Learning

### 1. Create a Virtual RF Device

1. Go to **Settings -> Devices & Services -> Add Integration**.
2. Search for **RF-Devices**.
3. Enter a **Device Name** (for example, `Lounge Ceiling Fan`), pick your auto-detected **ESPHome RF Bridge** (or choose `Custom` to specify any Home Assistant TX service and RX event), and adjust **Transmission Retries** (default `3`) and **Delay Between Retries** (default `15 ms`).
4. Click **Submit**. You can add as many virtual RF Devices as you have physical RF appliances.

### 2. Clone Remote Buttons (Rapid-Fire Wizard)

1. On your RF-Devices entry, click **Configure** -> **Add Button Entity**.
2. Enter a **Button Name** (for example, `Light Toggle` or `Fan Speed 2`) and keep **Learn RF Code Now** enabled.
3. Click **Submit** — Home Assistant displays a live listening spinner for up to 30 seconds.
4. Press the button on your physical RF remote. Once captured, review the code preview and click **Submit** to save.
5. Select **Add Another Button** to immediately learn the next key on your remote, or **Finish and Close** when done.

### 3. Add RF Binary Sensors & State Sensors

1. Click **Configure** -> **Add Sensor Entity**.
2. Choose **Binary Sensor (ON/OFF)** (ideal for door/window reed switches with distinct open/close codes, or PIR motion sensors/doorbells using **Auto-Off Delay**) or **State Sensor**.
3. You can either paste known RF codes directly or leave the code blank and select **Learn RF Code (Recommended)** from the options menu to capture the signal over the air.

---

## Diagnostics

To inspect or share your configured buttons, sensors, and transceiver parameters:

1. Navigate to **Settings -> Devices & Services -> RF-Devices**.
2. Click the three-dot menu next to your device entry and select **Download diagnostics**.

---

## Troubleshooting

| Symptom | Cause & Resolution |
| :--- | :--- |
| **Bridge not listed in "Detected ESPHome RF Bridge"** | Ensure your ESPHome node is online, added to Home Assistant's ESPHome integration, and defines an API service ending in `_send_raw_rf` (see [`examples/esphome_rfbridge433.yaml`](examples/esphome_rfbridge433.yaml)). Alternatively, select `Custom` and enter your `domain.service` manually. |
| **Learning times out after 30 seconds** | Open **Developer Tools -> Events**, subscribe to `esphome.rf_code_received` (or your custom RX event), and press your remote. Verify `GDO2`/receiver wiring, 433.92 MHz frequency tuning, and that your remote uses amplitude/OOK modulation supported by `remote_receiver`. |
| **Learning captures background noise immediately** | 433 MHz receivers pick up ambient RF static if unfiltered. Add the `x.size() > 20` edge-count filter shown in [`examples/esphome_rfbridge433.yaml`](examples/esphome_rfbridge433.yaml) so only genuine packet frames are forwarded to Home Assistant. |
| **Physical device responds intermittently to button presses** | Increase **Transmission Retries** from `3` to `5`–`8` or adjust **Delay Between Retries (ms)** via **Configure -> Edit Transceiver Settings**. |

---

## Migrating from `UniversalRFEntities` (`rf_entities` v1.x) to `RF-Devices` (`rf_devices` v2.0.0)

Version `2.0.0` renames the integration from **Universal RF Entities** (`custom_components/rf_entities`, domain `rf_entities`) to **RF-Devices** (`custom_components/rf_devices`, domain `rf_devices`) for HACS Default Store submission:

1. **Before removing `v1.x`**, record your existing button/sensor names and RF codes (from `<config>/.storage/core.config_entries` under `"domain": "rf_entities"`).
2. Remove the legacy **Universal RF Entities** config entries in **Settings -> Devices & Services**, uninstall the old custom repository in HACS, delete `<config>/custom_components/rf_entities/` if still present, and install **RF-Devices** `v2.0.0`.
3. Recreate your devices via **Add Integration -> RF-Devices** (or, for advanced users migrating `.storage/core.config_entries` while Home Assistant is stopped, changing `"domain": "rf_entities"` to `"domain": "rf_devices"` preserves all entity `unique_id` formats: `<entry_id>_button_<slug>`, `<entry_id>_binary_<slug>`, and `<entry_id>_sensor_<slug>`).
4. Update any custom automations listening for `rf_entities_learned_code` to `rf_devices_learned_code`.

---

## License

Released under the [MIT License](LICENSE). Copyright (c) 2026 TiSocks.
