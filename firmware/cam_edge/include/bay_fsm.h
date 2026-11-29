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

// Kết quả đối chiếu QR vận đơn do Gateway đọc (req Mục 4.3: qr_valid)
enum class QrStatus : uint8_t {
  NONE = 0,     // chưa yêu cầu
  PENDING,      // đã gửi NEED_QR, đang chờ Gateway trả qrResult
  VALID,        // QR khớp mã vận đơn shipper nhập
  INVALID,      // QR sai / không đọc được
  UNVERIFIED    // Gateway không trả lời kịp (mất kết nối) -> chỉ dựa vào TinyML
};

struct FsmSnapshot {
  LockerState state;
  bool        fragile;          // true: hàng dễ vỡ -> móp là REJECTED; false: nhận kèm cảnh báo ảnh
  bool        damaged_warning;  // true nếu nhận vào tủ khi hộp có dấu hiệu móp
  BoxClass    last_box_class;
  float       last_box_conf;
  uint16_t    height_mm;
  QrStatus    qr_status;
  uint8_t     qr_fail;          // số lần Gateway báo QR sai trong lần gửi hàng này
  uint16_t    qr_seq;           // tăng mỗi lần cần Gateway đọc QR -> mqtt_link phát sự kiện NEED_QR
};

void        bay_fsm_init();
void        bay_fsm_apply_onboard_led();
bool        bay_fsm_capture_led_active();
void        bay_fsm_set_capture_led(bool on);
FsmSnapshot bay_fsm_get_snapshot();
const char *bay_fsm_state_name(LockerState s);
const char *bay_fsm_box_class_name(BoxClass c);
const char *bay_fsm_qr_status_name(QrStatus q);

// Các sự kiện từ Gateway / Kiosk / CoreIOT
bool bay_fsm_on_reserve(bool fragile);
bool bay_fsm_on_unlock();
void bay_fsm_on_reset();

// Sự kiện từ LOCKER_NODE (ESP-NOW) và TinyML
void bay_fsm_on_node_status(bool present, bool changed, uint16_t height_mm);
// conf < 0.7 được hiểu là "đã chụp lại mà AI vẫn không chắc" -> REJECTED (main.cpp chỉ gửi conf thấp ở lần chụp cuối)
void bay_fsm_on_ai_result(BoxClass cls, float conf);
// Gateway trả qrResult (MQTT local/locker_cam/cmd): VALID / INVALID / UNVERIFIED
void bay_fsm_on_qr_result(QrStatus result);
void bay_fsm_tick(uint32_t now_ms);
