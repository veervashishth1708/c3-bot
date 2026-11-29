// ══════════════════════════════════════════════════════════════════════════════
//  microphone.cpp — INMP441 I2S driver + PTT button + audio streaming
// ══════════════════════════════════════════════════════════════════════════════
#include <Arduino.h>
#include <driver/i2s.h>
#include <ArduinoJson.h>
#include "config.h"
#include "network_client.h"
#include "oled_display.h"
#include "oled_protocol.h"
#include "microphone.h"

// ── I2S config ────────────────────────────────────────────────────────────────
static const i2s_config_t i2s_cfg = {
    .mode                 = (i2s_mode_t)(I2S_MODE_MASTER | I2S_MODE_RX),
    .sample_rate          = I2S_SAMPLE_RATE,
    .bits_per_sample      = I2S_BITS_PER_SAMPLE_32BIT,  // INMP441 always sends 32-bit
    .channel_format       = I2S_CHANNEL_FMT_ONLY_LEFT,  // L/R tied to GND
    .communication_format = I2S_COMM_FORMAT_STAND_I2S,
    .intr_alloc_flags     = ESP_INTR_FLAG_LEVEL1,
    .dma_buf_count        = 4,
    .dma_buf_len          = 256,
    .use_apll             = false,
    .tx_desc_auto_clear   = false,
    .fixed_mclk           = 0
};

static const i2s_pin_config_t i2s_pins = {
    .bck_io_num   = I2S_SCK_PIN,
    .ws_io_num    = I2S_WS_PIN,
    .data_out_num = I2S_PIN_NO_CHANGE,
    .data_in_num  = I2S_SD_PIN
};

// ── Audio frame buffer ────────────────────────────────────────────────────────
// INMP441 gives 32-bit samples; we keep upper 16 bits (actual audio)
static int16_t  _audio_buf[MIC_FRAME_SIZE];
static int32_t  _raw_buf[MIC_FRAME_SIZE];

// ── PTT state ──────────────────────────────────────────────────────────────────
static bool     _btn_last   = HIGH;
static uint32_t _btn_time   = 0;

// ── Microphone task ───────────────────────────────────────────────────────────
static void mic_task(void* arg) {
    size_t bytes_read = 0;

    for (;;) {
        // ── PTT debounce ─────────────────────────────────────────────────────
        bool btn_now = digitalRead(BTN_PTT_PIN);
        if (btn_now != _btn_last && (millis() - _btn_time) > DEBOUNCE_MS) {
            _btn_last = btn_now;
            _btn_time = millis();

            if (btn_now == LOW) {
                // Button pressed → PTT start
                g_ptt_active = true;
                ws_send_json("{\"type\":\"ptt_start\"}");
                Serial.println("[MIC] PTT start");
                // Flash LED
                digitalWrite(LED_BUILTIN_PIN, LOW);  // active-LOW
                // Show listening face
                OledCmd cmd{};
                cmd.view = OledView::FACE;
                cmd.expr = Expression::SURPRISED;
                oled_push_cmd(cmd);
            } else {
                // Button released → PTT stop
                g_ptt_active = false;
                ws_send_json("{\"type\":\"ptt_stop\"}");
                Serial.println("[MIC] PTT stop");
                digitalWrite(LED_BUILTIN_PIN, HIGH); // off
                // Return to idle face
                OledCmd cmd{};
                cmd.view = OledView::FACE;
                cmd.expr = Expression::THINKING;
                oled_push_cmd(cmd);
            }
        }

        // ── Audio capture & stream ────────────────────────────────────────────
        if (g_ptt_active) {
            esp_err_t ret = i2s_read(I2S_PORT, _raw_buf,
                                     MIC_FRAME_SIZE * sizeof(int32_t),
                                     &bytes_read, portMAX_DELAY);
            if (ret == ESP_OK && bytes_read > 0) {
                size_t samples = bytes_read / sizeof(int32_t);
                for (size_t i = 0; i < samples; i++) {
                    _audio_buf[i] = (int16_t)(_raw_buf[i] >> 14); // 32→16 bit
                }
                ws_send_audio((const uint8_t*)_audio_buf,
                              samples * sizeof(int16_t));
            }
        } else {
            // Drain I2S to prevent buffer overflow when idle
            i2s_read(I2S_PORT, _raw_buf,
                     MIC_FRAME_SIZE * sizeof(int32_t),
                     &bytes_read, 10 / portTICK_PERIOD_MS);
        }

        vTaskDelay(1 / portTICK_PERIOD_MS);
    }
}

// ── Public API ────────────────────────────────────────────────────────────────
void microphone_init() {
    i2s_driver_install(I2S_PORT, &i2s_cfg, 0, nullptr);
    i2s_set_pin(I2S_PORT, &i2s_pins);
    i2s_zero_dma_buffer(I2S_PORT);
    Serial.println("[MIC] I2S driver installed");

    pinMode(BTN_PTT_PIN, INPUT_PULLUP);
    pinMode(LED_BUILTIN_PIN, OUTPUT);
    digitalWrite(LED_BUILTIN_PIN, HIGH); // off
}

void microphone_start_task() {
    xTaskCreatePinnedToCore(mic_task, "mic_task",
                            4096, nullptr, 2, nullptr, 1);
}
