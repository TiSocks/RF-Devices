<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="custom_components/rf_bridge_devices/brand/dark_logo.png">
    <img alt="RF-Devices Logo" src="custom_components/rf_bridge_devices/brand/logo.png" width="380">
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

**RF-Devices** (`rf_bridge_devices`) lets you organise 433 MHz / Sub-GHz RF remotes, ceiling fans, blinds, garage doors, doorbells, contact sensors, and motion detectors as structured **Devices** in Home Assistant — completely from the UI, with **zero YAML** required in Home Assistant.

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

## Hardware & DIY RF Bridge Build Guide

RF-Devices works with any RF bridge that fires Home Assistant events on receive and exposes a service call on transmit, including:
- **DIY ESP32 + TI CC1101 Sub-GHz Transceiver** *(recommended — exceptional whole-home range, programmable frequency across `315 / 433.92 / 868 / 915 MHz`, and hardware SPI sensitivity)*
- **Sonoff RF Bridge (R1 / R2)** flashed with ESPHome
- **ESP8266 / ESP32 + generic 3-pin `FS1000A` / `SYN115` (TX) & `SRX882` / `SYN480R` (RX)** 433.92 MHz OOK modules
- **Broadlink RM4 Pro / `remote.send_command`** transceivers (via Custom Transceiver mode)

---

### Recommended DIY Bridge: Parts List (Bill of Materials)

You can build a high-power, long-range Sub-GHz RF transceiver bridge for under \$15 AUD / \$10 USD with zero soldering required:

| Qty | Component | Recommended Spec / Notes |
| :---: | :--- | :--- |
| **1×** | **ESP32 Development Board** | Standard `ESP-WROOM-32` (`ESP32-DevKitC` / `NodeMCU-32S`, 30-pin or 38-pin, USB-C or Micro-USB). Uses hardware RMT + VSPI. |
| **1×** | **TI CC1101 Transceiver Module (433 MHz)** | Ebyte `E07-M1101D-SMA` (with external quarter-wave whip antenna for maximum range) or standard 8-pin `CC1101 433 MHz` module with coiled spring antenna. *(Pick an `868/915 MHz` or `315 MHz` tuned module if your appliances use those bands.)* |
| **8×** | **Female-to-Female DuPont Jumper Wires** | `10–15 cm` ribbon jumpers for direct pin header connection (or hookup wire on perfboard). |
| **1×** | **10 µF – 100 µF Decoupling Capacitor** *(Optional)* | Placed across `3V3` and `GND` near the CC1101 header to smooth peak current spikes during multi-frame TX bursts. |
| **1×** | **5V USB Power Adapter + Cable + Enclosure** | Standard `5V ≥1A` USB wall adapter and a small vented ABS/3D-printed project box. |

> **⚠️ IMPORTANT — 3.3V ONLY!**  
> Connect the CC1101 `VCC` pin strictly to the ESP32's **`3V3`** pin — **never** to `5V` / `VIN`. Applying 5V directly to a bare CC1101 module will permanently damage the transceiver IC.

---

### ESP32 ↔ TI CC1101 Wiring Pinout

| CC1101 Pin | Function | ESP32 GPIO | Notes |
| :--- | :--- | :--- | :--- |
| **VCC** | `3.3V` Power | **`3V3`** | **3.3V DC only** (do not connect to `5V`/`VIN`) |
| **GND** | Ground | **`GND`** | Common ground |
| **SCK / SCLK** | SPI Clock | **`GPIO18`** | Hardware VSPI `CLK` |
| **MISO / SO** | SPI MISO | **`GPIO19`** | Hardware VSPI `MISO` |
| **MOSI / SI** | SPI MOSI | **`GPIO23`** | Hardware VSPI `MOSI` |
| **CSN / CS** | SPI Chip Select | **`GPIO5`** | Hardware VSPI `CS` |
| **GDO0** | Raw TX Modulation Input | **`GPIO4`** | Driven by ESP32 RMT `remote_transmitter` |
| **GDO2** | Raw RX Demodulated Output | **`GPIO2`** | Read by ESP32 RMT `remote_receiver` |

