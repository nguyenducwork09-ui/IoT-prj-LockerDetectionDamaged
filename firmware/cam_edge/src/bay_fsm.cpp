// FSM trạng thái tủ (1 ngăn), lưu NVS — hỗ trợ cơ chế "Nhận có điều kiện" (damaged_warning + fragile) (TV1)
#include "bay_fsm.h"
#include "espnow_link.h"

#include <Arduino.h>
#include <Preferences.h>
#include <freertos/FreeRTOS.h>
#include <freertos/semphr.h>

static const char *NVS_FSM_NS = "locker_fsm";
static constexpr uint8_t  CAM_LED_BUILTIN_PIN  = 2;
static constexpr uint8_t  CAM_LED_RGB_PIN      = 48;
static constexpr uint32_t DEPOSIT_TIMEOUT_MS   = 60000;
static constexpr float    AI_CONF_THRESHOLD  = 0.70f;
// VERIFYING (req Mục 4.2–4.3): khóa tủ khi hộp lành (conf ≥ 0.7) VÀ QR hợp lệ
static constexpr uint32_t QR_WAIT_MS           = 6000;   // Gateway đọc QR tối đa 5 s (+1 s mạng)
static constexpr uint8_t  QR_MAX_FAIL          = 2;      // QR sai QUÁ 2 lần -> REJECTED
static constexpr uint32_t VERIFYING_TIMEOUT_MS = 30000;  // lưới an toàn: không bao giờ kẹt ở VERIFYING

static SemaphoreHandle_t s_fsm_mutex = nullptr;
static FsmSnapshot s_snap = {
  LockerState::EMPTY,
  false,
  false,
  BoxClass::UNKNOWN,
  0.0f,
  0,
  QrStatus::NONE,
  0,
  0
};
static uint32_t s_state_entered_ms = 0;
static bool     s_ai_done          = false;  // đã có kết quả TinyML cho lần gửi hàng này
static uint32_t s_qr_req_ms        = 0;      // thời điểm gửi yêu cầu đọc QR gần nhất

// Yêu cầu Gateway đọc QR: tăng seq, mqtt_link (task_net) thấy seq mới sẽ phát NEED_QR
static void request_qr(uint32_t now_ms) {
  s_snap.qr_status = QrStatus::PENDING;
  s_snap.qr_seq++;
  s_qr_req_ms = now_ms;
}

static void save_state_nvs() {
  Preferences prefs;
  if (!prefs.begin(NVS_FSM_NS, false)) return;
  prefs.putUChar("state", static_cast<uint8_t>(s_snap.state));
  prefs.putBool("fragile", s_snap.fragile);
  prefs.putBool("dmg_warn", s_snap.damaged_warning);
  prefs.end();
}

// Điều khiển LED onboard trên ESP32-S3-CAM: chỉ bật sáng trắng khi OPEN_DEPOSIT / VERIFYING (lúc đặt hàng & chụp ảnh)
static void apply_onboard_led(LockerState st) {
  if (st == LockerState::OPEN_DEPOSIT || st == LockerState::VERIFYING) {
    digitalWrite(CAM_LED_BUILTIN_PIN, HIGH);
    neopixelWrite(CAM_LED_RGB_PIN, 255, 255, 255);  // Trắng sáng cân bằng (chụp tối rõ, chụp sáng ít lóa)
  } else {
    digitalWrite(CAM_LED_BUILTIN_PIN, LOW);
    neopixelWrite(CAM_LED_RGB_PIN, 0, 0, 0);        // Tắt hoàn toàn ở các trạng thái còn lại
  }
}

// Phát lệnh chấp hành (chốt, LED, còi) cho LED onboard CAM & YoloUNO qua ESP-NOW
static void apply_state_actuators(LockerState st) {
  apply_onboard_led(st);
  switch (st) {
    case LockerState::EMPTY:
      espnow_link_latch(false);         // Khóa
      espnow_link_led(0x00FF00);        // Xanh lá
      break;
    case LockerState::OPEN_DEPOSIT:
      espnow_link_latch(true);          // Mở cửa
      espnow_link_led(0x0066FF);        // Xanh dương
      espnow_link_buzzer(1);            // 1 tiếng bíp
      break;
    case LockerState::VERIFYING:
      espnow_link_led(0xFFFFFF);        // Trắng chiếu sáng lòng tủ khi chụp
      break;
    case LockerState::OCCUPIED:
      espnow_link_latch(false);         // Khóa
      espnow_link_led(0xFF0000);        // Đỏ
      espnow_link_buzzer(2);            // 2 tiếng ngắn
      break;
    case LockerState::REJECTED:
      espnow_link_latch(true);          // Mở cửa cho lấy lại
      espnow_link_led(0xFFAA00);        // Vàng cam
      espnow_link_buzzer(3);            // 3 tiếng cảnh báo
      break;
    case LockerState::OPEN_PICKUP:
      espnow_link_latch(true);          // Mở cửa
      espnow_link_led(0x00FF66);        // Xanh lá sáng
      espnow_link_buzzer(1);            // 1 tiếng
      break;
    case LockerState::TAMPER:
      espnow_link_latch(false);         // Giữ khóa
      espnow_link_led(0xFF0000);        // Đỏ
      espnow_link_buzzer(5);            // Còi báo động
      break;
  }
}

