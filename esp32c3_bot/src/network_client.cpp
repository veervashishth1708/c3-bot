// ══════════════════════════════════════════════════════════════════════════════
//  network_client.cpp — WiFi connect + WebSocket client + audio streaming
// ══════════════════════════════════════════════════════════════════════════════
#include <Arduino.h>
#include <WiFi.h>
#include <WebSocketsClient.h>
#include <ArduinoJson.h>
#include "config.h"
#include "oled_protocol.h"
#include "oled_display.h"
#include "network_client.h"

// ── Globals ───────────────────────────────────────────────────────────────────
volatile bool     g_ws_connected  = false;
volatile bool     g_ptt_active    = false;
volatile uint32_t g_epoch_offset  = 0;   // seconds since epoch at boot approximation

static WebSocketsClient  ws;
static uint32_t          _last_ping_ms   = 0;
static uint32_t          _reconnect_delay = RECONNECT_MIN_MS;
static uint32_t          _reconnect_at    = 0;

// ── Forward declarations ──────────────────────────────────────────────────────
static void on_ws_event(WStype_t type, uint8_t* payload, size_t length);
static void handle_json_msg(uint8_t* payload, size_t len);

// ── WiFi connect (blocking, with OLED feedback) ───────────────────────────────
static void wifi_connect() {
    Serial.printf("[NET] Connecting to %s\n", WIFI_SSID);
    WiFi.mode(WIFI_STA);
    WiFi.begin(WIFI_SSID, WIFI_PASSWORD);

    OledCmd cmd{};
    cmd.view    = OledView::BOOT;
    cmd.gimmick = Gimmick::WIFI_SCAN;
    snprintf(cmd.text, sizeof(cmd.text), "WiFi...");
    oled_push_cmd(cmd);

    uint32_t t0 = millis();
    while (WiFi.status() != WL_CONNECTED) {
        delay(500);
        Serial.print(".");
        if (millis() - t0 > 20000) {
            Serial.println("\n[NET] WiFi timeout, retrying...");
            WiFi.disconnect();
            delay(1000);
            WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
            t0 = millis();
        }
    }
    Serial.printf("\n[NET] WiFi connected: %s\n", WiFi.localIP().toString().c_str());
}

// ── WebSocket event handler ───────────────────────────────────────────────────
static void on_ws_event(WStype_t type, uint8_t* payload, size_t length) {
    switch (type) {
    case WStype_CONNECTED:
        Serial.println("[WS] Connected");
        g_ws_connected    = true;
        _reconnect_delay  = RECONNECT_MIN_MS;
        // Send auth
        {
            JsonDocument doc;
            doc["type"]  = "auth";
            doc["token"] = DEVICE_TOKEN;
            char buf[128];
            serializeJson(doc, buf);
            ws.sendTXT(buf);
        }
        // Show idle face
        {
            OledCmd cmd{};
            cmd.view = OledView::FACE;
            cmd.expr = Expression::IDLE;
            oled_push_cmd(cmd);
        }
        break;

    case WStype_DISCONNECTED:
        Serial.println("[WS] Disconnected");
        g_ws_connected = false;
        {
            OledCmd cmd{};
            cmd.view    = OledView::OFFLINE;
            cmd.gimmick = Gimmick::NONE;
            oled_push_cmd(cmd);
        }
        break;

    case WStype_TEXT:
        handle_json_msg(payload, length);
        break;

    case WStype_PING:
        Serial.println("[WS] Ping");
        break;

    case WStype_PONG:
        Serial.println("[WS] Pong");
        break;

    default:
        break;
    }
}