---

### Complete Sanitized ESPHome RF Bridge Code

A ready-to-flash configuration is provided in [`examples/esphome_rfbridge433.yaml`](examples/esphome_rfbridge433.yaml) (and shown below).

#### 1. Add Placeholders to ESPHome `secrets.yaml`

In **ESPHome Device Builder** -> **Secrets** (`secrets.yaml`), ensure you have entries for your Wi-Fi and API encryption key:

```yaml
rf_api_encryption_key: "REPLACE_WITH_32_BYTE_BASE64_ESPHOME_API_KEY"
wifi_ssid: "Your_WiFi_SSID"
wifi_password: "Your_WiFi_Password"
rf_fallback_ap_password: "Fallback_Hotspot_Password"
```

#### 2. Flash `rfbridge433.yaml` to Your ESP32

```yaml
esphome:
  name: rfbridge433
  friendly_name: RFBridge433

esp32:
  variant: esp32
  framework:
    type: esp-idf

logger:

api:
  encryption:
    key: !secret rf_api_encryption_key
  services:
    # Universal Raw Transmit Service — auto-detected by RF-Devices (*_send_raw_rf)
    - service: send_raw_rf
      variables:
        code: int[]
        retries: int
        delay_ms: int
      then:
        - repeat:
            count: !lambda "return retries;"
            then:
              - remote_transmitter.transmit_raw:
                  code: !lambda "return std::vector<int32_t>(code.begin(), code.end());"
              - delay: !lambda "return delay_ms;"

ota:
  - platform: esphome

wifi:
  ssid: !secret wifi_ssid
  password: !secret wifi_password
  ap:
    ssid: "RFBridge433 Fallback Hotspot"
    password: !secret rf_fallback_ap_password

captive_portal:

# Hardware VSPI bus connected to the TI CC1101 module
spi:
  clk_pin: GPIO18
  miso_pin: GPIO19
  mosi_pin: GPIO23

# TI CC1101 Sub-GHz transceiver (supports 315 / 433.92 / 868 / 915 MHz)
cc1101:
  cs_pin: GPIO5
  frequency: 433.92MHz

# RMT Transmitter with automatic half-duplex CC1101 TX -> RX switching
remote_transmitter:
  pin: GPIO4  # Wired to CC1101 GDO0
  carrier_duty_percent: 100%
  rmt_symbols: 320
  on_transmit:
    then:
      - cc1101.begin_tx:
  on_complete:
    then:
      - cc1101.begin_rx:

# RMT Receiver for universal raw OOK/ASK pulse capture
remote_receiver:
  pin: GPIO2  # Wired to CC1101 GDO2
  dump: raw
  on_raw:
    then:
      # Noise gate: ignore short (<20-edge) ambient 433 MHz static bursts
      - if:
          condition:
            lambda: "return x.size() > 20;"
          then:
            - homeassistant.event:
                event: esphome.rf_code_received
                data:
                  protocol: "raw"
                  code: !lambda |-
                    std::string res = "[";
                    for (size_t i = 0; i < x.size(); i++) {
                      res += std::to_string(x[i]);
                      if (i < x.size() - 1) res += ", ";
                    }
                    res += "]";
                    return res;
```

