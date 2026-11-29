// ══════════════════════════════════════════════════════════════════════════════
//  oled_views.cpp — clock, timer, loading, music, toast, gimmicks
// ══════════════════════════════════════════════════════════════════════════════
#include <Arduino.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#include <time.h>
#include "config.h"
#include "oled_protocol.h"
#include "network_client.h"

extern Adafruit_SSD1306 display;
void expr_render(Expression e, uint32_t now);  // from oled_expressions.cpp

// ── Status bar (bottom 12 px) ─────────────────────────────────────────────────
static void draw_status_bar(bool wifi_ok) {
    int y = SCREEN_HEIGHT - 11;
    display.drawFastHLine(0, y, SCREEN_WIDTH, SSD1306_WHITE);
    // WiFi icon
    if (wifi_ok) {
        display.drawCircle(6, SCREEN_HEIGHT - 5, 4, SSD1306_WHITE);
        display.drawCircle(6, SCREEN_HEIGHT - 5, 2, SSD1306_WHITE);
        display.drawPixel(6, SCREEN_HEIGHT - 5, SSD1306_WHITE);
    } else {
        display.drawLine(3, SCREEN_HEIGHT - 8, 9, SCREEN_HEIGHT - 2, SSD1306_WHITE);
    }
}

// ── CLOCK view ────────────────────────────────────────────────────────────────
void view_clock(uint32_t epoch_offset) {
    uint32_t epoch = millis() / 1000 + epoch_offset;
    struct tm t;
    time_t tt = (time_t)epoch;
    localtime_r(&tt, &t);

    display.setTextSize(3);
    display.setTextColor(SSD1306_WHITE);
    // HH:MM centered (3×5 font → each char ~18 px wide at size 3)
    char time_str[6];
    snprintf(time_str, sizeof(time_str), "%02d:%02d", t.tm_hour, t.tm_min);
    int16_t tx = (SCREEN_WIDTH - (5 * 18)) / 2;
    display.setCursor(tx, 8);
    display.print(time_str);

    // Date — smaller
    display.setTextSize(1);
    char date_str[16];
    const char* days[] = {"Sun","Mon","Tue","Wed","Thu","Fri","Sat"};
    const char* mons[] = {"Jan","Feb","Mar","Apr","May","Jun",
                           "Jul","Aug","Sep","Oct","Nov","Dec"};
    snprintf(date_str, sizeof(date_str), "%s %d %s",
             days[t.tm_wday], t.tm_mday, mons[t.tm_mon]);
    int16_t dx = (SCREEN_WIDTH - (strlen(date_str) * 6)) / 2;
    display.setCursor(dx, 46);
    display.print(date_str);
}

// ── TIMER view ────────────────────────────────────────────────────────────────
void view_timer(uint32_t remaining_s, uint32_t total_s, const char* label) {
    uint32_t mins = remaining_s / 60;
    uint32_t secs = remaining_s % 60;

    // Large countdown
    display.setTextSize(3);
    display.setTextColor(SSD1306_WHITE);
    char buf[8];
    snprintf(buf, sizeof(buf), "%02lu:%02lu", (unsigned long)mins, (unsigned long)secs);
    int16_t tx = (SCREEN_WIDTH - (5 * 18)) / 2;
    display.setCursor(tx, 6);
    display.print(buf);

    // Progress bar
    int bar_w = SCREEN_WIDTH - 8;
    int bar_h = 6;
    int bar_x = 4;
    int bar_y = 46;
    display.drawRect(bar_x, bar_y, bar_w, bar_h, SSD1306_WHITE);
    if (total_s > 0) {
        float prog = 1.0f - (float)remaining_s / (float)total_s;
        int fill = (int)(prog * (bar_w - 2));
        if (fill > 0)
            display.fillRect(bar_x + 1, bar_y + 1, fill, bar_h - 2, SSD1306_WHITE);
    }

    // Label
    display.setTextSize(1);
    int lx = (SCREEN_WIDTH - (strlen(label) * 6)) / 2;
    display.setCursor(lx < 0 ? 0 : lx, 56);
    display.print(label);
}

