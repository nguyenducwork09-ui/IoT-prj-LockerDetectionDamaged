// Suy luận TinyML EMPTY/BOX_OK/BOX_DAMAGED (TV1) – xem include/tinyml.h
//
// Model nhúng trong firmware từ ML/model_cnn/cnn_model_data.h (platformio.ini: -I../../ML/model_cnn).
// Train lại model -> chạy lại ML/cnnModel.py export -> build + nạp lại firmware.
//
// Lưu ý về dữ liệu train hiện tại (ML/model_cnn/metrics.json):
//   - Lớp EMPTY có 0 mẫu -> CNN không biết "ngăn trống". Ngăn trống được nhận ra bằng trừ ảnh nền
//     (img2feat, sau POST /calib) hoặc cảm biến IR + siêu âm của YoloUNO; đầu ra EMPTY của CNN bị bỏ qua.
//     Khi train lại có đủ ảnh ngăn trống thì bỏ đoạn chuẩn hóa 2 lớp trong tinyml_classify().
//   - Dataset cắt hộp bằng grabcut (OpenCV) – ESP32 cắt bằng trừ nền / cả ROI, ảnh vào CNN sẽ hơi khác lúc train.
#include "tinyml.h"

#include <Preferences.h>
#include <esp_heap_caps.h>
#include <freertos/FreeRTOS.h>
#include <freertos/semphr.h>

#include "camera.h"
#include "cnn_infer.h"
#include "img2feat.h"
#include "cnn_model_data.h"   // mảng model ~640 KB – CHỈ include ở file này

static_assert(CNN_MODEL_N_OUTPUT == TINYML_N_CLASSES, "model phải có 3 lớp EMPTY/BOX_OK/BOX_DAMAGED");
static_assert(CNN_MODEL_INPUT_CHANNELS == 1, "model phải nhận ảnh xám");

static const char *NVS_NS = "tinyml";

static i2f_ctx_t *s_ctx = nullptr;             // ~77 KB, cấp trong PSRAM
static uint8_t s_crop[CNN_MODEL_INPUT_SIZE * CNN_MODEL_INPUT_SIZE];
static bool s_model_ok = false;
static int s_last_load_rc = 0;
static SemaphoreHandle_t s_lock = nullptr;     // task_fsm_ai (core 1) và task_web (core 0) cùng gọi

struct Guard {
  Guard() { xSemaphoreTake(s_lock, portMAX_DELAY); }
  ~Guard() { xSemaphoreGive(s_lock); }
};

// ───────────────────────────────────────────────────────────────── cấu hình img2feat
// Không dùng img2feat_params.h: preprocessor hiện tại (ML/data/preprocessor) là grabcut/opencv nên
// imgToDF.py export-c từ chối xuất. CNN chỉ cần ảnh cắt uint8 (không cần mean/std) nên tự cấu hình ở đây,
// tham số giống ML/data/preprocessor/config.json.
static void make_config(i2f_config_t *c, bool with_background) {
  memset(c, 0, sizeof(*c));
  RoiRect r;
  camera_get_roi(&r);
  const float W = camera_frame_width(), H = camera_frame_height();
  c->out_size = CNN_MODEL_INPUT_SIZE;
  c->vflip = 0;                       // camera.cpp đã lật bằng sensor
  c->hmirror = 0;
  c->roi_x = r.x / W;
  c->roi_y = r.y / H;
  c->roi_w = r.w / W;
  c->roi_h = r.h / H;
  c->locate = with_background ? I2F_LOCATE_BACKGROUND : I2F_LOCATE_NONE;
  c->box_margin = 0.05f;
  c->min_box_area = 0.02f;
  c->bg_threshold = 40.0f;
  c->resize_mode = I2F_RESIZE_STRETCH;
  c->standardize = I2F_STD_NONE;      // CNN tự chuẩn hóa 0..255 bên trong model
}

static bool reinit_ctx(bool with_background) {
  i2f_config_t cfg;
  make_config(&cfg, with_background);
  return i2f_init(s_ctx, &cfg) == I2F_OK;
}

// ───────────────────────────────────────────────────────────────── ảnh nền (NVS, ≤ 19 KB)
static bool load_background() {
  Preferences p;
  if (!p.begin(NVS_NS, true)) return false;
  RoiRect cur;
  camera_get_roi(&cur);
  const int32_t w = p.getInt("bg_w", 0), h = p.getInt("bg_h", 0);
  const bool same_roi = p.getInt("roi_x", -1) == cur.x && p.getInt("roi_y", -1) == cur.y &&
                        p.getInt("roi_w", -1) == cur.w && p.getInt("roi_h", -1) == cur.h;
  bool ok = false;
  const size_t n = (size_t)w * h * 3;
  if (w > 0 && h > 0 && w * h <= I2F_WORK_N && same_roi && p.getBytesLength("bg") == n) {
    uint8_t *buf = (uint8_t *)malloc(n);
    ok = buf && p.getBytes("bg", buf, n) == n && reinit_ctx(true) &&
         i2f_load_background(s_ctx, buf, w, h) == I2F_OK;
    free(buf);
  } else if (w > 0) {
    Serial.println("[ML] Ảnh nền đã lưu không khớp ROI hiện tại -> cần /calib lại");
  }
  p.end();
  return ok;
}

