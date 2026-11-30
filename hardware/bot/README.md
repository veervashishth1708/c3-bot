# Desktop Bot Hardware — ESP32-C3 Super Mini (`HW-466AB`) + 7-Pin OLED + MAX4466

This folder documents the exact hardware wiring, pin allocation, and specifications verified against your components:
- **ESP32-C3 Super Mini (`HW-466AB`)**
- **0.96" 128×64 7-Pin SPI/I2C OLED Display (`SSD1306`, Blue PCB)**
- **MAX4466 Electret Microphone Sensor with Adjustable Gain** (Purple PCB)

---

## 1. Verified Bill of Materials (BOM)

| Qty | Component | Exact Module Details |
| :-: | :--- | :--- |
| 1 | **ESP32-C3 Super Mini (`HW-466AB`)** | 16-pin board (`GPIO0–4, 3V3, GND, 5V` on left; `GPIO21, 20, 10, 9, 8, 7, 6, 5` on right), USB-C, onboard `BOOT` (`GPIO9`), `RST`, blue LED (`GPIO8`) |
| 1 | **0.96" 128×64 7-Pin OLED (`SSD1306`)** | 7-pin header: `GND, VCC, D0, D1, RES, DC, CS` (ships configured for **4-wire SPI** by default; faster refresh for animations) |
| 1 | **MAX4466 Electret Microphone Module** | 3-pin header: `VCC, GND, OUT` — with rear adjustable gain trimmer (2.4V–5.5V supply) |
| 1 | **USB-C Data Cable + 5V Supply / PC USB** | Power & firmware flashing |
| — | **Breadboard & Jumper Wires** | Keep wiring neat and short (< 10 cm) |

---

## 2. Pinout & Connection Table (4-Wire Hardware SPI + Analog ADC)

Using **4-wire Hardware SPI (`FSPI`)** for the 7-pin OLED gives maximum frame rate with zero PCB modifications. The **MAX4466** microphone requires only **one ADC pin** (`GPIO3`), leaving `GPIO4` and `GPIO5` completely free.

### A. 7-Pin 0.96" OLED (`SSD1306`) → ESP32-C3 (`HW-466AB`)

| OLED Pin | Function (4-Wire SPI) | ESP32-C3 Pin | Notes |
| :--- | :--- | :--- | :--- |
| `GND` | Ground | `GND` | Common ground |
| `VCC` | Power | `3V3` | Use `3V3` to match 3.3V SPI logic |
| `D0` | `SCK` (SPI Clock) | `GPIO6` | Native ESP32-C3 `FSPI` clock (`FSPICLK`) |
| `D1` | `MOSI` (SPI Data) | `GPIO7` | Native ESP32-C3 `FSPI` data (`FSPID`) |
| `RES` | Reset | `GPIO0` | Hardware display reset |
| `DC` | Data / Command | `GPIO1` | Selects command vs pixel data |
| `CS` | Chip Select | `GPIO10` | Native ESP32-C3 `FSPI` CS (`FSPICS0`) |

### B. MAX4466 Electret Microphone Module → ESP32-C3 (`HW-466AB`)

| MAX4466 Pin | Function | ESP32-C3 / Rail | Notes |
| :--- | :--- | :--- | :--- |
| `VCC` | Power (2.4V–5.5V) | `3V3` | Connect to `3V3` on ESP32-C3 (DC bias will be ~1.65V, perfect for ADC) |
| `GND` | Ground | `GND` | Common ground rail |
| `OUT` | Analog Audio Out | `GPIO3` | `ADC1_CH3` — 12-bit ADC sampled at 16 kHz |

> **Gain Adjustment**: The MAX4466 module has a small potentiometer (trimmer) on the back.
> - Turn **clockwise** to increase gain/sensitivity (best for normal room voice).
> - Turn **counter-clockwise** if speech is clipping or too loud.
> - Default factory setting is usually ~mid-point (25x gain), which works well out of the box.

### C. Push-to-Talk (PTT) & Built-in Board Features

