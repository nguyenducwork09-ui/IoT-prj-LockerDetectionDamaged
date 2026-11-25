// FSM trạng thái tủ (1 ngăn), lưu NVS — hỗ trợ cơ chế "Nhận có điều kiện" (damaged_warning + fragile) (TV1)
#include "bay_fsm.h"
#include "espnow_link.h"

#include <Arduino.h>
#include <Preferences.h>
#include <freertos/FreeRTOS.h>
#include <freertos/semphr.h>

static const char *NVS_FSM_NS = "locker_fsm";
static constexpr uint32_t DEPOSIT_TIMEOUT_MS = 60000;
static constexpr float    AI_CONF_THRESHOLD  = 0.70f;

static SemaphoreHandle_t s_fsm_mutex = nullptr;
static FsmSnapshot s_snap = {
  LockerState::EMPTY,
  false,
  false,
  BoxClass::UNKNOWN,
  0.0f,
  0
};
static uint32_t s_state_entered_ms = 0;

static void save_state_nvs() {
  Preferences prefs;
  if (!prefs.begin(NVS_FSM_NS, false)) return;
  prefs.putUChar("state", static_cast<uint8_t>(s_snap.state));
  prefs.putBool("fragile", s_snap.fragile);
  prefs.putBool("dmg_warn", s_snap.damaged_warning);
  prefs.end();
}

// Phát lệnh chấp hành (chốt, LED, còi) sang YoloUNO qua ESP-NOW theo bảng Mục 4.2 đặc tả
static void apply_state_actuators(LockerState st) {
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
  save_state_nvs();
  apply_state_actuators(next);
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
  Serial.printf("[FSM] Init state=%s (fragile=%d, dmg_warn=%d)\n",
                bay_fsm_state_name(s_snap.state),
                s_snap.fragile ? 1 : 0,
                s_snap.damaged_warning ? 1 : 0);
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
  const uint32_t now = millis();

  if (cls == BoxClass::BOX_OK && conf >= AI_CONF_THRESHOLD) {
    s_snap.damaged_warning = false;
    transition_to(LockerState::OCCUPIED, now);
  } else if (cls == BoxClass::BOX_DAMAGED && conf >= AI_CONF_THRESHOLD) {
    if (s_snap.fragile) {
      // Hàng dễ vỡ: móp hộp -> từ chối nhận ngay
      s_snap.damaged_warning = false;
      transition_to(LockerState::REJECTED, now);
    } else {
      // Hàng thông thường (Hướng 1): vẫn khóa nhận vào tủ nhưng bật cờ cảnh báo + lưu ảnh bằng chứng
      s_snap.damaged_warning = true;
      transition_to(LockerState::OCCUPIED, now);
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
  if (s_fsm_mutex) xSemaphoreGive(s_fsm_mutex);
}