// ── ALARM ringing view ────────────────────────────────────────────────────────
void view_alarm(uint32_t now) {
    // Alternating flash
    bool phase = (now / 300) % 2 == 0;
    display.setTextSize(2);
    display.setTextColor(SSD1306_WHITE);
    if (phase) {
        display.setCursor(26, 10);
        display.print("ALARM!");
        // Bell glyph (simple)
        display.fillRoundRect(52, 32, 24, 18, 4, SSD1306_WHITE);
        display.fillRect(60, 50, 8, 4, SSD1306_WHITE);
    }
    display.setTextSize(1);
    display.setCursor(14, 56);
    display.print("Press PTT to snooze");
}

// ── TOAST / text popup ────────────────────────────────────────────────────────
void view_toast(const char* text, Expression bg_expr, uint32_t now) {
    // Background face (smaller)
    expr_render(bg_expr, now);
    // Toast box
    int tw = strlen(text) * 6 + 8;
    if (tw > SCREEN_WIDTH - 4) tw = SCREEN_WIDTH - 4;
    int tx = (SCREEN_WIDTH - tw) / 2;
    int ty = 48;
    display.fillRect(tx, ty, tw, 14, SSD1306_BLACK);
    display.drawRect(tx, ty, tw, 14, SSD1306_WHITE);
    display.setTextSize(1);
    display.setTextColor(SSD1306_WHITE);
    display.setCursor(tx + 4, ty + 3);
    // Truncate
    char trunc[22];
    strncpy(trunc, text, 21); trunc[21] = 0;
    display.print(trunc);
}

// ── LOADING spinner ───────────────────────────────────────────────────────────
void view_loading(const char* label, uint32_t now) {
    int cx = SCREEN_WIDTH / 2;
    int cy = 28;
    int r  = 14;
    // Spinning arc (8 segments)
    uint32_t seg = (now / 125) % 8;
    for (uint8_t i = 0; i < 8; i++) {
        float angle = i * PI / 4.0f;
        int x = cx + (int)(r * cosf(angle));
        int y = cy + (int)(r * sinf(angle));
        int dist = (i - seg + 8) % 8;
        if (dist < 4) {
            display.fillCircle(x, y, (dist == 0) ? 3 : (dist == 1) ? 2 : 1,
                               SSD1306_WHITE);
        }
    }
    display.setTextSize(1);
    display.setTextColor(SSD1306_WHITE);
    int lx = (SCREEN_WIDTH - (strlen(label) * 6)) / 2;
    display.setCursor(lx < 0 ? 0 : lx, 50);
    display.print(label);
}

// ── MUSIC EQ bars ────────────────────────────────────────────────────────────
static uint8_t _eq_bars[8] = {4,8,12,10,14,8,6,4};
static uint32_t _eq_last = 0;

void view_music(const char* title, uint32_t now) {
    if (now - _eq_last > 120) {
        _eq_last = now;
        for (int i = 0; i < 8; i++) {
            int delta = random(-3, 4);
            _eq_bars[i] = constrain(_eq_bars[i] + delta, 2, 28);
        }
    }
    int bw = 10;
    int gap = 4;
    int total_w = 8 * bw + 7 * gap;
    int start_x = (SCREEN_WIDTH - total_w) / 2;
    int base_y  = 46;
    for (int i = 0; i < 8; i++) {
        int x = start_x + i * (bw + gap);
        int h = _eq_bars[i];
        display.fillRect(x, base_y - h, bw, h, SSD1306_WHITE);
    }
    // Track title
    display.setTextSize(1);
    display.setTextColor(SSD1306_WHITE);
    int tx = (SCREEN_WIDTH - (strlen(title) * 6)) / 2;
    display.setCursor(tx < 0 ? 0 : tx, 54);
    // Scroll if too long: just truncate for now
    char trunc[22];
    strncpy(trunc, title, 21); trunc[21] = 0;
    display.print(trunc);
}

