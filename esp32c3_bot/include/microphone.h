#pragma once
#include "oled_protocol.h"

void microphone_init();      // start I2S driver
void microphone_start_task(); // FreeRTOS task wrapper
