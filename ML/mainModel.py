"""
mainModel.py – MLP phân loại EMPTY / BOX_OK / BOX_DAMAGED trên DataFrame do imgToDF.py sinh ra,
và xuất model sang C (mlp_model_data.h) để chạy trên ESP32 bằng thư viện firmware/cam_edge/lib/mlp_infer.

Mạng: input (9 g_* + 96*96 p_*) -> [Dense + ReLU + Dropout] x k -> Dense(3) -> softmax
Huấn luyện: numpy thuần (không cần torch/tensorflow), AdamW, dropout, tăng cường dữ liệu bằng lật ngang.
            Loss mặc định = cross-entropy có class weight (tùy chọn: soft macro-F1, hoặc cộng cả hai);
            chọn epoch tốt nhất + early stopping theo macro-F1 thật trên tập valid.

Ví dụ:
    python MLP/mainModel.py train --data MLP/data --out MLP/model
    python MLP/mainModel.py train --data MLP/data_esp --out MLP/model_esp \
           --export-c firmware/cam_edge/include/mlp_model_data.h
    python MLP/mainModel.py predict anh1.jpg anh2.jpg --model MLP/model
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from imgToDF import (GEOM_COLS, LABELS, ImageToDataFrame, load_df,  # noqa: E402
                     preproc_fingerprint)

N_CLASSES = len(LABELS)


# --------------------------------------------------------------------------- dữ liệu
def feature_cols(df: pd.DataFrame) -> list[str]:
    return [c for c in df.columns if c.startswith("g_") or c.startswith("p_")]


def load_split(data_dir: Path, split: str) -> pd.DataFrame | None:
    for ext in (".parquet", ".pkl"):
        p = data_dir / f"{split}{ext}"
        if p.exists():
            return load_df(p)
    return None


def flip_features(X: np.ndarray, conv: ImageToDataFrame) -> np.ndarray:
    """Lật ngang ảnh hộp (tăng cường dữ liệu): đảo pixel theo cột, đổi dấu g_cx và g_angle.
    Pixel được bỏ chuẩn hóa -> lật -> chuẩn hóa lại bằng đúng mean/std nên vẫn chính xác."""
    n, ng = conv.cfg.size, len(GEOM_COLS)
    G = X[:, :ng].copy()
    G[:, GEOM_COLS.index("g_cx")] *= -1
    G[:, GEOM_COLS.index("g_angle")] *= -1
    P = X[:, ng:]
    if conv.cfg.standardize in {"per_pixel", "global"}:
        raw = P * conv.std_ + conv.mean_
        raw = raw.reshape(-1, n, n)[:, :, ::-1].reshape(len(X), -1)
        P = (raw - conv.mean_) / conv.std_
    else:
        P = P.reshape(-1, n, n)[:, :, ::-1].reshape(len(X), -1)
    return np.hstack([G, P]).astype(np.float32)


# --------------------------------------------------------------------------- mô hình
@dataclass
class MLP:
    W: list[np.ndarray]          # W[l]: (n_out, n_in) – cùng bố cục với C (hàng = nơ-ron ra)
    b: list[np.ndarray]

    @classmethod
    def create(cls, sizes: list[int], rng: np.random.Generator) -> "MLP":
        W, b = [], []
        for n_in, n_out in zip(sizes[:-1], sizes[1:]):
            W.append((rng.standard_normal((n_out, n_in)) * np.sqrt(2.0 / n_in)).astype(np.float32))  # He init
            b.append(np.zeros(n_out, dtype=np.float32))
        return cls(W, b)

    @property
    def sizes(self) -> list[int]:
        return [self.W[0].shape[1]] + [w.shape[0] for w in self.W]

    def forward(self, X: np.ndarray, drop_in: float = 0.0, drop: float = 0.0,
                rng: np.random.Generator | None = None):
        """Trả về logits và cache (cho backward). Dropout chỉ bật khi rng != None."""
        cache = []
        h = X
        if rng is not None and drop_in > 0:
            h = h * ((rng.random(h.shape) >= drop_in) / (1 - drop_in)).astype(np.float32)
        for l, (W, b) in enumerate(zip(self.W, self.b)):
            z = h @ W.T + b
            last = l == len(self.W) - 1
            mask = None
            if not last:
                z = np.maximum(z, 0)
                if rng is not None and drop > 0:
                    mask = ((rng.random(z.shape) >= drop) / (1 - drop)).astype(np.float32)
                    z = z * mask
            cache.append((h, z, mask))
            h = z
        return h, cache

    def backward(self, cache, dlogits: np.ndarray):
        gW, gb = [None] * len(self.W), [None] * len(self.W)
        d = dlogits
        for l in range(len(self.W) - 1, -1, -1):
            h_in, z, mask = cache[l]
            if l != len(self.W) - 1:
                if mask is not None:
                    d = d * mask
                d = d * (z > 0)
            gW[l] = d.T @ h_in
            gb[l] = d.sum(axis=0)
            if l > 0:
                d = d @ self.W[l]
        return gW, gb

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        logits, _ = self.forward(X.astype(np.float32))
        return softmax(logits)

    def save(self, path: Path, **meta) -> None:
        arrays = {f"W{i}": w for i, w in enumerate(self.W)} | {f"b{i}": b for i, b in enumerate(self.b)}
        np.savez(path, **arrays, meta=json.dumps(meta, ensure_ascii=False))

    @classmethod
    def load(cls, path: Path) -> tuple["MLP", dict]:
        z = np.load(path)
        k = sum(1 for n in z.files if n.startswith("W"))
        return cls([z[f"W{i}"] for i in range(k)], [z[f"b{i}"] for i in range(k)]), json.loads(str(z["meta"]))


def softmax(z: np.ndarray) -> np.ndarray:
    z = z - z.max(axis=1, keepdims=True)
    e = np.exp(z)
    return e / e.sum(axis=1, keepdims=True)


# --------------------------------------------------------------------------- lượng tử hóa int8
def quantize(model: MLP) -> list[tuple[np.ndarray, np.ndarray]]:
    """int8 đối xứng theo từng nơ-ron ra: w ≈ q * scale, scale = max|w_hàng| / 127."""
    out = []
    for W in model.W:
        scale = np.abs(W).max(axis=1) / 127.0
        scale = np.where(scale == 0, 1.0, scale).astype(np.float32)
        q = np.clip(np.round(W / scale[:, None]), -127, 127).astype(np.int8)
        out.append((q, scale))
    return out


def predict_proba_int8(model: MLP, X: np.ndarray) -> np.ndarray:
    """Mô phỏng đúng phép tính của mlp_infer.c (int8 * float, float32)."""
    h = X.astype(np.float32)
    q = quantize(model)
    for l, ((w, s), b) in enumerate(zip(q, model.b)):
        h = (h @ w.astype(np.float32).T) * s + b
        if l != len(q) - 1:
            h = np.maximum(h, 0)
    return softmax(h)


# --------------------------------------------------------------------------- hàm loss
def ce_loss_grad(p: np.ndarray, y: np.ndarray, cw: np.ndarray) -> tuple[float, np.ndarray]:
    """Cross-entropy có class weight. Trả về (loss, dLoss/dlogits)."""
    wy = cw[y]
    loss = float(-(wy * np.log(p[np.arange(len(y)), y] + 1e-12)).sum() / wy.sum())
    d = p.copy()
    d[np.arange(len(y)), y] -= 1
    return loss, d * (wy / wy.sum())[:, None]


def soft_f1_loss_grad(p: np.ndarray, y: np.ndarray, eps: float = 1e-7) -> tuple[float, np.ndarray]:
    """Soft macro-F1 loss = 1 - trung bình F1 "mềm" của các lớp có mặt trong batch.

    F1 thật đếm TP/FP/FN bằng argmax nên không có đạo hàm. Bản mềm thay số đếm bằng xác suất:
        TP_c = Σ_i p_ic·y_ic      FP_c = Σ_i p_ic·(1-y_ic)      FN_c = Σ_i (1-p_ic)·y_ic
        F1_c = 2·TP_c / (2·TP_c + FP_c + FN_c) = 2·TP_c / (Σ_i p_ic + Σ_i y_ic)
    Khi p tiến về one-hot thì soft-F1 tiến về F1 thật. Trả về (loss, dLoss/dlogits)."""
    Y = np.eye(p.shape[1], dtype=p.dtype)[y]
    present = Y.sum(0) > 0
    tp = (p * Y).sum(0)
    D = p.sum(0) + Y.sum(0) + eps
    f1 = 2 * tp / D
    k = present.sum()
    loss = float(1 - f1[present].sum() / k)
    # dF1_c/dp_ic = 2·y_ic/D_c - 2·TP_c/D_c²   ->   dL/dp = -(1/k)·dF1/dp   (chỉ lớp có mặt)
    g = -(2 * Y / D - 2 * tp / D ** 2) * present / k
    # qua softmax: dL/dz_i = p_i ⊙ (g_i - <g_i, p_i>)
    return loss, p * (g - (g * p).sum(1, keepdims=True))


def macro_f1(y: np.ndarray, pred: np.ndarray) -> float:
    """Macro-F1 thật (argmax) trên các lớp có mặt trong y – cùng định nghĩa với evaluate()."""
    f = []
    for c in np.unique(y):
        tp = np.sum((pred == c) & (y == c))
        den = np.sum(pred == c) + np.sum(y == c)
        f.append(2 * tp / den if den else 0.0)
    return float(np.mean(f))


# --------------------------------------------------------------------------- huấn luyện
def train(Xtr, ytr, Xva, yva, hidden: list[int], epochs: int, lr: float, wd: float, batch: int,
          drop_in: float, drop: float, patience: int, seed: int, loss: str = "ce", verbose: bool = True):
    """loss: "f1" (soft macro-F1), "ce" (cross-entropy) hoặc "ce+f1" (cộng cả hai).
    Chọn epoch tốt nhất + early stopping theo macro-F1 THẬT trên valid (hòa thì loss valid thấp hơn)."""
    rng = np.random.default_rng(seed)
    model = MLP.create([Xtr.shape[1], *hidden, N_CLASSES], rng)

    # class weight cân bằng cho CE (soft-F1 macro vốn đã cân bằng giữa các lớp)
    counts = np.bincount(ytr, minlength=N_CLASSES).astype(np.float32)
    cw = np.where(counts > 0, len(ytr) / (np.count_nonzero(counts) * np.maximum(counts, 1)), 0).astype(np.float32)

    def loss_grad(p, y):
        if loss == "ce":
            return ce_loss_grad(p, y, cw)
        if loss == "f1":
            return soft_f1_loss_grad(p, y)
        l1, g1 = ce_loss_grad(p, y, cw)
        l2, g2 = soft_f1_loss_grad(p, y)
        return l1 + l2, g1 + g2

    params = model.W + model.b
    m = [np.zeros_like(p) for p in params]
    v = [np.zeros_like(p) for p in params]
    b1, b2, eps, t = 0.9, 0.999, 1e-8, 0

    def score(X, y):
        p = model.predict_proba(X)
        pred = p.argmax(1)
        return loss_grad(p, y)[0], macro_f1(y, pred), float((pred == y).mean())

    best = ((-1.0, -np.inf), None, 0)          # (macro-F1 valid, -loss valid)
    history = []
    for ep in range(1, epochs + 1):
        idx = rng.permutation(len(Xtr))
        for s in range(0, len(idx), batch):
            bi = idx[s:s + batch]
            xb, yb = Xtr[bi], ytr[bi]
            logits, cache = model.forward(xb, drop_in, drop, rng)
            _, d = loss_grad(softmax(logits), yb)          # forward -> loss -> dLoss/dlogits
            gW, gb = model.backward(cache, d.astype(np.float32))   # backward qua các lớp
            t += 1
            for i, g in enumerate(gW + gb):                       # AdamW
                m[i] = b1 * m[i] + (1 - b1) * g
                v[i] = b2 * v[i] + (1 - b2) * g * g
                upd = lr * (m[i] / (1 - b1 ** t)) / (np.sqrt(v[i] / (1 - b2 ** t)) + eps)
                if i < len(model.W):
                    params[i] -= lr * wd * params[i]              # weight decay chỉ cho W
                params[i] -= upd.astype(np.float32)
        tr_loss, tr_f1, tr_acc = score(Xtr, ytr)
        va_loss, va_f1, va_acc = score(Xva, yva)
        history.append(dict(epoch=ep, train_loss=tr_loss, train_f1=tr_f1, train_acc=tr_acc,
                            valid_loss=va_loss, valid_f1=va_f1, valid_acc=va_acc))
        if (va_f1, -va_loss) > best[0]:
            best = ((va_f1, -va_loss), ([w.copy() for w in model.W], [b.copy() for b in model.b]), ep)
        if verbose and (ep % 10 == 0 or ep == 1):
            print(f"  epoch {ep:3d}  train loss {tr_loss:.3f} F1 {tr_f1:.3f} | "
                  f"valid loss {va_loss:.3f} F1 {va_f1:.3f} acc {va_acc:.3f}", flush=True)
        if ep - best[2] >= patience:
            if verbose:
                print(f"  early stop ở epoch {ep}; lấy lại trọng số tốt nhất ở epoch {best[2]}")
            break
    model.W, model.b = best[1]
    return model, history, best[2]


# --------------------------------------------------------------------------- đánh giá
def evaluate(y: np.ndarray, pred: np.ndarray) -> dict:
    cm = np.zeros((N_CLASSES, N_CLASSES), dtype=int)
    for a, b in zip(y, pred):
        cm[a, b] += 1
    per = {}
    for k, name in enumerate(LABELS):
        if cm[k].sum() == 0 and cm[:, k].sum() == 0:
            continue
        p = cm[k, k] / max(cm[:, k].sum(), 1)
        r = cm[k, k] / max(cm[k].sum(), 1)
        per[name] = dict(precision=round(p, 3), recall=round(r, 3),
                         f1=round(2 * p * r / max(p + r, 1e-12), 3), support=int(cm[k].sum()))
    present = [v for k, v in per.items() if v["support"] > 0]
    return dict(accuracy=round(float((y == pred).mean()), 4),
                macro_f1=round(float(np.mean([v["f1"] for v in present])), 4),
                per_class=per, confusion_matrix=cm.tolist())


def print_eval(name: str, ev: dict) -> None:
    print(f"\n[{name}] accuracy {ev['accuracy']:.3f}  macro-F1 {ev['macro_f1']:.3f}")
    for k, v in ev["per_class"].items():
        print(f"   {k:<12} precision {v['precision']:.3f}  recall {v['recall']:.3f}  "
              f"f1 {v['f1']:.3f}  (n={v['support']})")
    print("   ma trận nhầm lẫn (hàng = thật, cột = đoán):", "  ".join(LABELS))
    for k, row in enumerate(ev["confusion_matrix"]):
        print(f"   {LABELS[k]:<12} {row}")


# --------------------------------------------------------------------------- xuất C
def export_c_model(model: MLP, meta: dict, out: Path, quant: str = "int8") -> Path:
    def cf(x: float) -> str:
        s = f"{float(np.float32(x)):.9g}"
        return (s if any(ch in s for ch in ".e") else s + ".0") + "f"

    def arr(ctype: str, name: str, v: np.ndarray, fmt, per_line: int) -> str:
        v = v.ravel()
        body = ",\n".join("    " + ",".join(fmt(x) for x in v[i:i + per_line]) for i in range(0, len(v), per_line))
        return f"static const {ctype} {name}[{len(v)}] = {{\n{body}\n}};\n"

    sizes = model.sizes
    lines = [
        "/* TỰ SINH bởi MLP/mainModel.py – KHÔNG sửa tay.",
        f" * Kiến trúc: {' -> '.join(map(str, sizes))}  (ReLU ở lớp ẩn, softmax ở cuối), trọng số {quant}",
        f" * Dữ liệu: {meta.get('data')}  | preprocessor engine: {meta.get('engine')}",
        f" * Test accuracy: {meta.get('test_accuracy')}  (int8: {meta.get('test_accuracy_int8')})",
    ]
    if meta.get("engine") != "c":
        lines.append(" * CẢNH BÁO: dataset dùng engine 'opencv' (grabcut) – ESP32 KHÔNG tái tạo được đặc trưng này;"
                     "\n *           file này chỉ để thử tích hợp. Model thật: train trên dataset build bằng --engine c.")
    lines += [
        " * Chứa mảng static lớn: chỉ #include file này trong ĐÚNG 1 file .c/.cpp. */",
        "#pragma once",
        '#include "mlp_infer.h"',
        "",
        f"#define MLP_MODEL_N_INPUT       {sizes[0]}",
        f"#define MLP_MODEL_N_OUTPUT      {sizes[-1]}",
        f"#define MLP_MODEL_MAX_WIDTH     {max(sizes[1:])}",
        f"#define MLP_MODEL_PREPROC_HASH  0x{meta['preproc_hash']:08X}u   /* phải khớp I2F_PARAM_HASH */",
        "",
        f"static const char *const MLP_MODEL_LABELS[{N_CLASSES}] = {{" + ", ".join(f'"{s}"' for s in LABELS) + "};",
        "",
    ]
    layer_inits = []
    q = quantize(model) if quant == "int8" else None
    for l, (W, b) in enumerate(zip(model.W, model.b)):
        relu = int(l != len(model.W) - 1)
        if quant == "int8":
            wq, sc = q[l]
            lines.append(arr("int8_t", f"mlp_w{l}", wq, lambda x: str(int(x)), 40))
            lines.append(arr("float", f"mlp_s{l}", sc, cf, 8))
            w_q, w_f, w_s = f"mlp_w{l}", "NULL", f"mlp_s{l}"
        else:
            lines.append(arr("float", f"mlp_w{l}", W, cf, 8))
            w_q, w_f, w_s = "NULL", f"mlp_w{l}", "NULL"
        lines.append(arr("float", f"mlp_b{l}", b, cf, 8))
        layer_inits.append(f"    {{{W.shape[1]}, {W.shape[0]}, {w_q}, {w_f}, {w_s}, mlp_b{l}, {relu}}}")
    lines += [
        f"static const mlp_layer_t mlp_layers[{len(model.W)}] = {{",
        ",\n".join(layer_inits),
        "};",
        "",
        f"static const mlp_model_t MLP_MODEL = {{{len(model.W)}, mlp_layers, {sizes[0]}, {sizes[-1]}, "
        f"{max(sizes[1:])}}};",
        "",
    ]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines), encoding="utf-8")
    return out


# --------------------------------------------------------------------------- lệnh
def cmd_train(a) -> None:
    data = Path(a.data)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    tr, va, te = (load_split(data, s) for s in ("train", "valid", "test"))
    if tr is None or va is None:
        raise SystemExit(f"Cần {data}/train và {data}/valid (chạy imgToDF.py build trước)")
    conv = ImageToDataFrame.load(data / "preprocessor")
    cols = feature_cols(tr)
    Xtr, ytr = tr[cols].to_numpy(np.float32), tr["label_id"].to_numpy()
    Xva, yva = va[cols].to_numpy(np.float32), va["label_id"].to_numpy()
    if a.drop_nobox:
        keep = tr["g_found"].to_numpy() == 1
        keep |= ytr == LABELS.index("EMPTY")          # ảnh EMPTY không có hộp là đúng
        Xtr, ytr = Xtr[keep], ytr[keep]
    if a.flip_aug:
        Xtr, ytr = np.vstack([Xtr, flip_features(Xtr, conv)]), np.concatenate([ytr, ytr])
    hidden = [int(h) for h in a.hidden.split(",") if h]

    print(f"Train {len(Xtr)} mẫu (đã gồm lật ngang: {a.flip_aug}), valid {len(Xva)}, "
          f"{Xtr.shape[1]} đặc trưng, mạng {Xtr.shape[1]} -> {' -> '.join(map(str, hidden))} -> {N_CLASSES}")
    t0 = time.time()
    print(f"Loss huấn luyện: {a.loss}  | chọn epoch theo: macro-F1 trên valid")
    model, history, best_ep = train(Xtr, ytr, Xva, yva, hidden, a.epochs, a.lr, a.wd, a.batch,
                                    a.dropout_in, a.dropout, a.patience, a.seed, a.loss)
    print(f"Huấn luyện xong trong {time.time() - t0:.1f}s, epoch tốt nhất: {best_ep}")

    metrics = {"valid": evaluate(yva, model.predict_proba(Xva).argmax(1))}
    print_eval("valid", metrics["valid"])
    if te is not None:
        Xte, yte = te[cols].to_numpy(np.float32), te["label_id"].to_numpy()
        metrics["test"] = evaluate(yte, model.predict_proba(Xte).argmax(1))
        metrics["test_int8"] = evaluate(yte, predict_proba_int8(model, Xte).argmax(1))
        # mốc khắt khe: đoán hằng 1 lớp tốt nhất có thể trên chính tập test
        metrics["test_baseline_majority"] = round(float(np.bincount(yte).max() / len(yte)), 4)
        print_eval("test", metrics["test"])
        print(f"\n   test accuracy sau lượng tử hóa int8: {metrics['test_int8']['accuracy']:.3f}"
              f"  | mốc so sánh (luôn đoán lớp đông nhất của test): {metrics['test_baseline_majority']:.3f}")

    meta = dict(data=str(data), engine=conv.cfg.engine, hidden=hidden, labels=LABELS, feature_cols=cols,
                preproc_hash=preproc_fingerprint(conv), best_epoch=best_ep,
                test_accuracy=metrics.get("test", {}).get("accuracy"),
                test_accuracy_int8=metrics.get("test_int8", {}).get("accuracy"),
                train_args={k: v for k, v in vars(a).items() if k != "func"})
    model.save(out / "mlp.npz", **meta)
    (out / "metrics.json").write_text(json.dumps(dict(metrics=metrics, meta={k: v for k, v in meta.items()
                                                                            if k != "feature_cols"}),
                                                 indent=2, ensure_ascii=False), encoding="utf-8")
    pd.DataFrame(history).to_csv(out / "history.csv", index=False)
    h = export_c_model(model, meta, out / "mlp_model_data.h", a.quant)
    print(f"\nĐã lưu: {out / 'mlp.npz'}, {out / 'metrics.json'}, {out / 'history.csv'}, {h}")
    if a.export_c:
        print(f"Đã xuất model C cho firmware: {export_c_model(model, meta, Path(a.export_c), a.quant)}")
    if conv.cfg.engine != "c":
        print("LƯU Ý: dataset dùng engine 'opencv' -> ESP32 không tái tạo được đặc trưng; "
              "model thật cho ESP32 cần train trên dataset build bằng --engine c / --locate background.")


def cmd_export(a) -> None:
    model, meta = MLP.load(Path(a.model) / "mlp.npz")
    print(f"-> {export_c_model(model, meta, Path(a.out), a.quant)}")


def cmd_predict(a) -> None:
    mdir = Path(a.model)
    model, meta = MLP.load(mdir / "mlp.npz")
    conv = ImageToDataFrame.load(Path(meta["data"]) / "preprocessor")
    if preproc_fingerprint(conv) != meta["preproc_hash"]:
        raise SystemExit("Preprocessor đã thay đổi so với lúc train model -> train lại.")
    df = conv.transform(a.images)
    p = model.predict_proba(df[meta["feature_cols"]].to_numpy(np.float32))
    for path, row in zip(a.images, p):
        k = int(row.argmax())
        print(f"{LABELS[k]:<12} conf {row[k]:.3f}   " +
              " ".join(f"{n}={v:.2f}" for n, v in zip(LABELS, row)) + f"   {path}")


def main(argv=None) -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="MLP phân loại hộp + xuất model C cho ESP32")
    sub = ap.add_subparsers(dest="cmd", required=True)

    t = sub.add_parser("train")
    t.add_argument("--data", default="MLP/data")
    t.add_argument("--out", default="MLP/model")
    t.add_argument("--hidden", default="64", help="số nơ-ron các lớp ẩn, vd '64,32'")
    t.add_argument("--epochs", type=int, default=300)
    t.add_argument("--lr", type=float, default=3e-4)
    t.add_argument("--wd", type=float, default=1e-2, help="weight decay (AdamW)")
    t.add_argument("--batch", type=int, default=32)
    t.add_argument("--dropout-in", type=float, default=0.2)
    t.add_argument("--dropout", type=float, default=0.5)
    t.add_argument("--patience", type=int, default=40)
    t.add_argument("--seed", type=int, default=0)
    t.add_argument("--no-flip-aug", dest="flip_aug", action="store_false")
    t.add_argument("--drop-nobox", action="store_true", help="bỏ ảnh train không tìm thấy hộp")
    t.add_argument("--loss", default="ce", choices=["ce", "f1", "ce+f1"],
                   help="ce = cross-entropy (mặc định), f1 = soft macro-F1, ce+f1 = cộng cả hai")
    t.add_argument("--quant", default="int8", choices=["int8", "float"])
    t.add_argument("--export-c", default=None, help="ghi thêm mlp_model_data.h vào đường dẫn này")
    t.set_defaults(func=cmd_train)

    e = sub.add_parser("export-c")
    e.add_argument("--model", default="MLP/model")
    e.add_argument("-o", "--out", default="firmware/cam_edge/include/mlp_model_data.h")
    e.add_argument("--quant", default="int8", choices=["int8", "float"])
    e.set_defaults(func=cmd_export)

    p = sub.add_parser("predict")
    p.add_argument("images", nargs="+")
    p.add_argument("--model", default="MLP/model")
    p.set_defaults(func=cmd_predict)

    a = ap.parse_args(argv)
    a.func(a)


if __name__ == "__main__":
    main()
