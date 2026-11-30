// ══════════════════════════════════════════════════════════════════════════════
//  oled_expressions.cpp — procedural eye engine: 13 expressions + tweening
//  128×64 SSD1306, eyes drawn in top 48 px, status bar in bottom 16 px
// ══════════════════════════════════════════════════════════════════════════════
#include <Arduino.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#include "config.h"
#include "oled_protocol.h"

// Forward-declared from oled_display.cpp
extern Adafruit_SSD1306 display;

// ── Eye geometry constants ───────────────────────────────────────────────────
#define EYE_Y_CENTER   24
#define EYE_L_X        36
#define EYE_R_X        92
#define EYE_MAX_W      28
#define EYE_MAX_H      28
#define PUPIL_R        4

// ── Tweening state ────────────────────────────────────────────────────────────
struct EyeState {
    float w, h;         // current width / height
    float px, py;       // pupil offset from eye centre
    float tgt_w, tgt_h;
    float tgt_px, tgt_py;
};

// Renamed from _L/_R (conflict with ctype.h locale macros)
static EyeState eyeL, eyeR;
static uint32_t _blink_next   = 0;
static uint32_t _saccade_next = 0;
static bool     _blinking     = false;
static uint32_t _blink_phase  = 0;
static Expression _cur_expr   = Expression::IDLE;
static bool     _expr_dirty   = true;

// Linear tween helper — renamed from lerp() to avoid conflict with std::lerp (C++20 / GCC14)
static inline float flerpf(float a, float b, float t) { return a + (b - a) * t; }

// ── Set target eye shape for each expression ──────────────────────────────────
void expr_set(Expression e) {
    if (e == _cur_expr && !_expr_dirty) return;
    _cur_expr   = e;
    _expr_dirty = false;

    switch (e) {
    case Expression::IDLE:
        eyeL.tgt_w = 24; eyeL.tgt_h = 24; eyeL.tgt_px = 0; eyeL.tgt_py = 0;
        eyeR.tgt_w = 24; eyeR.tgt_h = 24; eyeR.tgt_px = 0; eyeR.tgt_py = 0;
        break;
    case Expression::HAPPY:
        eyeL.tgt_w = 26; eyeL.tgt_h = 14; eyeL.tgt_px = 0; eyeL.tgt_py = 4;
        eyeR.tgt_w = 26; eyeR.tgt_h = 14; eyeR.tgt_px = 0; eyeR.tgt_py = 4;
        break;
    case Expression::SAD:
        eyeL.tgt_w = 22; eyeL.tgt_h = 18; eyeL.tgt_px = -2; eyeL.tgt_py = 2;
        eyeR.tgt_w = 22; eyeR.tgt_h = 18; eyeR.tgt_px =  2; eyeR.tgt_py = 2;
        break;
    case Expression::ANGRY:
        eyeL.tgt_w = 24; eyeL.tgt_h = 20; eyeL.tgt_px = 0; eyeL.tgt_py = -2;
        eyeR.tgt_w = 24; eyeR.tgt_h = 20; eyeR.tgt_px = 0; eyeR.tgt_py = -2;
        break;
    case Expression::SURPRISED:
        eyeL.tgt_w = 28; eyeL.tgt_h = 28; eyeL.tgt_px = 0; eyeL.tgt_py = 0;
        eyeR.tgt_w = 28; eyeR.tgt_h = 28; eyeR.tgt_px = 0; eyeR.tgt_py = 0;
        break;
    case Expression::SLEEPY:
        eyeL.tgt_w = 24; eyeL.tgt_h = 10; eyeL.tgt_px = 0; eyeL.tgt_py = 3;
        eyeR.tgt_w = 24; eyeR.tgt_h = 10; eyeR.tgt_px = 0; eyeR.tgt_py = 3;
        break;
    case Expression::THINKING:
        eyeL.tgt_w = 20; eyeL.tgt_h = 18; eyeL.tgt_px = 2;  eyeL.tgt_py = -4;
        eyeR.tgt_w = 24; eyeR.tgt_h = 22; eyeR.tgt_px = 3;  eyeR.tgt_py = -4;
        break;
    case Expression::LOVE:
        eyeL.tgt_w = 20; eyeL.tgt_h = 20; eyeL.tgt_px = 0; eyeL.tgt_py = 0;
        eyeR.tgt_w = 20; eyeR.tgt_h = 20; eyeR.tgt_px = 0; eyeR.tgt_py = 0;
        break;
    case Expression::WINK:
        eyeL.tgt_w = 24; eyeL.tgt_h = 24; eyeL.tgt_px = 0; eyeL.tgt_py = 0;  // normal
        eyeR.tgt_w = 24; eyeR.tgt_h =  2; eyeR.tgt_px = 0; eyeR.tgt_py = 0;  // closed
        break;
    case Expression::DIZZY:
        eyeL.tgt_w = 24; eyeL.tgt_h = 24; eyeL.tgt_px = 0; eyeL.tgt_py = 0;
        eyeR.tgt_w = 24; eyeR.tgt_h = 24; eyeR.tgt_px = 0; eyeR.tgt_py = 0;
        break;
    case Expression::CONFUSED:
        eyeL.tgt_w = 24; eyeL.tgt_h = 20; eyeL.tgt_px = 0; eyeL.tgt_py = -2;
        eyeR.tgt_w = 24; eyeR.tgt_h = 24; eyeR.tgt_px = 0; eyeR.tgt_py =  0;
        break;
    case Expression::EXCITED:
        eyeL.tgt_w = 28; eyeL.tgt_h = 26; eyeL.tgt_px = 0; eyeL.tgt_py = -2;
        eyeR.tgt_w = 28; eyeR.tgt_h = 26; eyeR.tgt_px = 0; eyeR.tgt_py = -2;
        break;
    case Expression::DEAD:
        eyeL.tgt_w = 24; eyeL.tgt_h = 24; eyeL.tgt_px = 0; eyeL.tgt_py = 0;
        eyeR.tgt_w = 24; eyeR.tgt_h = 24; eyeR.tgt_px = 0; eyeR.tgt_py = 0;
        break;
    default:
        break;
    }
}

