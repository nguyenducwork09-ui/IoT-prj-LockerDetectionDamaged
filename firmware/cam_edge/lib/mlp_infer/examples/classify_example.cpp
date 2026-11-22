// Ví dụ gọi model MLP trên LOCKER_CAM: ảnh camera -> img2feat -> mlp_infer -> EMPTY/BOX_OK/BOX_DAMAGED
// (dán vào tinyml.cpp hoặc dùng làm tham khảo – thư mục examples/ không được PlatformIO build tự động)
//
// Cần 2 header TỰ SINH đặt trong firmware/cam_edge/include/ (cùng 1 dataset):
//   img2feat_params.h  <- python MLP/imgToDF.py export-c   -p MLP/data_esp/preprocessor -o firmware/cam_edge/include/img2feat_params.h
//   mlp_model_data.h   <- python MLP/mainModel.py train --data MLP/data_esp --out MLP/model_esp
//                                --export-c firmware/cam_edge/include/mlp_model_data.h
// Hai header chứa mảng static lớn -> chỉ #include trong ĐÚNG 1 file .cpp (file này / tinyml.cpp).

#include <Arduino.h>
#include "esp_camera.h"

#include "img2feat.h"          // lib/img2feat   : tiền xử lý (giống imgToDF.py --engine c)
#include "img2feat_params.h"   // include/       : cấu hình + mean/std lúc train
#include "mlp_infer.h"         // lib/mlp_infer  : bộ suy luận MLP
#include "mlp_model_data.h"    // include/       : trọng số model (MLP_MODEL)

// ---- Kiểm tra lúc BIÊN DỊCH: model và tiền xử lý phải sinh từ cùng một dataset
#if !defined(I2F_PARAM_HASH) || !defined(MLP_MODEL_PREPROC_HASH)
#error "header tự sinh quá cũ (thiếu *_HASH) -> chạy lại export-c / mainModel.py train"
#elif MLP_MODEL_PREPROC_HASH != I2F_PARAM_HASH
#error "mlp_model_data.h và img2feat_params.h không cùng preprocessor -> export lại cả hai"
#endif
static_assert(MLP_MODEL_N_INPUT == I2F_PARAM_N_FEATURES, "số đặc trưng không khớp");

// ---- Bộ nhớ: cấp phát 1 lần, dùng lại cho mọi lần suy luận
static i2f_ctx_t *s_ctx[2];                                  // mỗi ngăn 1 ctx (~77 KB, để trong PSRAM)
static float s_feat[I2F_PARAM_N_FEATURES];                    // vector đặc trưng ~36 KB
static float s_scratch[MLP_SCRATCH_SIZE(MLP_MODEL_MAX_WIDTH)];  // bộ nhớ tạm của MLP (2*64 float)

typedef enum { CLS_EMPTY = 0, CLS_BOX_OK = 1, CLS_BOX_DAMAGED = 2 } box_class_t;

typedef struct {
    box_class_t cls;
    float conf;           // xác suất của lớp được chọn
    float probs[MLP_MODEL_N_OUTPUT];
    i2f_box_t box;        // khung hộp trong ROI (để vẽ / gửi Gateway)
    uint32_t ms;          // thời gian xử lý
} classify_result_t;

// Gọi 1 lần trong setup(), sau khi camera đã khởi tạo
bool classifier_init(const float roi[2][4])
{
    for (int bay = 0; bay < 2; bay++) {
        i2f_config_t cfg;
        i2f_param_config(&cfg);                       // y hệt cấu hình lúc train
        cfg.roi_x = roi[bay][0]; cfg.roi_y = roi[bay][1];
        cfg.roi_w = roi[bay][2]; cfg.roi_h = roi[bay][3];
        s_ctx[bay] = (i2f_ctx_t *)ps_malloc(sizeof(i2f_ctx_t));
        if (!s_ctx[bay] || i2f_init(s_ctx[bay], &cfg) != I2F_OK) return false;
    }
    return true;
}

