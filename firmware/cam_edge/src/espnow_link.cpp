// ESP-NOW phía CAM: ACK, gửi lại, heartbeat (TV2)
//  - Callback nhận (chạy trong task Wi-Fi) chỉ kiểm tra gói rồi đẩy vào Queue / báo ACK.
//  - Task gửi riêng lo: gửi edge_cmd_t, chờ MSG_ACK 50 ms, gửi lại tối đa 3 lần, heartbeat 2 s.
#include "espnow_link.h"

#include <WiFi.h>
#include <esp_idf_version.h>
#include <esp_now.h>
#include <esp_system.h>
#include <freertos/semphr.h>
#include <freertos/task.h>
#include <string.h>

static constexpr uint32_t ACK_TIMEOUT_MS = 50;
static constexpr uint8_t  MAX_RETRIES    = 3;
static constexpr uint32_t HEARTBEAT_MS   = 2000;
static constexpr uint32_t NODE_LOST_MS   = 10000;

struct TxReq {
  uint8_t  cmd;
  uint8_t  arg;
  uint32_t rgb;
};

static uint8_t s_node_mac[6] = {0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF};  // Broadcast cho tới khi học được MAC thật
static bool    s_node_mac_known = false;
static portMUX_TYPE s_mux = portMUX_INITIALIZER_UNLOCKED;

static QueueHandle_t     s_rx_queue = nullptr;
static QueueHandle_t     s_tx_queue = nullptr;
static SemaphoreHandle_t s_ack_sem  = nullptr;

static volatile uint16_t s_acked_seq    = 0;
static volatile uint32_t s_last_node_ms = 0;
static volatile bool     s_heard_node   = false;
static node_pkt_t        s_last_status  = {};
static bool              s_has_status   = false;

static EspNowStats s_stats = {};
static uint16_t    s_tx_seq = 1;
static uint16_t    s_hb_seq = 1;
static bool        s_ready  = false;

static bool is_broadcast(const uint8_t *mac) {
  for (int i = 0; i < 6; ++i) {
    if (mac[i] != 0xFF) return false;
  }
  return true;
}

static void get_target_mac(uint8_t *out) {
  portENTER_CRITICAL(&s_mux);
  memcpy(out, s_node_mac, 6);
  portEXIT_CRITICAL(&s_mux);
}

static void learn_node_mac(const uint8_t *mac) {
  if (!mac || is_broadcast(mac)) return;
  bool learned = false;
  portENTER_CRITICAL(&s_mux);
  if (!s_node_mac_known) {
    memcpy(s_node_mac, mac, 6);
    s_node_mac_known = true;
    learned = true;
  }
  portEXIT_CRITICAL(&s_mux);
  if (learned) {
    Serial.printf("[ESPNOW] Learned node MAC %02X:%02X:%02X:%02X:%02X:%02X\n",
                  mac[0], mac[1], mac[2], mac[3], mac[4], mac[5]);
  }
}

static void ensure_peer(const uint8_t *mac) {
  if (esp_now_is_peer_exist(mac)) return;
  esp_now_peer_info_t peer = {};
  memcpy(peer.peer_addr, mac, 6);
  peer.channel = 0;  // Dùng kênh hiện tại của radio
  peer.ifidx = (WiFi.getMode() == WIFI_AP) ? WIFI_IF_AP : WIFI_IF_STA;
  peer.encrypt = false;  // TODO: bật PMK/LMK ở bước hoàn thiện
  esp_now_add_peer(&peer);
}