// ── Autonomous blink / saccade scheduler ─────────────────────────────────────
static void update_autonomous(uint32_t now) {
    // Blink
    if (!_blinking && now >= _blink_next) {
        _blinking    = true;
        _blink_phase = 0;
        _blink_next  = now + random(2500, 6000);
    }
    if (_blinking) {
        _blink_phase += 25;
        float t = _blink_phase / 150.0f;
        if (t <= 0.5f) {
            float h = flerpf(eyeL.tgt_h, 2.0f, t * 2.0f);
            eyeL.h = eyeR.h = h;
        } else if (t <= 1.0f) {
            float h = flerpf(2.0f, eyeL.tgt_h, (t - 0.5f) * 2.0f);
            eyeL.h = eyeR.h = h;
        } else {
            eyeL.h = eyeR.h = eyeL.tgt_h;
            _blinking = false;
        }
    }

    // Saccade – random pupil shift
    if (now >= _saccade_next) {
        float dx = (float)random(-6, 7);
        float dy = (float)random(-4, 5);
        eyeL.tgt_px = eyeR.tgt_px = dx;
        eyeL.tgt_py = eyeR.tgt_py = dy;
        _saccade_next = now + random(1000, 4000);
    }
}

// ── Draw a single eye ─────────────────────────────────────────────────────────
static void draw_eye(int cx, int cy, float w, float h, float px, float py,
                     Expression expr) {
    int hw = (int)(w / 2);
    int hh = (int)(h / 2);

    if (expr == Expression::DIZZY || expr == Expression::DEAD) {
        // X eyes
        display.drawLine(cx - hw, cy - hh, cx + hw, cy + hh, SSD1306_WHITE);
        display.drawLine(cx + hw, cy - hh, cx - hw, cy + hh, SSD1306_WHITE);
        return;
    }

    if (expr == Expression::LOVE) {
        // Heart shape approximation using circles + lines
        int r = hw / 2;
        display.fillCircle(cx - r, cy - 2, r, SSD1306_WHITE);
        display.fillCircle(cx + r, cy - 2, r, SSD1306_WHITE);
        for (int i = 0; i < hw; i++) {
            display.drawLine(cx - hw + i, cy - 2, cx, cy + hh, SSD1306_WHITE);
            display.drawLine(cx + hw - i, cy - 2, cx, cy + hh, SSD1306_WHITE);
        }
        return;
    }

    // Normal filled eye + erase inner to leave border
    display.fillRoundRect(cx - hw, cy - hh, (int)w, (int)h, 4, SSD1306_WHITE);
    if (w > 8 && h > 8) {
        display.fillRoundRect(cx - hw + 2, cy - hh + 2,
                              (int)w - 4, (int)h - 4, 3, SSD1306_BLACK);
        // Pupil
        int ppx = cx + (int)px;
        int ppy = cy + (int)py;
        ppx = constrain(ppx, cx - hw + PUPIL_R + 2, cx + hw - PUPIL_R - 2);
        ppy = constrain(ppy, cy - hh + PUPIL_R + 2, cy + hh - PUPIL_R - 2);
        display.fillCircle(ppx, ppy, PUPIL_R, SSD1306_WHITE);
        // Highlight dot
        display.drawPixel(ppx - 1, ppy - 1, SSD1306_BLACK);
    }

    // Happy: clip bottom half to make arch
    if (expr == Expression::HAPPY) {
        display.fillRect(cx - hw - 1, cy, (int)w + 2, hh + 2, SSD1306_BLACK);
    }
    // Angry: clip top inner corners
    if (expr == Expression::ANGRY) {
        display.fillTriangle(cx - hw, cy - hh, cx - hw + 10, cy - hh,
                             cx - hw, cy - hh + 10, SSD1306_BLACK);
        display.fillTriangle(cx + hw, cy - hh, cx + hw - 10, cy - hh,
                             cx + hw, cy - hh + 10, SSD1306_BLACK);
    }
}

