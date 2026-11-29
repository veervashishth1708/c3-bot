# C3Bot — ESP32-C3 Desktop AI Bot

> A fully local, voice-controlled AI desktop companion powered by an **ESP32-C3 Super Mini**, a **SSD1306 OLED** (animated eyes), an **INMP441 microphone**, and a Python FastAPI brain running on your PC.

```
┌─────────────────────────────────────────────────────────────┐
│                        YOUR PC                              │
│  FastAPI server  ──  AI / STT / TTS / Scheduler / Music     │
│  Dashboard  ──  10-tab mobile web UI  (port 8000)           │
└──────────────┬──────────────────────────────┬───────────────┘
               │  WebSocket /ws/bot           │  HTTP REST
               ▼                              ▼
    ┌──────────────────┐           ┌──────────────────────┐
    │  ESP32-C3 Bot    │           │  ESP8266 Light Node  │
    │  OLED (animated) │           │  4-channel relay     │
    │  INMP441 mic     │           │  Room / desk lights  │
    │  PTT button      │           │  c3bot-light.local   │
    └──────────────────┘           └──────────────────────┘
```

---

## Quick Start

### 1. Prerequisites
- Python 3.11+ (or the bundled 3.14.7 venv)
- Windows 10/11

### 2. Create virtual environment & install deps
```bat
cd c3bot
python -m venv pc_app\.venv
pc_app\.venv\Scripts\python.exe -m pip install -r pc_app\requirements.txt
```

### 3. Configure
```bat
copy .env.example .env
notepad .env
```
Edit `.env`:
- Set `AI_PROVIDER` (start with `offline` — no key needed)
- Add `GEMINI_API_KEY` or `GROQ_API_KEY` for real AI responses
- Set `LIGHT_NODE_SIMULATE=true` while hardware isn't ready

### 4. Launch server
```bat
start.bat
```
Or in PowerShell:
```powershell
.\start.ps1
```

### 5. Open dashboard
Navigate to `http://<YOUR-PC-LAN-IP>:8000` on any device on the same WiFi.

---

## Project Structure

```
c3bot/
├── start.bat                   ← Windows launcher
├── start.ps1                   ← PowerShell launcher
├── .env                        ← Your config (don't commit)
├── .env.example                ← Template
│
├── pc_app/                     ← Python FastAPI server
│   ├── main.py                 ← Entry point
│   ├── server/app.py           ← FastAPI + WebSocket
│   ├── api/routes.py           ← 40+ REST endpoints
│   ├── dashboard/              ← 10-tab mobile web UI
│   ├── ai_manager/             ← Gemini / Groq / OpenAI / Ollama / offline
│   ├── audio_input/            ← PTT + VAD + PCM buffering
│   ├── speech_to_text/         ← Whisper (Groq / local)
│   ├── text_to_speech/         ← edge-tts + Windows SAPI
│   ├── command_router/         ← Intent routing
│   ├── scheduler/              ← Timers, alarms, reminders
│   ├── smart_home/             ← ESP8266 relay control
│   ├── music_manager/          ← YouTube / Spotify
│   ├── search_manager/         ← DDG / Tavily / Serper
│   ├── config/                 ← Settings, DB, logging
│   └── device_manager/         ← Bot device registry
│
├── esp32c3_bot/                ← ESP32-C3 PlatformIO firmware
│   ├── platformio.ini
│   ├── include/
│   │   ├── config.h            ← WiFi, pins, tokens
│   │   ├── oled_protocol.h     ← Expression/View/Gimmick enums
│   │   ├── network_client.h
│   │   ├── microphone.h
│   │   └── oled_display.h
│   └── src/
│       ├── main.cpp            ← setup() / loop()
│       ├── network_client.cpp  ← WiFi + WebSocket
│       ├── microphone.cpp      ← I2S INMP441 + PTT
│       ├── oled_display.cpp    ← FreeRTOS display task
│       ├── oled_expressions.cpp ← 13 expressions + tweening engine
│       └── oled_views.cpp      ← Clock, timer, music, gimmicks
│
├── esp8266_light_node/         ← ESP8266 PlatformIO firmware
│   ├── platformio.ini
│   ├── include/config.h        ← WiFi, relay pins, token
│   └── src/main.cpp            ← HTTP REST + EEPROM + mDNS
│
└── hardware/
    ├── bot/                    ← ESP32-C3 + OLED + INMP441 wiring
    ├── esp_light_control/      ← ESP8266 + relay wiring
    └── bluetooth_speaker/      ← DIY speaker guide
```

