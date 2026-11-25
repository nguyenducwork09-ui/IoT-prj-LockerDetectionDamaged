// Điều khiển camera OV3660 + cắt vùng ROI lưu NVS cho LOCKER_CAM (ESP32-S3-WROOM 2 cổng USB-C)
#pragma once
#include <stddef.h>
#include <stdint.h>

struct RoiRect {
  int x;
  int y;
  int w;
  int h;
};

bool camera_init();
bool camera_is_ready();
int  camera_frame_width();
int  camera_frame_height();

void camera_get_roi(RoiRect *roi);
bool camera_set_roi(const RoiRect &roi);
void camera_reset_roi();

// Chụp ảnh JPEG (use_roi = true sẽ cắt theo ROI hiện tại).
// Người gọi phải free(*out_buf) sau khi dùng xong.
bool camera_capture_jpeg(bool use_roi, uint8_t **out_buf, size_t *out_len);

// Chụp cả khung, giải mã JPEG -> 3 byte/pixel thứ tự B,G,R (fmt2rgb888 của esp32-camera).
// Dùng cho TinyML (lib/img2feat, I2F_PIX_BGR888). Người gọi phải free(*out_buf).
bool camera_capture_bgr888(uint8_t **out_buf, int *width, int *height);
