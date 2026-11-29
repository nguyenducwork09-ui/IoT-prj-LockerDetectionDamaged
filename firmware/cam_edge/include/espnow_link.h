// ESP-NOW phía LOCKER_CAM: nhận node_pkt_t từ YoloUNO, gửi edge_cmd_t có ACK + gửi lại, heartbeat (TV2)
#pragma once

#include <Arduino.h>
#include <freertos/FreeRTOS.h>
#include <freertos/queue.h>

#include "protocol.h"

struct EspNowStats {
  uint32_t rx_ok;        // gói hợp lệ nhận được
  uint32_t rx_bad;       // gói sai phiên bản / sai độ dài / sai CRC
  uint32_t tx_ok;        // lệnh được node ACK
  uint32_t tx_fail;      // lệnh gửi 1 + 3 lần vẫn không có ACK
  uint32_t retries;      // tổng số lần gửi lại
  uint32_t last_rtt_us;  // RTT gần nhất (µs)
  uint32_t avg_rtt_us;   // RTT trung bình trượt EMA (µs)
};

// Gọi sau khi Wi-Fi đã được bật (STA hoặc AP). Tạo queue + task gửi.
bool espnow_link_init();
bool espnow_link_ready();

// Queue các node_pkt_t (MSG_NODE_STATUS) cho task_fsm_ai đọc.
QueueHandle_t espnow_link_rx_queue();

// Gửi lệnh xuống YoloUNO — không chặn: đưa vào hàng đợi, task gửi lo ACK + gửi lại.
bool espnow_link_send_cmd(uint8_t cmd, uint8_t arg, uint32_t rgb = 0);
bool espnow_link_latch(bool open);
bool espnow_link_led(uint32_t rgb);
bool espnow_link_buzzer(uint8_t count);

// Trạng thái liên lạc với YoloUNO (mất > 10 s không nghe gì = mất liên lạc)
bool     espnow_link_node_alive();
uint32_t espnow_link_node_age_ms();
bool     espnow_link_get_last_status(node_pkt_t *out);
EspNowStats espnow_link_get_stats();
