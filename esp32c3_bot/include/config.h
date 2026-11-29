#pragma once

// ── WiFi ─────────────────────────────────────────────────────────────────────
#define WIFI_SSID        "YourWiFiSSID"
#define WIFI_PASSWORD    "YourWiFiPassword"

// ── PC Host ───────────────────────────────────────────────────────────────────
#define PC_HOST          "192.168.1.XXX"   // Replace with your PC's LAN IP
#define PC_PORT          8000
#define PC_WS_PATH       "/ws/bot"
#define DEVICE_TOKEN     "c3bot-device-secret"   // Must match BOT_DEVICE_TOKEN in .env
#define HEARTBEAT_MS     15000                   // 15 s ping interval

// ── SPI OLED (7-pin SSD1306 128×64) ─────────────────────────────────────────
//   GND → GND   VCC → 3V3
//   D0  → GPIO6 (FSPI CLK)
//   D1  → GPIO7 (FSPI MOSI)
//   RES → GPIO0
//   DC  → GPIO1
//   CS  → GPIO10 (FSPI CS0)
#define OLED_CLK_PIN     6
#define OLED_MOSI_PIN    7
#define OLED_RST_PIN     0
#define OLED_DC_PIN      1
#define OLED_CS_PIN      10
#define SCREEN_WIDTH     128
#define SCREEN_HEIGHT    64
#define OLED_ADDR        0x3C   // unused for SPI but kept for lib compat
#define OLED_FPS_TARGET  40     // display task target Hz (25 ms/frame)

// ── INMP441 I2S Microphone ───────────────────────────────────────────────────
//   VDD → 3.3V (NEVER 5V!)   GND → GND   L/R → GND (left channel)
//   SCK → GPIO3   WS → GPIO4   SD → GPIO5
#define I2S_SCK_PIN      3
#define I2S_WS_PIN       4
#define I2S_SD_PIN       5
#define I2S_PORT         I2S_NUM_0
#define I2S_SAMPLE_RATE  16000
#define I2S_SAMPLE_BITS  16
#define I2S_CHANNELS     1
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
