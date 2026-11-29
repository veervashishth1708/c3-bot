// ══════════════════════════════════════════════════════════════════════════════
//  main.cpp — ESP32-C3 Bot firmware entry point
//  Board: ESP32-C3 Super Mini (HW-466AB)
// ══════════════════════════════════════════════════════════════════════════════
#include <Arduino.h>
#include "config.h"
#include "oled_display.h"
#include "oled_protocol.h"
#include "network_client.h"
#include "microphone.h"

void setup() {
    Serial.begin(115200);
    delay(500);
    Serial.println("\n\n[C3BOT] Booting...");

    // ── OLED: show boot screen immediately ───────────────────────────────────
    oled_init();
    oled_start_task();   // Core 0 display task

    // ── Boot logo delay ───────────────────────────────────────────────────────
    OledCmd boot_cmd{};
    boot_cmd.view    = OledView::BOOT;
    boot_cmd.gimmick = Gimmick::NONE;
    snprintf(boot_cmd.text, sizeof(boot_cmd.text), "Starting...");
    oled_push_cmd(boot_cmd);
    delay(BOOT_LOGO_MS);

    // ── WiFi + WebSocket ──────────────────────────────────────────────────────
    network_init();

    // ── I2S Microphone ────────────────────────────────────────────────────────
    microphone_init();
    microphone_start_task();  // Core 1 mic + PTT task

    Serial.println("[C3BOT] Setup complete");
}

void loop() {
    // WebSocket keep-alive + event pump (must run on Core 1 / main loop)
    network_loop();

    // Small yield to let FreeRTOS breathe
    delay(1);
}
