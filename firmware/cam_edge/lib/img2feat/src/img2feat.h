/*
 * img2feat – ảnh camera -> vector đặc trưng đã chuẩn hóa (bản C của MLP/imgToDF.py, engine "c").
 *
 * Cùng một file img2feat.c được:
 *   - biên dịch vào firmware ESP32-S3 (PlatformIO lib), và
 *   - biên dịch thành thư viện động để MLP/imgToDF.py gọi qua ctypes khi tạo dataset (--engine c)
 * => đặc trưng lúc huấn luyện và lúc chạy trên ESP32 giống hệt nhau.
 *
 * Pipeline: frame -> lật (vflip/hmirror) -> ROI ngăn tủ -> định vị hộp (so với ảnh ngăn trống)
 *           -> cắt theo hộp + lề (gốc tọa độ = tâm hộp) -> out_size x out_size xám -> [0,1] -> z-score
 *
 * Vector đầu ra (cùng thứ tự cột DataFrame, bỏ các cột meta):
 *   [0..8]   g_found, g_cx, g_cy, g_w, g_h, g_area, g_fill, g_aspect, g_angle
 *   [9..]    p_<hàng>_<cột>, row-major, out_size*out_size giá trị
 *
 * Không dùng malloc: mọi bộ nhớ nằm trong i2f_ctx_t (~80 KB với I2F_WORK_MAX = 80).
 * Trên ESP32 nên cấp phát ctx trong PSRAM:  ctx = (i2f_ctx_t*)ps_malloc(sizeof(i2f_ctx_t));
 * Mỗi ngăn tủ dùng 1 ctx riêng (ROI và ảnh nền riêng).
 */
#ifndef IMG2FEAT_H
#define IMG2FEAT_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* Cạnh lớn nhất của ảnh thu nhỏ dùng để định vị hộp (đổi được bằng -DI2F_WORK_MAX=...). */
#ifndef I2F_WORK_MAX
#define I2F_WORK_MAX 80
#endif
#if I2F_WORK_MAX < 8 || I2F_WORK_MAX > 255
#error "I2F_WORK_MAX phai trong [8, 255]"
#endif

#define I2F_N_GEOM  9     /* số đặc trưng hình học g_* đứng đầu vector */
#define I2F_MAX_OUT 256   /* out_size tối đa */

/* Định dạng pixel của frame đầu vào */
enum {
    I2F_PIX_GRAY8  = 0,   /* esp32-camera PIXFORMAT_GRAYSCALE */
    I2F_PIX_RGB565 = 1,   /* esp32-camera PIXFORMAT_RGB565 (byte cao trước) */
    I2F_PIX_RGB888 = 2,   /* R,G,B */
    I2F_PIX_BGR888 = 3    /* B,G,R (OpenCV, fmt2rgb888 của esp32-camera) */
};
enum { I2F_LOCATE_NONE = 0, I2F_LOCATE_BACKGROUND = 1 };
enum { I2F_RESIZE_STRETCH = 0, I2F_RESIZE_CENTER_CROP = 1, I2F_RESIZE_LETTERBOX = 2 };
enum { I2F_STD_NONE = 0, I2F_STD_GLOBAL = 1, I2F_STD_PER_PIXEL = 2, I2F_STD_PER_IMAGE = 3 };
enum { I2F_OK = 0, I2F_ERR_ARG = -1, I2F_ERR_NO_BG = -2 };

typedef struct {
    const uint8_t *data;
    int32_t width, height;
    int32_t stride;       /* byte mỗi hàng; 0 = width * bytes_per_pixel */
    int32_t format;       /* I2F_PIX_* */
} i2f_frame_t;

