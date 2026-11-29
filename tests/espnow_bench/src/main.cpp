// Benchmark 1000 gói ESP-NOW ping-pong (RTT & tỷ lệ mất gói) — dùng chung common/protocol.h (TV2)
#include <Arduino.h>
#include <WiFi.h>
#include <esp_idf_version.h>
#include <esp_now.h>
#include <esp_wifi.h>
#include <freertos/FreeRTOS.h>
#include <freertos/semphr.h>
#include <algorithm>
#include <vector>

#include "protocol.h"

#ifndef BENCH_ROLE_SENDER
#define BENCH_ROLE_SENDER 1
#endif

#ifndef BENCH_ENCRYPT
#define BENCH_ENCRYPT 0
#endif

static constexpr uint16_t BENCH_PACKETS    = 1000;
static constexpr uint32_t ACK_TIMEOUT_MS   = 50;
static constexpr uint8_t  PMK_KEY[16]      = {'L','O','C','K','E','R','_','P','M','K','_','2','0','2','6','!'};
static constexpr uint8_t  LMK_KEY[16]      = {'L','O','C','K','E','R','_','L','M','K','_','2','0','2','6','!'};

static uint8_t s_peer_mac[6] = {0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF};
static SemaphoreHandle_t s_ack_sem = nullptr;
static volatile uint16_t s_ack_seq = 0;

static void ensure_peer(const uint8_t *mac) {
  if (esp_now_is_peer_exist(mac)) return;
  esp_now_peer_info_t peer = {};
  memcpy(peer.peer_addr, mac, 6);
  peer.channel = ESPNOW_CHANNEL;
  peer.ifidx = WIFI_IF_STA;
#if BENCH_ENCRYPT
  const bool is_bc = (mac[0] == 0xFF && mac[1] == 0xFF && mac[2] == 0xFF &&
                      mac[3] == 0xFF && mac[4] == 0xFF && mac[5] == 0xFF);
  if (!is_bc) {
    peer.encrypt = true;
    memcpy(peer.lmk, LMK_KEY, 16);
  }
#endif
  esp_now_add_peer(&peer);
}

static void handle_rx(const uint8_t *src_mac, const uint8_t *data, int len) {
  if (!data || len != (int)sizeof(edge_cmd_t)) return;
  edge_cmd_t pkt;
  memcpy(&pkt, data, sizeof(pkt));
  if (pkt.ver != PROTO_VER || pkt.crc8 != proto_crc8(&pkt, sizeof(pkt) - 1)) return;

  if (src_mac && src_mac[0] != 0xFF && s_peer_mac[0] == 0xFF) {
    memcpy(s_peer_mac, src_mac, 6);
    ensure_peer(s_peer_mac);
  }

#if BENCH_ROLE_SENDER
  if (pkt.type == MSG_ACK) {
    s_ack_seq = pkt.seq;
    xSemaphoreGive(s_ack_sem);
  }
#else
  if (pkt.type == MSG_EDGE_CMD) {
    edge_cmd_t ack = {};
    ack.ver  = PROTO_VER;
    ack.type = MSG_ACK;
    ack.seq  = pkt.seq;
    ack.crc8 = proto_crc8(&ack, sizeof(ack) - 1);
    esp_now_send(src_mac ? src_mac : s_peer_mac, reinterpret_cast<const uint8_t *>(&ack), sizeof(ack));
  }
#endif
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

static void run_sender_bench() {
  std::vector<uint32_t> rtts;
  rtts.reserve(BENCH_PACKETS);
  uint32_t lost = 0;

  Serial.printf("\n[BENCH] Bat dau gui %u goi ping-pong (ch=%d, encrypt=%d)...\n",
                BENCH_PACKETS, ESPNOW_CHANNEL, BENCH_ENCRYPT);

  for (uint16_t i = 1; i <= BENCH_PACKETS; ++i) {
    edge_cmd_t pkt = {};
    pkt.ver  = PROTO_VER;
    pkt.type = MSG_EDGE_CMD;
    pkt.seq  = i;
    pkt.cmd  = CMD_LED;
    pkt.crc8 = proto_crc8(&pkt, sizeof(pkt) - 1);

    while (xSemaphoreTake(s_ack_sem, 0) == pdTRUE) {}
    const uint32_t t0 = micros();
    esp_now_send(s_peer_mac, reinterpret_cast<const uint8_t *>(&pkt), sizeof(pkt));

    bool ok = false;
    const TickType_t deadline = xTaskGetTickCount() + pdMS_TO_TICKS(ACK_TIMEOUT_MS);
    for (;;) {
      const TickType_t now = xTaskGetTickCount();
      if (static_cast<int32_t>(deadline - now) <= 0) break;
      if (xSemaphoreTake(s_ack_sem, deadline - now) == pdTRUE && s_ack_seq == i) {
        rtts.push_back(micros() - t0);
        ok = true;
        break;
      }
    }
    if (!ok) lost++;
    if (i % 100 == 0) {
      Serial.printf("  Tien do: %u/%u (mat=%lu)\n", i, BENCH_PACKETS, (unsigned long)lost);
    }
    delay(5);
  }

  const float loss_pct = (lost * 100.0f) / BENCH_PACKETS;
  if (!rtts.empty()) {
    std::sort(rtts.begin(), rtts.end());
    double sum = 0;
    for (uint32_t v : rtts) sum += v;
    const double avg_ms = (sum / rtts.size()) / 1000.0;
    const double min_ms = rtts.front() / 1000.0;
    const double max_ms = rtts.back() / 1000.0;
    const double p95_ms = rtts[(size_t)((rtts.size() - 1) * 0.95)] / 1000.0;
    const bool pass = (avg_ms <= 10.0) && (loss_pct <= 1.0f);
    Serial.printf("\n=== KET QUA ESP-NOW BENCH (n=%u, enc=%d) ===\n", BENCH_PACKETS, BENCH_ENCRYPT);
    Serial.printf("OK=%u | Lost=%lu (%.2f%%)\n", (unsigned)rtts.size(), (unsigned long)lost, loss_pct);
    Serial.printf("RTT (ms): min=%.2f | avg=%.2f | p95=%.2f | max=%.2f\n", min_ms, avg_ms, p95_ms, max_ms);
    Serial.printf("Chi tieu (avg <= 10 ms, loss <= 1%%): %s\n", pass ? "PASS" : "FAIL");
  } else {
    Serial.println("[BENCH] FAIL: 0/1000 ACK (kiem tra kenh Wi-Fi va responder)");
  }
}

void setup() {
  Serial.begin(115200);
  delay(800);
  WiFi.mode(WIFI_STA);
  esp_wifi_set_channel(ESPNOW_CHANNEL, WIFI_SECOND_CHAN_NONE);

  s_ack_sem = xSemaphoreCreateBinary();
  esp_now_init();
#if BENCH_ENCRYPT
  esp_now_set_pmk(PMK_KEY);
#endif
  esp_now_register_recv_cb(on_recv);
  ensure_peer(s_peer_mac);

  Serial.printf("[ESPNOW-BENCH] MAC=%s | Role=%s | ch=%d | enc=%d\n",
                WiFi.macAddress().c_str(),
                BENCH_ROLE_SENDER ? "SENDER" : "RESPONDER",
                ESPNOW_CHANNEL, BENCH_ENCRYPT);

#if BENCH_ROLE_SENDER
  delay(1500);
  run_sender_bench();
#endif
}

void loop() {
  delay(1000);
}
