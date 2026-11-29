#pragma once

void oled_init();
void oled_start_task();      // FreeRTOS display task
void oled_push_cmd(const struct OledCmd& cmd);
