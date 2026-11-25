// OV3660 + PSRAM, chụp ảnh, cắt ROI lưu NVS — Freenove ESP32-S3-WROOM CAM (2 cổng USB-C) (TV1)
#include "camera.h"

#include <Arduino.h>
#include <Preferences.h>
#include <esp_camera.h>
#include <freertos/FreeRTOS.h>
#include <freertos/semphr.h>
#include <img_converters.h>
#include <stdlib.h>
#include <string.h>

// Sơ đồ chân chuẩn Freenove ESP32-S3-WROOM CAM (FNK0085 / FNK0086)
#define PWDN_GPIO_NUM  -1
#define RESET_GPIO_NUM -1
#define XCLK_GPIO_NUM  15
#define SIOD_GPIO_NUM   4
#define SIOC_GPIO_NUM   5
#define Y9_GPIO_NUM    16
#define Y8_GPIO_NUM    17
#define Y7_GPIO_NUM    18
#define Y6_GPIO_NUM    12
#define Y5_GPIO_NUM    10
#define Y4_GPIO_NUM     8
#define Y3_GPIO_NUM     9
#define Y2_GPIO_NUM    11
#define VSYNC_GPIO_NUM  6
#define HREF_GPIO_NUM   7
#define PCLK_GPIO_NUM  13

static const char *NVS_NS = "locker_cam";

static bool s_ready = false;
static int  s_frame_w = 800;
static int  s_frame_h = 600;
static RoiRect s_roi = {0, 0, 800, 600};
static SemaphoreHandle_t s_cam_mutex = nullptr;

static RoiRect clamp_roi(const RoiRect &in) {
  RoiRect r = in;
  if (r.x < 0) r.x = 0;
  if (r.y < 0) r.y = 0;
  if (r.x >= s_frame_w - 16) r.x = 0;
  if (r.y >= s_frame_h - 16) r.y = 0;
  if (r.w < 16) r.w = s_frame_w - r.x;
  if (r.h < 16) r.h = s_frame_h - r.y;
  if (r.x + r.w > s_frame_w) r.w = s_frame_w - r.x;
  if (r.y + r.h > s_frame_h) r.h = s_frame_h - r.y;
  return r;
}

static void load_roi_from_nvs() {
  Preferences prefs;
  if (!prefs.begin(NVS_NS, true)) {
    s_roi = {0, 0, s_frame_w, s_frame_h};
    return;
  }
  RoiRect r;
  r.x = prefs.getInt("roi_x", 0);
  r.y = prefs.getInt("roi_y", 0);
  r.w = prefs.getInt("roi_w", s_frame_w);
  r.h = prefs.getInt("roi_h", s_frame_h);
  prefs.end();
  s_roi = clamp_roi(r);
}

static void *alloc_buf(size_t size) {
  if (psramFound()) {
    void *p = ps_malloc(size);
    if (p) return p;
  }
  return malloc(size);
}

