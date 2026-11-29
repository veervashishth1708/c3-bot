# Desktop Bot Hardware — ESP32-C3 Super Mini (`HW-466AB`) + 7-Pin OLED + INMP441

This folder documents the exact hardware wiring, pin allocation, and specifications verified against your components:
- **ESP32-C3 Super Mini (`HW-466AB`)**
- **0.96" 128×64 7-Pin SPI/I2C OLED Display (`SSD1306`, Blue PCB)**
- **INMP441 I2S Digital MEMS Microphone**

---

## 1. Verified Bill of Materials (BOM)

| Qty | Component | Exact Module Details |
| :-: | :--- | :--- |
| 1 | **ESP32-C3 Super Mini (`HW-466AB`)** | 16-pin board (`GPIO0–4, 3V3, GND, 5V` on left; `GPIO21, 20, 10, 9, 8, 7, 6, 5` on right), USB-C, onboard `BOOT` (`GPIO9`), `RST`, blue LED (`GPIO8`) |
| 1 | **0.96" 128×64 7-Pin OLED (`SSD1306`)** | 7-pin header: `GND, VCC, D0, D1, RES, DC, CS` (ships configured for **4-wire SPI** by default; faster refresh for animations) |
| 1 | **INMP441 I2S MEMS Microphone** | Round 6-pin module (`VDD, GND, L/R, WS, SCK, SD`) — **3.3V ONLY** |
| 1 | **USB-C Data Cable + 5V Supply / PC USB** | Power & firmware flashing |
| — | **Breadboard & Jumper Wires** | Keep I2S and SPI wires short (< 10 cm) |

---

## 2. Pinout & Connection Table (4-Wire Hardware SPI + I2S)

Using **4-wire Hardware SPI (`FSPI`)** for the 7-pin OLED requires **zero SMD resistor modifications** on the OLED PCB and gives much higher frame rates for smooth eye animations and gimmicks. All 8 required GPIOs use **clean, non-strapping pins** (`0, 1, 3, 4, 5, 6, 7, 10`), leaving UART0 (`GPIO20/21`) and strapping pins (`GPIO2/8/9`) free.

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

> **Why not I2C by default?** Your 7-pin OLED (`GND, VCC, D0, D1, RES, DC, CS`) comes factory-configured for **4-wire SPI**. Switching it to I2C requires desoldering and moving tiny SMD resistors (`R1–R4`) on the back of the OLED board. Keeping it in **4-wire SPI** works out of the box and updates the OLED faster!
> *(If your board was specifically re-jumpered for I2C, tie `CS`→`GND`, `DC`→`GND` for `0x3C`, `RES`→`GPIO0`, `D0 (SCL)`→`GPIO7`, `D1 (SDA)`→`GPIO6`.)*

### B. INMP441 I2S Microphone → ESP32-C3 (`HW-466AB`)

| INMP441 Pin | Function | ESP32-C3 / Rail | Notes |
| :--- | :--- | :--- | :--- |
| `VDD` | Power | `3V3` | **STRICTLY 3.3V — 5V will destroy the INMP441** |
| `GND` | Ground | `GND` | Common ground |
| `L/R` | Channel Select | `GND` | Tied to `GND` = **Left channel** (mono); tie to `3V3` for Right |
| `SCK` | I2S Bit Clock (`BCLK`) | `GPIO3` | Continuous clock driven by ESP32-C3 |
| `WS` | I2S Word Select (`LRCLK`) | `GPIO4` | Sample rate clock (`16 kHz`) |
| `SD` | I2S Serial Data (`DOUT`) | `GPIO5` | Audio data from mic to ESP32-C3 |

### C. Push-to-Talk (PTT) & Built-in Board Features

| Feature | ESP32-C3 Pin | Notes |
| :--- | :--- | :--- |
| Onboard `BOOT` Button | `GPIO9` | Active-LOW (`INPUT_PULLUP`); safe to use as PTT button **after boot** (zero extra wiring) |
| Onboard Blue LED | `GPIO8` | Active-LOW status LED (built into `HW-466AB`) |
| UART0 Debug (Optional) | `GPIO20` (`RX`), `GPIO21` (`TX`) | Left free |

