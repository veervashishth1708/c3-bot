#pragma once

// ── WiFi ─────────────────────────────────────────────────────────────────────
#define WIFI_SSID       "YourWiFiSSID"
#define WIFI_PASSWORD   "YourWiFiPassword"

// ── Auth token (must match LIGHT_NODE_TOKEN in .env) ─────────────────────────
#define DEVICE_TOKEN    "changeme-secret-token"

// ── HTTP server port ──────────────────────────────────────────────────────────
#define HTTP_PORT       80

// ── mDNS hostname → c3bot-light.local ────────────────────────────────────────
#define MDNS_NAME       "c3bot-light"

// ── Relay GPIOs (boot-safe, active-LOW) ──────────────────────────────────────
//   Remove JD-VCC jumper for opto-isolation!
//   IN1 → D1 (GPIO5)   IN2 → D2 (GPIO4)
//   IN3 → D5 (GPIO14)  IN4 → D6 (GPIO12)
#define RELAY_COUNT     4
static const uint8_t RELAY_PINS[RELAY_COUNT] = {5, 4, 14, 12};

// Channel friendly names (edit to match your setup)
static const char* RELAY_NAMES[RELAY_COUNT] = {
    "Room Light",
    "Desk Lamp",
    "Fan",
    "Socket"
};

// Active-LOW: HIGH = relay OFF, LOW = relay ON
#define RELAY_ON    LOW
#define RELAY_OFF   HIGH

// ── EEPROM layout ─────────────────────────────────────────────────────────────
#define EEPROM_SIZE     8      // 1 byte per relay (0=off, 1=on)
#define EEPROM_MAGIC    0xC3   // sanity byte at address 4
