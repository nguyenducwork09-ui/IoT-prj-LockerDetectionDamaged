// cnn_infer – xem mô tả trong cnn_infer.h
#include "cnn_infer.h"

#include <Arduino.h>
#include <LittleFS.h>
#include <esp_heap_caps.h>

#include <math.h>
#include <new>
#include <stdlib.h>
#include <string.h>

#include "tensorflow/lite/micro/micro_interpreter.h"
#include "tensorflow/lite/micro/micro_mutable_op_resolver.h"
#include "tensorflow/lite/schema/schema_generated.h"

namespace {

// Các op mà MobileNetV2 (cnnModel.py) cần, + vài op phổ biến để đổi kiến trúc không phải sửa firmware
using Resolver = tflite::MicroMutableOpResolver<14>;

struct Slot {                                   // 1 model đã nạp
    uint8_t *model_buf = nullptr;               // chỉ != nullptr khi slot sở hữu buffer (nạp từ file)
    uint8_t *arena = nullptr;
    tflite::MicroInterpreter *interp = nullptr;
    alignas(tflite::MicroInterpreter) uint8_t interp_mem[sizeof(tflite::MicroInterpreter)];
    cnn_info_t info{};
};

Resolver *g_resolver = nullptr;
alignas(Resolver) uint8_t g_resolver_mem[sizeof(Resolver)];
Slot g_slots[2];
int g_active = -1;                              // slot đang dùng

Resolver *resolver()
{
    if (!g_resolver) {
        g_resolver = new (g_resolver_mem) Resolver();
        g_resolver->AddAdd();
        g_resolver->AddConv2D();
        g_resolver->AddDepthwiseConv2D();
        g_resolver->AddDequantize();
        g_resolver->AddFullyConnected();
        g_resolver->AddMean();
        g_resolver->AddMul();
        g_resolver->AddQuantize();
        g_resolver->AddSoftmax();
        g_resolver->AddReshape();
        g_resolver->AddAveragePool2D();
        g_resolver->AddMaxPool2D();
        g_resolver->AddPad();
        g_resolver->AddLogistic();
    }
    return g_resolver;
}

void free_slot(Slot &s)
{
    if (s.interp) {
        s.interp->~MicroInterpreter();
        s.interp = nullptr;
    }
    if (s.arena) heap_caps_free(s.arena);
    if (s.model_buf) heap_caps_free(s.model_buf);
    s.arena = s.model_buf = nullptr;
    memset(&s.info, 0, sizeof(s.info));
}

void *psram_alloc(size_t n)
{
    void *p = heap_caps_aligned_alloc(16, n, MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
    return p ? p : heap_caps_aligned_alloc(16, n, MALLOC_CAP_8BIT);   // không có PSRAM -> RAM trong
}

// model.meta: các dòng "key=value"
void parse_meta(const char *path, cnn_info_t &info)
{
    for (int k = 0; k < CNN_MAX_CLASSES; k++) snprintf(info.labels[k], sizeof(info.labels[k]), "C%d", k);
    if (!path) return;
    File f = LittleFS.open(path, "r");
    if (!f) return;
    while (f.available()) {
        String line = f.readStringUntil('\n');
        line.trim();
        int eq = line.indexOf('=');
        if (eq <= 0 || line.startsWith("#")) continue;
        String key = line.substring(0, eq), val = line.substring(eq + 1);
        key.trim();
        val.trim();
        if (key == "preproc_hash") {
            info.preproc_hash = (uint32_t)strtoul(val.c_str(), nullptr, 0);
        } else if (key == "version") {
            strncpy(info.version, val.c_str(), sizeof(info.version) - 1);
        } else if (key == "labels") {
            int k = 0, start = 0;
            while (k < CNN_MAX_CLASSES && start <= (int)val.length()) {
                int comma = val.indexOf(',', start);
                if (comma < 0) comma = val.length();
                String name = val.substring(start, comma);
                name.trim();
                strncpy(info.labels[k], name.c_str(), sizeof(info.labels[k]) - 1);
                info.labels[k][sizeof(info.labels[k]) - 1] = 0;
                k++;
                start = comma + 1;
            }
        }
    }
    f.close();
}

// Phần chung của cnn_load / cnn_load_mem: dựng interpreter cho model ở `buf` (đã nằm trong bộ nhớ).
// Thành công -> đổi sang slot idx. Lỗi -> giải phóng slot, model cũ vẫn chạy.
int activate_slot(int idx, const uint8_t *buf, size_t n, const char *meta_path, uint32_t t0)
{
    Slot &s = g_slots[idx];
    if (n < 64 || memcmp(buf + 4, "TFL3", 4) != 0) { free_slot(s); return CNN_ERR_MODEL; }
    const tflite::Model *model = tflite::GetModel(buf);
    if (model->version() != TFLITE_SCHEMA_VERSION) { free_slot(s); return CNN_ERR_MODEL; }

    s.arena = (uint8_t *)psram_alloc(CNN_ARENA_BYTES);
    if (!s.arena) { free_slot(s); return CNN_ERR_NOMEM; }
    s.interp = new (s.interp_mem) tflite::MicroInterpreter(model, *resolver(), s.arena, CNN_ARENA_BYTES);
    if (s.interp->AllocateTensors() != kTfLiteOk) { free_slot(s); return CNN_ERR_ALLOC; }

    TfLiteTensor *in = s.interp->input(0), *out = s.interp->output(0);
    if (in->dims->size != 4 || in->dims->data[0] != 1 || in->dims->data[3] != 1 ||
        in->dims->data[1] != in->dims->data[2] || (in->type != kTfLiteFloat32 && in->type != kTfLiteInt8) ||
        out->dims->data[out->dims->size - 1] > CNN_MAX_CLASSES ||
        (out->type != kTfLiteFloat32 && out->type != kTfLiteInt8)) {
        free_slot(s);
        return CNN_ERR_SHAPE;
    }

    s.info.input_size = in->dims->data[1];
    s.info.input_is_int8 = in->type == kTfLiteInt8;
    s.info.n_classes = out->dims->data[out->dims->size - 1];
    s.info.model_bytes = n;
    s.info.arena_used = s.interp->arena_used_bytes();
    parse_meta(meta_path, s.info);
    s.info.load_ms = millis() - t0;

    int old = g_active;
    g_active = idx;                              // đổi sang model mới
    if (old >= 0) free_slot(g_slots[old]);
    return CNN_OK;
}

}  // namespace

extern "C" int cnn_load(const char *model_path, const char *meta_path)
{
    if (!model_path) return CNN_ERR_ARG;
    uint32_t t0 = millis();
    int idx = (g_active == 0) ? 1 : 0;          // nạp vào slot rảnh, chỉ đổi khi thành công
    Slot &s = g_slots[idx];
    free_slot(s);

    File f = LittleFS.open(model_path, "r");
    if (!f) return CNN_ERR_FS;
    size_t n = f.size();
    if (n < 64) { f.close(); return CNN_ERR_MODEL; }
    s.model_buf = (uint8_t *)psram_alloc(n);
    if (!s.model_buf) { f.close(); return CNN_ERR_NOMEM; }
    size_t got = f.read(s.model_buf, n);
    f.close();
    if (got != n) { free_slot(s); return CNN_ERR_MODEL; }
    return activate_slot(idx, s.model_buf, n, meta_path, t0);
}

extern "C" int cnn_load_mem(const uint8_t *model, size_t len, const char *const *labels, int n_labels,
                            const char *version, uint32_t preproc_hash)
{
    if (!model) return CNN_ERR_ARG;
    uint32_t t0 = millis();
    int idx = (g_active == 0) ? 1 : 0;
    free_slot(g_slots[idx]);                     // model_buf = nullptr: buffer thuộc người gọi (flash)
    int rc = activate_slot(idx, model, len, nullptr, t0);
    if (rc != CNN_OK) return rc;
    cnn_info_t &info = g_slots[idx].info;        // điền thông tin thay cho model.meta
    for (int k = 0; labels && k < n_labels && k < CNN_MAX_CLASSES; k++) {
        strncpy(info.labels[k], labels[k], sizeof(info.labels[k]) - 1);
        info.labels[k][sizeof(info.labels[k]) - 1] = 0;
    }
    if (version) strncpy(info.version, version, sizeof(info.version) - 1);
    info.preproc_hash = preproc_hash;
    return CNN_OK;
}

extern "C" int cnn_predict(const uint8_t *img, float *probs)
{
    if (g_active < 0) return CNN_ERR_NOT_LOADED;
    if (!img) return CNN_ERR_ARG;
    Slot &s = g_slots[g_active];
    TfLiteTensor *in = s.interp->input(0);
    const int n = s.info.input_size * s.info.input_size;
    if (in->type == kTfLiteFloat32) {
        float *d = in->data.f;
        for (int i = 0; i < n; i++) d[i] = (float)img[i];          // model tự chuẩn hóa 0..255
    } else {
        int8_t *d = in->data.int8;
        const float inv = 1.0f / in->params.scale;
        const int zp = in->params.zero_point;
        for (int i = 0; i < n; i++) {
            int q = (int)lroundf(img[i] * inv) + zp;
            d[i] = (int8_t)(q < -128 ? -128 : (q > 127 ? 127 : q));
        }
    }
    if (s.interp->Invoke() != kTfLiteOk) return CNN_ERR_ALLOC;

    TfLiteTensor *out = s.interp->output(0);
    int best = 0;
    float bestp = -1e30f;
    for (int k = 0; k < s.info.n_classes; k++) {
        float p = out->type == kTfLiteFloat32 ? out->data.f[k]
                                              : (out->data.int8[k] - out->params.zero_point) * out->params.scale;
        if (probs) probs[k] = p;
        if (p > bestp) { bestp = p; best = k; }
    }
    return best;
}

extern "C" const cnn_info_t *cnn_info(void)
{
    return g_active < 0 ? nullptr : &g_slots[g_active].info;
}

extern "C" void cnn_unload(void)
{
    for (Slot &s : g_slots) free_slot(s);
    g_active = -1;
}
