/* mlp_infer – xem mô tả trong mlp_infer.h */
#include "mlp_infer.h"

#include <math.h>
#include <stddef.h>

static void dense(const mlp_layer_t *L, const float *x, float *y)
{
    int32_t i, j;
    for (j = 0; j < L->n_out; j++) {
        float acc = 0.f;
        if (L->w_q) {
            const int8_t *w = L->w_q + (size_t)j * (size_t)L->n_in;
            for (i = 0; i < L->n_in; i++) acc += (float)w[i] * x[i];
            acc *= L->w_scale[j];
        } else {
            const float *w = L->w_f + (size_t)j * (size_t)L->n_in;
            for (i = 0; i < L->n_in; i++) acc += w[i] * x[i];
        }
        acc += L->bias[j];
        if (L->relu && acc < 0.f) acc = 0.f;
        y[j] = acc;
    }
}

int mlp_predict(const mlp_model_t *m, const float *x, float *scratch, float *probs)
{
    const float *in = x;
    float *out = scratch;
    int32_t l, k, best = 0;
    float mx, sum = 0.f;
    if (!m || !x || !scratch || m->n_layers < 1) return -1;
    for (l = 0; l < m->n_layers; l++) {
        const mlp_layer_t *L = &m->layers[l];
        if ((L->w_q == NULL && L->w_f == NULL) || L->n_out > m->max_width) return -1;
        out = scratch + (l % 2) * m->max_width;       /* luân phiên 2 nửa scratch */
        dense(L, in, out);
        in = out;
    }
    /* softmax ổn định số học */
    mx = out[0];
    for (k = 1; k < m->n_out; k++)
        if (out[k] > mx) { mx = out[k]; best = k; }
    if (probs) {
        for (k = 0; k < m->n_out; k++) { probs[k] = expf(out[k] - mx); sum += probs[k]; }
        for (k = 0; k < m->n_out; k++) probs[k] /= sum;
    }
    return best;
}