#### How the Bridge Architecture Works
1. **Auto-Discovery (`*_send_raw_rf`)**: Naming the ESPHome API service `send_raw_rf` registers `esphome.<node_name>_send_raw_rf` in Home Assistant, which **RF-Devices** discovers automatically during setup.
2. **Half-Duplex CC1101 Switching**: Because a single CC1101 shares one antenna between receive and transmit, `on_transmit` switches the radio into TX (`cc1101.begin_tx`), transmits the signed microsecond pulse array (`[+high_us, -low_us, ...]`) via ESP32 hardware RMT (`rmt_symbols: 320` handles long ceiling-fan & awning frames), and `on_complete` immediately returns the CC1101 to continuous RX (`cc1101.begin_rx`).
3. **RF Static Noise Gate (`x.size() > 20`)**: Unfiltered 433 MHz receivers constantly output random 1–5 edge noise spikes. Requiring `> 20` transitions filters out ambient RF static at the edge so your Home Assistant event bus stays completely quiet until a real remote or sensor transmits.
4. **Using Separate 3-Pin TX/RX Modules Instead of CC1101**: If you use standalone 3-pin OOK modules (such as `SYN115`/`FS1000A` TX + `SRX882` RX) or a **Sonoff RF Bridge**, simply omit the `spi:`, `cc1101:`, and `on_transmit:`/`on_complete:` blocks and set `remote_transmitter.pin` and `remote_receiver.pin` to your board's TX/RX GPIOs.

---

## Installation

### Option 1: HACS (Recommended)

1. Click the badge above or open **HACS** in Home Assistant.
2. Search for **RF-Devices** under **Integrations** and click **Download**.
3. Restart Home Assistant.

### Option 2: Manual Installation

1. Download the latest release archive from [GitHub Releases](https://github.com/TiSocks/RF-Devices/releases).
2. Copy the `custom_components/rf_bridge_devices` folder into your Home Assistant `<config>/custom_components/rf_bridge_devices` directory.
3. Restart Home Assistant.

---

## UI Configuration & Rapid-Fire Learning

### 1. Create a Virtual RF Device

1. Go to **Settings -> Devices & Services -> Add Integration**.
2. Search for **RF-Devices**.
3. Enter a **Device Name** (for example, `Lounge Ceiling Fan`), pick your auto-detected **ESPHome RF Bridge** (or choose `Custom` to specify a TX service, optional `remote.*` transceiver entity when using `remote.send_command`, and RX event), and adjust **Transmission Retries** (default `3`) and **Delay Between Retries** (default `15 ms`).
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

To inspect or share your configured buttons, sensors, and transceiver parameters (learned RF codes are automatically redacted as `**REDACTED**` for safe sharing in issues):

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

## Migrating from `v2.0.x` (`rf_devices`) or `v1.x` (`rf_entities`) to `RF-Devices` (`rf_bridge_devices` v2.1.0+)

Version `2.0.3` renamed the integration domain and folder from `rf_devices` (`custom_components/rf_devices`) to `rf_bridge_devices` (`custom_components/rf_bridge_devices`) for the HACS Default Store (following the earlier `v2.0.0` rename from `rf_entities`). Starting in **`v2.1.0`**, **RF-Devices** includes a built-in **one-click lossless migration wizard**:

1. **Install or update RF-Devices `v2.1.0+`** from HACS and restart Home Assistant. **Do not delete** your existing `rf_entities` or `rf_devices` entries beforehand.
2. Go to **Settings -> Devices & Services -> Add Integration -> RF-Devices** (or click **Configure** on the auto-discovered **RF-Devices** card if one appears).
3. RF-Devices automatically detects your existing `rf_entities` and `rf_devices` configurations and presents **Migrate Existing RF Devices**. Leave **Migrate all existing RF devices (Recommended)** selected and click **Submit**.
4. All virtual devices, learned RF codes, buttons, sensors, exact `entity_id`s, areas, icons, labels, and automations are migrated in place to `rf_bridge_devices`, and the old legacy config entries are removed automatically.
5. Delete any leftover `<config>/custom_components/rf_devices/` or `<config>/custom_components/rf_entities/` folder if previously installed manually, and update any custom automations listening for `rf_entities_learned_code` or `rf_devices_learned_code` to `rf_bridge_devices_learned_code`.

---

## License

Released under the [MIT License](LICENSE). Copyright (c) 2026 TiSocks.
