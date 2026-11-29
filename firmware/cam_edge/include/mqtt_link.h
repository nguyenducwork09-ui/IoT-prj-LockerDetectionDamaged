// MQTT LAN tới Gateway (Mosquitto): local/locker_cam/* (TV1 / TV2)
#pragma once

#include <Arduino.h>
#include <stdint.h>

struct MqttConfig {
  String   host;
  uint16_t port;
  String   user;
  String   pass;
};

void mqtt_link_init();
void mqtt_link_loop();  // Chỉ gọi từ task_net (single-owner của PubSubClient)
bool mqtt_link_connected();

bool mqtt_load_config(MqttConfig &cfg);
void mqtt_save_config(const MqttConfig &cfg);
void mqtt_clear_config();
void mqtt_link_request_publish_state();
void mqtt_link_publish_ota_state(const char *fw_state, const char *target_ver = "", const char *err_msg = "");