---

## Hardware Wiring Summary

### ESP32-C3 Bot

| Component | Signal | GPIO |
|-----------|--------|------|
| OLED D0 (SCK) | FSPI CLK | GPIO6 |
| OLED D1 (MOSI) | FSPI MOSI | GPIO7 |
| OLED RES | Reset | GPIO0 |
| OLED DC | Data/Cmd | GPIO1 |
| OLED CS | FSPI CS | GPIO10 |
| INMP441 SCK | I2S Clock | GPIO3 |
| INMP441 WS | I2S Word Sel | GPIO4 |
| INMP441 SD | I2S Data | GPIO5 |
| INMP441 VDD | Power | **3.3V only!** |
| PTT button | BOOT btn | GPIO9 |

See [`hardware/bot/README.md`](hardware/bot/README.md) for full wiring diagram.

### ESP8266 Light Node

| Relay | GPIO | NodeMCU Pin |
|-------|------|-------------|
| CH1 (Room Light) | GPIO5 | D1 |
| CH2 (Desk Lamp) | GPIO4 | D2 |
| CH3 (Fan) | GPIO14 | D5 |
| CH4 (Socket) | GPIO12 | D6 |

See [`hardware/esp_light_control/README.md`](hardware/esp_light_control/README.md) for safety notes.

---

## Firmware Flashing (PlatformIO)

```bash
# ESP32-C3 Bot
cd esp32c3_bot
# Edit include/config.h → set WiFi SSID/pass + PC_HOST
pio run --target upload

# ESP8266 Light Node
cd esp8266_light_node
# Edit include/config.h → set WiFi SSID/pass
pio run --target upload
```

---

## Configuration Reference

| Variable | Default | Description |
|----------|---------|-------------|
| `AI_PROVIDER` | `offline` | `gemini` / `groq` / `openai` / `ollama` / `offline` |
| `GEMINI_API_KEY` | — | Google Gemini API key |
| `GROQ_API_KEY` | — | Groq API key (free tier available) |
| `TTS_PROVIDER` | `edge_tts` | `edge_tts` / `sapi` |
| `STT_PROVIDER` | `faster_whisper` | `faster_whisper` / `groq_whisper` |
| `LIGHT_NODE_SIMULATE` | `true` | `false` to use real ESP8266 |
| `LIGHT_NODE_IP` | `192.168.1.100` | Real IP when not simulating |
| `BOT_DEVICE_TOKEN` | `c3bot-device-secret` | Must match `config.h` on C3 |
| `DASHBOARD_PIN` | *(unset)* | Optional 4-digit PIN |

---

## OLED Expressions & Views

The ESP32-C3 runs a **fully self-contained animation engine** at 40 FPS.  
The PC sends lightweight JSON commands; no raw pixel data ever sent over WiFi.

| Expressions | Gimmicks |
|-------------|----------|
| idle, happy, sad, angry, surprised | sparkle, snake, matrix, heartbeat |
| sleepy, thinking, love, wink | fireworks, glitch, ghost, bounce |
| dizzy, confused, excited, dead | 3-2-1 countdown |

**Views:** Face · Clock · Timer (with progress bar) · Alarm · Toast · Loading spinner · Music EQ bars · Offline badge · Boot logo

---

## API Quick Reference

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/health` | GET | Server health check |
| `/api/chat` | POST | Send text command to AI |
| `/api/timers` | GET/POST/DELETE | Timer CRUD |
| `/api/alarms` | GET/POST/DELETE | Alarm CRUD |
| `/api/smart_home/relay` | POST | Control light relay |
| `/api/smart_home/status` | GET | Relay states |
| `/api/oled` | POST | Send OLED command |
| `/api/music/play` | POST | Play music |
| `/ws/bot` | WS | ESP32-C3 connection |
| `/ws/dashboard` | WS | Dashboard live updates |

Full API docs at `http://localhost:8000/docs` (Swagger UI).

---

## License
MIT — build your own desktop companion!
