# Desktop Bot Hardware — ESP32-C3 Super Mini (`HW-466AB`) + 4-Pin I2C OLED + MAX4466

This folder documents the exact hardware wiring, pin allocation, and specifications verified against your components:
- **ESP32-C3 Super Mini (`HW-466AB`)**
- **0.96" 128×64 4-Pin I2C OLED Display (`SSD1306`, Single Color)**
- **MAX4466 Electret Microphone Sensor with Adjustable Gain** (Purple PCB)

---

## 1. Verified Bill of Materials (BOM)

| Qty | Component | Exact Module Details |
| :-: | :--- | :--- |
| 1 | **ESP32-C3 Super Mini (`HW-466AB`)** | 16-pin board (`GPIO0–4, 3V3, GND, 5V` on left; `GPIO21, 20, 10, 9, 8, 7, 6, 5` on right), USB-C, onboard `BOOT` (`GPIO9`), `RST`, blue LED (`GPIO8`) |
| 1 | **0.96" 128×64 4-Pin I2C OLED (`SSD1306`)** | 4-pin header: `GND, VCC, SCL, SDA` (single color, I2C address `0x3C`) |
| 1 | **MAX4466 Electret Microphone Module** | 3-pin header: `VCC, GND, OUT` — with rear adjustable gain trimmer (2.4V–5.5V supply) |
| 1 | **USB-C Data Cable + 5V Supply / PC USB** | Power & firmware flashing |
| — | **Breadboard & Jumper Wires** | Keep wiring neat and short (< 10 cm) |

---

## 2. Pinout & Connection Table (400 kHz I2C + Analog ADC)

Using **4-Pin I2C** (`GPIO6` = `SCL`, `GPIO7` = `SDA`) requires only 2 signal wires and leaves `GPIO0`, `GPIO1`, `GPIO4`, `GPIO5`, and `GPIO10` completely free! The **MAX4466** microphone uses **one ADC pin** (`GPIO3`).

### A. 4-Pin 0.96" OLED (`SSD1306` Single Color) → ESP32-C3 (`HW-466AB`)

| OLED Pin | Function (I2C) | ESP32-C3 Pin | Notes |
| :--- | :--- | :--- | :--- |
| `GND` | Ground | `GND` | Common ground |
| `VCC` | Power | `3V3` | Use `3V3` to match 3.3V I2C logic (3.3V–5V tolerant modules also work fine on `3V3`) |
| `SCL` | I2C Clock | `GPIO6` | 400 kHz Fast I2C Clock |
| `SDA` | I2C Data | `GPIO7` | 400 kHz Fast I2C Data (`0x3C`, auto-fallback to `0x3D`) |

> **Check pin order on your OLED!** Some 4-pin 0.96" OLED modules have pins ordered `GND, VCC, SCL, SDA`, while others have `VCC, GND, SCL, SDA`. Always read the silkscreen label on your OLED PCB before connecting power!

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
| Free / Unused GPIOs | `GPIO0`, `GPIO1`, `GPIO2`, `GPIO4`, `GPIO5`, `GPIO10`, `GPIO20`, `GPIO21` | Left free for expansions |

---

## 3. Physical Layout & Wiring Diagram (`HW-466AB`)

![ESP32-C3 Desktop AI Bot Pin & Wiring Diagram](bot_pin_diagram.png)

Pin order matches your **ESP32-C3 Super Mini (`HW-466AB`)** header orientation (ceramic antenna at top, USB-C at bottom):

```text
                       [ Ceramic Antenna ]
     +--- Left Header ---+             +--- Right Header ---+
     | GPIO0  (Free)     |             | GPIO21 (Free)      |
     | GPIO1  (Free)     |             | GPIO20 (Free)      |
     | GPIO2  (Free)     |             | GPIO10 (Free)      |
     | GPIO3  (MIC OUT)  | <---------+ | GPIO9  (BOOT/PTT)  |
     | GPIO4  (Free)     |           | | GPIO8  (Board LED) |
     | 3V3    (Power Rail)---+       | | GPIO7  (OLED SDA)  |
     | GND    (Ground Rail)--+--+    | | GPIO6  (OLED SCL)  |
     | 5V     (USB VBUS) |   |  |    | | GPIO5  (Free)      |
     +-------------------+   |  |    | +--------------------+
           [ USB-C ]         |  |    |
                             |  |    |
  4-Pin I2C OLED (SSD1306)   |  |    |      MAX4466 Microphone
  +---------------------+    |  |    |      +------------------+
  | GND  --------------------+--+    +----> | OUT (Analog Out) |
  | VCC  --------------------+       +----> | GND              |
  | SCL  --> GPIO6      |            +----> | VCC (3.3V)       |
  | SDA  --> GPIO7      |                   +------------------+
  +---------------------+
```

---

## 4. `HW-466AB` Pin Allocation Summary

| GPIO | Assigned Role | Direction | Type / Function |
| :--- | :--- | :--- | :--- |
| `GPIO0` | *Unused* | — | Free |
| `GPIO1` | *Unused* | — | Free |
| `GPIO2` | *Unused* | — | Free (Strapping pin) |
| `GPIO3` | `MIC_OUT` | Input | **ADC1_CH3** (MAX4466 Analog Audio) |
| `GPIO4` | *Unused* | — | Free |
| `GPIO5` | *Unused* | — | Free |
| `GPIO6` | `OLED_SCL` | Output | Hardware I2C Clock (400 kHz) |
| `GPIO7` | `OLED_SDA` | In/Out | Hardware I2C Data (400 kHz) |
| `GPIO8` | Built-in LED | Output | Active-LOW status LED |
| `GPIO9` | Built-in BOOT | Input | Active-LOW Push-to-Talk (PTT) |
| `GPIO10` | *Unused* | — | Free |

---

## 5. Power & Assembly Tips
1. **Common 3.3V & GND**: Both the 4-pin OLED (`VCC`) and MAX4466 (`VCC`) share the `3V3` and `GND` pins on the `HW-466AB` (use a breadboard power rail).
2. **Verify VCC vs GND Order**: Double-check `GND` and `VCC` on the 4-pin OLED header before plugging in USB power — swapped power pins can damage the OLED.
3. **Clean Audio**: Keep the wire from MAX4466 `OUT` to `GPIO3` as short as possible to prevent ambient electrical noise pickup.
4. **Flashing Mode**: Because `HW-466AB` uses built-in USB-Serial/JTAG, if the serial port doesn't respond during upload, hold `BOOT` (`GPIO9`), tap `RST`, then release `BOOT`.