bool camera_init() {
  if (!s_cam_mutex) {
    s_cam_mutex = xSemaphoreCreateMutex();
  }
  camera_config_t config = {};
  config.ledc_channel = LEDC_CHANNEL_0;
  config.ledc_timer   = LEDC_TIMER_0;
  config.pin_d0       = Y2_GPIO_NUM;
  config.pin_d1       = Y3_GPIO_NUM;
  config.pin_d2       = Y4_GPIO_NUM;
  config.pin_d3       = Y5_GPIO_NUM;
  config.pin_d4       = Y6_GPIO_NUM;
  config.pin_d5       = Y7_GPIO_NUM;
  config.pin_d6       = Y8_GPIO_NUM;
  config.pin_d7       = Y9_GPIO_NUM;
  config.pin_xclk     = XCLK_GPIO_NUM;
  config.pin_pclk     = PCLK_GPIO_NUM;
  config.pin_vsync    = VSYNC_GPIO_NUM;
  config.pin_href     = HREF_GPIO_NUM;
  config.pin_sccb_sda = SIOD_GPIO_NUM;
  config.pin_sccb_scl = SIOC_GPIO_NUM;
  config.pin_pwdn     = PWDN_GPIO_NUM;
  config.pin_reset    = RESET_GPIO_NUM;
  config.xclk_freq_hz = 20000000;
  config.pixel_format = PIXFORMAT_JPEG;

  if (psramFound()) {
    config.frame_size   = FRAMESIZE_SVGA;  // 800x600
    config.jpeg_quality = 12;
    config.fb_count     = 2;
    config.fb_location  = CAMERA_FB_IN_PSRAM;
    config.grab_mode    = CAMERA_GRAB_LATEST;
    s_frame_w = 800;
    s_frame_h = 600;
  } else {
    config.frame_size   = FRAMESIZE_VGA;   // 640x480
    config.jpeg_quality = 14;
    config.fb_count     = 1;
    config.fb_location  = CAMERA_FB_IN_DRAM;
    config.grab_mode    = CAMERA_GRAB_WHEN_EMPTY;
    s_frame_w = 640;
    s_frame_h = 480;
  }

  esp_err_t err = esp_camera_init(&config);
  if (err != ESP_OK) {
    Serial.printf("[CAM] esp_camera_init failed: 0x%x\n", err);
    s_ready = false;
    return false;
  }

  sensor_t *s = esp_camera_sensor_get();
  if (s) {
    if (s->id.PID == OV3660_PID) {
      s->set_vflip(s, 1);
      s->set_brightness(s, 1);
      s->set_saturation(s, -1);
    }
    Serial.printf("[CAM] Sensor PID: 0x%04X\n", s->id.PID);
  }

  load_roi_from_nvs();
  s_ready = true;
  Serial.printf("[CAM] Ready (%dx%d), ROI=(%d,%d,%d,%d)\n",
                s_frame_w, s_frame_h, s_roi.x, s_roi.y, s_roi.w, s_roi.h);
  return true;
}

bool camera_is_ready() { return s_ready; }
int  camera_frame_width() { return s_frame_w; }
int  camera_frame_height() { return s_frame_h; }

void camera_get_roi(RoiRect *roi) {
  if (!roi) return;
  if (s_cam_mutex && xSemaphoreTake(s_cam_mutex, pdMS_TO_TICKS(1000)) == pdTRUE) {
    *roi = s_roi;
    xSemaphoreGive(s_cam_mutex);
  } else {
    *roi = s_roi;
  }
}

bool camera_set_roi(const RoiRect &roi) {
  RoiRect clamped = clamp_roi(roi);
  if (s_cam_mutex && xSemaphoreTake(s_cam_mutex, pdMS_TO_TICKS(1000)) != pdTRUE) {
    return false;
  }
  Preferences prefs;
  if (!prefs.begin(NVS_NS, false)) {
    if (s_cam_mutex) xSemaphoreGive(s_cam_mutex);
    return false;
  }
  prefs.putInt("roi_x", clamped.x);
  prefs.putInt("roi_y", clamped.y);
  prefs.putInt("roi_w", clamped.w);
  prefs.putInt("roi_h", clamped.h);
  prefs.end();
  s_roi = clamped;
  if (s_cam_mutex) xSemaphoreGive(s_cam_mutex);
  Serial.printf("[CAM] Saved ROI=(%d,%d,%d,%d)\n", clamped.x, clamped.y, clamped.w, clamped.h);
  return true;
}

void camera_reset_roi() {
  camera_set_roi({0, 0, s_frame_w, s_frame_h});
}

