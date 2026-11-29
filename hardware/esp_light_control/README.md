# Smart-Home Light Control Hardware — ESP8266 + 4-Channel Relay

This folder defines the hardware connections, boot-safe GPIO mapping, relay isolation, and safety guidelines for the secondary **ESP8266 4-Channel Light/Appliance Controller** node.

---

## 1. Bill of Materials (BOM)

| Qty | Component | Specification / Notes |
| :-: | :--- | :--- |
| 1 | **ESP8266 Dev Board** | NodeMCU v2/v3 (`ESP-12E`) or Wemos D1 Mini (`ESP8266`) |
| 1 | **4-Channel 5V Relay Module** | Opto-isolated relay board (typically Active-LOW, `10A / 250VAC` or `30VDC`) with `JD-VCC` jumper |
| 1 | **5V Power Supply (≥ 1A)** | Dedicated 5V/1A–2A USB or DC supply to power ESP8266 + 4 relay coils simultaneously |
| — | **Jumper Wires** | Female-to-female Dupont wires for control & power rails |
| 1 | **Insulated Enclosure & Screw Terminals** | Required if switching AC mains loads (`120V` / `230V`) |

---

## 2. Boot-Safe Pinout & Connection Table

On the ESP8266, several pins have boot-strapping or boot-pulse behavior (`D0/GPIO16`, `D3/GPIO0`, `D4/GPIO2`, `D8/GPIO15`). Using those for relays causes **relays to chatter on boot or prevents the ESP8266 from booting** when connected to an Active-LOW relay board.

The **4 safest GPIOs** on NodeMCU / Wemos D1 Mini are used below:

| Relay Input | NodeMCU / D1 Mini Label | ESP8266 GPIO | Active Level | Boot Behavior |
| :--- | :--- | :--- | :--- | :--- |
| `IN1` (Light 1) | `D1` | `GPIO5` | Active-LOW (configurable) | High-Z at boot, no boot glitch |
| `IN2` (Light 2) | `D2` | `GPIO4` | Active-LOW (configurable) | High-Z at boot, no boot glitch |
| `IN3` (Light 3) | `D5` | `GPIO14` | Active-LOW (configurable) | Safe general-purpose GPIO |
| `IN4` (Light 4) | `D6` | `GPIO12` | Active-LOW (configurable) | Safe general-purpose GPIO |
| *(Optional)* Status / Manual Button | `D7` | `GPIO13` | `INPUT_PULLUP` | Safe general-purpose GPIO |

> **Important Firmware Note**: In `setup()`, initialize relay pins by writing the **OFF** state (`HIGH` for Active-LOW modules) **before** or immediately with `pinMode(pin, OUTPUT)` so relays do not briefly click ON at startup.

---

## 3. Power & Optocoupler Wiring (`JD-VCC` Isolation)

Most 4-channel 5V relay modules include a 3-pin header (`GND` | `VCC` | `JD-VCC`) with a removable jumper bridging `VCC` and `JD-VCC`:

- **Why separate `VCC` and `JD-VCC`?**
  - `JD-VCC` powers the **5V relay coils** (~70–90 mA per active relay, up to ~360 mA with all 4 ON).
  - `VCC` on the `IN1–IN4` logic header powers the **optocoupler LEDs** driven by the ESP8266 GPIOs.
  - Because ESP8266 GPIOs output **3.3V** when `HIGH` (not 5V), connecting `VCC` to `5V` on some relay boards can cause a tiny current leakage (`5V - 3.3V = 1.7V`) that keeps optocouplers dimly triggered or stresses the 3.3V pin.

### Recommended Wiring (Opto-Isolated, 3.3V Logic Safe)

1. **Remove the `JD-VCC` ↔ `VCC` jumper** on the relay board.
2. Connect **External 5V (+)** → Relay `JD-VCC` AND ESP8266 `VIN` / `5V`.
3. Connect **External 5V (-)** → Relay `GND` AND ESP8266 `GND`.
4. Connect ESP8266 `3V3` → Relay logic `VCC` (on the `IN1..IN4` header).
   - *Note*: If your specific relay board's optocoupler LED + series resistor needs >3.3V to turn ON reliably (test by touching `IN1` to `GND`), check whether the board accepts `3.3V` on `VCC` or requires an NPN transistor / level shifter (`ULN2003` or `2N2222` + `1kΩ` resistors) between ESP8266 GPIOs and `IN1–IN4`.

---

## 4. Wiring Diagram

![ESP8266 4-Channel Relay Pin & Wiring Diagram](light_control_pin_diagram.png)

```text
   +----------------------+                 +------------------------------+
   |   External 5V >= 1A  |                 |   4-Channel 5V Relay Board   |
   |   +5V            GND |                 |  [Remove JD-VCC/VCC Jumper!] |
   +----+--------------+--+                 |                              |
        |              |                    |   JD-VCC <-------------------+--- +5V
        |              +------------------->|   GND    <-------------------+--- GND
        |                                   |                              |
        |     +------------------------+    |                              |
        +---->| VIN (5V)   ESP8266     |    |                              |
              |           NodeMCU /    |    |                              |
        +---->| GND       D1 Mini      |    |                              |
        |     |                    3V3 |--->|   VCC (Logic Ref)            |
        |     |             D1 (GPIO5) |--->|   IN1  ---> [Relay 1: COM/NO]|
        |     |             D2 (GPIO4) |--->|   IN2  ---> [Relay 2: COM/NO]|
        |     |             D5 (GPIO14)|--->|   IN3  ---> [Relay 3: COM/NO]|
        |     |             D6 (GPIO12)|--->|   IN4  ---> [Relay 4: COM/NO]|
        |     +------------------------+    +------------------------------+
        |
       GND (Shared with External 5V -)
```

---

## 5. Relay Load Output Wiring (Lights / Appliances)

Each relay channel has 3 screw terminals:
- **`COM`** (Common)
- **`NO`** (Normally Open — disconnected when relay is OFF, connected when ON) — **Use `COM` + `NO` for standard light switching**
- **`NC`** (Normally Closed — connected when relay is OFF)

### AC Mains Wiring Example (Single Light Bulb)

```text
  AC Live (Hot) -----> [ COM ]  Relay Channel  [ NO ] -----> Light Bulb (+)
  AC Neutral ----------------------------------------------> Light Bulb (-)
```

> [!CAUTION]
> **HIGH VOLTAGE SAFETY WARNING**
> - Disconnect AC mains power at the breaker before touching relay screw terminals.
> - Only switch the **Live (Hot)** wire through `COM` and `NO`; never short Live and Neutral across a relay.
> - Mount the ESP8266 and relay board inside a non-conductive enclosure with proper strain relief and clearance beneath the relay PCB solder joints.
> - For inductive loads (fans, motors, ballasts), add an RC snubber or MOV across the contacts to prevent ESP8266 brownouts/resets from EMI spikes.

---

## 6. ESP8266 Pins to Avoid for Relays

| Pin | GPIO | Reason to Avoid for Relays |
| :--- | :--- | :--- |
| `D0` | `GPIO16` | Pulses `HIGH` briefly during boot; no hardware PWM/interrupts |
| `D3` | `GPIO0` | Strapping pin — pulling `LOW` at boot puts ESP8266 into flash mode |
| `D4` | `GPIO2` | Strapping pin + onboard LED; must stay `HIGH` at boot |
| `D8` | `GPIO15` | Strapping pin — internal/external pull-down; pulling `HIGH` prevents boot |
