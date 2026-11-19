// Gói tin ESP-NOW dùng chung LOCKER_NODE (YoloUNO) <-> LOCKER_CAM — xem req Mục 5.1 (TV2)
#pragma once
#include <stdint.h>

#define PROTO_VER 1
enum : uint8_t { MSG_NODE_STATUS = 1, MSG_EDGE_CMD = 2, MSG_ACK = 3, MSG_HEARTBEAT = 4 };
enum : uint8_t { CMD_LATCH = 1, CMD_LED = 2, CMD_BUZZER = 3, CMD_CALIB = 4 };
enum : uint8_t { LATCH_LOCK = 0, LATCH_OPEN = 1 };

typedef struct __attribute__((packed)) {
  uint8_t  ver, type;       // PROTO_VER, MSG_NODE_STATUS
  uint16_t seq;
  uint8_t  ir_state;        // 0: không có vật, 1: hộp chạm đáy
  uint8_t  present;         // kết quả hợp nhất IR + siêu âm (0/1)
  uint8_t  changed;         // 1 khi trạng thái vừa thay đổi ổn định 2 giây
  uint16_t height_mm;       // chiều cao hộp (mm)
  uint8_t  latch_pos;       // LATCH_LOCK / LATCH_OPEN
  uint8_t  crc8;
} node_pkt_t;               // 11 byte

typedef struct __attribute__((packed)) {
  uint8_t  ver, type;       // PROTO_VER, MSG_EDGE_CMD
  uint16_t seq;
  uint8_t  cmd;             // CMD_*
  uint8_t  arg;             // vị trí chốt / số tiếng còi / ...
  uint32_t rgb;             // màu LED (CMD_LED)
  uint8_t  crc8;
} edge_cmd_t;               // 11 byte

static_assert(sizeof(node_pkt_t) == 11, "node_pkt_t must be 11 bytes");
static_assert(sizeof(edge_cmd_t) == 11, "edge_cmd_t must be 11 bytes");
