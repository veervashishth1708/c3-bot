// ══════════════════════════════════════════════════════════════════════════════
//  main.cpp — ESP8266 Light Controller Node
//  Hardware: NodeMCU v2 + 4-channel relay module (active-LOW, opto-isolated)
// ══════════════════════════════════════════════════════════════════════════════
#include <Arduino.h>
#include <ESP8266WiFi.h>
#include <ESP8266WebServer.h>
#include <ESP8266mDNS.h>
#include <EEPROM.h>
#include <ArduinoJson.h>
#include "config.h"

// ── Relay state ───────────────────────────────────────────────────────────────
static bool relay_state[RELAY_COUNT] = {false, false, false, false};

// ── HTTP server ───────────────────────────────────────────────────────────────
static ESP8266WebServer server(HTTP_PORT);

// ── EEPROM helpers ────────────────────────────────────────────────────────────
static void eeprom_save() {
    EEPROM.write(4, EEPROM_MAGIC);
    for (int i = 0; i < RELAY_COUNT; i++) {
        EEPROM.write(i, relay_state[i] ? 1 : 0);
    }
    EEPROM.commit();
}

static void eeprom_load() {
    EEPROM.begin(EEPROM_SIZE);
    if (EEPROM.read(4) == EEPROM_MAGIC) {
        for (int i = 0; i < RELAY_COUNT; i++) {
            relay_state[i] = (EEPROM.read(i) == 1);
        }
        Serial.println("[EEPROM] Loaded saved relay states");
    } else {
        Serial.println("[EEPROM] No saved state, all OFF");
        eeprom_save();
    }
}

// ── Apply relay state to GPIO ─────────────────────────────────────────────────
static void relay_apply(int ch) {
    if (ch < 0 || ch >= RELAY_COUNT) return;
    digitalWrite(RELAY_PINS[ch], relay_state[ch] ? RELAY_ON : RELAY_OFF);
}

static void relay_apply_all() {
    for (int i = 0; i < RELAY_COUNT; i++) relay_apply(i);
}

// ── Auth middleware ───────────────────────────────────────────────────────────
static bool check_auth() {
    if (!server.hasHeader("X-Device-Token") ||
        server.header("X-Device-Token") != DEVICE_TOKEN) {
        server.send(401, "application/json", "{\"error\":\"Unauthorized\"}");
        return false;
    }
    return true;
}

// ── Build status JSON ─────────────────────────────────────────────────────────
static String build_status_json() {
    StaticJsonDocument<512> doc;
    doc["device"]  = "c3bot-light";
    doc["version"] = "1.0.0";
    doc["ip"]      = WiFi.localIP().toString();

    JsonArray relays = doc.createNestedArray("relays");
    for (int i = 0; i < RELAY_COUNT; i++) {
        JsonObject r = relays.createNestedObject();
        r["channel"] = i + 1;
        r["name"]    = RELAY_NAMES[i];
        r["state"]   = relay_state[i] ? "on" : "off";
        r["pin"]     = RELAY_PINS[i];
    }
    String out;
    serializeJson(doc, out);
    return out;
}

// ══════════════════════════════════════════════════════════════════════════════
//  Route Handlers
// ══════════════════════════════════════════════════════════════════════════════

// GET /api/status
static void handle_status() {
    if (!check_auth()) return;
    server.send(200, "application/json", build_status_json());
}

// GET /api/status/open (no auth — for PC ping/discovery)
static void handle_status_open() {
    StaticJsonDocument<64> doc;
    doc["device"] = "c3bot-light";
    doc["ip"]     = WiFi.localIP().toString();
    String out; serializeJson(doc, out);
    server.send(200, "application/json", out);
}

