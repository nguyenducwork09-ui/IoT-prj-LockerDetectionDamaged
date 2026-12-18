// Máy trạng thái tủ 1 ngăn (FSM) lưu NVS — hỗ trợ Hướng 1: phân loại hàng dễ vỡ (fragile) & cảnh báo kèm ảnh (damaged_warning)
#pragma once

#include <stdint.h>

enum class LockerState : uint8_t {
  EMPTY = 0,
  OPEN_DEPOSIT,
  VERIFYING,
  OCCUPIED,
  REJECTED,
  OPEN_PICKUP,
  TAMPER
};

enum class BoxClass : uint8_t {
  UNKNOWN = 0,
  EMPTY_BOX,
  BOX_OK,
  BOX_DAMAGED
};

struct FsmSnapshot {
  LockerState state;
  bool        fragile;          // true: hàng dễ vỡ -> móp là REJECTED; false: nhận kèm cảnh báo ảnh
  bool        damaged_warning;  // true nếu nhận vào tủ khi hộp có dấu hiệu móp
  BoxClass    last_box_class;
  float       last_box_conf;
  uint16_t    height_mm;
};

void        bay_fsm_init();
FsmSnapshot bay_fsm_get_snapshot();
const char *bay_fsm_state_name(LockerState s);
const char *bay_fsm_box_class_name(BoxClass c);

// Các sự kiện từ Gateway / Kiosk / CoreIOT
bool bay_fsm_on_reserve(bool fragile);
bool bay_fsm_on_unlock();
void bay_fsm_on_reset();

// Sự kiện từ LOCKER_NODE (ESP-NOW) và TinyML
void bay_fsm_on_node_status(bool present, bool changed, uint16_t height_mm);
// conf < 0.7 được hiểu là "đã chụp lại mà AI vẫn không chắc" -> REJECTED (main.cpp chỉ gửi conf thấp ở lần chụp cuối)
void bay_fsm_on_ai_result(BoxClass cls, float conf);
void bay_fsm_tick(uint32_t now_ms);
