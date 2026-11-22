// Ví dụ dùng CNN (model trên LittleFS) trên LOCKER_CAM – tham khảo cho tinyml.cpp / web_server.cpp.
// Thư mục examples/ không được PlatformIO build tự động.
//
// ─── Model KHÔNG nằm trong firmware ───────────────────────────────────────────────────────────────
//   /model.tflite + /model.meta nằm trên phân vùng LittleFS (3.4 MB). Đổi model không cần nạp lại firmware:
//   (1) Lúc phát triển (qua USB):
//         python MLP/cnnModel.py export --deploy firmware/cam_edge/data
//         cd firmware/cam_edge && pio run -t uploadfs
//   (2) Khi tủ đã lắp đặt (qua Wi-Fi), dùng endpoint /model trong file này:
//         curl -F "file=@MLP/model_cnn/model.meta"          "http://<ip-cam>/model?f=meta"
//         curl -F "file=@MLP/model_cnn/box_cnn_int8.tflite" "http://<ip-cam>/model?f=tflite"
//       -> CAM ghi file tạm, nạp thử; lỗi thì tự khôi phục model cũ.
//
// ─── Luồng xử lý 1 lần kiểm hàng ──────────────────────────────────────────────────────────────────
//   camera (RGB565) -> i2f_crop (tìm hộp + cắt 96x96 xám, giống lúc train) -> cnn_predict -> nhãn + xác suất

#include <Arduino.h>
#include <LittleFS.h>
#include <WebServer.h>
#include "esp_camera.h"

#include "cnn_infer.h"
#include "img2feat.h"
#include "img2feat_params.h"   // cấu hình tiền xử lý (imgToDF.py export-c); include ở ĐÚNG 1 file .cpp

static const char *MODEL_PATH = "/model.tflite";
static const char *META_PATH = "/model.meta";

static i2f_ctx_t *s_ctx[2];                       // mỗi ngăn 1 ctx (ROI + ảnh nền riêng), ~77 KB PSRAM mỗi cái
static uint8_t s_crop[I2F_PARAM_OUT_SIZE * I2F_PARAM_OUT_SIZE];
static bool s_model_ok = false;

// ──────────────────────────────────────────────────────────────────────────── nạp model
static bool load_model()
{
    int rc = cnn_load(MODEL_PATH, META_PATH);
    if (rc != CNN_OK) {
        Serial.printf("[cnn] nạp %s lỗi %d\n", MODEL_PATH, rc);
        return false;
    }
    const cnn_info_t *in = cnn_info();
    Serial.printf("[cnn] model %s: %u KB, vào %dx%d %s, %d lớp (%s/%s/%s), arena dùng %u KB, nạp %lu ms\n",
                  in->version, (unsigned)(in->model_bytes / 1024), (int)in->input_size, (int)in->input_size,
                  in->input_is_int8 ? "int8" : "float", (int)in->n_classes, in->labels[0], in->labels[1],
                  in->labels[2], (unsigned)(in->arena_used / 1024), (unsigned long)in->load_ms);
    // Model phải train trên ảnh cắt bởi ĐÚNG cấu hình tiền xử lý đang chạy
    if (in->input_size != I2F_PARAM_OUT_SIZE) {
        Serial.println("[cnn] kích thước đầu vào model khác I2F_PARAM_OUT_SIZE -> từ chối");
        cnn_unload();
        return false;
    }
    if (in->preproc_hash != I2F_PARAM_HASH)
        Serial.printf("[cnn] CẢNH BÁO: preproc_hash model 0x%08lX != firmware 0x%08lX "
                      "(model train với tiền xử lý khác)\n",
                      (unsigned long)in->preproc_hash, (unsigned long)I2F_PARAM_HASH);
    return true;
}

// Gọi trong setup() sau khi camera đã khởi tạo
bool classifier_setup(const float roi[2][4])
{
    if (!LittleFS.begin(true)) {                  // true: format nếu phân vùng chưa có LittleFS
        Serial.println("[cnn] mount LittleFS lỗi");
        return false;
    }
    for (int bay = 0; bay < 2; bay++) {
        i2f_config_t cfg;
        i2f_param_config(&cfg);
        cfg.roi_x = roi[bay][0]; cfg.roi_y = roi[bay][1]; cfg.roi_w = roi[bay][2]; cfg.roi_h = roi[bay][3];
        s_ctx[bay] = (i2f_ctx_t *)ps_malloc(sizeof(i2f_ctx_t));
        if (!s_ctx[bay] || i2f_init(s_ctx[bay], &cfg) != I2F_OK) return false;
        // (nạp ảnh nền đã lưu – xem lib/img2feat/examples/esp32_cam_example.cpp)
    }
    s_model_ok = load_model();
    return s_model_ok;
}

// ──────────────────────────────────────────────────────────────────────────── phân loại
typedef struct {
    int cls;                          // 0 EMPTY, 1 BOX_OK, 2 BOX_DAMAGED
    float conf;
    float probs[CNN_MAX_CLASSES];
    i2f_box_t box;
    uint32_t ms_crop, ms_cnn;
} classify_result_t;

