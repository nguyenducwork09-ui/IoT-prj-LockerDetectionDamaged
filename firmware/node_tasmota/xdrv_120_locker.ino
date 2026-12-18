// Driver Tasmota: ESP-NOW, HC-SR04 (lọc trung vị 5 mẫu), động cơ bước 28BYJ-48, lệnh Latch/LockerCalib (TV2)
#ifdef USE_LOCKER_DRV

#define XDRV_120 120

#include <esp_now.h>
#include <esp_wifi.h>
#include <WiFi.h>
#include <freertos/FreeRTOS.h>
#include <freertos/queue.h>
#include "protocol.h"

// --- Chân phần cứng Yolo UNO (khớp user_config_override.h) ---
#define LOCKER_PIN_IR       5   // D2  = GPIO 5  (IR LM393, active LOW khi có vật)
#define LOCKER_PIN_TRIG     7   // D4  = GPIO 7  (HC-SR04 TRIG)
#define LOCKER_PIN_ECHO     8   // D5  = GPIO 8  (HC-SR04 ECHO qua phân áp)
#define LOCKER_PIN_IN1      1   // A0  = GPIO 1  (ULN2003 IN1)
#define LOCKER_PIN_IN2      2   // A1  = GPIO 2  (ULN2003 IN2)
#define LOCKER_PIN_IN3      6   // D3  = GPIO 6  (ULN2003 IN3)
#define LOCKER_PIN_IN4      4   // A3  = GPIO 4  (ULN2003 IN4)

// 28BYJ-48 half-step: 4096 bước / 360° -> 90° = 1024 bước
static constexpr int LOCKER_STEPS_90_DEG = 1024;
static constexpr uint8_t HALF_STEP_SEQ[8][4] = {
  {1, 0, 0, 0}, {1, 1, 0, 0}, {0, 1, 0, 0}, {0, 1, 1, 0},
  {0, 0, 1, 0}, {0, 0, 1, 1}, {0, 0, 0, 1}, {1, 0, 0, 1}
};

struct RxMsg {
  uint8_t src_mac[6];
  uint8_t len;
  uint8_t data[16];
};

static QueueHandle_t s_rx_queue = nullptr;
static uint8_t s_cam_mac[6] = {0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF};  // Broadcast mặc định, tự học MAC khi nhận gói từ CAM
static bool s_espnow_ready = false;

// Trạng thái cảm biến & chốt khóa
static uint16_t s_dist_buf[5] = {200, 200, 200, 200, 200};
static uint8_t  s_dist_idx = 0;
static uint16_t s_empty_dist_mm = 200;  // Chiều cao lòng tủ mặc định 20 cm (hiệu chỉnh bằng LockerCalib)
static uint16_t s_height_mm = 0;
static uint8_t  s_ir_state = 0;
static uint8_t  s_raw_present = 0;
static uint8_t  s_stable_present = 0;
static uint8_t  s_changed_pending = 0;
static uint8_t  s_changed_hold = 0;
static uint32_t s_present_since_ms = 0;

static uint8_t  s_latch_pos = LATCH_LOCK;
static int      s_current_step = 0;
static int      s_target_step = 0;
static uint32_t s_last_step_us = 0;
static uint8_t  s_step_phase = 0;

static uint16_t s_tx_seq = 1;
static uint16_t s_last_rx_cmd_seq = 0;
static uint32_t s_last_tx_status_ms = 0;
static uint32_t s_last_tx_hb_ms = 0;
static uint32_t s_last_cam_hb_ms = 0;
static uint8_t  s_tick_50ms = 0;

static volatile uint8_t s_tx_fail_streak = 0;
static uint8_t  s_send_err_streak = 0;
static bool     s_was_wifi_connected = false;
static int      s_last_wifi_channel = -1;
static uint32_t s_last_reinit_ms = 0;
static uint32_t s_pending_reinit_ms = 0;

// --- Tính trung vị 5 mẫu ---
static uint16_t median5(const uint16_t *arr) {
  uint16_t b[5];
  memcpy(b, arr, sizeof(b));
  for (int i = 0; i < 4; ++i) {
    for (int j = i + 1; j < 5; ++j) {
      if (b[j] < b[i]) {
        uint16_t t = b[i]; b[i] = b[j]; b[j] = t;
      }
    }
  }
  return b[2];
}

