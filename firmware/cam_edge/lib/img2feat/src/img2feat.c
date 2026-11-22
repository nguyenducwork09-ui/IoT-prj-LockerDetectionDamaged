/* img2feat – xem mô tả trong img2feat.h */
#include "img2feat.h"

#include <math.h>
#include <string.h>

typedef struct { int x0, y0, w, h; } rect_t;

typedef struct {
    const uint8_t *data;
    int w, h, stride, fmt, bpp, vflip, hmirror;
} src_t;

typedef struct {
    int area, minx, miny, maxx, maxy;
    int64_t sx, sy, sxx, syy, sxy;
} comp_t;

static int iround(float v) { return (int)floorf(v + 0.5f); }
static int clampi(int v, int lo, int hi) { return v < lo ? lo : (v > hi ? hi : v); }
static int maxi(int a, int b) { return a > b ? a : b; }
static int mini(int a, int b) { return a < b ? a : b; }

static int bpp_of(int fmt)
{
    switch (fmt) {
    case I2F_PIX_GRAY8:  return 1;
    case I2F_PIX_RGB565: return 2;
    case I2F_PIX_RGB888:
    case I2F_PIX_BGR888: return 3;
    default:             return 0;
    }
}

static int src_init(src_t *s, const i2f_frame_t *f, const i2f_config_t *c)
{
    if (!f || !f->data || f->width <= 0 || f->height <= 0) return I2F_ERR_ARG;
    s->bpp = bpp_of(f->format);
    if (!s->bpp) return I2F_ERR_ARG;
    s->stride = f->stride ? f->stride : f->width * s->bpp;
    if (s->stride < f->width * s->bpp) return I2F_ERR_ARG;
    s->data = f->data;
    s->w = f->width;
    s->h = f->height;
    s->fmt = f->format;
    s->vflip = c->vflip;
    s->hmirror = c->hmirror;
    return I2F_OK;
}

/* Đọc pixel tại tọa độ của ảnh ĐÃ lật. */
static inline void src_rgb(const src_t *s, int x, int y, int *r, int *g, int *b)
{
    const uint8_t *p;
    if (s->hmirror) x = s->w - 1 - x;
    if (s->vflip) y = s->h - 1 - y;
    p = s->data + (size_t)y * (size_t)s->stride + (size_t)x * (size_t)s->bpp;
    switch (s->fmt) {
    case I2F_PIX_GRAY8:
        *r = *g = *b = p[0];
        break;
    case I2F_PIX_RGB565: {
        unsigned v = ((unsigned)p[0] << 8) | p[1];
        *r = (int)(((v >> 11) * 527u + 23u) >> 6);
        *g = (int)((((v >> 5) & 63u) * 259u + 33u) >> 6);
        *b = (int)(((v & 31u) * 527u + 23u) >> 6);
        break;
    }
    case I2F_PIX_RGB888:
        *r = p[0]; *g = p[1]; *b = p[2];
        break;
    default: /* BGR888 */
        *b = p[0]; *g = p[1]; *r = p[2];
        break;
    }
}

/* Xám BT.601, cùng hệ số số nguyên với OpenCV; xám thuần cho ra đúng giá trị cũ. */
static inline int gray_of(int r, int g, int b) { return (r * 4899 + g * 9617 + b * 1868 + 8192) >> 14; }

static rect_t roi_rect(const i2f_config_t *c, int W, int H)
{
    rect_t r = {0, 0, W, H};
    if (c->roi_w > 0.f && c->roi_h > 0.f) {
        int a = clampi(iround(c->roi_x * (float)W), 0, W - 1);
        int b = clampi(iround(c->roi_y * (float)H), 0, H - 1);
        int e = clampi(iround((c->roi_x + c->roi_w) * (float)W), a + 1, W);
        int f = clampi(iround((c->roi_y + c->roi_h) * (float)H), b + 1, H);
        r.x0 = a; r.y0 = b; r.w = e - a; r.h = f - b;
    }
    return r;
}

/* ------------------------------------------------------------------ ảnh thu nhỏ để định vị */
static void work_dims(int rw, int rh, int *ww, int *wh)
{
    int m = maxi(rw, rh);
    if (m <= I2F_WORK_MAX) { *ww = rw; *wh = rh; return; }
    *ww = clampi((int)(((int64_t)rw * I2F_WORK_MAX + m / 2) / m), 1, I2F_WORK_MAX);
    *wh = clampi((int)(((int64_t)rh * I2F_WORK_MAX + m / 2) / m), 1, I2F_WORK_MAX);
}

