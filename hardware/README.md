# Hardware Architecture Overview

This directory contains the complete hardware specifications, wiring diagrams, pin mappings, and Bills of Materials (BOM) for all physical devices in the **ESP32-C3 Desktop AI Bot** system.

## Subfolders

1. [`bot/`](bot/README.md) — **Desktop AI Bot Unit** ([Pin Diagram](bot/bot_pin_diagram.png))
   - MCU: **ESP32-C3 Super Mini (`HW-466AB`)**
   - Display: **0.96" 128×64 OLED (`SSD1306`, 7-pin SPI/I2C module — wired in 4-wire Hardware SPI mode by default)**
   - Microphone: **INMP441** I2S digital MEMS microphone (round 6-pin breakout)
   - Push-to-Talk: Onboard `BOOT` button (`GPIO9`) after boot, or optional external switch if reconfigured

2. [`esp_light_control/`](esp_light_control/README.md) — **Smart-Home Light / Appliance Controller** ([Pin Diagram](esp_light_control/light_control_pin_diagram.png))
   - MCU: **ESP8266** (NodeMCU v2/v3 ESP-12E or Wemos D1 Mini)
   - Output stage: **4-Channel Relay Module** (5V opto-isolated, Active-LOW)
   - Controls up to 4 independent lights or appliances over Wi-Fi from the PC server

3. [`bluetooth_speaker/`](bluetooth_speaker/README.md) — **Audio Output Speaker Unit**
   - Homemade or standalone Bluetooth speaker paired directly to the Windows PC
   - Plays AI TTS speech, music (Spotify/YouTube), alarms, timers, and reminders

## System Hardware Topology

```text
[ESP32-C3 Bot: INMP441 + 7-Pin SPI OLED] <--- Wi-Fi (LAN) ---> [PC Host Server] <--- Wi-Fi (LAN) ---> [ESP8266 + 4CH Relay]
                                                                      |
                                                                  Bluetooth
                                                                      v
                                                            [Bluetooth Speaker]
```

## General Safety Notes
- **3.3V Logic Only on MCUs**: Both the ESP32-C3 and ESP8266 operate at **3.3V** GPIO logic. Never connect 5V directly to GPIO, SPI/I2C, or INMP441 `VDD` pins.
- **USB-C / 5V Power**: Power the ESP32-C3 via USB-C (5V). Power the ESP8266 + 4-channel relay coils from a stable **5V ≥ 1A** supply.
- **AC Mains Isolation**: When wiring AC lights to the 4-channel relay outputs, isolate all high-voltage terminals inside a non-conductive enclosure and never touch live terminals while powered.
