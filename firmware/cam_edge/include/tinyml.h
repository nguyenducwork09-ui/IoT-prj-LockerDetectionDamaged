// Suy luận TinyML EMPTY / BOX_OK / BOX_DAMAGED trên LOCKER_CAM (TV1)
//   camera (cả khung, BGR888) -> img2feat: cắt ROI ngăn -> 96x96 xám -> CNN (cnn_infer)
//   Không tìm hộp: CNN nhìn cả ROI và tự phân biệt cả 3 lớp.
//   Model nhúng trong firmware: ML/model_cnn_v2/cnn_model_data.h
#pragma once
#include <Arduino.h>
#include <stdint.h>

#define TINYML_N_CLASSES 3
enum { TINYML_EMPTY = 0, TINYML_BOX_OK = 1, TINYML_BOX_DAMAGED = 2 };

struct TinymlResult {
  int      cls;                       // TINYML_*
  float    conf;                      // xác suất lớp cls
  float    probs[TINYML_N_CLASSES];
  uint32_t ms_capture, ms_crop, ms_cnn;
};

bool tinyml_init();                   // gọi sau camera_init()
bool tinyml_ready();
bool tinyml_classify(TinymlResult *r);
bool tinyml_classify_on_ai_core(TinymlResult *r, uint32_t timeout_ms = 8000);
void tinyml_service_web_request();
const char *tinyml_label(int cls);
void tinyml_on_roi_changed();         // ROI đổi (web /roi) -> cập nhật vùng cắt

// Ảnh 96x96 xám vừa đưa vào CNN (để xem trên web /crop, so với ảnh lúc train)
const uint8_t *tinyml_last_crop(int *size);
String tinyml_info_json();