/* GIỮ ĐÚNG THỨ TỰ TRƯỜNG: MLP/imgToDF.py ánh xạ struct này qua ctypes. */
typedef struct {
    int32_t out_size;                    /* 96 */
    int32_t vflip, hmirror;              /* 0/1 */
    float   roi_x, roi_y, roi_w, roi_h;  /* ROI chuẩn hóa [0,1], gốc trên-trái; roi_w<=0 => cả frame */
    int32_t locate;                      /* I2F_LOCATE_* */
    float   box_margin;                  /* 0.05 */
    float   min_box_area;                /* 0.02: vùng nhỏ hơn tỉ lệ này của ROI bị bỏ */
    float   bg_threshold;                /* 40: ngưỡng |dR|+|dG|+|dB| so với ảnh nền */
    int32_t resize_mode;                 /* I2F_RESIZE_* */
    int32_t standardize;                 /* I2F_STD_* */
    const float *mean;                   /* GLOBAL: 1 phần tử; PER_PIXEL: out_size^2 phần tử */
    const float *std;
} i2f_config_t;

/* Khung hộp, tọa độ pixel trong ROI (gốc trên-trái), [x0,x1) x [y0,y1). */
typedef struct {
    int32_t found;
    int32_t x0, y0, x1, y1;
    int32_t roi_w, roi_h;
    float   area;    /* diện tích vùng hộp / diện tích ROI */
    float   fill;    /* diện tích vùng hộp / diện tích khung bao */
    float   angle;   /* độ, [-45, 45), ngược chiều kim đồng hồ là dương */
} i2f_box_t;

#define I2F_WORK_N (I2F_WORK_MAX * I2F_WORK_MAX)

typedef struct {
    i2f_config_t cfg;
    int32_t  has_bg, bg_w, bg_h;
    uint8_t  bg[I2F_WORK_N * 3];     /* ảnh ngăn trống thu nhỏ, RGB */
    uint8_t  cur[I2F_WORK_N * 3];    /* frame hiện tại thu nhỏ, RGB */
    uint8_t  mask[I2F_WORK_N];
    uint8_t  tmp[I2F_WORK_N];
    uint16_t stack[I2F_WORK_N];
    uint16_t hist[3][511];
} i2f_ctx_t;

size_t i2f_ctx_size(void);
size_t i2f_n_features(const i2f_config_t *cfg);

/* Khởi tạo ctx với cấu hình (xóa ảnh nền cũ). */
int i2f_init(i2f_ctx_t *ctx, const i2f_config_t *cfg);

/* Chụp ảnh nền: gọi khi ngăn chắc chắn TRỐNG (lúc hiệu chuẩn), cùng ROI/độ phân giải với lúc chạy. */
int i2f_set_background(i2f_ctx_t *ctx, const i2f_frame_t *frame);
/* Lấy/nạp ảnh nền (RGB, w*h*3 byte) để lưu NVS/LittleFS, khởi động lại không cần chụp lại. */
int i2f_get_background(const i2f_ctx_t *ctx, const uint8_t **data, int32_t *w, int32_t *h);
int i2f_load_background(i2f_ctx_t *ctx, const uint8_t *data, int32_t w, int32_t h);

/* Chỉ định vị hộp. */
int i2f_locate(i2f_ctx_t *ctx, const i2f_frame_t *frame, i2f_box_t *box);

/* Toàn bộ pipeline.
 *   features: mảng i2f_n_features(cfg) float (bắt buộc)
 *   crop_u8 : ảnh hộp out_size*out_size xám uint8 trước chuẩn hóa (NULL nếu không cần)
 *   box     : khung hộp (NULL nếu không cần) */
int i2f_extract(i2f_ctx_t *ctx, const i2f_frame_t *frame, float *features, uint8_t *crop_u8, i2f_box_t *box);

/* Chỉ định vị + cắt ảnh hộp out_size*out_size xám uint8 (không tính đặc trưng/chuẩn hóa).
 * Dùng cho CNN (lib/cnn_infer): crop_u8 chính là đầu vào của model. */
int i2f_crop(i2f_ctx_t *ctx, const i2f_frame_t *frame, uint8_t *crop_u8, i2f_box_t *box);

#ifdef __cplusplus
}
#endif
#endif /* IMG2FEAT_H */
