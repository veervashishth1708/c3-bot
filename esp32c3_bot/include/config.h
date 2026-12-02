#pragma once

// ── WiFi ─────────────────────────────────────────────────────────────────────
#define WIFI_SSID        "CSE-AIDS"
#define WIFI_PASSWORD    "Piet@123"

// ── PC Host ───────────────────────────────────────────────────────────────────
#define PC_HOST          "10.9.6.166"      // PC LAN IP
#define PC_PORT          8000
#define PC_WS_PATH       "/ws/bot"
#define DEVICE_TOKEN     "c3bot-device-secret"   // Must match DEVICE_TOKEN in .env
#define HEARTBEAT_MS     15000                   // 15 s ping interval

// ── I2C OLED (4-pin SSD1306 128×64, single color) ────────────────────────────
//   GND → GND   VCC → 3V3
//   SCL → GPIO6
//   SDA → GPIO7
#define OLED_SCL_PIN     6
#define OLED_SDA_PIN     7
#define OLED_RST_PIN     -1     // 4-pin I2C OLED has no external RST pin
#define SCREEN_WIDTH     128
#define SCREEN_HEIGHT    64
#define OLED_ADDR        0x3C   // Standard I2C address (falls back to 0x3D if needed)
#define OLED_I2C_FREQ    400000 // 400 kHz Fast I2C
#define OLED_FPS_TARGET  30     // display task target Hz (~33 ms/frame over I2C)

// ── MAX4466 Electret Analog Microphone ────────────────────────────────────────
//   VCC → 3.3V (2.4V–5.5V supported; 3.3V recommended)
//   GND → GND
//   OUT → GPIO3 (ADC1 Channel 3)
#define MIC_ADC_PIN      3
#define MIC_SAMPLE_RATE  16000
#define MIC_FRAME_SIZE   320    // samples per WebSocket audio frame (20 ms @ 16kHz)

// ── Buttons / LEDs ───────────────────────────────────────────────────────────
#define BTN_PTT_PIN      9    // BOOT button – active LOW (PTT)
#define LED_BUILTIN_PIN  8    // Built-in blue LED – active LOW
#define DEBOUNCE_MS      30

// ── Boot logo display time ────────────────────────────────────────────────────
#define BOOT_LOGO_MS     2000

// ── Reconnect back-off ────────────────────────────────────────────────────────
#define RECONNECT_MIN_MS 2000
#define RECONNECT_MAX_MS 30000