static void transition_to(LockerState next, uint32_t now_ms) {
  if (s_snap.state == next) return;
  Serial.printf("[FSM] %s -> %s (fragile=%d, dmg_warn=%d)\n",
                bay_fsm_state_name(s_snap.state),
                bay_fsm_state_name(next),
                s_snap.fragile ? 1 : 0,
                s_snap.damaged_warning ? 1 : 0);
  s_snap.state = next;
  s_state_entered_ms = now_ms;
  if (next == LockerState::VERIFYING) {   // lần kiểm định mới: xóa kết quả cũ, yêu cầu Gateway đọc QR
    s_ai_done = false;
    s_snap.last_box_class = BoxClass::UNKNOWN;
    s_snap.last_box_conf = 0.0f;
    s_snap.qr_fail = 0;
    request_qr(now_ms);
  } else if (next != LockerState::OCCUPIED) {
    s_snap.qr_status = QrStatus::NONE;    // OCCUPIED giữ lại qr_status để báo lên Gateway/CoreIOT
  }
  save_state_nvs();
  apply_state_actuators(next);
}

// Quyết định ở VERIFYING khi đã đủ thông tin (gọi với mutex đang giữ).
static void try_decide(uint32_t now_ms) {
  if (s_snap.state != LockerState::VERIFYING || !s_ai_done) return;
  const BoxClass cls = s_snap.last_box_class;
  const float conf = s_snap.last_box_conf;

  // AI không chắc dù đã chụp lại, hoặc camera thấy ngăn trống trong khi cảm biến báo có hàng
  if (conf < AI_CONF_THRESHOLD || (cls != BoxClass::BOX_OK && cls != BoxClass::BOX_DAMAGED)) {
    Serial.printf("[FSM] AI không kết luận được (%s, conf=%.2f) -> từ chối\n", bay_fsm_box_class_name(cls), conf);
    s_snap.damaged_warning = false;
    transition_to(LockerState::REJECTED, now_ms);
    return;
  }
  // Hàng dễ vỡ bị móp: từ chối ngay, không cần chờ QR
  if (cls == BoxClass::BOX_DAMAGED && s_snap.fragile) {
    s_snap.damaged_warning = false;
    transition_to(LockerState::REJECTED, now_ms);
    return;
  }
  // Còn lại phải có kết quả QR: VALID, hoặc UNVERIFIED (mất Gateway -> chỉ dựa vào TinyML, req Mục 4.2)
  if (s_snap.qr_status != QrStatus::VALID && s_snap.qr_status != QrStatus::UNVERIFIED) return;
  // Hàng thông thường bị móp (Hướng 1): vẫn khóa nhận nhưng bật cờ cảnh báo + lưu ảnh bằng chứng
  s_snap.damaged_warning = (cls == BoxClass::BOX_DAMAGED);
  transition_to(LockerState::OCCUPIED, now_ms);
}

const char *bay_fsm_state_name(LockerState s) {
  switch (s) {
    case LockerState::EMPTY:        return "EMPTY";
    case LockerState::OPEN_DEPOSIT: return "OPEN_DEPOSIT";
    case LockerState::VERIFYING:    return "VERIFYING";
    case LockerState::OCCUPIED:     return "OCCUPIED";
    case LockerState::REJECTED:     return "REJECTED";
    case LockerState::OPEN_PICKUP:  return "OPEN_PICKUP";
    case LockerState::TAMPER:       return "TAMPER";
    default:                        return "UNKNOWN";
  }
}

const char *bay_fsm_box_class_name(BoxClass c) {
  switch (c) {
    case BoxClass::EMPTY_BOX:   return "EMPTY";
    case BoxClass::BOX_OK:      return "BOX_OK";
    case BoxClass::BOX_DAMAGED: return "BOX_DAMAGED";
    default:                    return "UNKNOWN";
  }
}