bool camera_capture_jpeg(bool use_roi, uint8_t **out_buf, size_t *out_len) {
  if (!s_ready || !out_buf || !out_len) return false;
  *out_buf = nullptr;
  *out_len = 0;

  if (s_cam_mutex && xSemaphoreTake(s_cam_mutex, pdMS_TO_TICKS(3000)) != pdTRUE) {
    Serial.println("[CAM] Mutex timeout");
    return false;
  }

  camera_fb_t *fb = esp_camera_fb_get();
  if (!fb) {
    if (s_cam_mutex) xSemaphoreGive(s_cam_mutex);
    Serial.println("[CAM] esp_camera_fb_get failed");
    return false;
  }

  RoiRect r = s_roi;
  bool full_frame = !use_roi ||
                    (r.x == 0 && r.y == 0 &&
                     r.w == (int)fb->width && r.h == (int)fb->height);
  if (full_frame) {
    uint8_t *copy = static_cast<uint8_t *>(alloc_buf(fb->len));
    if (!copy) {
      esp_camera_fb_return(fb);
      if (s_cam_mutex) xSemaphoreGive(s_cam_mutex);
      return false;
    }
    memcpy(copy, fb->buf, fb->len);
    *out_buf = copy;
    *out_len = fb->len;
    esp_camera_fb_return(fb);
    if (s_cam_mutex) xSemaphoreGive(s_cam_mutex);
    return true;
  }

  // Giải mã JPEG -> RGB888 để cắt đúng vùng ROI, sau đó nén lại JPEG
  const int fw = static_cast<int>(fb->width);
  const int fh = static_cast<int>(fb->height);
  uint8_t *rgb_full = static_cast<uint8_t *>(alloc_buf(static_cast<size_t>(fw) * fh * 3));
  if (!rgb_full) {
    esp_camera_fb_return(fb);
    if (s_cam_mutex) xSemaphoreGive(s_cam_mutex);
    return false;
  }

  bool decoded = fmt2rgb888(fb->buf, fb->len, PIXFORMAT_JPEG, rgb_full);
  esp_camera_fb_return(fb);
  if (s_cam_mutex) xSemaphoreGive(s_cam_mutex);
  if (!decoded) {
    free(rgb_full);
    Serial.println("[CAM] fmt2rgb888 failed");
    return false;
  }

  if (r.x + r.w > fw) r.w = fw - r.x;
  if (r.y + r.h > fh) r.h = fh - r.y;

  const size_t crop_bytes = static_cast<size_t>(r.w) * r.h * 3;
  uint8_t *rgb_crop = static_cast<uint8_t *>(alloc_buf(crop_bytes));
  if (!rgb_crop) {
    free(rgb_full);
    return false;
  }

  const size_t src_stride = static_cast<size_t>(fw) * 3;
  const size_t dst_stride = static_cast<size_t>(r.w) * 3;
  for (int row = 0; row < r.h; ++row) {
    const uint8_t *src_row = rgb_full + static_cast<size_t>(r.y + row) * src_stride + static_cast<size_t>(r.x) * 3;
    memcpy(rgb_crop + static_cast<size_t>(row) * dst_stride, src_row, dst_stride);
  }
  free(rgb_full);

  bool encoded = fmt2jpg(rgb_crop, crop_bytes, r.w, r.h, PIXFORMAT_RGB888, 85, out_buf, out_len);
  free(rgb_crop);
  if (!encoded) {
    Serial.println("[CAM] fmt2jpg crop failed");
    return false;
  }
  return true;
}

bool camera_capture_bgr888(uint8_t **out_buf, int *width, int *height) {
  if (!s_ready || !out_buf || !width || !height) return false;
  *out_buf = nullptr;

  if (s_cam_mutex && xSemaphoreTake(s_cam_mutex, pdMS_TO_TICKS(3000)) != pdTRUE) {
    Serial.println("[CAM] Mutex timeout");
    return false;
  }
  // GRAB_LATEST giữ 2 frame: bỏ frame cũ (có thể chụp trước khi LED trắng bật) rồi lấy frame mới
  camera_fb_t *fb = esp_camera_fb_get();
  if (fb) esp_camera_fb_return(fb);
  fb = esp_camera_fb_get();
  if (!fb) {
    if (s_cam_mutex) xSemaphoreGive(s_cam_mutex);
    Serial.println("[CAM] esp_camera_fb_get failed");
    return false;
  }

  const int fw = static_cast<int>(fb->width);
  const int fh = static_cast<int>(fb->height);
  uint8_t *rgb = static_cast<uint8_t *>(alloc_buf(static_cast<size_t>(fw) * fh * 3));
  bool ok = rgb && fmt2rgb888(fb->buf, fb->len, fb->format, rgb);
  esp_camera_fb_return(fb);
  if (s_cam_mutex) xSemaphoreGive(s_cam_mutex);
  if (!ok) {
    free(rgb);
    Serial.println("[CAM] fmt2rgb888 failed");
    return false;
  }
  *out_buf = rgb;
  *width = fw;
  *height = fh;
  return true;
}