// ── OFFLINE badge ─────────────────────────────────────────────────────────────
void view_offline(uint32_t now) {
    // Idle face in background
    expr_render(Expression::SAD, now);
    // Overlay badge
    display.setTextSize(1);
    display.setTextColor(SSD1306_WHITE);
    display.fillRoundRect(28, 50, 72, 12, 3, SSD1306_BLACK);
    display.drawRoundRect(28, 50, 72, 12, 3, SSD1306_WHITE);
    display.setCursor(32, 53);
    display.print("No Connection");
}

// ── BOOT logo ─────────────────────────────────────────────────────────────────
void view_boot(const char* label, uint32_t now) {
    display.setTextSize(2);
    display.setTextColor(SSD1306_WHITE);
    display.setCursor(16, 8);
    display.print("C3 Bot");

    // Loading bars growing from bottom
    uint32_t elapsed = now;
    int fill = (int)((elapsed % BOOT_LOGO_MS) * (SCREEN_WIDTH - 8) / BOOT_LOGO_MS);
    display.drawRect(4, 46, SCREEN_WIDTH - 8, 8, SSD1306_WHITE);
    display.fillRect(5, 47, fill, 6, SSD1306_WHITE);

    display.setTextSize(1);
    int lx = (SCREEN_WIDTH - strlen(label) * 6) / 2;
    display.setCursor(lx < 0 ? 0 : lx, 58);
    display.print(label);
}

// ══════════════════════════════════════════════════════════════════════════════
//  GIMMICKS
// ══════════════════════════════════════════════════════════════════════════════

// ── Sparkle ───────────────────────────────────────────────────────────────────
static void gimmick_sparkle(uint32_t now) {
    // 20 random pixels, refreshed every 80 ms
    static uint32_t last = 0;
    static int16_t xs[20], ys[20];
    if (now - last > 80) {
        last = now;
        for (int i = 0; i < 20; i++) {
            xs[i] = random(0, SCREEN_WIDTH);
            ys[i] = random(0, SCREEN_HEIGHT - 12);
        }
    }
    for (int i = 0; i < 20; i++) display.drawPixel(xs[i], ys[i], SSD1306_WHITE);
}

// ── Snake ─────────────────────────────────────────────────────────────────────
static void gimmick_snake(uint32_t now) {
    int seg  = (now / 60) % (SCREEN_WIDTH + SCREEN_HEIGHT);
    int head_x = seg % SCREEN_WIDTH;
    int head_y = (seg / SCREEN_WIDTH) * 8 % (SCREEN_HEIGHT - 12);
    for (int i = 0; i < 12; i++) {
        int sx = (head_x - i + SCREEN_WIDTH) % SCREEN_WIDTH;
        display.drawPixel(sx, head_y, SSD1306_WHITE);
    }
}

// ── Matrix rain ───────────────────────────────────────────────────────────────
static void gimmick_matrix(uint32_t now) {
    static uint32_t last = 0;
    static uint8_t cols[16];
    if (now - last > 100) {
        last = now;
        for (int c = 0; c < 16; c++) {
            cols[c] = (cols[c] + 1) % (SCREEN_HEIGHT - 12);
        }
    }
    for (int c = 0; c < 16; c++) {
        int x = c * 8;
        int y = cols[c];
        display.setCursor(x, y);
        display.setTextSize(1);
        display.setTextColor(SSD1306_WHITE);
        display.print((char)(random(33, 126)));
    }
}

// ── Heartbeat EKG ────────────────────────────────────────────────────────────
static void gimmick_heartbeat(uint32_t now) {
    int offset = (now / 8) % SCREEN_WIDTH;
    int baseline = 32;
    // Simple EKG waveform pattern (repeating)
    static const int8_t wave[] = {0,0,0,1,3,10,20,-15,5,2,0,0,0,0,0,0};
    int wl = sizeof(wave);
    for (int x = 0; x < SCREEN_WIDTH; x++) {
        int idx = (x + offset) % wl;
        int y = baseline - wave[idx];
        display.drawPixel(x, constrain(y, 0, SCREEN_HEIGHT - 13), SSD1306_WHITE);
    }
    display.setCursor(2, 54); display.setTextSize(1);
    display.setTextColor(SSD1306_WHITE);
    display.print("♥ 72 BPM");
}

