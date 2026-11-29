#pragma once
#include <stdint.h>

// ═══════════════════════════════════════════════════════════════════════════════
//  OLED Protocol – shared types used across all display modules
// ═══════════════════════════════════════════════════════════════════════════════

// ── View (what the OLED is showing right now) ─────────────────────────────────
enum class OledView : uint8_t {
    BOOT        = 0,   // boot logo + wifi animation
    FACE        = 1,   // animated eyes / expression (default)
    CLOCK       = 2,   // clock (HH:MM, date)
    TIMER       = 3,   // countdown timer + progress bar
    ALARM       = 4,   // alarm ringing animation
    TOAST       = 5,   // short text popup (3 s auto-dismiss)
    LOADING     = 6,   // spinner + optional label
    MUSIC       = 7,   // EQ bars + track info
    OFFLINE     = 8,   // no-wifi badge
    GIMMICK     = 9,   // special one-shot animation
};

// ── Expression (face shape) ───────────────────────────────────────────────────
enum class Expression : uint8_t {
    IDLE        = 0,   // normal open eyes with autonomous blink/saccade
    HAPPY       = 1,   // ^_^ arched eyes
    SAD         = 2,   // droopy eyes
    ANGRY       = 3,   // slanted inner-high eyebrows
    SURPRISED   = 4,   // wide round eyes
    SLEEPY      = 5,   // half-closed, slow blink
    THINKING    = 6,   // one eye squint + upward pupil shift
    LOVE        = 7,   // heart-shaped pupils
    WINK        = 8,   // one eye closed
    DIZZY       = 9,   // X eyes + spiral
    CONFUSED    = 10,  // one raised eyebrow
    EXCITED     = 11,  // wide eyes + highlight dots
    DEAD        = 12,  // X eyes, tongue out
    BLINK       = 13,  // autonomous blink (internal use)
};

// ── Gimmick (overlay animation, plays once then returns) ──────────────────────
enum class Gimmick : uint8_t {
    NONE        = 0,
    BOOT_LOGO   = 1,   // c3bot logo + boot bars
    WIFI_SCAN   = 2,   // dots scanning animation
    SPARKLE     = 3,   // random star particles
    SNAKE       = 4,   // snake crawling across screen
    MATRIX      = 5,   // falling characters
    HEARTBEAT   = 6,   // EKG line
    FIREWORKS   = 7,   // pixel firework burst
    GLITCH      = 8,   // screen corruption effect
    RAINBOW     = 9,   // scrolling colour bands (simulated on mono OLED via dither)
    GHOST       = 10,  // Pac-Man ghost walk
    BOUNCE      = 11,  // bouncing ball
    TYPING      = 12,  // typewriter cursor
    COUNT_3     = 13,  // 3-2-1 countdown
};

// ── Lightweight message passed to display task via FreeRTOS queue ─────────────
struct OledCmd {
    OledView   view;
    Expression expr;
    Gimmick    gimmick;
    char       text[48];        // toast / loading label
    uint32_t   param1;          // multi-purpose: timer seconds, brightness, etc.
    uint32_t   param2;          // multi-purpose: timer total_seconds
    uint8_t    brightness;      // 0-255
    bool       clear_text;      // dismiss toast immediately
};
