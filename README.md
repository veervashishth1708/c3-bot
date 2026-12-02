# C3 Bot

A self-contained desktop AI assistant bot powered by **ESP32-C3 Super Mini** and a **Windows PC**.  
The ESP32-C3 handles the OLED display and microphone (Push-to-Talk). All AI, speech, and logic run on the PC over WebSocket.

---

## Hardware

| Component | Details |
|---|---|
| MCU | ESP32-C3 Super Mini (HW-466AB) |
| Display | 0.96" SSD1306 I2C OLED 128×64 (4-pin, single color) |
| Microphone | MAX4466 Electret Microphone with Adjustable Gain |
| Speaker | Any Bluetooth or 3.5mm speaker on the PC |
| Light node | ESP8266 (optional, smart home relay) |

### Bot Wiring (ESP32-C3)

| OLED pin | GPIO / Rail |
|---|---|
| GND | GND |
| VCC | 3.3V |
| SCL | GPIO 6 |
| SDA | GPIO 7 |

| MAX4466 pin | GPIO / Rail |
|---|---|
| OUT (Analog) | GPIO 3 (ADC1_CH3) |
| GND | GND |
| VCC | 3.3V |

| Button / LED | GPIO |
|---|---|
| PTT (BOOT btn) | GPIO 9 |
| Blue LED | GPIO 8 |

---

## Project Structure

```
c3bot/
├── pc_app/                  # Windows PC application (Python + FastAPI)
│   ├── main.py              # Entry point
│   ├── server/app.py        # FastAPI + WebSocket server
│   ├── api/routes.py        # REST API endpoints
│   ├── config/              # Settings, database, logging
│   ├── ai_manager/          # Gemini / Groq / OpenAI / Ollama / offline
│   ├── audio_input/         # Microphone + VAD (PTT from C3)
│   ├── speech_to_text/      # Whisper (Groq / faster-whisper)
│   ├── text_to_speech/      # edge-tts / Windows SAPI
│   ├── search_manager/      # DuckDuckGo / Tavily / weather
│   ├── smart_home/          # ESP8266 light control
│   ├── scheduler/           # Alarms, timers, reminders
│   ├── music_manager/       # YouTube / Spotify / media keys
│   ├── command_router/      # Intent routing
│   └── dashboard/           # 10-tab web UI (index.html)
├── esp32c3_bot/             # ESP32-C3 firmware (arduino-cli / Arduino IDE)
│   ├── esp32c3_bot.ino      # Sketch entry (includes main.cpp)
│   ├── include/             # Header files
│   └── src/                 # C++ source files
├── esp8266_light_node/      # Optional smart light relay firmware
├── hardware/                # Wiring diagrams and pinout docs
├── start.bat                # Start PC server (Windows)
├── start.ps1                # Start PC server (PowerShell)
├── .env.example             # Environment variable template
└── README.md
```

---

## PC Setup

### 1. Create virtual environment and install dependencies

```bat
cd c3bot
python -m venv pc_app\.venv
pc_app\.venv\Scripts\pip install -r requirements.txt
```

### 2. Configure environment

```bat
copy .env.example .env
```

Edit `.env`:
- Set `LLM_PROVIDER` (offline / gemini / groq / openai / ollama)
- Add API keys if using cloud AI
- Set `DEVICE_TOKEN` — must match the token in `esp32c3_bot/include/config.h`

### 3. Start the server

```bat
start.bat
```

Dashboard opens at `http://localhost:8000`

---

## Firmware Setup

### 1. Install Arduino IDE 2.x

Download from [arduino.cc/en/software](https://www.arduino.cc/en/software).

### 2. Install ESP32 board package

In Arduino IDE → Boards Manager → search **esp32** → install **esp32 by Espressif Systems** (3.x).

### 3. Install libraries

In Arduino IDE → Library Manager install:
- **Adafruit SSD1306** (2.5+)
- **Adafruit GFX Library** (1.11+)
- **ArduinoJson** (7.x)
- **WebSockets** (2.7+) by Markus Sattler

### 4. Configure firmware

Edit `esp32c3_bot/include/config.h`:

```c
#define WIFI_SSID     "YourNetwork"
#define WIFI_PASSWORD "YourPassword"
#define PC_HOST       "192.168.x.xxx"   // Your PC's LAN IP
#define DEVICE_TOKEN  "c3bot-device-secret"   // Must match .env DEVICE_TOKEN
```

### 5. Flash

- Open `esp32c3_bot/esp32c3_bot.ino` in Arduino IDE
- Select board: **ESP32C3 Dev Module** (or **nologo ESP32C3 Super Mini** if shown)
- Select the correct COM port
- Upload

---

## Features

- **Push-to-talk** via BOOT button on ESP32-C3
- **Animated OLED face** — 13 expressions with smooth tweening
- **OLED gimmicks** — matrix rain, fireworks, snake, heartbeat, etc.
- **Clock, timer, music EQ** views on OLED
- **AI chat** — Gemini, Groq, OpenAI, Ollama, or offline mode
- **Whisper STT** — Groq Whisper or local faster-whisper
- **edge-tts / SAPI TTS**
- **Web search** — DuckDuckGo, Tavily, weather
- **Alarms, timers, reminders** with chime sounds
- **YouTube music playback** (yt-dlp)
- **Smart home** — ESP8266 relay control
- **10-tab web dashboard** — live OLED canvas, settings, logs, smart home

---

## License

MIT