static void save_background() {
  const uint8_t *bg;
  int32_t w, h;
  if (i2f_get_background(s_ctx, &bg, &w, &h) != I2F_OK) return;
  RoiRect r;
  camera_get_roi(&r);
  Preferences p;
  if (!p.begin(NVS_NS, false)) return;
  p.putBytes("bg", bg, (size_t)w * h * 3);
  p.putInt("bg_w", w);
  p.putInt("bg_h", h);
  p.putInt("roi_x", r.x); p.putInt("roi_y", r.y); p.putInt("roi_w", r.w); p.putInt("roi_h", r.h);
  p.end();
}

bool tinyml_calibrate_background() {
  if (!s_ctx) return false;
  Guard g;
  uint8_t *px = nullptr;
  int w, h;
  if (!camera_capture_bgr888(&px, &w, &h)) return false;
  i2f_frame_t fr = {px, w, h, 0, I2F_PIX_BGR888};
  bool ok = reinit_ctx(true) && i2f_set_background(s_ctx, &fr) == I2F_OK;
  free(px);
  if (!ok) {
    reinit_ctx(false);
    return false;
  }
  save_background();
  Serial.println("[ML] Đã hiệu chuẩn ảnh nền ngăn trống");
  return true;
}

void tinyml_clear_background() {
  if (!s_ctx) return;
  Guard g;
  Preferences p;
  if (p.begin(NVS_NS, false)) {
    p.clear();
    p.end();
  }
  reinit_ctx(false);
}

bool tinyml_has_background() { return s_ctx && s_ctx->has_bg; }

void tinyml_on_roi_changed() {
  tinyml_clear_background();          // ảnh nền chụp theo ROI cũ không còn đúng
}

// ───────────────────────────────────────────────────────────────── khởi tạo
bool tinyml_init() {
  if (!s_lock) s_lock = xSemaphoreCreateMutex();
  if (!s_ctx) s_ctx = (i2f_ctx_t *)heap_caps_malloc(sizeof(i2f_ctx_t), MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
  if (!s_ctx) s_ctx = (i2f_ctx_t *)malloc(sizeof(i2f_ctx_t));
  if (!s_ctx || !reinit_ctx(false)) {
    Serial.println("[ML] Không cấp phát/khởi tạo được img2feat");
    return false;
  }
  if (load_background()) Serial.println("[ML] Đã nạp ảnh nền từ NVS");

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

// ───────────────────────────────────────────────────────────────── phân loại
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
  i2f_box_t box;
  int rc = i2f_crop(s_ctx, &fr, s_crop, &box);
  free(px);
  if (rc != I2F_OK) return false;
  uint32_t t2 = millis();

  r->box_found = box.found;
  r->box[0] = box.x0; r->box[1] = box.y0; r->box[2] = box.x1; r->box[3] = box.y1;
  if (s_ctx->cfg.locate == I2F_LOCATE_BACKGROUND && !box.found) {
    r->cls = TINYML_EMPTY;            // trừ nền không thấy vật gì -> ngăn trống
    r->probs[TINYML_EMPTY] = 1.f;
  } else {
    if (cnn_predict(s_crop, r->probs) < 0) return false;
    // Lớp EMPTY của model chưa từng có mẫu train (metrics.json) -> đầu ra EMPTY vô nghĩa.
    // Có vật trong ngăn (cảm biến/trừ nền đã xác nhận) -> chỉ so BOX_OK vs BOX_DAMAGED, chuẩn hóa lại tổng = 1.
    const float ok = r->probs[TINYML_BOX_OK], dmg = r->probs[TINYML_BOX_DAMAGED], s = ok + dmg;
    r->probs[TINYML_EMPTY] = 0.f;
    r->probs[TINYML_BOX_OK] = s > 0.f ? ok / s : 0.5f;
    r->probs[TINYML_BOX_DAMAGED] = s > 0.f ? dmg / s : 0.5f;
    r->cls = r->probs[TINYML_BOX_DAMAGED] > r->probs[TINYML_BOX_OK] ? TINYML_BOX_DAMAGED : TINYML_BOX_OK;
  }
  r->conf = r->probs[r->cls];
  r->ms_capture = t1 - t0;
  r->ms_crop = t2 - t1;
  r->ms_cnn = millis() - t2;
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
           "\"input_type\":\"%s\",\"arena_kb\":%u,\"labels\":[\"%s\",\"%s\",\"%s\"],\"background\":%s,"
           "\"preproc_hash\":\"0x%08lX\"}",
           s_model_ok ? "true" : "false", s_last_load_rc, in ? (unsigned)in->model_bytes : 0u,
           in ? (int)in->input_size : 0, in && in->input_is_int8 ? "int8" : "float32",
           in ? (unsigned)(in->arena_used / 1024) : 0u, CNN_MODEL_LABELS[0], CNN_MODEL_LABELS[1],
           CNN_MODEL_LABELS[2], tinyml_has_background() ? "true" : "false",
           (unsigned long)CNN_MODEL_PREPROC_HASH);
  return String(buf);
}