/* Thu nhỏ ROI bằng trung bình vùng (area average), ra RGB. */
static void build_work(const src_t *s, rect_t roi, uint8_t *out, int ww, int wh)
{
    int i, j, x, y;
    for (j = 0; j < wh; j++) {
        int ya = roi.y0 + (int)((int64_t)j * roi.h / wh);
        int yb = roi.y0 + (int)((int64_t)(j + 1) * roi.h / wh);
        if (yb <= ya) yb = ya + 1;
        for (i = 0; i < ww; i++) {
            int xa = roi.x0 + (int)((int64_t)i * roi.w / ww);
            int xb = roi.x0 + (int)((int64_t)(i + 1) * roi.w / ww);
            int32_t sr = 0, sg = 0, sb = 0, n;
            uint8_t *o = out + ((size_t)j * ww + i) * 3;
            if (xb <= xa) xb = xa + 1;
            for (y = ya; y < yb; y++)
                for (x = xa; x < xb; x++) {
                    int r, g, b;
                    src_rgb(s, x, y, &r, &g, &b);
                    sr += r; sg += g; sb += b;
                }
            n = (int32_t)(xb - xa) * (yb - ya);
            o[0] = (uint8_t)((sr + n / 2) / n);
            o[1] = (uint8_t)((sg + n / 2) / n);
            o[2] = (uint8_t)((sb + n / 2) / n);
        }
    }
}

/* Mask tiền cảnh = khác ảnh nền; bù lệch sáng toàn cục (auto-exposure) bằng trung vị độ lệch. */
static void bg_mask(i2f_ctx_t *c, int ww, int wh)
{
    int n = ww * wh, k, ch, med[3];
    memset(c->hist, 0, sizeof c->hist);
    for (k = 0; k < n; k++) {
        int i = k % ww, j = k / ww;
        int bi = ((j * c->bg_h) / wh) * c->bg_w + (i * c->bg_w) / ww;   /* nearest nếu khác kích thước */
        for (ch = 0; ch < 3; ch++)
            c->hist[ch][c->cur[k * 3 + ch] - c->bg[bi * 3 + ch] + 255]++;
    }
    for (ch = 0; ch < 3; ch++) {
        int cum = 0, half = (n + 1) / 2, v;
        med[ch] = 255;
        for (v = 0; v < 511; v++) {
            cum += c->hist[ch][v];
            if (cum >= half) { med[ch] = v; break; }
        }
    }
    for (k = 0; k < n; k++) {
        int i = k % ww, j = k / ww, dist = 0;
        int bi = ((j * c->bg_h) / wh) * c->bg_w + (i * c->bg_w) / ww;
        for (ch = 0; ch < 3; ch++) {
            int d = c->cur[k * 3 + ch] - c->bg[bi * 3 + ch] + 255 - med[ch];
            dist += d < 0 ? -d : d;
        }
        c->mask[k] = (float)dist > c->cfg.bg_threshold ? 255 : 0;
    }
}

/* Giãn / co 3x3; ngoài biên được bỏ qua. */
static void morph3(uint8_t *m, uint8_t *t, int w, int h, int dilate)
{
    int x, y, dx, dy;
    for (y = 0; y < h; y++)
        for (x = 0; x < w; x++) {
            int v = dilate ? 0 : 255;
            for (dy = -1; dy <= 1; dy++) {
                int yy = y + dy;
                if (yy < 0 || yy >= h) continue;
                for (dx = -1; dx <= 1; dx++) {
                    int xx = x + dx;
                    uint8_t p;
                    if (xx < 0 || xx >= w) continue;
                    p = m[yy * w + xx];
                    if (dilate && p) { v = 255; goto done; }
                    if (!dilate && !p) { v = 0; goto done; }
                }
            }
        done:
            t[y * w + x] = (uint8_t)v;
        }
    memcpy(m, t, (size_t)w * h);
}

