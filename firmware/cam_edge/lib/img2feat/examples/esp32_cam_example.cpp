// Ví dụ dùng img2feat trên LOCKER_CAM (tham khảo cho camera.cpp / tinyml.cpp – không được build tự động).
//
// Chuẩn bị:
//   1. Thu dataset trong tủ thật (ảnh đủ frame, cùng độ phân giải, cùng hướng camera) + 1 ảnh ngăn trống.
//   2. Trên PC:
//        python MLP/imgToDF.py build <dataset> -o MLP/data_esp --locate background \
//               --background empty_bay1.jpg --roi 0,0,0.5,1
//        python MLP/imgToDF.py export-c -p MLP/data_esp/preprocessor -o firmware/cam_edge/include/img2feat_params.h
//   3. Huấn luyện mô hình trên MLP/data_esp/*.parquet (cột g_* + p_*), nhúng vào tinyml.cpp.
//
// Ảnh nền mỗi ngăn ~19 KB -> lưu bằng LittleFS (phân vùng NVS của default_16MB.csv chỉ 20 KB).

#include <Arduino.h>
#include <LittleFS.h>
#include "esp_camera.h"
#include "img2feat.h"
#include "img2feat_params.h"

static i2f_ctx_t *g_ctx[2];                           // mỗi ngăn 1 ctx (ROI + ảnh nền riêng)
static float g_feat[I2F_PARAM_N_FEATURES];

// ROI ngăn (chuẩn hóa 0..1) – lấy từ trang /roi (NVS); ở đây hard-code ví dụ
static const float ROI[2][4] = {{0.0f, 0.0f, 0.5f, 1.0f}, {0.5f, 0.0f, 0.5f, 1.0f}};

static i2f_frame_t to_frame(const camera_fb_t *fb)
{
    // camera cấu hình PIXFORMAT_RGB565 (hoặc GRAYSCALE -> I2F_PIX_GRAY8)
    i2f_frame_t f = {fb->buf, (int32_t)fb->width, (int32_t)fb->height, 0,
                     fb->format == PIXFORMAT_GRAYSCALE ? I2F_PIX_GRAY8 : I2F_PIX_RGB565};
    return f;
}

bool img2feat_setup()
{
    for (int bay = 0; bay < 2; bay++) {
        i2f_config_t cfg;
        i2f_param_config(&cfg);                        // y hệt lúc huấn luyện
        cfg.roi_x = ROI[bay][0]; cfg.roi_y = ROI[bay][1];
        cfg.roi_w = ROI[bay][2]; cfg.roi_h = ROI[bay][3];
        g_ctx[bay] = (i2f_ctx_t *)ps_malloc(sizeof(i2f_ctx_t));   // ~77 KB trong PSRAM
        if (!g_ctx[bay] || i2f_init(g_ctx[bay], &cfg) != I2F_OK) return false;

        // nạp ảnh nền đã lưu (nếu có)
        char path[24];
        snprintf(path, sizeof path, "/bg%d.bin", bay + 1);
        File f = LittleFS.open(path, "r");
        if (f && f.size() > 2) {
            uint8_t wh[2];
            f.read(wh, 2);
            static uint8_t buf[I2F_WORK_N * 3];
            size_t n = (size_t)wh[0] * wh[1] * 3;
            if (f.read(buf, n) == n) i2f_load_background(g_ctx[bay], buf, wh[0], wh[1]);
        }
    }
    return true;
}

// Gọi khi ngăn chắc chắn TRỐNG (lệnh CMD_CALIB, hoặc cảm biến siêu âm/IR báo trống ổn định)
bool img2feat_calibrate(int bay /*0/1*/)
{
    camera_fb_t *fb = esp_camera_fb_get();
    if (!fb) return false;
    i2f_frame_t fr = to_frame(fb);
    int rc = i2f_set_background(g_ctx[bay], &fr);
    esp_camera_fb_return(fb);
    if (rc != I2F_OK) return false;

    const uint8_t *data; int32_t w, h;
    i2f_get_background(g_ctx[bay], &data, &w, &h);
    char path[24];
    snprintf(path, sizeof path, "/bg%d.bin", bay + 1);
    File f = LittleFS.open(path, "w");
    uint8_t wh[2] = {(uint8_t)w, (uint8_t)h};
    f.write(wh, 2);
    f.write(data, (size_t)w * h * 3);
    f.close();
    return true;
}

// Chụp + trích đặc trưng; trả về false nếu lỗi. g_feat[0] (g_found) == 0 => không thấy hộp (EMPTY)
bool img2feat_capture(int bay, i2f_box_t *box)
{
    camera_fb_t *fb = esp_camera_fb_get();
    if (!fb) return false;
    i2f_frame_t fr = to_frame(fb);
    uint32_t t0 = millis();
    int rc = i2f_extract(g_ctx[bay], &fr, g_feat, NULL, box);
    esp_camera_fb_return(fb);
    Serial.printf("img2feat bay%d rc=%d found=%d box=(%ld,%ld)-(%ld,%ld) %lu ms\n", bay + 1, rc, (int)box->found,
                  (long)box->x0, (long)box->y0, (long)box->x1, (long)box->y1, (unsigned long)(millis() - t0));
    // -> đưa g_feat (I2F_PARAM_N_FEATURES float) vào mô hình trong tinyml.cpp
    return rc == I2F_OK;
}
