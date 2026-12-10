// Suy luận TinyML EMPTY/BOX_OK/BOX_DAMAGED (TV1) – xem include/tinyml.h
//
// Model nhúng trong firmware từ ML/model_cnn_v2/cnn_model_data.h (platformio.ini: -I../../ML/model_cnn_v2).
// Train lại: python ML/imgToDF.py build ML/dataset -o ML/data_v2 --locate none --engine c --standardize none
//            python ML/cnnModel.py train --data ML/data_v2 --out ML/model_cnn_v2   -> build + nạp lại firmware.
//
// KHÔNG tìm hộp trước khi phân loại: CNN nhìn CẢ vùng ROI của ngăn (thu về 96x96 xám), tự học cả 3 lớp
// (EMPTY / BOX_OK / BOX_DAMAGED). Bản cũ tìm hộp bằng trừ nền / grabcut rồi mới cắt -> hộp nghiêng, bóng đổ,
// hộp cùng màu nền là "không tìm thấy hộp". Tiền xử lý ở đây = img2feat.c với locate=NONE, giống hệt lúc build
// dataset (imgToDF.py --engine c) nên ảnh vào CNN trên ESP32 và lúc train trùng nhau.
#include "tinyml.h"

#include <esp_heap_caps.h>
#include <freertos/FreeRTOS.h>
#include <freertos/semphr.h>

#include "camera.h"
#include "cnn_infer.h"
#include "img2feat.h"
#include "cnn_model_data.h"   // mảng model ~640 KB – CHỈ include ở file này

static_assert(CNN_MODEL_N_OUTPUT == TINYML_N_CLASSES, "model phải có 3 lớp EMPTY/BOX_OK/BOX_DAMAGED");
static_assert(CNN_MODEL_INPUT_CHANNELS == 1, "model phải nhận ảnh xám");

static i2f_ctx_t *s_ctx = nullptr;             // ~77 KB, cấp trong PSRAM
static uint8_t s_crop[CNN_MODEL_INPUT_SIZE * CNN_MODEL_INPUT_SIZE];
static bool s_model_ok = false;
static int s_last_load_rc = 0;
static SemaphoreHandle_t s_lock = nullptr;     // task_fsm_ai (core 1) và task_web (core 0) cùng gọi
static SemaphoreHandle_t s_web_done_sem = nullptr;
static volatile bool     s_web_req_pending = false;
static volatile bool     s_web_req_busy = false;
static bool              s_web_req_ok = false;
static TinymlResult      s_web_req_res = {};

struct Guard {
  Guard() { xSemaphoreTake(s_lock, portMAX_DELAY); }
  ~Guard() { xSemaphoreGive(s_lock); }
};

// Cấu hình img2feat = ML/data_v2/preprocessor/config.json (locate none, stretch, không chuẩn hóa)
static bool reinit_ctx() {
  i2f_config_t c;
  memset(&c, 0, sizeof(c));
  RoiRect r;
  camera_get_roi(&r);
  const float W = camera_frame_width(), H = camera_frame_height();
  c.out_size = CNN_MODEL_INPUT_SIZE;
  c.vflip = 0;                        // camera.cpp đã lật bằng sensor
  c.hmirror = 0;
  c.roi_x = r.x / W;
  c.roi_y = r.y / H;
  c.roi_w = r.w / W;
  c.roi_h = r.h / H;
  c.locate = I2F_LOCATE_NONE;         // cả ROI -> 96x96, không tìm hộp
  c.resize_mode = I2F_RESIZE_STRETCH;
  c.standardize = I2F_STD_NONE;       // CNN tự chuẩn hóa 0..255 bên trong model
  return i2f_init(s_ctx, &c) == I2F_OK;
}

void tinyml_on_roi_changed() {
  if (!s_ctx) return;
  Guard g;
  reinit_ctx();
}