/* Thành phần liên thông 8 hướng; chọn vùng có điểm = diện tích * (1 - khoảng cách tới tâm). */
static int best_component(i2f_ctx_t *c, int w, int h, comp_t *best)
{
    int idx, n = w * h, found = 0;
    float best_score = -1.f, min_area = c->cfg.min_box_area * (float)w * (float)h;
    for (idx = 0; idx < n; idx++) {
        comp_t cp;
        int sp = 0, bw, bh;
        float d, score;
        if (c->mask[idx] != 255) continue;
        memset(&cp, 0, sizeof cp);
        cp.minx = cp.miny = 1 << 30;
        cp.maxx = cp.maxy = -1;
        c->stack[sp++] = (uint16_t)idx;
        c->mask[idx] = 1;                       /* đánh dấu đã thăm */
        while (sp) {
            int p = c->stack[--sp], x = p % w, y = p / w, dx, dy;
            cp.area++;
            cp.minx = mini(cp.minx, x); cp.maxx = maxi(cp.maxx, x);
            cp.miny = mini(cp.miny, y); cp.maxy = maxi(cp.maxy, y);
            cp.sx += x; cp.sy += y;
            cp.sxx += (int64_t)x * x; cp.syy += (int64_t)y * y; cp.sxy += (int64_t)x * y;
            for (dy = -1; dy <= 1; dy++)
                for (dx = -1; dx <= 1; dx++) {
                    int xx = x + dx, yy = y + dy, q;
                    if (xx < 0 || yy < 0 || xx >= w || yy >= h) continue;
                    q = yy * w + xx;
                    if (c->mask[q] == 255) { c->mask[q] = 1; c->stack[sp++] = (uint16_t)q; }
                }
        }
        if ((float)cp.area < min_area) continue;
        bw = cp.maxx - cp.minx + 1;
        bh = cp.maxy - cp.miny + 1;
        d = hypotf(((float)cp.minx + (float)bw / 2.f - (float)w / 2.f) / (float)w,
                   ((float)cp.miny + (float)bh / 2.f - (float)h / 2.f) / (float)h);
        score = (float)cp.area * (1.f - d);
        if (score > best_score) { best_score = score; *best = cp; found = 1; }
    }
    return found;
}

static int locate_impl(i2f_ctx_t *c, const src_t *s, rect_t roi, i2f_box_t *box)
{
    int ww, wh;
    comp_t cp;
    memset(box, 0, sizeof *box);
    box->x1 = box->roi_w = roi.w;
    box->y1 = box->roi_h = roi.h;
    if (c->cfg.locate == I2F_LOCATE_NONE) return I2F_OK;
    if (!c->has_bg) return I2F_ERR_NO_BG;

    work_dims(roi.w, roi.h, &ww, &wh);
    build_work(s, roi, c->cur, ww, wh);
    bg_mask(c, ww, wh);
    /* đóng (lấp lỗ) rồi mở (xóa nhiễu lấm tấm) */
    morph3(c->mask, c->tmp, ww, wh, 1);
    morph3(c->mask, c->tmp, ww, wh, 1);
    morph3(c->mask, c->tmp, ww, wh, 0);
    morph3(c->mask, c->tmp, ww, wh, 0);
    morph3(c->mask, c->tmp, ww, wh, 0);
    morph3(c->mask, c->tmp, ww, wh, 1);

    if (!best_component(c, ww, wh, &cp)) return I2F_OK;
    {
        float sxr = (float)roi.w / (float)ww, syr = (float)roi.h / (float)wh;
        float a = (float)cp.area, mx = (float)cp.sx / a, my = (float)cp.sy / a;
        float mu20 = (float)cp.sxx / a - mx * mx;
        float mu02 = (float)cp.syy / a - my * my;
        float mu11 = (float)cp.sxy / a - mx * my;
        /* trục chính theo moment bậc 2; đổi dấu vì trục y ảnh hướng xuống */
        float ang = -0.5f * atan2f(2.f * mu11, mu20 - mu02) * (180.f / 3.14159265f);
        ang = fmodf(ang + 45.f, 90.f);
        if (ang < 0.f) ang += 90.f;
        ang -= 45.f;
        box->found = 1;
        box->x0 = (int)floorf((float)cp.minx * sxr);
        box->y0 = (int)floorf((float)cp.miny * syr);
        box->x1 = mini(roi.w, (int)ceilf((float)(cp.maxx + 1) * sxr));
        box->y1 = mini(roi.h, (int)ceilf((float)(cp.maxy + 1) * syr));
        box->area = a / (float)(ww * wh);
        box->fill = a / (float)((cp.maxx - cp.minx + 1) * (cp.maxy - cp.miny + 1));
        box->angle = ang;
    }
    return I2F_OK;
}

static void geom_features(const i2f_box_t *b, float *g)
{
    int bw, bh;
    if (!b->found) {
        g[0] = 0.f; g[1] = 0.f; g[2] = 0.f; g[3] = 1.f; g[4] = 1.f;
        g[5] = 0.f; g[6] = 0.f; g[7] = 0.f; g[8] = 0.f;
        return;
    }
    bw = b->x1 - b->x0;
    bh = b->y1 - b->y0;
    g[0] = 1.f;
    g[1] = (float)(b->x0 + b->x1) / 2.f / (float)b->roi_w * 2.f - 1.f;   /* gốc tâm ROI, x sang phải */
    g[2] = 1.f - (float)(b->y0 + b->y1) / 2.f / (float)b->roi_h * 2.f;   /* y hướng lên */
    g[3] = (float)bw / (float)b->roi_w;
    g[4] = (float)bh / (float)b->roi_h;
    g[5] = b->area;
    g[6] = b->fill;
    g[7] = logf((float)maxi(bw, 1) / (float)maxi(bh, 1));
    g[8] = b->angle / 45.f;
}

