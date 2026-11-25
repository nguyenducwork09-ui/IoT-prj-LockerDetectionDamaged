// Suy luận TinyML EMPTY / BOX_OK / BOX_DAMAGED trên LOCKER_CAM (TV1)
//   camera (cả khung, BGR888) -> img2feat: cắt ROI + tìm hộp -> 96x96 xám -> CNN (cnn_infer)
//   Model nhúng trong firmware: ML/model_cnn/cnn_model_data.h
#pragma once
#include <Arduino.h>
#include <stdint.h>

#define TINYML_N_CLASSES 3
enum { TINYML_EMPTY = 0, TINYML_BOX_OK = 1, TINYML_BOX_DAMAGED = 2 };

struct TinymlResult {
  int      cls;                       // TINYML_*
  float    conf;                      // xác suất lớp cls
  float    probs[TINYML_N_CLASSES];
  bool     box_found;                 // chỉ có nghĩa khi đã hiệu chuẩn ảnh nền
  int      box[4];                    // x0,y0,x1,y1 trong ROI (ảnh làm việc của img2feat)
  uint32_t ms_capture, ms_crop, ms_cnn;
};

bool tinyml_init();                   // gọi sau camera_init()
bool tinyml_ready();
bool tinyml_classify(TinymlResult *r);
const char *tinyml_label(int cls);

// Hiệu chuẩn: chụp ảnh ngăn TRỐNG làm nền -> img2feat định vị hộp bằng trừ nền. Lưu NVS.
bool tinyml_calibrate_background();
void tinyml_clear_background();
bool tinyml_has_background();
void tinyml_on_roi_changed();         // ROI đổi -> ảnh nền cũ không còn đúng

// Ảnh 96x96 xám vừa đưa vào CNN (để xem trên web /crop, so với ảnh lúc train)
const uint8_t *tinyml_last_crop(int *size);
String tinyml_info_json();