// ── Main expression render (called every frame) ───────────────────────────────
void expr_render(Expression expr, uint32_t now) {
    expr_set(expr);
    if (_cur_expr == Expression::IDLE ||
        _cur_expr == Expression::HAPPY ||
        _cur_expr == Expression::SURPRISED) {
        update_autonomous(now);
    }

    // Tween toward target
    float speed = 0.18f;
    if (!_blinking) {
        eyeL.h = flerpf(eyeL.h, eyeL.tgt_h, speed);
        eyeR.h = flerpf(eyeR.h, eyeR.tgt_h, speed);
    }
    eyeL.w  = flerpf(eyeL.w,  eyeL.tgt_w,  speed);
    eyeR.w  = flerpf(eyeR.w,  eyeR.tgt_w,  speed);
    eyeL.px = flerpf(eyeL.px, eyeL.tgt_px, speed);
    eyeR.px = flerpf(eyeR.px, eyeR.tgt_px, speed);
    eyeL.py = flerpf(eyeL.py, eyeL.tgt_py, speed);
    eyeR.py = flerpf(eyeR.py, eyeR.tgt_py, speed);

    draw_eye(EYE_L_X, EYE_Y_CENTER, eyeL.w, eyeL.h, eyeL.px, eyeL.py, expr);
    draw_eye(EYE_R_X, EYE_Y_CENTER, eyeR.w, eyeR.h, eyeR.px, eyeR.py, expr);

    // Dead expression: tongue
    if (expr == Expression::DEAD) {
        display.fillRoundRect(56, 50, 16, 10, 3, SSD1306_WHITE);
    }

    // Excited: highlight dots
    if (expr == Expression::EXCITED) {
        display.drawPixel(EYE_L_X + 8, EYE_Y_CENTER - 8, SSD1306_WHITE);
        display.drawPixel(EYE_L_X + 10, EYE_Y_CENTER - 6, SSD1306_WHITE);
        display.drawPixel(EYE_R_X + 8, EYE_Y_CENTER - 8, SSD1306_WHITE);
        display.drawPixel(EYE_R_X + 10, EYE_Y_CENTER - 6, SSD1306_WHITE);
    }
}

// ── Init tweening state to open eyes ─────────────────────────────────────────
void expr_init() {
    eyeL = {24, 24, 0, 0, 24, 24, 0, 0};
    eyeR = {24, 24, 0, 0, 24, 24, 0, 0};
    _blink_next   = millis() + 2000;
    _saccade_next = millis() + 1000;
}