/* Cắt hộp + lề, đưa về out_size x out_size xám (area average), ghi px ∈ [0,1]. */
static void render(const src_t *s, rect_t roi, const i2f_box_t *b, const i2f_config_t *c,
                   float *px, uint8_t *u8)
{
    int n = c->out_size, cx0 = 0, cy0 = 0, cw = roi.w, ch = roi.h;
    int offx = 0, offy = 0, nw = n, nh = n, ox, oy, x, y;
    if (b->found) {
        int bw = b->x1 - b->x0, bh = b->y1 - b->y0;
        int mx = iround((float)bw * c->box_margin), my = iround((float)bh * c->box_margin);
        int cx1 = mini(roi.w, b->x1 + mx), cy1 = mini(roi.h, b->y1 + my);
        cx0 = maxi(0, b->x0 - mx);
        cy0 = maxi(0, b->y0 - my);
        cw = cx1 - cx0;
        ch = cy1 - cy0;
    }
    if (c->resize_mode == I2F_RESIZE_CENTER_CROP) {
        int sq = mini(cw, ch);
        cx0 += (cw - sq) / 2;
        cy0 += (ch - sq) / 2;
        cw = ch = sq;
    } else if (c->resize_mode == I2F_RESIZE_LETTERBOX) {
        int m = maxi(cw, ch);
        nw = clampi(iround((float)cw * (float)n / (float)m), 1, n);
        nh = clampi(iround((float)ch * (float)n / (float)m), 1, n);
        offx = (n - nw) / 2;
        offy = (n - nh) / 2;
    }
    for (oy = 0; oy < n; oy++)
        for (ox = 0; ox < n; ox++) {
            int g = 0;
            if (ox >= offx && ox < offx + nw && oy >= offy && oy < offy + nh) {
                int u = ox - offx, v = oy - offy;
                int xa = cx0 + (int)((int64_t)u * cw / nw), xb = cx0 + (int)((int64_t)(u + 1) * cw / nw);
                int ya = cy0 + (int)((int64_t)v * ch / nh), yb = cy0 + (int)((int64_t)(v + 1) * ch / nh);
                int32_t sum = 0, cnt;
                if (xb <= xa) xb = xa + 1;
                if (yb <= ya) yb = ya + 1;
                for (y = ya; y < yb; y++)
                    for (x = xa; x < xb; x++) {
                        int r, gg, bb;
                        src_rgb(s, roi.x0 + x, roi.y0 + y, &r, &gg, &bb);
                        sum += gray_of(r, gg, bb);
                    }
                cnt = (int32_t)(xb - xa) * (yb - ya);
                g = (int)((sum + cnt / 2) / cnt);
            }
            if (px) px[oy * n + ox] = (float)g / 255.f;
            if (u8) u8[oy * n + ox] = (uint8_t)g;
        }
}

static int standardize(const i2f_config_t *c, float *px)
{
    int i, n = c->out_size * c->out_size;
    switch (c->standardize) {
    case I2F_STD_NONE:
        return I2F_OK;
    case I2F_STD_GLOBAL:
        if (!c->mean || !c->std) return I2F_ERR_ARG;
        for (i = 0; i < n; i++) px[i] = (px[i] - c->mean[0]) / c->std[0];
        return I2F_OK;
    case I2F_STD_PER_PIXEL:
        if (!c->mean || !c->std) return I2F_ERR_ARG;
        for (i = 0; i < n; i++) px[i] = (px[i] - c->mean[i]) / c->std[i];
        return I2F_OK;
    case I2F_STD_PER_IMAGE: {
        float m = 0.f, v = 0.f, sd;
        for (i = 0; i < n; i++) m += px[i];
        m /= (float)n;
        for (i = 0; i < n; i++) v += (px[i] - m) * (px[i] - m);
        sd = sqrtf(v / (float)n);
        if (sd < 1e-6f) sd = 1.f;
        for (i = 0; i < n; i++) px[i] = (px[i] - m) / sd;
        return I2F_OK;
    }
    default:
        return I2F_ERR_ARG;
    }
}

/* ------------------------------------------------------------------ API */
size_t i2f_ctx_size(void) { return sizeof(i2f_ctx_t); }