bool classify_bay(int bay, classify_result_t *r)
{
    if (!s_model_ok) return false;
    camera_fb_t *fb = esp_camera_fb_get();        // camera để PIXFORMAT_RGB565 hoặc GRAYSCALE
    if (!fb) return false;
    i2f_frame_t fr = {fb->buf, (int32_t)fb->width, (int32_t)fb->height, 0,
                      fb->format == PIXFORMAT_GRAYSCALE ? I2F_PIX_GRAY8 : I2F_PIX_RGB565};
    uint32_t t0 = millis();
    int rc = i2f_crop(s_ctx[bay], &fr, s_crop, &r->box);  // tìm hộp + cắt 96x96 xám
    esp_camera_fb_return(fb);
    if (rc != I2F_OK) return false;
    uint32_t t1 = millis();

    if (s_ctx[bay]->cfg.locate == I2F_LOCATE_BACKGROUND && !r->box.found) {
        r->cls = 0;                               // trừ nền không thấy gì -> ngăn trống
        r->conf = 1.f;
        r->probs[0] = 1.f; r->probs[1] = r->probs[2] = 0.f;
    } else {
        r->cls = cnn_predict(s_crop, r->probs);   // <-- gọi model
        if (r->cls < 0) return false;
        r->conf = r->probs[r->cls];
    }
    r->ms_crop = t1 - t0;
    r->ms_cnn = millis() - t1;
    Serial.printf("[cnn] ngăn %d: %s conf %.2f | crop %lu ms, cnn %lu ms\n", bay + 1,
                  cnn_info()->labels[r->cls], r->conf, (unsigned long)r->ms_crop, (unsigned long)r->ms_cnn);
    return true;
}

// ──────────────────────────────────────────────────────────────────────────── cập nhật model qua HTTP
// Gắn vào WebServer của web_server.cpp:   register_model_endpoint(server);
static File s_upload;
static String s_upload_kind;          // "tflite" | "meta"
static bool s_upload_ok;

static void on_model_upload(WebServer &srv)
{
    HTTPUpload &up = srv.upload();
    if (up.status == UPLOAD_FILE_START) {
        s_upload_kind = srv.arg("f");
        s_upload_ok = (s_upload_kind == "tflite" || s_upload_kind == "meta");
        if (s_upload_ok) s_upload = LittleFS.open(s_upload_kind == "tflite" ? "/model.tflite.new" : "/model.meta.new", "w");
        s_upload_ok = s_upload_ok && s_upload;
    } else if (up.status == UPLOAD_FILE_WRITE && s_upload_ok) {
        s_upload_ok = s_upload.write(up.buf, up.currentSize) == up.currentSize;
    } else if (up.status == UPLOAD_FILE_END || up.status == UPLOAD_FILE_ABORTED) {
        if (s_upload) s_upload.close();
        s_upload_ok = s_upload_ok && up.status == UPLOAD_FILE_END;
    }
}

static void on_model_done(WebServer &srv)
{
    if (!s_upload_ok) {
        srv.send(400, "text/plain", "upload lỗi (dùng ?f=tflite hoặc ?f=meta, field 'file')\n");
        return;
    }
    if (s_upload_kind == "meta") {
        LittleFS.remove(META_PATH);
        LittleFS.rename("/model.meta.new", META_PATH);
        srv.send(200, "text/plain", "đã lưu model.meta – tải tiếp model.tflite để áp dụng\n");
        return;
    }
    // tflite: giữ bản cũ làm backup, thử nạp bản mới, lỗi thì khôi phục
    LittleFS.remove("/model.tflite.bak");
    LittleFS.rename(MODEL_PATH, "/model.tflite.bak");
    LittleFS.rename("/model.tflite.new", MODEL_PATH);
    if (load_model()) {
        s_model_ok = true;
        const cnn_info_t *in = cnn_info();
        srv.send(200, "text/plain", String("OK – đang dùng model ") + in->version + "\n");
    } else {
        LittleFS.remove(MODEL_PATH);
        LittleFS.rename("/model.tflite.bak", MODEL_PATH);
        s_model_ok = load_model();
        srv.send(422, "text/plain", "model mới lỗi – đã khôi phục model cũ\n");
    }
}

void register_model_endpoint(WebServer &srv)
{
    srv.on("/model", HTTP_POST, [&srv]() { on_model_done(srv); }, [&srv]() { on_model_upload(srv); });
    srv.on("/model", HTTP_GET, [&srv]() {
        const cnn_info_t *in = cnn_info();
        if (!in) { srv.send(503, "text/plain", "chưa có model\n"); return; }
        char buf[256];
        snprintf(buf, sizeof buf, "{\"version\":\"%s\",\"bytes\":%u,\"input\":%d,\"arena_kb\":%u,\"labels\":[\"%s\",\"%s\",\"%s\"]}",
                 in->version, (unsigned)in->model_bytes, (int)in->input_size, (unsigned)(in->arena_used / 1024),
                 in->labels[0], in->labels[1], in->labels[2]);
        srv.send(200, "application/json", buf);
    });
}
