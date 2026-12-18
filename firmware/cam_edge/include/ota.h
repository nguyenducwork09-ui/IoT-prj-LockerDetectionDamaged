// OTA qua Local Webserver /update (TV2)
#pragma once

#include <Arduino.h>
#include <WebServer.h>

#define CAM_FW_VERSION "1.1.0"

void ota_init();
void ota_loop();
bool ota_is_busy();
const char *ota_get_state();
const char *ota_get_last_error();
void ota_register_web_routes(WebServer &server);