size_t i2f_n_features(const i2f_config_t *cfg)
{
    return I2F_N_GEOM + (size_t)cfg->out_size * (size_t)cfg->out_size;
}

int i2f_init(i2f_ctx_t *ctx, const i2f_config_t *cfg)
{
    if (!ctx || !cfg) return I2F_ERR_ARG;
    if (cfg->out_size < 1 || cfg->out_size > I2F_MAX_OUT) return I2F_ERR_ARG;
    if (cfg->locate != I2F_LOCATE_NONE && cfg->locate != I2F_LOCATE_BACKGROUND) return I2F_ERR_ARG;
    if (cfg->resize_mode < I2F_RESIZE_STRETCH || cfg->resize_mode > I2F_RESIZE_LETTERBOX) return I2F_ERR_ARG;
    if (cfg->standardize < I2F_STD_NONE || cfg->standardize > I2F_STD_PER_IMAGE) return I2F_ERR_ARG;
    if (cfg->box_margin < 0.f) return I2F_ERR_ARG;
    memset(ctx, 0, sizeof *ctx);
    ctx->cfg = *cfg;
    return I2F_OK;
}

int i2f_set_background(i2f_ctx_t *ctx, const i2f_frame_t *frame)
{
    src_t s;
    rect_t roi;
    int ww, wh, rc;
    if (!ctx) return I2F_ERR_ARG;
    if ((rc = src_init(&s, frame, &ctx->cfg)) != I2F_OK) return rc;
    roi = roi_rect(&ctx->cfg, s.w, s.h);
    work_dims(roi.w, roi.h, &ww, &wh);
    build_work(&s, roi, ctx->bg, ww, wh);
    ctx->bg_w = ww;
    ctx->bg_h = wh;
    ctx->has_bg = 1;
    return I2F_OK;
}

int i2f_get_background(const i2f_ctx_t *ctx, const uint8_t **data, int32_t *w, int32_t *h)
{
    if (!ctx || !ctx->has_bg) return I2F_ERR_NO_BG;
    if (data) *data = ctx->bg;
    if (w) *w = ctx->bg_w;
    if (h) *h = ctx->bg_h;
    return I2F_OK;
}

int i2f_load_background(i2f_ctx_t *ctx, const uint8_t *data, int32_t w, int32_t h)
{
    if (!ctx || !data || w < 1 || h < 1 || w > I2F_WORK_MAX || h > I2F_WORK_MAX) return I2F_ERR_ARG;
    memcpy(ctx->bg, data, (size_t)w * h * 3);
    ctx->bg_w = w;
    ctx->bg_h = h;
    ctx->has_bg = 1;
    return I2F_OK;
}

int i2f_locate(i2f_ctx_t *ctx, const i2f_frame_t *frame, i2f_box_t *box)
{
    src_t s;
    int rc;
    if (!ctx || !box) return I2F_ERR_ARG;
    if ((rc = src_init(&s, frame, &ctx->cfg)) != I2F_OK) return rc;
    return locate_impl(ctx, &s, roi_rect(&ctx->cfg, s.w, s.h), box);
}

int i2f_crop(i2f_ctx_t *ctx, const i2f_frame_t *frame, uint8_t *crop_u8, i2f_box_t *box)
{
    src_t s;
    rect_t roi;
    i2f_box_t local;
    int rc;
    if (!ctx || !crop_u8) return I2F_ERR_ARG;
    if ((rc = src_init(&s, frame, &ctx->cfg)) != I2F_OK) return rc;
    if (!box) box = &local;
    roi = roi_rect(&ctx->cfg, s.w, s.h);
    if ((rc = locate_impl(ctx, &s, roi, box)) != I2F_OK) return rc;
    render(&s, roi, box, &ctx->cfg, NULL, crop_u8);
    return I2F_OK;
}

int i2f_extract(i2f_ctx_t *ctx, const i2f_frame_t *frame, float *features, uint8_t *crop_u8, i2f_box_t *box)
{
    src_t s;
    rect_t roi;
    i2f_box_t local;
    int rc;
    if (!ctx || !features) return I2F_ERR_ARG;
    if ((rc = src_init(&s, frame, &ctx->cfg)) != I2F_OK) return rc;
    if (!box) box = &local;
    roi = roi_rect(&ctx->cfg, s.w, s.h);
    if ((rc = locate_impl(ctx, &s, roi, box)) != I2F_OK) return rc;
    geom_features(box, features);
    render(&s, roi, box, &ctx->cfg, features + I2F_N_GEOM, crop_u8);
    return standardize(&ctx->cfg, features + I2F_N_GEOM);
}
