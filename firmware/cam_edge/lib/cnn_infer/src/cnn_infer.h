/*
 * cnn_infer – chạy model CNN (.tflite) đọc từ LittleFS bằng TensorFlow Lite Micro (+ ESP-NN).
 *
 * 2 cách nạp model:
 *   - cnn_load():     file /model.tflite (+ /model.meta) trên LittleFS – đổi model không cần nạp lại firmware
 *   - cnn_load_mem(): mảng nhúng trong firmware (ML/model_cnn/cnn_model_data.h)
 *   -> đổi model chỉ cần ghi file mới (uploadfs, HTTP upload, OTA dữ liệu) rồi gọi cnn_load() lại,
 *      không phải build/nạp lại firmware.
 *
 * Model do MLP/cnnModel.py sinh ra:
 *   đầu vào : ảnh hộp xám SIZE x SIZE (crop_u8 của i2f_extract), float32 hoặc int8 – tự nhận từ model
 *   đầu ra  : xác suất N lớp (float32 hoặc int8 – tự giải lượng tử)
 * File /model.meta (text "key=value") đi kèm: labels, preproc_hash, input_size, ...
 *
 * API C thuần (gọi được từ .c và .cpp). Không thread-safe: gọi từ 1 task.
 */
#ifndef CNN_INFER_H
#define CNN_INFER_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#ifndef CNN_ARENA_BYTES
#define CNN_ARENA_BYTES (1024 * 1024)   /* vùng nhớ tensor của TFLM, cấp trong PSRAM */
#endif
#define CNN_MAX_CLASSES 8

enum {
    CNN_OK = 0,
    CNN_ERR_FS = -1,          /* không mount được LittleFS / không mở được file */
    CNN_ERR_NOMEM = -2,       /* thiếu PSRAM */
    CNN_ERR_MODEL = -3,       /* file không phải .tflite hợp lệ / sai phiên bản schema */
    CNN_ERR_ALLOC = -4,       /* AllocateTensors thất bại (thiếu arena hoặc op chưa đăng ký) */
    CNN_ERR_SHAPE = -5,       /* đầu vào/ra không đúng dạng [1,S,S,1] / [1,N] */
    CNN_ERR_NOT_LOADED = -6,
    CNN_ERR_ARG = -7
};

typedef struct {
    int32_t input_size;               /* S */
    int32_t input_is_int8;            /* 0: float32, 1: int8 */
    int32_t n_classes;
    uint32_t preproc_hash;            /* từ model.meta (0 nếu không có) – so với I2F_PARAM_HASH */
    char labels[CNN_MAX_CLASSES][16]; /* từ model.meta, mặc định "C0".. */
    char version[32];                 /* từ model.meta */
    size_t model_bytes;
    size_t arena_used;                /* byte arena thực dùng (để chỉnh CNN_ARENA_BYTES) */
    uint32_t load_ms;
} cnn_info_t;

/* Nạp (hoặc nạp lại) model. meta_path có thể NULL. LittleFS phải được mount trước
 * (LittleFS.begin()). Model cũ chỉ bị thay khi model mới nạp THÀNH CÔNG. */
int cnn_load(const char *model_path, const char *meta_path);

/* Nạp model nằm sẵn trong bộ nhớ – vd mảng cnn_model_tflite[] của cnn_model_data.h (nằm trong flash).
 * Buffer KHÔNG được copy: phải tồn tại suốt thời gian dùng model (mảng static const là đạt).
 * labels/version có thể NULL; preproc_hash = CNN_MODEL_PREPROC_HASH (0 nếu không có). */
int cnn_load_mem(const uint8_t *model, size_t len, const char *const *labels, int n_labels,
                 const char *version, uint32_t preproc_hash);

/* Phân loại 1 ảnh xám uint8 kích thước input_size x input_size (row-major).
 * probs: n_classes float (có thể NULL). Trả về chỉ số lớp lớn nhất, hoặc mã lỗi âm. */
int cnn_predict(const uint8_t *img, float *probs);

/* Thông tin model đang dùng (NULL nếu chưa nạp). */
const cnn_info_t *cnn_info(void);

void cnn_unload(void);

#ifdef __cplusplus
}
#endif
#endif /* CNN_INFER_H */