// POST /api/relay
//  Body: {"cmd_id":"<uuid>","channel":1-4,"action":"on|off|toggle"}
//  OR    {"cmd_id":"<uuid>","channel":0,"action":"on|off"}  // 0 = all channels
static void handle_relay() {
    if (!check_auth()) return;

    if (!server.hasArg("plain")) {
        server.send(400, "application/json", "{\"error\":\"No body\"}");
        return;
    }

    StaticJsonDocument<256> req;
    DeserializationError err = deserializeJson(req, server.arg("plain"));
    if (err) {
        server.send(400, "application/json", "{\"error\":\"Bad JSON\"}");
        return;
    }

    const char* cmd_id  = req["cmd_id"]  | "";
    int         channel = req["channel"] | -1;   // 1-4, or 0 = all
    const char* action  = req["action"]  | "";

    // Validate
    if (channel < 0 || channel > RELAY_COUNT ||
        (strcmp(action,"on") && strcmp(action,"off") && strcmp(action,"toggle"))) {
        server.send(400, "application/json",
                    "{\"error\":\"channel must be 0-4, action must be on|off|toggle\"}");
        return;
    }

    // Apply
    int start = (channel == 0) ? 0 : channel - 1;
    int end   = (channel == 0) ? RELAY_COUNT : channel;

    for (int i = start; i < end; i++) {
        if      (strcmp(action,"on")     == 0) relay_state[i] = true;
        else if (strcmp(action,"off")    == 0) relay_state[i] = false;
        else                                   relay_state[i] = !relay_state[i];
        relay_apply(i);
        Serial.printf("[RELAY] CH%d → %s\n", i + 1, relay_state[i] ? "ON" : "OFF");
    }

    eeprom_save();

    // Response
    StaticJsonDocument<512> res;
    res["cmd_id"] = cmd_id;
    res["ok"]     = true;
    JsonArray states = res.createNestedArray("state");
    for (int i = 0; i < RELAY_COUNT; i++) {
        JsonObject s = states.createNestedObject();
        s["channel"] = i + 1;
        s["state"]   = relay_state[i] ? "on" : "off";
    }
    String out; serializeJson(res, out);
    server.send(200, "application/json", out);
}

// OPTIONS (CORS preflight)
static void handle_options() {
    server.sendHeader("Access-Control-Allow-Origin", "*");
    server.sendHeader("Access-Control-Allow-Methods", "GET, POST, OPTIONS");
    server.sendHeader("Access-Control-Allow-Headers", "X-Device-Token, Content-Type");
    server.send(204);
}

// 404
static void handle_not_found() {
    server.send(404, "application/json", "{\"error\":\"Not found\"}");
}

// ══════════════════════════════════════════════════════════════════════════════
//  Setup & Loop
// ══════════════════════════════════════════════════════════════════════════════
void setup() {
    Serial.begin(115200);
    delay(500);
    Serial.println("\n[C3BOT-LIGHT] Booting...");

    // ── Init relays OFF before setting OUTPUT (prevents boot glitch) ─────────
    for (int i = 0; i < RELAY_COUNT; i++) {
        digitalWrite(RELAY_PINS[i], RELAY_OFF);  // HIGH = OFF (active-LOW)
        pinMode(RELAY_PINS[i], OUTPUT);
    }

    // ── Load saved state from EEPROM ─────────────────────────────────────────
    eeprom_load();
    relay_apply_all();

    // ── WiFi ──────────────────────────────────────────────────────────────────
    WiFi.mode(WIFI_STA);
    WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
    Serial.print("[NET] Connecting");
    uint32_t t0 = millis();
    while (WiFi.status() != WL_CONNECTED) {
        delay(500); Serial.print(".");
        if (millis() - t0 > 20000) ESP.restart();
    }
    Serial.printf("\n[NET] IP: %s\n", WiFi.localIP().toString().c_str());

    // ── mDNS ──────────────────────────────────────────────────────────────────
    if (MDNS.begin(MDNS_NAME)) {
        MDNS.addService("http", "tcp", HTTP_PORT);
        Serial.printf("[mDNS] %s.local\n", MDNS_NAME);
    }

    // ── HTTP routes ───────────────────────────────────────────────────────────
    server.collectHeaders("X-Device-Token");
    server.on("/api/status",         HTTP_GET,     handle_status);
    server.on("/api/status/open",    HTTP_GET,     handle_status_open);
    server.on("/api/relay",          HTTP_POST,    handle_relay);
    server.on("/api/relay",          HTTP_OPTIONS, handle_options);
    server.on("/api/status",         HTTP_OPTIONS, handle_options);
    server.onNotFound(handle_not_found);
    server.begin();
    Serial.printf("[HTTP] Listening on port %d\n", HTTP_PORT);
}

void loop() {
    server.handleClient();
    MDNS.update();
}
