// Webserver cục bộ trên LOCKER_CAM: /, /capture, /roi, /dataset, /wifi
#pragma once

#include <Arduino.h>

void web_server_init();
void web_server_loop();
bool web_server_capture_led_active();

bool wifi_load_credentials(String &ssid, String &pass);
void wifi_save_credentials(const String &ssid, const String &pass);
void wifi_clear_credentials();
