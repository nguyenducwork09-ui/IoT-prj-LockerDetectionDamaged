/*
 * mlp_infer – suy luận MLP (Dense + ReLU, softmax ở cuối) cho ESP32, C99 thuần, không malloc.
 *
 * Trọng số do MLP/mainModel.py sinh ra trong mlp_model_data.h (biến MLP_MODEL), lượng tử hóa
 * int8 theo từng nơ-ron đầu ra (w ≈ w_q * scale) hoặc float32. Mảng const nằm trong flash.
 *
 *   y_j = bias_j + scale_j * Σ_i w_q[j][i] * x_i        (int8)
 *   y_j = bias_j +           Σ_i w  [j][i] * x_i        (float)
 *   ReLU ở mọi lớp ẩn, softmax ở lớp ra.
 */
#ifndef MLP_INFER_H
#define MLP_INFER_H

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

typedef struct {
    int32_t n_in, n_out;
    const int8_t *w_q;      /* [n_out][n_in] int8, hoặc NULL nếu dùng w_f */
    const float  *w_f;      /* [n_out][n_in] float, hoặc NULL nếu dùng w_q */
    const float  *w_scale;  /* [n_out] (chỉ với w_q) */
    const float  *bias;     /* [n_out] */
    int32_t relu;           /* 1: ReLU sau lớp này */
} mlp_layer_t;

typedef struct {
    int32_t n_layers;
    const mlp_layer_t *layers;
    int32_t n_in, n_out;
    int32_t max_width;      /* số nơ-ron lớn nhất của các lớp -> kích thước scratch */
} mlp_model_t;

/* Số float scratch cần cho mlp_predict. */
#define MLP_SCRATCH_SIZE(max_width) (2 * (max_width))

/*
 * x       : vector đầu vào n_in float (chính là features từ i2f_extract)
 * scratch : MLP_SCRATCH_SIZE(model->max_width) float
 * probs   : n_out float, xác suất từng lớp (tổng = 1); có thể NULL
 * Trả về chỉ số lớp có xác suất cao nhất, hoặc -1 nếu tham số sai.
 */
int mlp_predict(const mlp_model_t *model, const float *x, float *scratch, float *probs);

#ifdef __cplusplus
}
#endif
#endif /* MLP_INFER_H */