bool tinyml_init() {
  if (!s_lock) s_lock = xSemaphoreCreateMutex();
  if (!s_web_done_sem) s_web_done_sem = xSemaphoreCreateBinary();
  if (!s_ctx) s_ctx = (i2f_ctx_t *)heap_caps_malloc(sizeof(i2f_ctx_t), MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
  if (!s_ctx) s_ctx = (i2f_ctx_t *)malloc(sizeof(i2f_ctx_t));
  if (!s_ctx || !reinit_ctx()) {
    Serial.println("[ML] Không cấp phát/khởi tạo được img2feat");
    return false;
  }

  s_last_load_rc = cnn_load_mem(cnn_model_tflite, cnn_model_tflite_len, CNN_MODEL_LABELS, CNN_MODEL_N_OUTPUT,
                                "embedded", CNN_MODEL_PREPROC_HASH);
  if (s_last_load_rc != CNN_OK) {
    // -4 CNN_ERR_ALLOC: thiếu op trong resolver hoặc CNN_ARENA_BYTES quá nhỏ; -2: thiếu PSRAM
    Serial.printf("[ML] Nạp model lỗi %d\n", s_last_load_rc);
    return false;
  }
  const cnn_info_t *in = cnn_info();
  if (in->input_size != CNN_MODEL_INPUT_SIZE) {
    Serial.println("[ML] Kích thước đầu vào model khác CNN_MODEL_INPUT_SIZE");
    cnn_unload();
    return false;
  }
  s_model_ok = true;
  Serial.printf("[ML] Model %u KB, vào %dx%d %s, arena dùng %u KB, nạp %lu ms\n",
                (unsigned)(in->model_bytes / 1024), (int)in->input_size, (int)in->input_size,
                in->input_is_int8 ? "int8" : "float32", (unsigned)(in->arena_used / 1024),
                (unsigned long)in->load_ms);
  return true;
}

bool tinyml_ready() { return s_model_ok; }

const char *tinyml_label(int cls) {
  return (cls >= 0 && cls < TINYML_N_CLASSES) ? CNN_MODEL_LABELS[cls] : "UNKNOWN";
}

bool tinyml_classify(TinymlResult *r) {
  if (!s_model_ok || !r) return false;
  Guard g;
  memset(r, 0, sizeof(*r));
  uint32_t t0 = millis();
  uint8_t *px = nullptr;
  int w, h;
  if (!camera_capture_bgr888(&px, &w, &h)) return false;
  uint32_t t1 = millis();

  i2f_frame_t fr = {px, w, h, 0, I2F_PIX_BGR888};
  int rc = i2f_crop(s_ctx, &fr, s_crop, nullptr);   // ROI -> 96x96 xám
  free(px);
  if (rc != I2F_OK) return false;
  uint32_t t2 = millis();

  r->cls = cnn_predict(s_crop, r->probs);
  if (r->cls < 0) return false;
  r->conf = r->probs[r->cls];
  r->ms_capture = t1 - t0;
  r->ms_crop = t2 - t1;
  r->ms_cnn = millis() - t2;
  return true;
}

void tinyml_service_web_request() {
  if (!s_web_req_pending) return;
  s_web_req_pending = false;
  s_web_req_busy = true;
  s_web_req_ok = tinyml_classify(&s_web_req_res);
  s_web_req_busy = false;
  if (s_web_done_sem) {
    xSemaphoreGive(s_web_done_sem);
  }
}

bool tinyml_classify_on_ai_core(TinymlResult *r, uint32_t timeout_ms) {
  if (!s_model_ok || !r || !s_web_done_sem) return false;
  if (s_web_req_pending || s_web_req_busy) return false;
  xSemaphoreTake(s_web_done_sem, 0);
  s_web_req_ok = false;
  s_web_req_pending = true;
  if (xSemaphoreTake(s_web_done_sem, pdMS_TO_TICKS(timeout_ms)) != pdTRUE) {
    return false;
  }
  if (!s_web_req_ok) return false;
  *r = s_web_req_res;
  return true;
}

const uint8_t *tinyml_last_crop(int *size) {
  if (size) *size = CNN_MODEL_INPUT_SIZE;
  return s_crop;
}

String tinyml_info_json() {
  const cnn_info_t *in = cnn_info();
  char buf[320];
  snprintf(buf, sizeof buf,
           "{\"ready\":%s,\"load_rc\":%d,\"source\":\"cnn_model_data.h\",\"bytes\":%u,\"input\":%d,"
           "\"input_type\":\"%s\",\"arena_kb\":%u,\"labels\":[\"%s\",\"%s\",\"%s\"],\"locate\":\"none\","
           "\"preproc_hash\":\"0x%08lX\"}",
           s_model_ok ? "true" : "false", s_last_load_rc, in ? (unsigned)in->model_bytes : 0u,
           in ? (int)in->input_size : 0, in && in->input_is_int8 ? "int8" : "float32",
           in ? (unsigned)(in->arena_used / 1024) : 0u, CNN_MODEL_LABELS[0], CNN_MODEL_LABELS[1],
           CNN_MODEL_LABELS[2], (unsigned long)CNN_MODEL_PREPROC_HASH);
  return String(buf);
}