// --- Đọc HC-SR04 không chặn lâu (pulseIn timeout 6 ms ~ 1 m) ---
static uint16_t read_hcsr04_mm() {
  digitalWrite(LOCKER_PIN_TRIG, LOW);
  delayMicroseconds(2);
  digitalWrite(LOCKER_PIN_TRIG, HIGH);
  delayMicroseconds(10);
  digitalWrite(LOCKER_PIN_TRIG, LOW);

  unsigned long us = pulseIn(LOCKER_PIN_ECHO, HIGH, 6000);
  if (us == 0) return s_empty_dist_mm;
  return (uint16_t)((us * 343UL) / 2000UL);
}

// --- Ngắt điện 4 cuộn dây động cơ bước ---
static void stepper_release() {
  digitalWrite(LOCKER_PIN_IN1, LOW);
  digitalWrite(LOCKER_PIN_IN2, LOW);
  digitalWrite(LOCKER_PIN_IN3, LOW);
  digitalWrite(LOCKER_PIN_IN4, LOW);
}

static void stepper_apply_phase(uint8_t phase) {
  digitalWrite(LOCKER_PIN_IN1, HALF_STEP_SEQ[phase][0]);
  digitalWrite(LOCKER_PIN_IN2, HALF_STEP_SEQ[phase][1]);
  digitalWrite(LOCKER_PIN_IN3, HALF_STEP_SEQ[phase][2]);
  digitalWrite(LOCKER_PIN_IN4, HALF_STEP_SEQ[phase][3]);
}

static void locker_set_latch(uint8_t pos) {
  s_latch_pos = (pos == LATCH_OPEN) ? LATCH_OPEN : LATCH_LOCK;
  s_target_step = (s_latch_pos == LATCH_OPEN) ? LOCKER_STEPS_90_DEG : 0;
}

