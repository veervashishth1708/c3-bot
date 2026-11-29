#pragma once
#include <WebSocketsClient.h>
#include "oled_protocol.h"

// ── State shared between modules ──────────────────────────────────────────────
extern volatile bool     g_ws_connected;
extern volatile bool     g_ptt_active;
extern volatile uint32_t g_epoch_offset;   // local epoch = millis()/1000 + offset
extern QueueHandle_t     g_oled_queue;     // display task command queue

void network_init();         // connect WiFi + open WebSocket
void network_loop();         // call from main loop
void ws_send_json(const char* json);
void ws_send_audio(const uint8_t* data, size_t len);
