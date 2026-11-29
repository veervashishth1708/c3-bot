# Bluetooth Speaker Hardware & PC Audio Output

This folder documents the **Bluetooth Speaker** hardware unit (homemade or off-the-shelf) that connects directly to the **PC Host Server** over Bluetooth to play AI speech (TTS), music (Spotify/YouTube), alarms, timers, and reminders.

> **Architecture Note**: Per the PC-centric specification, the ESP32-C3 desktop bot does **not** drive the speaker. The PC pairs with the Bluetooth speaker and manages audio output selection and playback.

---

## 1. Option A — Off-the-Shelf Bluetooth Speaker
- Pair the speaker directly in **Windows Settings → Bluetooth & devices**.
- Set it as the output device (or select it explicitly in the PC dashboard's **Music / Audio Output** settings).

---

## 2. Option B — Homemade Bluetooth Speaker (DIY Build BOM & Wiring)

| Qty | Component | Specification / Notes |
| :-: | :--- | :--- |
| 1 | **Bluetooth Audio Receiver + Amp Board** | e.g., `PAM8403` + `MH-M18`/`BLK-MD-SPK` or integrated `XY-P15W` / `TPA3116` BT 5.0 amp module |
| 1–2 | **Speaker Driver(s)** | `4Ω` or `8Ω`, `3W–10W` full-range speaker(s) matching amplifier rating |
| 1 | **Power Supply / Battery** | `5V / 2A` USB power (for `PAM8403`) or `12V` adapter / `18650` + `TP4056` + boost converter |
| 1 | **Enclosure** | Small wooden/3D-printed speaker box for better bass & acoustics |

### Typical DIY Wiring (`5V` Stereo Amp + BT Receiver)

```text
  [5V 2A Power] ---> [BT Audio Receiver] --(L/R/GND)--> [PAM8403 Amp] ---> [4Ω 3W Speaker(s)]
       |                                                    ^
       +----------------------------------------------------+
```

---

## 3. Windows PC Pairing & Reliability Tips
1. **Disable Hands-Free Telephony (HFP)** if the speaker has a built-in mic you don't want used: use the **Stereo (A2DP)** profile so music and TTS stay crisp rather than dropping to low-bandwidth call audio.
2. **Prevent Auto-Sleep**: Some portable/DIY BT speakers auto-power-off after 10–15 minutes of silence; the PC audio manager can optionally keep a subtle silence/keepalive stream or handle reconnect fallback to PC speakers.
