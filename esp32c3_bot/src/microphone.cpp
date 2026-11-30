// ══════════════════════════════════════════════════════════════════════════════
//  microphone.cpp — MAX4466 Electret Microphone ADC Driver + PTT + Streaming
//  Samples analog OUT on GPIO3 (ADC1_CH3) at 16kHz, removes DC bias,
//  and streams 16-bit PCM audio chunks over WebSocket during PTT.
// ══════════════════════════════════════════════════════════════════════════════
#include <Arduino.h>
#include <ArduinoJson.h>
#include "config.h"
#include "network_client.h"
#include "oled_display.h"
#include "oled_protocol.h"
#include "microphone.h"

// ── Audio frame buffer ────────────────────────────────────────────────────────
static int16_t  _audio_buf[MIC_FRAME_SIZE];
static float    _dc_bias = 2048.0f;  // running DC offset tracking (center of 12-bit ADC)

// ── PTT state ─────────────────────────────────────────────────────────────────
static bool     _btn_last = HIGH;
static uint32_t _btn_time = 0;

// ── Microphone task ───────────────────────────────────────────────────────────
static void mic_task(void* arg) {
    for (;;) {
        // ── PTT debounce ─────────────────────────────────────────────────────
        bool btn_now = (bool)digitalRead(BTN_PTT_PIN);
        if (btn_now != _btn_last && (millis() - _btn_time) > DEBOUNCE_MS) {
            _btn_last = btn_now;
            _btn_time = millis();

            if (btn_now == LOW) {
                // Button pressed → PTT start
                g_ptt_active = true;
                ws_send_json("{\"type\":\"ptt_start\"}");
                Serial.println("[MIC] PTT start");
                digitalWrite(LED_BUILTIN_PIN, LOW);   // active-LOW = LED ON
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
                digitalWrite(LED_BUILTIN_PIN, HIGH);  // LED OFF
                // Return to thinking face while PC processes
                OledCmd cmd{};
                cmd.view = OledView::FACE;
                cmd.expr = Expression::THINKING;
                oled_push_cmd(cmd);
            }
        }

        // ── Audio capture & stream ────────────────────────────────────────────
        if (g_ptt_active) {
            // Read MIC_FRAME_SIZE samples at 16 kHz (62.5 us period)
            uint32_t next_sample_us = micros();

            for (int i = 0; i < MIC_FRAME_SIZE; i++) {
                // Precise pacing for 16 kHz sample rate
                while ((int32_t)(micros() - next_sample_us) < 0) {
                    // spin wait
                }
                next_sample_us += 62;
                if ((i & 1) == 0) next_sample_us += 1; // 62.5 us avg (16,000 Hz)

                int raw = analogRead(MIC_ADC_PIN); // 0..4095 (12-bit)

                // High-pass filter: track and remove DC bias
                _dc_bias += 0.005f * ((float)raw - _dc_bias);
                float ac = (float)raw - _dc_bias;

                // Scale 12-bit AC (-2048..2047) to 16-bit signed PCM (-32768..32767)
                int32_t sample = (int32_t)(ac * 16.0f);
                if (sample > 32767) sample = 32767;
                if (sample < -32768) sample = -32768;
                _audio_buf[i] = (int16_t)sample;
            }

            ws_send_audio((const uint8_t*)_audio_buf, MIC_FRAME_SIZE * sizeof(int16_t));
        } else {
            // While idle, lightly track ambient DC bias so filter is settled when PTT starts
            int raw = analogRead(MIC_ADC_PIN);
            _dc_bias += 0.02f * ((float)raw - _dc_bias);
            vTaskDelay(10 / portTICK_PERIOD_MS);
        }

        vTaskDelay(1 / portTICK_PERIOD_MS);
    }
}

// ── Public API ────────────────────────────────────────────────────────────────
void microphone_init() {
    // Configure ADC pin for MAX4466 analog output
    pinMode(MIC_ADC_PIN, INPUT);
    analogReadResolution(12); // 12-bit (0..4095)
    analogSetAttenuation(ADC_11db); // 0 - 3.1V range (suitable for 3.3V VCC)

    // Pre-seed DC bias
    int initial_read = analogRead(MIC_ADC_PIN);
    if (initial_read > 500 && initial_read < 3500) {
        _dc_bias = (float)initial_read;
    } else {
        _dc_bias = 2048.0f;
    }

    pinMode(BTN_PTT_PIN, INPUT_PULLUP);
    pinMode(LED_BUILTIN_PIN, OUTPUT);
    digitalWrite(LED_BUILTIN_PIN, HIGH);  // off (active-LOW)

    Serial.printf("[MIC] MAX4466 analog mic initialised on GPIO%d (ADC1_CH3), DC bias: %.1f\n",
                  MIC_ADC_PIN, _dc_bias);
}

void microphone_start_task() {
    xTaskCreatePinnedToCore(mic_task, "mic_task",
                            4096, nullptr, 2, nullptr, 1);
}