const char *bay_fsm_qr_status_name(QrStatus q) {
  switch (q) {
    case QrStatus::PENDING:    return "PENDING";
    case QrStatus::VALID:      return "VALID";
    case QrStatus::INVALID:    return "INVALID";
    case QrStatus::UNVERIFIED: return "UNVERIFIED";
    default:                   return "NONE";
  }
}

void bay_fsm_init() {
  if (!s_fsm_mutex) {
    s_fsm_mutex = xSemaphoreCreateMutex();
  }
  Preferences prefs;
  if (prefs.begin(NVS_FSM_NS, true)) {
    uint8_t saved = prefs.getUChar("state", static_cast<uint8_t>(LockerState::EMPTY));
    if (saved <= static_cast<uint8_t>(LockerState::TAMPER)) {
      s_snap.state = static_cast<LockerState>(saved);
    }
    s_snap.fragile = prefs.getBool("fragile", false);
    s_snap.damaged_warning = prefs.getBool("dmg_warn", false);
    prefs.end();
  }
  s_state_entered_ms = millis();
  if (s_snap.state == LockerState::VERIFYING) {
    request_qr(s_state_entered_ms);   // mất điện giữa lúc kiểm định -> kiểm định lại từ đầu (main.cpp chạy lại AI)
  }
  Serial.printf("[FSM] Init state=%s (fragile=%d, dmg_warn=%d)\n",
                bay_fsm_state_name(s_snap.state),
                s_snap.fragile ? 1 : 0,
                s_snap.damaged_warning ? 1 : 0);
}

void bay_fsm_apply_onboard_led() {
  LockerState st = s_snap.state;
  if (s_fsm_mutex && xSemaphoreTake(s_fsm_mutex, pdMS_TO_TICKS(500)) == pdTRUE) {
    st = s_snap.state;
    xSemaphoreGive(s_fsm_mutex);
  }
  apply_onboard_led(st);
}

bool bay_fsm_capture_led_active() {
  LockerState st = s_snap.state;
  if (s_fsm_mutex && xSemaphoreTake(s_fsm_mutex, pdMS_TO_TICKS(500)) == pdTRUE) {
    st = s_snap.state;
    xSemaphoreGive(s_fsm_mutex);
  }
  return st == LockerState::OPEN_DEPOSIT || st == LockerState::VERIFYING;
}

void bay_fsm_set_capture_led(bool on) {
  if (on) {
    digitalWrite(CAM_LED_BUILTIN_PIN, HIGH);
    neopixelWrite(CAM_LED_RGB_PIN, 255, 255, 255);
  } else {
    bay_fsm_apply_onboard_led();
  }
}

FsmSnapshot bay_fsm_get_snapshot() {
  FsmSnapshot copy = s_snap;
  if (s_fsm_mutex && xSemaphoreTake(s_fsm_mutex, pdMS_TO_TICKS(500)) == pdTRUE) {
    copy = s_snap;
    xSemaphoreGive(s_fsm_mutex);
  }
  return copy;
}

bool bay_fsm_on_reserve(bool fragile) {
  if (s_fsm_mutex && xSemaphoreTake(s_fsm_mutex, pdMS_TO_TICKS(500)) != pdTRUE) return false;
  bool ok = false;
  if (s_snap.state == LockerState::EMPTY) {
    s_snap.fragile = fragile;
    s_snap.damaged_warning = false;
    s_snap.last_box_class = BoxClass::UNKNOWN;
    s_snap.last_box_conf = 0.0f;
    transition_to(LockerState::OPEN_DEPOSIT, millis());
    ok = true;
  }
  if (s_fsm_mutex) xSemaphoreGive(s_fsm_mutex);
  return ok;
}

bool bay_fsm_on_unlock() {
  if (s_fsm_mutex && xSemaphoreTake(s_fsm_mutex, pdMS_TO_TICKS(500)) != pdTRUE) return false;
  bool ok = false;
  if (s_snap.state == LockerState::OCCUPIED) {
    transition_to(LockerState::OPEN_PICKUP, millis());
    ok = true;
  }
  if (s_fsm_mutex) xSemaphoreGive(s_fsm_mutex);
  return ok;
}

void bay_fsm_on_reset() {
  if (s_fsm_mutex && xSemaphoreTake(s_fsm_mutex, pdMS_TO_TICKS(500)) != pdTRUE) return;
  s_snap.fragile = false;
  s_snap.damaged_warning = false;
  s_snap.last_box_class = BoxClass::UNKNOWN;
  s_snap.last_box_conf = 0.0f;
  transition_to(LockerState::EMPTY, millis());
  if (s_fsm_mutex) xSemaphoreGive(s_fsm_mutex);
}