// ── Parse incoming JSON command from PC ──────────────────────────────────────
static void handle_json_msg(uint8_t* payload, size_t len) {
    JsonDocument doc;
    DeserializationError err = deserializeJson(doc, payload, len);
    if (err) {
        Serial.printf("[WS] JSON err: %s\n", err.c_str());
        return;
    }

    const char* type = doc["type"] | "unknown";
    Serial.printf("[WS] msg: %s\n", type);

    OledCmd cmd{};

    // ── oled_cmd ─────────────────────────────────────────────────────────────
    if (strcmp(type, "oled_cmd") == 0) {
        const char* view_s = doc["view"] | "face";
        const char* expr_s = doc["expr"] | "idle";
        const char* gimm_s = doc["gimmick"] | "none";
        const char* text_s = doc["text"]    | "";

        // Map view string → enum
        if      (strcmp(view_s,"face")    == 0) cmd.view = OledView::FACE;
        else if (strcmp(view_s,"clock")   == 0) cmd.view = OledView::CLOCK;
        else if (strcmp(view_s,"timer")   == 0) cmd.view = OledView::TIMER;
        else if (strcmp(view_s,"alarm")   == 0) cmd.view = OledView::ALARM;
        else if (strcmp(view_s,"toast")   == 0) cmd.view = OledView::TOAST;
        else if (strcmp(view_s,"loading") == 0) cmd.view = OledView::LOADING;
        else if (strcmp(view_s,"music")   == 0) cmd.view = OledView::MUSIC;
        else if (strcmp(view_s,"gimmick") == 0) cmd.view = OledView::GIMMICK;
        else                                     cmd.view = OledView::FACE;

        // Map expression string → enum  (PC side → firmware enum)
        if      (strcmp(expr_s,"idle")      == 0) cmd.expr = Expression::IDLE;
        else if (strcmp(expr_s,"happy")     == 0) cmd.expr = Expression::HAPPY;
        else if (strcmp(expr_s,"sad")       == 0) cmd.expr = Expression::SAD;
        else if (strcmp(expr_s,"angry")     == 0) cmd.expr = Expression::ANGRY;
        else if (strcmp(expr_s,"surprised") == 0) cmd.expr = Expression::SURPRISED;
        else if (strcmp(expr_s,"sleepy")    == 0) cmd.expr = Expression::SLEEPY;
        else if (strcmp(expr_s,"thinking")  == 0) cmd.expr = Expression::THINKING;
        else if (strcmp(expr_s,"love")      == 0) cmd.expr = Expression::LOVE;
        else if (strcmp(expr_s,"wink")      == 0) cmd.expr = Expression::WINK;
        else if (strcmp(expr_s,"dizzy")     == 0) cmd.expr = Expression::DIZZY;
        else if (strcmp(expr_s,"confused")  == 0) cmd.expr = Expression::CONFUSED;
        else if (strcmp(expr_s,"excited")   == 0) cmd.expr = Expression::EXCITED;
        else if (strcmp(expr_s,"dead")      == 0) cmd.expr = Expression::DEAD;
        // PC-side aliases
        else if (strcmp(expr_s,"listening") == 0) cmd.expr = Expression::SURPRISED;
        else if (strcmp(expr_s,"speaking")  == 0) cmd.expr = Expression::EXCITED;
        else if (strcmp(expr_s,"sleeping")  == 0) cmd.expr = Expression::SLEEPY;
        else if (strcmp(expr_s,"error")     == 0) cmd.expr = Expression::CONFUSED;
        else                                        cmd.expr = Expression::IDLE;

        // Map gimmick string → enum
        if      (strcmp(gimm_s,"sparkle")   == 0) cmd.gimmick = Gimmick::SPARKLE;
        else if (strcmp(gimm_s,"snake")     == 0) cmd.gimmick = Gimmick::SNAKE;
        else if (strcmp(gimm_s,"matrix")    == 0) cmd.gimmick = Gimmick::MATRIX;
        else if (strcmp(gimm_s,"heartbeat") == 0) cmd.gimmick = Gimmick::HEARTBEAT;
        else if (strcmp(gimm_s,"fireworks") == 0) cmd.gimmick = Gimmick::FIREWORKS;
        else if (strcmp(gimm_s,"glitch")    == 0) cmd.gimmick = Gimmick::GLITCH;
        else if (strcmp(gimm_s,"ghost")     == 0) cmd.gimmick = Gimmick::GHOST;
        else if (strcmp(gimm_s,"bounce")    == 0) cmd.gimmick = Gimmick::BOUNCE;
        else if (strcmp(gimm_s,"count3")    == 0) cmd.gimmick = Gimmick::COUNT_3;
        else                                        cmd.gimmick = Gimmick::NONE;

        strncpy(cmd.text, text_s, sizeof(cmd.text)-1);
        cmd.brightness = doc["brightness"] | 255;
        oled_push_cmd(cmd);
    }

    // ── clock_sync ───────────────────────────────────────────────────────────
    else if (strcmp(type, "clock_sync") == 0) {
        uint32_t epoch = doc["epoch"] | 0;
        if (epoch > 0) {
            g_epoch_offset = epoch - (millis() / 1000);
        }
    }

    // ── timer_sync ───────────────────────────────────────────────────────────
    else if (strcmp(type, "timer_sync") == 0) {
        cmd.view    = OledView::TIMER;
        cmd.param1  = doc["remaining_s"] | 0;   // remaining seconds
        cmd.param2  = doc["total_s"]     | 0;   // total seconds (for progress bar)
        strncpy(cmd.text, doc["label"] | "Timer", sizeof(cmd.text)-1);
        oled_push_cmd(cmd);
    }

    // ── music_sync ───────────────────────────────────────────────────────────
    else if (strcmp(type, "music_sync") == 0) {
        cmd.view = OledView::MUSIC;
        strncpy(cmd.text, doc["title"] | "Playing...", sizeof(cmd.text)-1);
        oled_push_cmd(cmd);
    }

    // ── pong ─────────────────────────────────────────────────────────────────
    else if (strcmp(type, "pong") == 0) {
        // heartbeat acknowledged
    }

    // ── mic_config ───────────────────────────────────────────────────────────
    else if (strcmp(type, "mic_config") == 0) {
        // future: adjust gain/vad threshold
    }
}

// ── Public API ───────────────────────────────────────────────────────────────
void network_init() {
    wifi_connect();
    ws.begin(PC_HOST, PC_PORT, PC_WS_PATH);
    ws.onEvent(on_ws_event);
    ws.setReconnectInterval(RECONNECT_MIN_MS);
    ws.enableHeartbeat(HEARTBEAT_MS, 3000, 2);
}

void network_loop() {
    ws.loop();
}

void ws_send_json(const char* json) {
    if (g_ws_connected) ws.sendTXT(json);
}

void ws_send_audio(const uint8_t* data, size_t len) {
    if (g_ws_connected && g_ptt_active) ws.sendBIN(data, len);
}