---

## 3. Physical Layout & Wiring Diagram (`HW-466AB`)

![ESP32-C3 Desktop AI Bot Pin & Wiring Diagram](bot_pin_diagram.png)

Pin order matches your **ESP32-C3 Super Mini (`HW-466AB`)** header orientation (ceramic antenna at top, USB-C at bottom):

```text
                       [ Ceramic Antenna ]
     +--- Left Header ---+             +--- Right Header ---+
     | GPIO0  (OLED RES) |             | GPIO21 (U0TX Free) |
     | GPIO1  (OLED DC)  |             | GPIO20 (U0RX Free) |
     | GPIO2  (Strapping)|             | GPIO10 (OLED CS)   |
     | GPIO3  (MIC SCK)  |             | GPIO9  (BOOT/PTT)  |
     | GPIO4  (MIC WS)   |             | GPIO8  (Board LED) |
     | 3V3    (Power)    |             | GPIO7  (OLED D1)   |
     | GND    (Ground)   |             | GPIO6  (OLED D0)   |
     | 5V     (USB VBUS) |             | GPIO5  (MIC SD)    |
     +-------------------+  [ USB-C ]  +--------------------+

  7-Pin OLED (4-Wire SPI)               INMP441 (I2S Mic)
  +---------------------+               +------------------+
  | GND  --> GND        |               | VDD --> 3V3      |
  | VCC  --> 3V3        |               | GND --> GND      |
  | D0   --> GPIO6      |               | L/R --> GND      |
  | D1   --> GPIO7      |               | SCK --> GPIO3    |
  | RES  --> GPIO0      |               | WS  --> GPIO4    |
  | DC   --> GPIO1      |               | SD  --> GPIO5    |
  | CS   --> GPIO10     |               +------------------+
  +---------------------+
```

---

## 4. `HW-466AB` Pin Allocation Summary

| GPIO | Assigned Role | Strapping / Notes |
| :--- | :--- | :--- |
| `GPIO0` | `OLED_RES` | Clean GPIO |
| `GPIO1` | `OLED_DC` | Clean GPIO |
| `GPIO2` | Unused (Reserved) | Strapping pin |
| `GPIO3` | `I2S_SCK` (INMP441) | Clean GPIO |
| `GPIO4` | `I2S_WS` (INMP441) | Clean GPIO |
| `GPIO5` | `I2S_SD` (INMP441) | Clean GPIO |
| `GPIO6` | `OLED_D0` (`SPI_SCK`) | Native FSPI CLK |
| `GPIO7` | `OLED_D1` (`SPI_MOSI`) | Native FSPI MOSI |
| `GPIO8` | Onboard Blue LED | Strapping pin (do not pull LOW externally) |
| `GPIO9` | Onboard `BOOT` / PTT | Strapping pin (active-LOW after boot) |
| `GPIO10` | `OLED_CS` (`SPI_CS`) | Native FSPI CS |
| `GPIO20` | Free (`U0RX`) | Hardware UART0 RX |
| `GPIO21` | Free (`U0TX`) | Hardware UART0 TX |

---

## 5. Power & Assembly Tips
1. **Common 3.3V & GND**: Both the 7-pin OLED (`VCC`) and INMP441 (`VDD`) share the `3V3` and `GND` pins on the `HW-466AB` (use a breadboard rail or Y-split). Total peak current (~380 mA with Wi-Fi TX) is safely supported by the onboard LDO over USB-C.
2. **Never Feed 5V to INMP441**: Double-check that INMP441 `VDD` goes to **`3V3`**, never `5V`.
3. **Keep I2S Wires Away From Antenna**: Route `GPIO3`, `GPIO4`, `GPIO5` neatly along the lower/side edge away from the red ceramic Wi-Fi antenna to avoid RF hum in microphone recordings.
4. **Flashing Mode Note**: Because `HW-466AB` uses built-in USB-Serial/JTAG, if the serial port doesn't respond during upload, hold `BOOT` (`GPIO9`), tap `RST`, then release `BOOT`.