void bay_fsm_on_node_status(bool present, bool changed, uint16_t height_mm) {
  if (s_fsm_mutex && xSemaphoreTake(s_fsm_mutex, pdMS_TO_TICKS(500)) != pdTRUE) return;
  s_snap.height_mm = height_mm;
  const uint32_t now = millis();

  if (s_snap.state == LockerState::OPEN_DEPOSIT && present && changed) {
    transition_to(LockerState::VERIFYING, now);
  } else if (s_snap.state == LockerState::REJECTED && !present && changed) {
    s_snap.fragile = false;
    s_snap.damaged_warning = false;
    transition_to(LockerState::EMPTY, now);
  } else if (s_snap.state == LockerState::OPEN_PICKUP && !present && changed) {
    s_snap.fragile = false;
    s_snap.damaged_warning = false;
    transition_to(LockerState::EMPTY, now);
  } else if (s_snap.state == LockerState::OCCUPIED && !present && changed) {
    transition_to(LockerState::TAMPER, now);
  }

  if (s_fsm_mutex) xSemaphoreGive(s_fsm_mutex);
}

void bay_fsm_on_ai_result(BoxClass cls, float conf) {
  if (s_fsm_mutex && xSemaphoreTake(s_fsm_mutex, pdMS_TO_TICKS(500)) != pdTRUE) return;
  if (s_snap.state != LockerState::VERIFYING) {
    if (s_fsm_mutex) xSemaphoreGive(s_fsm_mutex);
    return;
  }

  s_snap.last_box_class = cls;
  s_snap.last_box_conf = conf;
  s_ai_done = true;
  try_decide(millis());   // khóa chỉ khi QR cũng đã có kết quả (VALID / UNVERIFIED)

  if (s_fsm_mutex) xSemaphoreGive(s_fsm_mutex);
}

void bay_fsm_on_qr_result(QrStatus result) {
  if (s_fsm_mutex && xSemaphoreTake(s_fsm_mutex, pdMS_TO_TICKS(500)) != pdTRUE) return;
  // Chỉ nhận khi đang chờ (bỏ qua trả lời trễ / trùng)
  if (s_snap.state == LockerState::VERIFYING && s_snap.qr_status == QrStatus::PENDING) {
    const uint32_t now = millis();
    Serial.printf("[FSM] QR: %s\n", bay_fsm_qr_status_name(result));
    if (result == QrStatus::INVALID) {
      s_snap.qr_fail++;
      if (s_snap.qr_fail > QR_MAX_FAIL) {
        s_snap.qr_status = QrStatus::INVALID;
        s_snap.damaged_warning = false;
        transition_to(LockerState::REJECTED, now);   // req: QR sai quá 2 lần -> REJECTED
      } else {
        request_qr(now);                             // shipper xoay mặt QR về phía camera, đọc lại
      }
    } else if (result == QrStatus::VALID || result == QrStatus::UNVERIFIED) {
      s_snap.qr_status = result;
      try_decide(now);
    }
  }
  if (s_fsm_mutex) xSemaphoreGive(s_fsm_mutex);
}

void bay_fsm_tick(uint32_t now_ms) {
  if (s_fsm_mutex && xSemaphoreTake(s_fsm_mutex, pdMS_TO_TICKS(500)) != pdTRUE) return;
  if (s_snap.state == LockerState::OPEN_DEPOSIT && (now_ms - s_state_entered_ms >= DEPOSIT_TIMEOUT_MS)) {
    s_snap.fragile = false;
    s_snap.damaged_warning = false;
    transition_to(LockerState::EMPTY, now_ms);
  }
  if (s_snap.state == LockerState::VERIFYING) {
    // Gateway không trả lời (mất MQTT / Gateway tắt) -> chỉ dựa vào TinyML, qr_valid = UNVERIFIED
    if (s_snap.qr_status == QrStatus::PENDING && now_ms - s_qr_req_ms >= QR_WAIT_MS) {
      Serial.println("[FSM] Gateway không trả kết quả QR -> UNVERIFIED");
      s_snap.qr_status = QrStatus::UNVERIFIED;
      try_decide(now_ms);
    }
    // Lưới an toàn: TinyML lỗi / không ai gửi kết quả AI -> không kẹt ở VERIFYING, mở cửa cho shipper lấy lại hàng
    if (s_snap.state == LockerState::VERIFYING && now_ms - s_state_entered_ms >= VERIFYING_TIMEOUT_MS) {
      Serial.println("[FSM] VERIFYING quá thời gian -> REJECTED");
      s_snap.damaged_warning = false;
      transition_to(LockerState::REJECTED, now_ms);
    }
  }
  if (s_fsm_mutex) xSemaphoreGive(s_fsm_mutex);
}