// --- Nhận gói (chạy trong task Wi-Fi: chỉ kiểm tra nhanh rồi đẩy Queue) ---
static void handle_rx(const uint8_t *mac, const uint8_t *data, int len) {
  if (!data || len < 4 || !s_rx_queue) return;
  if (data[0] != PROTO_VER) {
    s_stats.rx_bad++;
    return;
  }
  const uint8_t type = data[1];

  if (type == MSG_NODE_STATUS || type == MSG_HEARTBEAT) {
    if (len != (int)sizeof(node_pkt_t)) {
      s_stats.rx_bad++;
      return;
    }
    node_pkt_t pkt;
    memcpy(&pkt, data, sizeof(pkt));
    if (pkt.crc8 != proto_crc8(&pkt, sizeof(pkt) - 1)) {
      s_stats.rx_bad++;
      return;
    }
    s_stats.rx_ok++;
    learn_node_mac(mac);
    s_last_node_ms = millis();
    s_heard_node = true;

    if (type == MSG_NODE_STATUS) {
      portENTER_CRITICAL(&s_mux);
      s_last_status = pkt;
      s_has_status = true;
      portEXIT_CRITICAL(&s_mux);
      if (xQueueSend(s_rx_queue, &pkt, 0) != pdTRUE) {
        node_pkt_t dropped;
        xQueueReceive(s_rx_queue, &dropped, 0);  // Đầy: bỏ gói cũ nhất, giữ gói mới
        xQueueSend(s_rx_queue, &pkt, 0);
      }
    }
    return;
  }

  if (type == MSG_ACK) {
    if (len != (int)sizeof(edge_cmd_t)) {
      s_stats.rx_bad++;
      return;
    }
    edge_cmd_t ack;
    memcpy(&ack, data, sizeof(ack));
    if (ack.crc8 != proto_crc8(&ack, sizeof(ack) - 1)) {
      s_stats.rx_bad++;
      return;
    }
    s_stats.rx_ok++;
    learn_node_mac(mac);
    s_last_node_ms = millis();
    s_heard_node = true;
    s_acked_seq = ack.seq;
    xSemaphoreGive(s_ack_sem);
  }
}

#if ESP_IDF_VERSION >= ESP_IDF_VERSION_VAL(5, 0, 0)
static void on_recv(const esp_now_recv_info_t *info, const uint8_t *data, int len) {
  handle_rx(info ? info->src_addr : nullptr, data, len);
}
#else
static void on_recv(const uint8_t *mac, const uint8_t *data, int len) {
  handle_rx(mac, data, len);
}
#endif

// --- Gửi (chỉ task gửi được gọi các hàm này) ---
static void send_raw(const void *buf, size_t len) {
  uint8_t mac[6];
  get_target_mac(mac);
  ensure_peer(mac);
  esp_err_t err = esp_now_send(mac, static_cast<const uint8_t *>(buf), len);
  if (err != ESP_OK) {
    Serial.printf("[ESPNOW] esp_now_send err=0x%x\n", err);
  }
}

static void send_heartbeat() {
  edge_cmd_t hb = {};
  hb.ver  = PROTO_VER;
  hb.type = MSG_HEARTBEAT;
  hb.seq  = s_hb_seq++;
  hb.crc8 = proto_crc8(&hb, sizeof(hb) - 1);
  send_raw(&hb, sizeof(hb));
}

static bool deliver_cmd(const TxReq &req) {
  edge_cmd_t cmd = {};
  cmd.ver  = PROTO_VER;
  cmd.type = MSG_EDGE_CMD;
  cmd.seq  = s_tx_seq++;
  if (s_tx_seq == 0) s_tx_seq = 1;  // seq = 0 dành riêng (node dùng làm giá trị khởi tạo)
  cmd.cmd  = req.cmd;
  cmd.arg  = req.arg;
  cmd.rgb  = req.rgb;
  cmd.crc8 = proto_crc8(&cmd, sizeof(cmd) - 1);

  for (uint8_t attempt = 0; attempt <= MAX_RETRIES; ++attempt) {
    if (attempt > 0) s_stats.retries++;
    while (xSemaphoreTake(s_ack_sem, 0) == pdTRUE) {}  // Xóa tín hiệu ACK cũ còn sót
    const uint32_t t0_us = micros();
    send_raw(&cmd, sizeof(cmd));

    const TickType_t deadline = xTaskGetTickCount() + pdMS_TO_TICKS(ACK_TIMEOUT_MS);
    for (;;) {
      const TickType_t now = xTaskGetTickCount();
      if (static_cast<int32_t>(deadline - now) <= 0) break;
      if (xSemaphoreTake(s_ack_sem, deadline - now) == pdTRUE && s_acked_seq == cmd.seq) {
        const uint32_t rtt = micros() - t0_us;
        s_stats.last_rtt_us = rtt;
        s_stats.avg_rtt_us = (s_stats.avg_rtt_us == 0) ? rtt : ((s_stats.avg_rtt_us * 3 + rtt) / 4);
        s_stats.tx_ok++;
        return true;
      }
    }
  }
  s_stats.tx_fail++;
  Serial.printf("[ESPNOW] Cmd %u (seq=%u) KHONG co ACK sau %u lan gui\n",
                req.cmd, cmd.seq, MAX_RETRIES + 1);
  return false;
}