// Gọi khi ngăn TRỐNG (lệnh CMD_CALIB) – xem lib/img2feat/examples để lưu/nạp nền từ LittleFS
bool classifier_calibrate(int bay)
{
    camera_fb_t *fb = esp_camera_fb_get();
    if (!fb) return false;
    i2f_frame_t fr = {fb->buf, (int32_t)fb->width, (int32_t)fb->height, 0,
                      fb->format == PIXFORMAT_GRAYSCALE ? I2F_PIX_GRAY8 : I2F_PIX_RGB565};
    int rc = i2f_set_background(s_ctx[bay], &fr);
    esp_camera_fb_return(fb);
    return rc == I2F_OK;
}

// Chụp 1 frame và phân loại hàng trong ngăn `bay` (0/1)
bool classifier_run(int bay, classify_result_t *out)
{
    uint32_t t0 = millis();

    // 1) Chụp ảnh (camera để PIXFORMAT_RGB565 hoặc GRAYSCALE, KHÔNG dùng JPEG)
    camera_fb_t *fb = esp_camera_fb_get();
    if (!fb) return false;
    i2f_frame_t fr = {fb->buf, (int32_t)fb->width, (int32_t)fb->height, 0,
                      fb->format == PIXFORMAT_GRAYSCALE ? I2F_PIX_GRAY8 : I2F_PIX_RGB565};

    // 2) Ảnh -> vector đặc trưng (tìm hộp, cắt, 96x96, chuẩn hóa) – giống hệt hàng DataFrame lúc train
    int rc = i2f_extract(s_ctx[bay], &fr, s_feat, NULL, &out->box);
    esp_camera_fb_return(fb);                         // trả frame càng sớm càng tốt
    if (rc != I2F_OK) return false;                   // I2F_ERR_NO_BG: chưa hiệu chuẩn ngăn trống

    // 3) Đặc trưng -> xác suất 3 lớp
    int k = mlp_predict(&MLP_MODEL, s_feat, s_scratch, out->probs);
    if (k < 0) return false;

    // 4) Luật bổ sung: chế độ trừ nền mà không thấy hộp => EMPTY chắc chắn
    //    (s_feat[0] = g_found; với locate NONE nó luôn = 0 nên không áp dụng)
    if (s_ctx[bay]->cfg.locate == I2F_LOCATE_BACKGROUND && s_feat[0] == 0.0f) {
        k = CLS_EMPTY;
        out->probs[0] = 1.f; out->probs[1] = out->probs[2] = 0.f;
    }
    out->cls = (box_class_t)k;
    out->conf = out->probs[k];
    out->ms = millis() - t0;
    return true;
}

// ---- Cách dùng (vd trong FSM khi ngăn vào VERIFYING) – req Mục 4.3:
//   BOX_OK (conf >= 0.7) + QR hợp lệ -> khóa; BOX_DAMAGED -> REJECTED; conf thấp -> chụp lại tối đa 2 lần
void verify_bay_example(int bay)
{
    classify_result_t r;
    for (int attempt = 0; attempt < 3; attempt++) {
        if (!classifier_run(bay, &r)) { Serial.println("classifier lỗi"); return; }
        Serial.printf("bay%d: %s conf=%.2f [E=%.2f OK=%.2f DMG=%.2f] box=(%ld,%ld)-(%ld,%ld) %lu ms\n",
                      bay + 1, MLP_MODEL_LABELS[r.cls], r.conf, r.probs[0], r.probs[1], r.probs[2],
                      (long)r.box.x0, (long)r.box.y0, (long)r.box.x1, (long)r.box.y1, (unsigned long)r.ms);
        if (r.conf >= 0.7f) break;                     // đủ tự tin
    }
    // switch (r.cls) { case CLS_BOX_OK: ...; case CLS_BOX_DAMAGED: ...; case CLS_EMPTY: ...; }
}