// ── Fireworks ────────────────────────────────────────────────────────────────
static void gimmick_fireworks(uint32_t now) {
    uint32_t phase = (now / 50) % 32;
    int cx = 32 + (now / 2000 % 3) * 32;
    int cy = 20 + (now / 3000 % 2) * 10;
    if (phase < 16) {
        int r = phase * 2;
        display.drawCircle(cx, cy, r, SSD1306_WHITE);
        // Sparks
        for (int a = 0; a < 360; a += 45) {
            float rad = a * PI / 180.0f;
            int sx = cx + (int)((r + 2) * cosf(rad));
            int sy = cy + (int)((r + 2) * sinf(rad));
            display.drawPixel(sx, constrain(sy, 0, SCREEN_HEIGHT-13), SSD1306_WHITE);
        }
    }
}

// ── Ghost walk ────────────────────────────────────────────────────────────────
static void gimmick_ghost(uint32_t now) {
    int gx = (now / 30) % (SCREEN_WIDTH + 20) - 10;
    int gy = 20;
    // Ghost body
    display.fillRoundRect(gx, gy, 20, 20, 8, SSD1306_WHITE);
    // Eyes (black holes)
    display.fillCircle(gx + 5, gy + 7, 3, SSD1306_BLACK);
    display.fillCircle(gx + 14, gy + 7, 3, SSD1306_BLACK);
    // Wavy bottom
    for (int i = 0; i < 4; i++) {
        bool up = (i + (now / 200)) % 2 == 0;
        int bx = gx + i * 5;
        display.fillRect(bx, gy + 18, 5, up ? 4 : 2, SSD1306_BLACK);
    }
}

// ── Bounce ball ───────────────────────────────────────────────────────────────
static void gimmick_bounce(uint32_t now) {
    float t  = now / 500.0f;
    int bx   = (int)(SCREEN_WIDTH / 2 + (SCREEN_WIDTH / 2 - 6) * sinf(t * 0.7f));
    int by   = (int)(SCREEN_HEIGHT / 2 - 6 + (SCREEN_HEIGHT / 2 - 12) * fabsf(sinf(t)));
    display.fillCircle(bx, by, 6, SSD1306_WHITE);
    // Shadow
    display.fillEllipse(bx, SCREEN_HEIGHT - 14, 8, 2, SSD1306_WHITE);
}

// ── 3-2-1 Countdown ───────────────────────────────────────────────────────────
static uint32_t _count_start = 0;
static void gimmick_count3(uint32_t now) {
    if (_count_start == 0) _count_start = now;
    uint32_t elapsed = now - _count_start;
    int num = 3 - (int)(elapsed / 1000);
    if (num <= 0) { _count_start = 0; return; }
    display.setTextSize(5);
    display.setTextColor(SSD1306_WHITE);
    display.setCursor(52, 6);
    display.print(num);
}

// ── Glitch ────────────────────────────────────────────────────────────────────
static void gimmick_glitch(uint32_t now) {
    // Random horizontal bars
    for (int i = 0; i < 6; i++) {
        int y = random(0, SCREEN_HEIGHT - 12);
        int w = random(10, SCREEN_WIDTH);
        int x = random(0, SCREEN_WIDTH - w);
        display.invertDisplay(false);
        display.fillRect(x, y, w, random(1, 5), SSD1306_WHITE);
    }
}

// ── Dispatch gimmick render ───────────────────────────────────────────────────
void gimmick_render(Gimmick g, uint32_t now) {
    switch (g) {
    case Gimmick::SPARKLE:   gimmick_sparkle(now);   break;
    case Gimmick::SNAKE:     gimmick_snake(now);     break;
    case Gimmick::MATRIX:    gimmick_matrix(now);    break;
    case Gimmick::HEARTBEAT: gimmick_heartbeat(now); break;
    case Gimmick::FIREWORKS: gimmick_fireworks(now); break;
    case Gimmick::GHOST:     gimmick_ghost(now);     break;
    case Gimmick::BOUNCE:    gimmick_bounce(now);    break;
    case Gimmick::COUNT_3:   gimmick_count3(now);    break;
    case Gimmick::GLITCH:    gimmick_glitch(now);    break;
    default: break;
    }
}
