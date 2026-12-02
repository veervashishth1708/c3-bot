// ══════════════════════════════════════════════════════════════════════════════
//  oled_display.cpp — FreeRTOS display task, compositor, brightness control
// ══════════════════════════════════════════════════════════════════════════════
#include <Arduino.h>
#include <Wire.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#include "config.h"
#include "oled_protocol.h"
#include "oled_display.h"
#include "network_client.h"

// ── Shared display object (extern in expression/views .cpp) ──────────────────
Adafruit_SSD1306 display(SCREEN_WIDTH, SCREEN_HEIGHT,
                          &Wire, OLED_RST_PIN, OLED_I2C_FREQ, OLED_I2C_FREQ);

// ── FreeRTOS queue for commands ───────────────────────────────────────────────
QueueHandle_t g_oled_queue;

// ── Current state ─────────────────────────────────────────────────────────────
static OledCmd    _cur_cmd;
static uint32_t   _toast_expires  = 0;   // millis() when toast auto-dismisses
static uint32_t   _gimmick_expires = 0;  // gimmick plays for N seconds
static OledView   _pre_gimmick_view = OledView::FACE;
static Expression _pre_gimmick_expr = Expression::IDLE;
static uint32_t   _pixel_shift_ms  = 0; // burn-in shift timer
static int8_t     _pixel_shift_x   = 0;
static int8_t     _pixel_shift_y   = 0;

// ── Forward declarations ──────────────────────────────────────────────────────
extern void expr_init();
extern void expr_render(Expression e, uint32_t now);
extern void gimmick_render(Gimmick g, uint32_t now);
extern void view_clock(uint32_t epoch_offset);
extern void view_timer(uint32_t remaining, uint32_t total, const char* label);
extern void view_alarm(uint32_t now);
extern void view_toast(const char* text, Expression bg_expr, uint32_t now);
extern void view_loading(const char* label, uint32_t now);
extern void view_music(const char* title, uint32_t now);
extern void view_offline(uint32_t now);
extern void view_boot(const char* label, uint32_t now);

// ── Burn-in prevention: shift all content ±1 px every 30 s ───────────────────
static void update_burn_in(uint32_t now) {
    if (now - _pixel_shift_ms > 30000) {
        _pixel_shift_ms = now;
        _pixel_shift_x  = random(-1, 2);
        _pixel_shift_y  = random(-1, 2);
        display.setRotation(0);
        display.startscrollleft(0x00, 0x0F); // gentle scroll ~5 s
        delay(5000);
        display.stopscroll();
    }
}

// ── Render one frame ──────────────────────────────────────────────────────────
static void render_frame(uint32_t now) {
    display.clearDisplay();

    // ── Gimmick override: fullscreen animation (auto-expires after ~5 s) ─────
    if (_cur_cmd.gimmick != Gimmick::NONE && _cur_cmd.gimmick != Gimmick::BOOT_LOGO) {
        if (now < _gimmick_expires) {
            gimmick_render(_cur_cmd.gimmick, now);
            display.display();
            return;
        } else {
            // Gimmick done — restore pre-gimmick view
            _cur_cmd.gimmick = Gimmick::NONE;
            _cur_cmd.view    = _pre_gimmick_view;
            _cur_cmd.expr    = _pre_gimmick_expr;
        }
    }

    // ── Toast auto-dismiss ────────────────────────────────────────────────────
    if (_cur_cmd.view == OledView::TOAST && now >= _toast_expires) {
        _cur_cmd.view = OledView::FACE;
    }

    // ── Render current view ───────────────────────────────────────────────────
    switch (_cur_cmd.view) {
    case OledView::BOOT:
        view_boot(_cur_cmd.text[0] ? _cur_cmd.text : "Starting...", now);
        break;
    case OledView::FACE:
        expr_render(_cur_cmd.expr, now);
        break;
    case OledView::CLOCK:
        view_clock(g_epoch_offset);
        break;
    case OledView::TIMER:
        view_timer(_cur_cmd.param1, _cur_cmd.param2, _cur_cmd.text);
        break;
    case OledView::ALARM:
        view_alarm(now);
        break;
    case OledView::TOAST:
        view_toast(_cur_cmd.text, _cur_cmd.expr, now);
        break;
    case OledView::LOADING:
        view_loading(_cur_cmd.text[0] ? _cur_cmd.text : "Loading...", now);
        break;
    case OledView::MUSIC:
        view_music(_cur_cmd.text[0] ? _cur_cmd.text : "Playing...", now);
        break;
    case OledView::OFFLINE:
        view_offline(now);
        break;
    case OledView::GIMMICK:
        // Shouldn't reach here, handled above
        break;
    }

    // ── Timer countdown tick (local between syncs) ───────────────────────────
    static uint32_t _last_tick = 0;
    if (_cur_cmd.view == OledView::TIMER && _cur_cmd.param1 > 0) {
        if (now - _last_tick >= 1000) {
            _last_tick = now;
            _cur_cmd.param1--;
        }
    }

    display.display();
}

