// Gói tin ESP-NOW dùng chung LOCKER_NODE (YoloUNO) <-> LOCKER_CAM — xem req Mục 5.1 (TV2)
#pragma once
#include <stdint.h>

#define PROTO_VER 1
enum : uint8_t { MSG_NODE_STATUS = 1, MSG_EDGE_CMD = 2, MSG_ACK = 3, MSG_HEARTBEAT = 4 };
enum : uint8_t { CMD_LATCH = 1, CMD_LED = 2, CMD_BUZZER = 3, CMD_CALIB = 4 };
enum : uint8_t { LATCH_LOCK_ALL = 0, LATCH_OPEN_BAY1 = 1, LATCH_OPEN_BAY2 = 2 };

typedef struct __attribute__((packed)) {
  uint8_t  ver, type;       // PROTO_VER, MSG_NODE_STATUS
  uint16_t seq;
  uint8_t  ir_mask;         // bit0: ngăn 1, bit1: ngăn 2
  uint8_t  present_mask;    // kết quả hợp nhất IR + siêu âm
  uint8_t  change_mask;     // ngăn vừa thay đổi ổn định 2 giây
  uint16_t height_mm[2];
  uint8_t  latch_pos;       // LATCH_*
  uint8_t  crc8;
} node_pkt_t;               // 14 byte

typedef struct __attribute__((packed)) {
  uint8_t  ver, type;       // PROTO_VER, MSG_EDGE_CMD
  uint16_t seq;
  uint8_t  cmd;             // CMD_*
  uint8_t  bay;             // 0: cả tủ, 1, 2
  uint8_t  arg;             // vị trí chốt / số tiếng còi / ...
  uint32_t rgb;             // màu LED (CMD_LED)
  uint8_t  crc8;
} edge_cmd_t;               // 12 byte

static_assert(sizeof(node_pkt_t) == 14, "node_pkt_t must be 14 bytes");
static_assert(sizeof(edge_cmd_t) == 12, "edge_cmd_t must be 12 bytes");