// --- Callback nhận ESP-NOW (chạy trong Wi-Fi task -> chỉ đẩy vào Queue) ---
// Bọc trong struct LockerEspNow để bộ chuyển đổi .ino của PlatformIO không tự sinh prototype trước <esp_now.h>
struct LockerEspNow {
#if ESP_IDF_VERSION >= ESP_IDF_VERSION_VAL(5, 0, 0)
  static void on_recv(const esp_now_recv_info_t *info, const uint8_t *data, int len) {
    if (!info || !data || len <= 0 || len > 16 || !s_rx_queue) return;
    RxMsg msg = {};
    memcpy(msg.src_mac, info->src_addr, 6);
    msg.len = (uint8_t)len;
    memcpy(msg.data, data, len);
    xQueueSend(s_rx_queue, &msg, 0);  // Callback chạy trong task Wi-Fi (không phải ISR) -> dùng xQueueSend, không chờ
  }
#else
  static void on_recv(const uint8_t *mac, const uint8_t *data, int len) {
    if (!mac || !data || len <= 0 || len > 16 || !s_rx_queue) return;
    RxMsg msg = {};
    memcpy(msg.src_mac, mac, 6);
    msg.len = (uint8_t)len;
    memcpy(msg.data, data, len);
    xQueueSend(s_rx_queue, &msg, 0);  // Callback chạy trong task Wi-Fi (không phải ISR) -> dùng xQueueSend, không chờ
  }
#endif

#if ESP_IDF_VERSION >= ESP_IDF_VERSION_VAL(5, 5, 0)
  static void on_send(const esp_now_send_info_t *tx_info, esp_now_send_status_t status) {
    (void)tx_info;
#else
  static void on_send(const uint8_t *mac_addr, esp_now_send_status_t status) {
    (void)mac_addr;
#endif
    if (status == ESP_NOW_SEND_SUCCESS) {
      s_tx_fail_streak = 0;
    } else if (s_tx_fail_streak < 255) {
      s_tx_fail_streak++;
    }
  }
};

static void espnow_register_peer(const uint8_t *mac) {
  if (esp_now_is_peer_exist(mac)) return;
  esp_now_peer_info_t peer = {};
  memcpy(peer.peer_addr, mac, 6);
  peer.channel = 0;  // Dùng kênh Wi-Fi hiện tại
  peer.encrypt = false;
  esp_now_add_peer(&peer);
}

static void espnow_reinit_locker(const char *reason) {
  const uint32_t now = millis();
  if (now - s_last_reinit_ms < 2500) return;  // Giới hạn tần suất tránh re-init liên tục
  if (WiFi.getMode() == WIFI_OFF) {
    s_espnow_ready = false;
    return;
  }
  s_last_reinit_ms = now;
  esp_now_deinit();
  s_espnow_ready = false;
  if (esp_now_init() != ESP_OK) {
    AddLog(LOG_LEVEL_ERROR, PSTR("LCK: esp_now_init failed (%s)"), reason ? reason : "");
    return;
  }
  esp_now_register_recv_cb(LockerEspNow::on_recv);
  esp_now_register_send_cb(LockerEspNow::on_send);
  static const uint8_t kBroadcastMac[6] = {0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF};
  espnow_register_peer(kBroadcastMac);
  if (s_cam_mac[0] != 0xFF) {
    espnow_register_peer(s_cam_mac);
  }
  s_tx_fail_streak = 0;
  s_send_err_streak = 0;
  s_espnow_ready = true;
  AddLog(LOG_LEVEL_INFO, PSTR("LCK: ESP-NOW ready [%s] (ch=%d)"), reason ? reason : "", WiFi.channel());
}

// Khi chưa nối được router: ép radio về ESPNOW_CHANNEL (cố gắng tối đa; đáng tin nhất là đặt router cố định kênh này)
static void espnow_enforce_channel() {
  static uint32_t s_last_ms = 0;
  if (WiFi.status() == WL_CONNECTED) return;  // Đã nối router -> kênh do router quyết định
  if (millis() - s_last_ms < 3000) return;
  s_last_ms = millis();
  esp_wifi_set_channel(ESPNOW_CHANNEL, WIFI_SECOND_CHAN_NONE);
}

static void espnow_send_pkt(const void *buf, size_t len) {
  if (!s_espnow_ready) return;
  esp_err_t err = esp_now_send(s_cam_mac, (const uint8_t *)buf, len);
  if (err != ESP_OK) {
    if (s_send_err_streak < 255) s_send_err_streak++;
  } else {
    s_send_err_streak = 0;
  }
}

static void send_ack(uint16_t seq) {
  if (!s_espnow_ready) return;
  edge_cmd_t ack = {};
  ack.ver  = PROTO_VER;
  ack.type = MSG_ACK;
  ack.seq  = seq;
  ack.crc8 = proto_crc8(&ack, sizeof(ack) - 1);
  espnow_send_pkt(&ack, sizeof(ack));
}

static void send_heartbeat() {
  if (!s_espnow_ready) return;
  node_pkt_t hb = {};
  hb.ver  = PROTO_VER;
  hb.type = MSG_HEARTBEAT;
  hb.seq  = s_tx_seq++;
  hb.crc8 = proto_crc8(&hb, sizeof(hb) - 1);
  espnow_send_pkt(&hb, sizeof(hb));
}

static void send_node_status(bool force_changed) {
  if (!s_espnow_ready) return;
  node_pkt_t pkt = {};
  pkt.ver       = PROTO_VER;
  pkt.type      = MSG_NODE_STATUS;
  pkt.seq       = s_tx_seq++;
  pkt.ir_state  = s_ir_state;
  pkt.present   = s_stable_present;
  pkt.changed   = force_changed ? 1 : 0;
  pkt.height_mm = s_height_mm;
  pkt.latch_pos = s_latch_pos;
  pkt.crc8      = proto_crc8(&pkt, sizeof(pkt) - 1);
  espnow_send_pkt(&pkt, sizeof(pkt));
}

static void process_rx_queue() {
  if (!s_rx_queue) return;
  RxMsg msg;
  while (xQueueReceive(s_rx_queue, &msg, 0) == pdTRUE) {
    if (msg.len < 4) continue;
    const uint8_t ver  = msg.data[0];
    const uint8_t type = msg.data[1];
    if (ver != PROTO_VER) continue;

    // Tự học MAC của CAM nếu đang để broadcast
    if (s_cam_mac[0] == 0xFF && msg.src_mac[0] != 0xFF) {
      memcpy(s_cam_mac, msg.src_mac, 6);
      espnow_register_peer(s_cam_mac);
    }

    if (type == MSG_HEARTBEAT) {
      s_last_cam_hb_ms = millis();
      continue;
    }

    if (type == MSG_EDGE_CMD && msg.len == sizeof(edge_cmd_t)) {
      edge_cmd_t cmd;
      memcpy(&cmd, msg.data, sizeof(cmd));
      if (cmd.crc8 != proto_crc8(&cmd, sizeof(cmd) - 1)) continue;

      s_last_cam_hb_ms = millis();
      send_ack(cmd.seq);

      if (cmd.seq == s_last_rx_cmd_seq) continue;  // Bỏ qua gói trùng
      s_last_rx_cmd_seq = cmd.seq;

      switch (cmd.cmd) {
        case CMD_LATCH:
          locker_set_latch(cmd.arg);
          break;
        case CMD_LED: {
          char cmnd[48];
          snprintf(cmnd, sizeof(cmnd), "Color %06lX", (unsigned long)(cmd.rgb & 0xFFFFFF));
          ExecuteCommand(cmnd, SRC_IGNORE);
          break;
        }
        case CMD_BUZZER: {
          char cmnd[32];
          snprintf(cmnd, sizeof(cmnd), "Buzzer %u,1", (unsigned)(cmd.arg ? cmd.arg : 1));
          ExecuteCommand(cmnd, SRC_IGNORE);
          break;
        }
        case CMD_CALIB:
          s_empty_dist_mm = median5(s_dist_buf);
          break;
      }
    }
  }
}

// --- Khởi tạo driver ---
static void LockerInit() {
  pinMode(LOCKER_PIN_IR, INPUT_PULLUP);
  pinMode(LOCKER_PIN_TRIG, OUTPUT);
  pinMode(LOCKER_PIN_ECHO, INPUT);
  pinMode(LOCKER_PIN_IN1, OUTPUT);
  pinMode(LOCKER_PIN_IN2, OUTPUT);
  pinMode(LOCKER_PIN_IN3, OUTPUT);
  pinMode(LOCKER_PIN_IN4, OUTPUT);
  stepper_release();

  if (!s_rx_queue) {
    s_rx_queue = xQueueCreate(16, sizeof(RxMsg));
  }
  s_last_cam_hb_ms = millis();
}

// --- Vòng lặp nhanh: xoay động cơ bước không chặn ---
static void LockerLoop() {
  if (s_current_step == s_target_step) return;
  const uint32_t now_us = micros();
  if (now_us - s_last_step_us < 1800) return;  // ~1.8 ms/bước
  s_last_step_us = now_us;

  if (s_current_step < s_target_step) {
    s_current_step++;
    s_step_phase = (s_step_phase + 1) & 0x07;
  } else {
    s_current_step--;
    s_step_phase = (s_step_phase + 7) & 0x07;
  }
  stepper_apply_phase(s_step_phase);

  if (s_current_step == s_target_step) {
    stepper_release();  // Ngắt cuộn dây sau khi xoay xong
  }
}

// --- Chu kỳ 50 ms: đọc cảm biến mỗi 100 ms, gửi ESP-NOW 5 Hz, xử lý Queue ---
static void LockerEvery50ms() {
  const uint32_t now = millis();
  const wifi_mode_t wmode = WiFi.getMode();
  const bool wifi_ok = (WiFi.status() == WL_CONNECTED);
  const int ch = WiFi.channel();

  if (wmode == WIFI_OFF) {
    s_espnow_ready = false;
  }
  if (wifi_ok != s_was_wifi_connected) {
    s_was_wifi_connected = wifi_ok;
    s_pending_reinit_ms = now + (wifi_ok ? 600 : 1000);
  }
  if (ch > 0 && ch != s_last_wifi_channel) {
    s_last_wifi_channel = ch;
    if (wifi_ok && s_espnow_ready) {
      s_pending_reinit_ms = now + 500;
    }
  }

  // Tự khôi phục ESP-NOW khi khởi tạo, đổi trạng thái/kênh Wi-Fi, lỗi TX liên tiếp hoặc mất heartbeat CAM
  if (!s_espnow_ready) {
    espnow_reinit_locker("init");
  } else if (s_pending_reinit_ms != 0 && (int32_t)(now - s_pending_reinit_ms) >= 0) {
    s_pending_reinit_ms = 0;
    espnow_reinit_locker("wifi_chg");
  } else if (s_send_err_streak >= 3 || s_tx_fail_streak >= 10) {
    if (s_cam_mac[0] != 0xFF && (now - s_last_cam_hb_ms > 5000)) {
      memset(s_cam_mac, 0xFF, 6);  // Quay về broadcast nếu CAM đổi MAC (AP <-> STA) hoặc không phản hồi
    }
    espnow_reinit_locker("tx_err");
  } else if ((now - s_last_cam_hb_ms > 8000) && (now - s_last_reinit_ms >= 8000)) {
    memset(s_cam_mac, 0xFF, 6);
    espnow_reinit_locker("hb_lost");
  }

  if (s_espnow_ready && !wifi_ok) {
    espnow_enforce_channel();
  }
  process_rx_queue();

  s_tick_50ms++;
  if ((s_tick_50ms & 0x01) == 0) {
    // Mỗi 100 ms: đọc IR + HC-SR04
    s_ir_state = (digitalRead(LOCKER_PIN_IR) == LOW) ? 1 : 0;
    s_dist_buf[s_dist_idx] = read_hcsr04_mm();
    s_dist_idx = (s_dist_idx + 1) % 5;

    const uint16_t dist_mm = median5(s_dist_buf);
    s_height_mm = (s_empty_dist_mm > dist_mm) ? (s_empty_dist_mm - dist_mm) : 0;

    const uint8_t cur_present = (s_ir_state == 1 || s_height_mm > 20) ? 1 : 0;
    if (cur_present != s_raw_present) {
      s_raw_present = cur_present;
      s_present_since_ms = now;
    } else if (s_raw_present != s_stable_present && (now - s_present_since_ms >= 2000)) {
      s_stable_present = s_raw_present;
      s_changed_pending = 1;
    }
  }

  if (s_changed_pending) {
    s_changed_pending = 0;
    s_last_tx_status_ms = now;
    s_changed_hold = 3;  // Lặp changed=1 thêm 3 gói (~600 ms) phòng mất gói
    send_node_status(true);
  } else if (now - s_last_tx_status_ms >= 200) {  // 5 Hz
    s_last_tx_status_ms = now;
    send_node_status(s_changed_hold > 0);
    if (s_changed_hold > 0) s_changed_hold--;
  }

  if (now - s_last_tx_hb_ms >= 2000) {
    s_last_tx_hb_ms = now;
    send_heartbeat();
  }
}

// --- Lệnh Tasmota: Latch, LockerCalib ---
const char kLockerCommands[] PROGMEM = "|"  // Không tiền tố
  "Latch|LockerCalib";

void CmndLatch(void) {
  if (XdrvMailbox.payload == 0 || XdrvMailbox.payload == 1) {
    locker_set_latch((uint8_t)XdrvMailbox.payload);
  }
  ResponseCmndNumber(s_latch_pos);
}

void CmndLockerCalib(void) {
  s_empty_dist_mm = median5(s_dist_buf);
  ResponseCmndNumber(s_empty_dist_mm);
}

void (* const LockerCommand[])(void) PROGMEM = {
  &CmndLatch, &CmndLockerCalib
};

// --- Xuất JSON vào tele/locker_node/SENSOR ---
static void LockerShow(bool json) {
  if (!json) return;
  const uint32_t cam_hb_age = millis() - s_last_cam_hb_ms;
  ResponseAppend_P(PSTR(",\"Locker\":{\"Height\":%u.%u,\"Ir\":%u,\"Present\":%u,\"Latch\":%u,\"CamHbMs\":%lu}"),
                   (unsigned)(s_height_mm / 10), (unsigned)(s_height_mm % 10),
                   s_ir_state, s_stable_present, s_latch_pos, (unsigned long)cam_hb_age);
}

// --- Điểm vào chuẩn của Tasmota Driver ---
bool Xdrv120(uint32_t function) {
  bool result = false;
  switch (function) {
    case FUNC_INIT:
      LockerInit();
      break;
    case FUNC_LOOP:
      LockerLoop();
      break;
    case FUNC_EVERY_50_MSECOND:
      LockerEvery50ms();
      break;
    case FUNC_COMMAND:
      result = DecodeCommand(kLockerCommands, LockerCommand);
      break;
    case FUNC_JSON_APPEND:
      LockerShow(true);
      break;
  }
  return result;
}

#endif  // USE_LOCKER_DRV