// ── FreeRTOS display task ─────────────────────────────────────────────────────
static void display_task(void* arg) {
    uint32_t last_frame = 0;
    const uint32_t frame_ms = 1000 / OLED_FPS_TARGET;

    for (;;) {
        // Drain queue (non-blocking)
        OledCmd incoming;
        while (xQueueReceive(g_oled_queue, &incoming, 0) == pdTRUE) {
            uint32_t now = millis();

            // Handle gimmick: save current view, set expiry
            if (incoming.gimmick != Gimmick::NONE &&
                incoming.gimmick != Gimmick::BOOT_LOGO &&
                incoming.gimmick != Gimmick::WIFI_SCAN) {
                _pre_gimmick_view  = _cur_cmd.view;
                _pre_gimmick_expr  = _cur_cmd.expr;
                _gimmick_expires   = now + 5000;
            }

            // Handle toast: set expiry
            if (incoming.view == OledView::TOAST) {
                _toast_expires = now + 3000;
            }

            _cur_cmd = incoming;
        }

        uint32_t now = millis();
        if (now - last_frame >= frame_ms) {
            last_frame = now;
            render_frame(now);
        }

        vTaskDelay(5 / portTICK_PERIOD_MS);
    }
}

// ── Public API ────────────────────────────────────────────────────────────────
void oled_init() {
    Wire.begin(OLED_SDA_PIN, OLED_SCL_PIN, OLED_I2C_FREQ);

    // Probe I2C address (0x3C standard, auto-fallback to 0x3D)
    uint8_t addr = OLED_ADDR;
    Wire.beginTransmission(addr);
    if (Wire.endTransmission() != 0) {
        Wire.beginTransmission(0x3D);
        if (Wire.endTransmission() == 0) {
            addr = 0x3D;
        }
    }

    // Pass periphBegin=false so Adafruit_SSD1306 keeps our custom SDA/SCL pins
    if (!display.begin(SSD1306_SWITCHCAPVCC, addr, true, false)) {
        Serial.println("[OLED] I2C Init FAILED");
        return;
    }
    display.clearDisplay();
    display.setTextColor(SSD1306_WHITE);
    display.setTextWrap(false);

    // Boot logo immediately
    display.setTextSize(2);
    display.setCursor(16, 8);
    display.print("C3 Bot");
    display.setTextSize(1);
    display.setCursor(16, 32);
    display.print("Booting...");
    display.display();

    expr_init();

    g_oled_queue = xQueueCreate(8, sizeof(OledCmd));
    Serial.printf("[OLED] I2C Ready at 0x%02X (SDA=GPIO%d, SCL=GPIO%d)\n",
                  addr, OLED_SDA_PIN, OLED_SCL_PIN);
}

void oled_start_task() {
    xTaskCreatePinnedToCore(display_task, "oled_task",
                            8192, nullptr, 1, nullptr, 0);  // Core 0
}

void oled_push_cmd(const OledCmd& cmd) {
    if (g_oled_queue) {
        xQueueSend(g_oled_queue, &cmd, 0);
    }
}