static void task_espnow_tx(void *arg) {
  (void)arg;
  uint32_t last_hb_ms = 0;
  for (;;) {
    TxReq req;
    if (xQueueReceive(s_tx_queue, &req, pdMS_TO_TICKS(50)) == pdTRUE) {
      deliver_cmd(req);
    }
    const uint32_t now = millis();
    if (now - last_hb_ms >= HEARTBEAT_MS) {
      last_hb_ms = now;
      send_heartbeat();
    }
  }
}

// --- API công khai ---
bool espnow_link_init() {
  if (s_ready) return true;
  if (WiFi.getMode() == WIFI_OFF) {
    WiFi.mode(WIFI_STA);
  }
  if (esp_now_init() != ESP_OK) {
    Serial.println("[ESPNOW] esp_now_init failed");
    return false;
  }

  s_rx_queue = xQueueCreate(8, sizeof(node_pkt_t));
  s_tx_queue = xQueueCreate(8, sizeof(TxReq));
  s_ack_sem  = xSemaphoreCreateBinary();
  s_tx_seq   = static_cast<uint16_t>(esp_random() % 60000) + 1;  // Tránh trùng seq cuối của node sau khi CAM reset

  esp_now_register_recv_cb(on_recv);
  uint8_t bc[6] = {0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF};
  ensure_peer(bc);

  xTaskCreatePinnedToCore(task_espnow_tx, "task_espnow_tx", 4096, nullptr, 3, nullptr, 0);
  s_ready = true;
  Serial.printf("[ESPNOW] Ready on channel %d (cau hinh: ESPNOW_CHANNEL=%d)\n",
                WiFi.channel(), ESPNOW_CHANNEL);
  return true;
}

bool espnow_link_ready() { return s_ready; }

QueueHandle_t espnow_link_rx_queue() { return s_rx_queue; }

bool espnow_link_send_cmd(uint8_t cmd, uint8_t arg, uint32_t rgb) {
  if (!s_ready) return false;
  TxReq req = {cmd, arg, rgb};
  return xQueueSend(s_tx_queue, &req, 0) == pdTRUE;
}

bool espnow_link_latch(bool open) {
  return espnow_link_send_cmd(CMD_LATCH, open ? LATCH_OPEN : LATCH_LOCK, 0);
}

bool espnow_link_led(uint32_t rgb) {
  return espnow_link_send_cmd(CMD_LED, 0, rgb);
}

bool espnow_link_buzzer(uint8_t count) {
  return espnow_link_send_cmd(CMD_BUZZER, count, 0);
}

bool espnow_link_node_alive() {
  return s_heard_node && (millis() - s_last_node_ms <= NODE_LOST_MS);
}

uint32_t espnow_link_node_age_ms() {
  return s_heard_node ? (millis() - s_last_node_ms) : 0xFFFFFFFFu;
}

bool espnow_link_get_last_status(node_pkt_t *out) {
  if (!out) return false;
  bool has;
  portENTER_CRITICAL(&s_mux);
  has = s_has_status;
  if (has) *out = s_last_status;
  portEXIT_CRITICAL(&s_mux);
  return has;
}

EspNowStats espnow_link_get_stats() { return s_stats; }