| Feature | ESP32-C3 Pin | Notes |
| :--- | :--- | :--- |
| Onboard `BOOT` Button | `GPIO9` | Active-LOW (`INPUT_PULLUP`); used as PTT button **after boot** (zero extra wiring) |
| Onboard Blue LED | `GPIO8` | Active-LOW status indicator (lights up during voice recording) |
| Free / Unused GPIOs | `GPIO2`, `GPIO4`, `GPIO5`, `GPIO20`, `GPIO21` | Left free for expansions |

---

## 3. Physical Layout & Wiring Diagram (`HW-466AB`)

![ESP32-C3 Desktop AI Bot Pin & Wiring Diagram](bot_pin_diagram.png)

Pin order matches your **ESP32-C3 Super Mini (`HW-466AB`)** header orientation (ceramic antenna at top, USB-C at bottom):

```text
                       [ Ceramic Antenna ]
     +--- Left Header ---+             +--- Right Header ---+
     | GPIO0  (OLED RES) |             | GPIO21 (Free)      |
     | GPIO1  (OLED DC)  |             | GPIO20 (Free)      |
     | GPIO2  (Free)     |             | GPIO10 (OLED CS)   |
     | GPIO3  (MIC OUT)  | <---------+ | GPIO9  (BOOT/PTT)  |
     | GPIO4  (Free)     |           | | GPIO8  (Board LED) |
     | 3V3    (Power Rail)---+       | | GPIO7  (OLED D1)   |
     | GND    (Ground Rail)--+--+    | | GPIO6  (OLED D0)   |
     | 5V     (USB VBUS) |   |  |    | | GPIO5  (Free)      |
     +-------------------+   |  |    | +--------------------+
           [ USB-C ]         |  |    |
                             |  |    |
  7-Pin OLED (4-Wire SPI)    |  |    |      MAX4466 Microphone
  +---------------------+    |  |    |      +------------------+
  | GND  --------------------+--+    +----> | OUT (Analog Out) |
  | VCC  --------------------+       +----> | GND              |
  | D0   --> GPIO6      |            +----> | VCC (3.3V)       |
  | D1   --> GPIO7      |                   +------------------+
  | RES  --> GPIO0      |
  | DC   --> GPIO1      |
  | CS   --> GPIO10     |
  +---------------------+
```

---

## 4. `HW-466AB` Pin Allocation Summary

| GPIO | Assigned Role | Direction | Type / Function |
| :--- | :--- | :--- | :--- |
| `GPIO0` | `OLED_RES` | Output | Digital Reset for SSD1306 |
| `GPIO1` | `OLED_DC` | Output | Data / Command selector |
| `GPIO2` | *Unused* | — | Free |
| `GPIO3` | `MIC_OUT` | Input | **ADC1_CH3** (MAX4466 Analog Audio) |
| `GPIO4` | *Unused* | — | Free |
| `GPIO5` | *Unused* | — | Free |
| `GPIO6` | `OLED_D0` | Output | Hardware FSPI Clock (`FSPICLK`) |
| `GPIO7` | `OLED_D1` | Output | Hardware FSPI MOSI (`FSPID`) |
| `GPIO8` | Built-in LED | Output | Active-LOW status LED |
| `GPIO9` | Built-in BOOT | Input | Active-LOW Push-to-Talk (PTT) |
| `GPIO10` | `OLED_CS` | Output | Hardware FSPI Chip Select (`FSPICS0`) |

---

## 5. Power & Assembly Tips
1. **Common 3.3V & GND**: Both the 7-pin OLED (`VCC`) and MAX4466 (`VCC`) share the `3V3` and `GND` pins on the `HW-466AB` (use a breadboard power rail).
2. **Clean Audio**: Keep the wire from MAX4466 `OUT` to `GPIO3` as short as possible to prevent ambient electrical noise pickup.
3. **Flashing Mode**: Because `HW-466AB` uses built-in USB-Serial/JTAG, if the serial port doesn't respond during upload, hold `BOOT` (`GPIO9`), tap `RST`, then release `BOOT`.
