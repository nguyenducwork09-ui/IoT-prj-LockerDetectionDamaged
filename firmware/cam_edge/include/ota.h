// OTA từ CoreIOT qua Gateway & Web /update, báo fw_state (TV2)
#pragma once

#include <Arduino.h>
#include <WebServer.h>

#define CAM_FW_VERSION "1.1.0"

void ota_init();
void ota_loop();
bool ota_start_http(const String &url, const String &target_ver, const String &checksum, const String &checksum_alg);
bool ota_is_busy();
const char *ota_get_state();
const char *ota_get_last_error();
void ota_register_web_routes(WebServer &server);
