"""
cnnModel.py – CNN phân loại EMPTY / BOX_OK / BOX_DAMAGED cho LOCKER_CAM.

Mô hình : MobileNetV2 (alpha 0.35) học chuyển giao từ ImageNet, đầu vào 96x96 ẢNH XÁM
          (lớp conv đầu = tổng trọng số RGB của ImageNet -> tương đương ảnh xám nhân 3 kênh).
Dữ liệu : MLP/data/*.parquet do imgToDF.py sinh ra; ảnh hộp 96x96 uint8 được khôi phục từ cột p_*
          (bỏ chuẩn hóa bằng mean/std của preprocessor) = đúng crop_u8 mà img2feat.c trả về trên ESP32.
Loss    : cross-entropy có class weight; chọn epoch tốt nhất theo macro-F1 trên tập valid.

Backend : - train  : Keras 3 + PyTorch -> chạy GPU NVIDIA (CUDA) trên Windows
          - export : Keras 3 + TensorFlow (CPU) -> TFLite INT8 -> header C cho ESP32 (TFLite Micro)
          (TensorFlow >= 2.11 không hỗ trợ GPU trên Windows native, nên tách 2 backend;
           file trọng số .weights.h5 của Keras dùng chung được cho mọi backend.)

Ví dụ:
    python MLP/cnnModel.py train                          # train trên GPU rồi tự export
    python MLP/cnnModel.py export --export-c firmware/cam_edge/include/cnn_model_data.h
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


def use_backend(name: str) -> None:
    """Phải gọi TRƯỚC khi import keras."""
    os.environ["KERAS_BACKEND"] = name
    os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")


# --------------------------------------------------------------------------- đánh giá
# (trước đây import từ mainModel.py – model MLP cũ; nay để ngay đây để cnnModel.py tự chạy được)
def macro_f1(y: np.ndarray, pred: np.ndarray) -> float:
    """Macro-F1 (argmax) trên các lớp có mặt trong y – cùng định nghĩa với evaluate()."""
    f = []
    for c in np.unique(y):
        tp = np.sum((pred == c) & (y == c))
        den = np.sum(pred == c) + np.sum(y == c)
        f.append(2 * tp / den if den else 0.0)
    return float(np.mean(f))


def evaluate(y: np.ndarray, pred: np.ndarray) -> dict:
    from imgToDF import LABELS
    n = len(LABELS)
    cm = np.zeros((n, n), dtype=int)
    for a, b in zip(y, pred):
        cm[a, b] += 1
    per = {}
    for k, name in enumerate(LABELS):
        if cm[k].sum() == 0 and cm[:, k].sum() == 0:
            continue
        p = cm[k, k] / max(cm[:, k].sum(), 1)
        r = cm[k, k] / max(cm[k].sum(), 1)
        per[name] = dict(precision=round(float(p), 3), recall=round(float(r), 3),
                         f1=round(float(2 * p * r / max(p + r, 1e-12)), 3), support=int(cm[k].sum()))
    present = [v for v in per.values() if v["support"] > 0]
    return dict(accuracy=round(float((y == pred).mean()), 4),
                macro_f1=round(float(np.mean([v["f1"] for v in present])), 4),
                per_class=per, confusion_matrix=cm.tolist())


def print_eval(name: str, ev: dict) -> None:
    from imgToDF import LABELS
    print(f"\n[{name}] accuracy {ev['accuracy']:.3f}  macro-F1 {ev['macro_f1']:.3f}")
    for k, v in ev["per_class"].items():
        print(f"   {k:<12} precision {v['precision']:.3f}  recall {v['recall']:.3f}  "
              f"f1 {v['f1']:.3f}  (n={v['support']})")
    print("   ma trận nhầm lẫn (hàng = thật, cột = đoán):", "  ".join(LABELS))
    for k, row in enumerate(ev["confusion_matrix"]):
        print(f"   {LABELS[k]:<12} {row}")


# --------------------------------------------------------------------------- dữ liệu
def load_split(data: Path, split: str):
    """-> (ảnh uint8 (N, S, S, 1), nhãn (N,)) hoặc None nếu không có split."""
    from imgToDF import ImageToDataFrame, load_df
    p = next((data / f"{split}{e}" for e in (".parquet", ".pkl") if (data / f"{split}{e}").exists()), None)
    if p is None:
        return None
    conv = ImageToDataFrame.load(data / "preprocessor")
    if not conv.cfg.grayscale:
        raise SystemExit("cnnModel cần dataset ảnh xám")
    df = load_df(p)
    P = df[[c for c in df.columns if c.startswith("p_")]].to_numpy(np.float32)
    mode = conv.cfg.standardize
    if mode in ("per_pixel", "global"):
        P = P * conv.std_ + conv.mean_
    elif mode == "per_image":
        raise SystemExit("standardize=per_image không khôi phục được ảnh gốc; build lại dataset với chế độ khác")
    s = conv.cfg.size
    img = np.clip(np.rint(P * 255.0), 0, 255).astype(np.uint8).reshape(-1, s, s, 1)
    return img, df["label_id"].to_numpy().astype(np.int64)


# --------------------------------------------------------------------------- mô hình
def build_core(size: int, alpha: float, n_classes: int, dropout: float, imagenet: bool):
    """Model xuất ra ESP32: ảnh xám 0..255 (float) -> xác suất n_classes."""
    import keras
    from keras import layers

    base = keras.applications.MobileNetV2(input_shape=(size, size, 1), alpha=alpha,
                                          include_top=False, weights=None)
    if imagenet:
        rgb = keras.applications.MobileNetV2(input_shape=(size, size, 3), alpha=alpha,
                                             include_top=False, weights="imagenet")
        for l1, l3 in zip(base.layers, rgb.layers):
            w = l3.get_weights()
            if w and w[0].ndim == 4 and w[0].shape[2] == 3 and l1.get_weights()[0].shape[2] == 1:
                w[0] = w[0].sum(axis=2, keepdims=True)   # conv đầu: RGB -> xám
            if w:
                l1.set_weights(w)
        del rgb
    inp = keras.Input((size, size, 1), name="image")
    x = layers.Rescaling(1 / 127.5, offset=-1.0, name="to_pm1")(inp)   # chuẩn hóa của MobileNetV2
    x = base(x)
    x = layers.GlobalAveragePooling2D(name="gap")(x)
    x = layers.Dropout(dropout, name="drop")(x)
    out = layers.Dense(n_classes, activation="softmax", name="probs")(x)
    return keras.Model(inp, out, name="box_cnn"), base


def gpu_augment(x):
    """Tăng cường dữ liệu trên GPU cho cả batch (torch): lật ngang, xoay ±25°, zoom 0.9–1.15,
    dịch ±8%, độ tương phản ×0.7–1.3, độ sáng ±25%. x: tensor (B, H, W, 1) giá trị 0..255.
    Chỉ dùng khi train – không nằm trong model xuất ra ESP32.
    (keras.layers.Random* trên backend torch chậm ~365 ms/batch, nghẽn GPU; bản này ~1 ms.)"""
    import math
    import torch
    import torch.nn.functional as F
    B, dev = x.shape[0], x.device
    u = lambda *s: torch.rand(*s, device=dev)
    xc = x.permute(0, 3, 1, 2)                                   # NHWC -> NCHW
    ang = (u(B) * 2 - 1) * math.radians(25)
    inv_zoom = 1.0 / (u(B) * 0.25 + 0.9)
    flip = torch.where(u(B) < 0.5, -1.0, 1.0)
    cos, sin = torch.cos(ang) * inv_zoom, torch.sin(ang) * inv_zoom
    tx, ty = (u(B) * 2 - 1) * 0.16, (u(B) * 2 - 1) * 0.16      # 8% cạnh ảnh (toạ độ chuẩn hóa [-1,1])
    theta = torch.stack([torch.stack([cos * flip, -sin, tx], 1),
                         torch.stack([sin * flip, cos, ty], 1)], 1)
    grid = F.affine_grid(theta, list(xc.shape), align_corners=False)
    xc = F.grid_sample(xc, grid, mode="bilinear", padding_mode="reflection", align_corners=False)
    m = xc.mean((2, 3), keepdim=True)
    xc = (xc - m) * (u(B, 1, 1, 1) * 0.6 + 0.7) + m + (u(B, 1, 1, 1) * 2 - 1) * 0.25 * 255
    return xc.clamp(0, 255).permute(0, 2, 3, 1).contiguous()


# --------------------------------------------------------------------------- train (backend torch / GPU)
def cmd_train(a) -> None:
    use_backend("torch")
    import keras
    import torch
    from imgToDF import LABELS, ImageToDataFrame, preproc_fingerprint

    dev = torch.cuda.get_device_name(0) if torch.cuda.is_available() else None
    print(f"Keras {keras.__version__} backend={keras.backend.backend()} | torch {torch.__version__} | "
          f"GPU: {dev or 'KHÔNG CÓ – đang chạy CPU'}")
    if dev is None and not a.allow_cpu:
        raise SystemExit("Không thấy GPU CUDA. Kiểm tra driver NVIDIA / bản torch +cuXXX, hoặc thêm --allow-cpu.")
    keras.utils.set_random_seed(a.seed)

    data, out = Path(a.data), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    tr, va, te = (load_split(data, s) for s in ("train", "valid", "test"))
    if tr is None or va is None:
        raise SystemExit(f"Cần {data}/train và {data}/valid (chạy imgToDF.py build trước)")
    (Xtr, ytr), (Xva, yva) = tr, va
    Xtr, Xva = Xtr.astype(np.float32), Xva.astype(np.float32)
    size = Xtr.shape[1]
    n_cls = len(LABELS)
    counts = np.bincount(ytr, minlength=n_cls)
    # Keras cần trọng số cho MỌI lớp; lớp không có mẫu (vd EMPTY) để 1.0 – không ảnh hưởng
    cw = {k: float(len(ytr) / (np.count_nonzero(counts) * counts[k])) if counts[k] else 1.0 for k in range(n_cls)}
    print(f"train {len(Xtr)} | valid {len(Xva)} | ảnh {size}x{size} xám | class weight {cw}")

    core, base = build_core(size, a.alpha, n_cls, a.dropout, imagenet=True)
    torch.backends.cudnn.benchmark = True
    dev_t = "cuda" if dev else "cpu"
    Xtr_t = torch.tensor(Xtr, device=dev_t)                    # ~128 MB, nằm sẵn trên GPU
    cw_arr = np.array([cw[k] for k in range(n_cls)], np.float32)
    rng = np.random.default_rng(a.seed)
    hist, best = [], {"f1": -1.0, "epoch": 0, "weights": None}

    def valid_scores():
        p = core.predict(Xva, batch_size=256, verbose=0)
        loss = float(-(cw_arr[yva] * np.log(p[np.arange(len(yva)), yva] + 1e-7)).sum() / cw_arr[yva].sum())
        return loss, macro_f1(yva, p.argmax(1)), float((p.argmax(1) == yva).mean())

    def run_phase(phase: str, epochs: int, patience: int, lr: float) -> None:
        """Vòng train thủ công: augment trên GPU -> train_on_batch (CE có class weight).
        Chọn epoch theo macro-F1 valid; dừng sớm nếu không cải thiện sau `patience` epoch."""
        core.compile(optimizer=keras.optimizers.Adam(lr), loss="sparse_categorical_crossentropy",
                     metrics=["accuracy"])
        wait = 0
        for _ in range(epochs):
            t1, perm, losses, accs = time.time(), rng.permutation(len(Xtr)), [], []
            for s in range(0, len(perm), a.batch):
                bi = perm[s:s + a.batch]
                xb = gpu_augment(Xtr_t[torch.as_tensor(bi, device=dev_t)])
                r = core.train_on_batch(xb, ytr[bi], sample_weight=cw_arr[ytr[bi]], return_dict=True)
                losses.append(float(r["loss"]))
                accs.append(float(r["accuracy"]))
            vl, vf1, vacc = valid_scores()
            hist.append(dict(phase=phase, epoch=len(hist) + 1, loss=np.mean(losses), accuracy=np.mean(accs),
                             val_loss=vl, val_accuracy=vacc, val_macro_f1=vf1, seconds=time.time() - t1))
            mark = ""
            if vf1 > best["f1"]:
                best.update(f1=vf1, epoch=len(hist), weights=core.get_weights())
                wait, mark = 0, "  *"
            else:
                wait += 1
            print(f"  [{phase:<8}] epoch {len(hist):3d}  loss {np.mean(losses):.3f} acc {np.mean(accs):.3f} | "
                  f"valid loss {vl:.3f} acc {vacc:.3f} F1 {vf1:.3f} | {time.time() - t1:.1f}s{mark}", flush=True)
            if wait >= patience:
                print(f"  dừng sớm: {patience} epoch không cải thiện F1 valid", flush=True)
                break

    t0 = time.time()
    # Pha 1: đóng băng backbone, chỉ học đầu phân loại
    base.trainable = False
    run_phase("head", a.epochs_head, a.epochs_head, a.lr_head)
    # Pha 2: mở toàn bộ backbone (giữ BatchNorm ở chế độ suy luận – an toàn với dữ liệu nhỏ)
    base.trainable = True
    for layer in base.layers:
        if isinstance(layer, keras.layers.BatchNormalization):
            layer.trainable = False
    run_phase("finetune", a.epochs_ft, a.patience, a.lr_ft)
    core.set_weights(best["weights"])
    print(f"Huấn luyện xong trong {time.time() - t0:.0f}s, epoch tốt nhất {best['epoch']} (valid F1 {best['f1']:.3f})")

    metrics = {"valid": evaluate(yva, core.predict(Xva, batch_size=256, verbose=0).argmax(1))}
    print_eval("valid (float)", metrics["valid"])
    if te is not None:
        Xte, yte = te
        metrics["test"] = evaluate(yte, core.predict(Xte.astype(np.float32), batch_size=256, verbose=0).argmax(1))
        metrics["test_baseline_majority"] = round(float(np.bincount(yte).max() / len(yte)), 4)
        print_eval("test (float)", metrics["test"])
        print(f"   mốc so sánh (luôn đoán lớp đông nhất của test): {metrics['test_baseline_majority']:.3f}")

    core.save_weights(out / "cnn.weights.h5")
    conv = ImageToDataFrame.load(data / "preprocessor")
    cfg = dict(data=str(data), size=size, alpha=a.alpha, dropout=a.dropout, labels=LABELS,
               engine=conv.cfg.engine, preproc_hash=preproc_fingerprint(conv), best_epoch=best["epoch"],
               gpu=dev, train_args={k: v for k, v in vars(a).items() if k != "func"})
    (out / "config.json").write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
    (out / "metrics.json").write_text(json.dumps(metrics, indent=2, ensure_ascii=False), encoding="utf-8")
    import pandas as pd
    pd.DataFrame(hist).to_csv(out / "history.csv", index=False)
    print(f"\nĐã lưu: {out / 'cnn.weights.h5'}, config.json, metrics.json, history.csv")

    if not a.no_export:   # export chạy ở process riêng vì cần backend TensorFlow
        cmd = [sys.executable, str(Path(__file__).resolve()), "export", "--model", str(out),
               "--float-layers", str(a.float_layers)]
        if a.export_c:
            cmd += ["--export-c", a.export_c]
        if a.deploy:
            cmd += ["--deploy", a.deploy]
        print("\n>>> Export TFLite INT8 (backend TensorFlow):", flush=True)
        subprocess.run(cmd, check=True, env={**os.environ, "KERAS_BACKEND": "tensorflow"})


# --------------------------------------------------------------------------- export (backend tensorflow)
def cmd_export(a) -> None:
    use_backend("tensorflow")
    import tensorflow as tf

    mdir = Path(a.model)
    cfg = json.loads((mdir / "config.json").read_text(encoding="utf-8"))
    size, labels = cfg["size"], cfg["labels"]
    core, _ = build_core(size, cfg["alpha"], len(labels), cfg["dropout"], imagenet=False)
    core.load_weights(mdir / "cnn.weights.h5")

    data = Path(cfg["data"])
    Xtr, _ = load_split(data, "train")
    rng = np.random.default_rng(0)
    rep = Xtr[rng.choice(len(Xtr), min(400, len(Xtr)), replace=False)].astype(np.float32)

    def representative():
        for x in rep:
            yield [x[None]]

    # SavedModel với đầu vào cố định [1, S, S, 1] (TFLite Micro cần shape tĩnh); trọng số được đóng băng
    import keras
    sm_dir = mdir / "saved_model"
    arch = keras.export.ExportArchive()
    arch.track(core)
    arch.add_endpoint(name="serve", fn=lambda x: core(x, training=False),
                      input_signature=[tf.TensorSpec([1, size, size, 1], tf.float32, name="image")])
    arch.write_out(str(sm_dir), verbose=False)

    def make_conv():
        c = tf.lite.TFLiteConverter.from_saved_model(str(sm_dir))
        c.optimizations = [tf.lite.Optimize.DEFAULT]
        c.representative_dataset = representative
        return c

    float_layers: list[str] = []
    if a.float_layers > 0:
        # Lượng tử hóa CHỌN LỌC: đo sai số int8 từng lớp, giữ float k lớp tệ nhất
        # (MobileNetV2: các depthwise conv đầu mạng mất chính xác nặng khi int8).
        # Đầu vào/ra của model khi đó là float32 (QUANTIZE/DEQUANTIZE nằm trong model).
        import csv
        import io
        dbg = tf.lite.experimental.QuantizationDebugger(converter=make_conv(), debug_dataset=representative)
        dbg.run()
        buf = io.StringIO()
        dbg.layer_statistics_dump(buf)
        buf.seek(0)
        rows = sorted(csv.DictReader(buf), key=lambda r: -np.sqrt(float(r["mean_squared_error"])) / float(r["scale"]))
        float_layers = [r["tensor_name"] for r in rows[:a.float_layers]]
        for r in rows[:a.float_layers]:
            print(f"  giữ float: {r['op_name']:<18} rmse/scale "
                  f"{np.sqrt(float(r['mean_squared_error'])) / float(r['scale']):.2f}  {r['tensor_name'][:70]}")
        opts = tf.lite.experimental.QuantizationDebugOptions(denylisted_nodes=float_layers)
        tfl = tf.lite.experimental.QuantizationDebugger(converter=make_conv(), debug_dataset=representative,
                                                        debug_options=opts).get_nondebug_quantized_model()
    else:
        conv = make_conv()
        conv.target_spec.supported_ops = [tf.lite.OpsSet.TFLITE_BUILTINS_INT8]
        conv.inference_input_type = tf.int8
        conv.inference_output_type = tf.int8
        tfl = conv.convert()
    (mdir / "box_cnn_int8.tflite").write_bytes(tfl)

    # Kernel tham chiếu (không XNNPACK) – gần với TFLite Micro trên ESP32
    it = tf.lite.Interpreter(model_content=tfl,
                             experimental_op_resolver_type=tf.lite.experimental.OpResolverType.BUILTIN_REF)
    it.allocate_tensors()
    ind, outd = it.get_input_details()[0], it.get_output_details()[0]
    in_s, in_zp = ind["quantization"] if ind["dtype"] == np.int8 else (1.0, 0)
    out_s, out_zp = outd["quantization"] if outd["dtype"] == np.int8 else (1.0, 0)
    ops = sorted({o["op_name"] for o in it._get_ops_details()})
    io_types = (np.dtype(ind["dtype"]).name, np.dtype(outd["dtype"]).name)
    print(f"TFLite: {len(tfl) / 1024:.0f} KB | input {io_types[0]} (scale {in_s:.6g} zp {in_zp}) | "
          f"output {io_types[1]} | float {len(float_layers)} lớp | ops: {', '.join(ops)}")

    def predict_int8(X):
        P = np.empty((len(X), len(labels)), np.float32)
        for k, x in enumerate(X.astype(np.float32)):
            xi = x[None]
            if ind["dtype"] == np.int8:
                xi = np.clip(np.rint(xi / in_s + in_zp), -128, 127).astype(np.int8)
            it.set_tensor(ind["index"], xi)
            it.invoke()
            P[k] = (it.get_tensor(outd["index"])[0].astype(np.float32) - out_zp) * out_s
        return P

    metrics = json.loads((mdir / "metrics.json").read_text(encoding="utf-8"))
    for split in ("valid", "test"):
        d = load_split(data, split)
        if d is None:
            continue
        X, y = d
        ev = evaluate(y, predict_int8(X).argmax(1))
        metrics[f"{split}_int8"] = ev
        print_eval(f"{split} (TFLite INT8)", ev)
    (mdir / "metrics.json").write_text(json.dumps(metrics, indent=2, ensure_ascii=False), encoding="utf-8")

    info = dict(ops=ops, inq=(in_s, in_zp), outq=(out_s, out_zp), io=io_types, float_layers=float_layers)
    header = write_c_header(tfl, cfg, info, mdir / "cnn_model_data.h")
    meta = write_meta(cfg, info, metrics, mdir / "model.meta")
    print(f"\nĐã lưu: {mdir / 'box_cnn_int8.tflite'}, {meta}, {header}")
    if a.export_c:
        print(f"Đã xuất cho firmware: {write_c_header(tfl, cfg, info, Path(a.export_c))}")
    if a.deploy:   # model nằm trên LittleFS, KHÔNG nằm trong firmware
        import shutil
        dst = Path(a.deploy)
        dst.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(mdir / "box_cnn_int8.tflite", dst / "model.tflite")
        shutil.copyfile(meta, dst / "model.meta")
        print(f"Đã chép model.tflite + model.meta vào {dst}  ->  nạp lên board: "
              f"cd firmware/cam_edge && pio run -t uploadfs")
    if cfg.get("engine") != "c":
        print("LƯU Ý: dataset dùng engine 'opencv' (grabcut) -> ESP32 không cắt hộp giống hệt lúc train; "
              "model thật cho ESP32 cần dataset build bằng --engine c / --locate background.")


def write_meta(cfg: dict, info: dict, metrics: dict, path: Path) -> Path:
    """model.meta: file text 'key=value' đi kèm model.tflite trên LittleFS (cnn_infer đọc lúc nạp)."""
    acc = (metrics.get("test_int8") or metrics.get("valid_int8") or {}).get("accuracy")
    lines = [
        "# TỰ SINH bởi MLP/cnnModel.py export – đi kèm model.tflite",
        f"version={time.strftime('%Y%m%d-%H%M%S')}",
        f"labels={','.join(cfg['labels'])}",
        f"preproc_hash=0x{cfg['preproc_hash']:08X}",
        f"input_size={cfg['size']}",
        f"input_type={info['io'][0]}",
        f"engine={cfg.get('engine')}",
        f"float_layers={len(info['float_layers'])}",
        f"test_accuracy={acc}",
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def write_c_header(tfl: bytes, cfg: dict, info: dict, path: Path) -> Path:
    body = ",\n".join("    " + ",".join(f"0x{b:02x}" for b in tfl[i:i + 20]) for i in range(0, len(tfl), 20))
    warn = ("" if cfg.get("engine") == "c" else
            " * CẢNH BÁO: dataset dùng engine 'opencv' (grabcut) – ESP32 không cắt hộp y hệt; chỉ để thử tích hợp.\n")
    (in_s, in_zp), (out_s, out_zp), (in_t, out_t) = info["inq"], info["outq"], info["io"]
    in_int8, out_int8 = int(in_t == "int8"), int(out_t == "int8")
    fl = "".join(f" *   - {n[:110]}\n" for n in info["float_layers"])

    def cf(x: float) -> str:   # literal float C hợp lệ: 1 -> "1.0f" ("1f" là lỗi cú pháp C)
        s = f"{float(x):.9g}"
        return (s if any(ch in s for ch in ".e") else s + ".0") + "f"
    in_s, out_s = cf(in_s), cf(out_s)
    txt = f"""/* TỰ SINH bởi MLP/cnnModel.py export – KHÔNG sửa tay.
 * MobileNetV2 alpha={cfg['alpha']} | đầu vào {cfg['size']}x{cfg['size']}x1 xám ({in_t}) | {len(tfl)} byte | TFLite INT8
 * Dữ liệu: {cfg['data']} | epoch tốt nhất {cfg['best_epoch']}
{warn} * Ops cần đăng ký trong tflite::MicroMutableOpResolver: {', '.join(info['ops'])}
 * {len(info['float_layers'])} lớp giữ float (sai số int8 lớn nhất), còn lại int8:
{fl} * Đầu vào: ảnh hộp uint8 (crop_u8 của i2f_extract), giá trị 0..255
 *   - CNN_MODEL_INPUT_IS_INT8 = 0: ghi thẳng float (0..255) vào tensor input
 *   - CNN_MODEL_INPUT_IS_INT8 = 1: q = round(u8 / CNN_MODEL_INPUT_SCALE) + CNN_MODEL_INPUT_ZERO_POINT
 * Đầu ra : xác suất 3 lớp (float, hoặc (q - ZERO_POINT) * SCALE nếu int8)
 * Chứa mảng static lớn: chỉ #include file này trong ĐÚNG 1 file .c/.cpp. */
#pragma once
#include <stdint.h>

#define CNN_MODEL_INPUT_SIZE        {cfg['size']}
#define CNN_MODEL_INPUT_CHANNELS    1
#define CNN_MODEL_N_OUTPUT          {len(cfg['labels'])}
#define CNN_MODEL_INPUT_IS_INT8     {in_int8}
#define CNN_MODEL_OUTPUT_IS_INT8    {out_int8}
#define CNN_MODEL_INPUT_SCALE       {in_s}
#define CNN_MODEL_INPUT_ZERO_POINT  ({in_zp})
#define CNN_MODEL_OUTPUT_SCALE      {out_s}
#define CNN_MODEL_OUTPUT_ZERO_POINT ({out_zp})
#define CNN_MODEL_PREPROC_HASH      0x{cfg['preproc_hash']:08X}u   /* phải khớp I2F_PARAM_HASH */

static const char *const CNN_MODEL_LABELS[{len(cfg['labels'])}] = {{{', '.join(f'"{s}"' for s in cfg['labels'])}}};

static const unsigned int cnn_model_tflite_len = {len(tfl)};
static const unsigned char cnn_model_tflite[] __attribute__((aligned(16))) = {{
{body}
}};
"""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(txt, encoding="utf-8")
    return path


# --------------------------------------------------------------------------- CLI
def main(argv=None) -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="CNN MobileNetV2 phân loại hộp + xuất TFLite INT8 cho ESP32")
    sub = ap.add_subparsers(dest="cmd", required=True)

    t = sub.add_parser("train", help="train trên GPU (Keras + PyTorch) rồi tự export")
    t.add_argument("--data", default="MLP/data")
    t.add_argument("--out", default="MLP/model_cnn")
    t.add_argument("--alpha", type=float, default=0.35, choices=[0.35, 0.5, 0.75, 1.0])
    t.add_argument("--dropout", type=float, default=0.3)
    t.add_argument("--batch", type=int, default=64)
    t.add_argument("--epochs-head", type=int, default=10)
    t.add_argument("--epochs-ft", type=int, default=60)
    t.add_argument("--patience", type=int, default=12)
    t.add_argument("--lr-head", type=float, default=1e-3)
    t.add_argument("--lr-ft", type=float, default=1e-4)
    t.add_argument("--seed", type=int, default=0)
    t.add_argument("--allow-cpu", action="store_true")
    t.add_argument("--no-export", action="store_true")
    t.add_argument("--export-c", default=None, help="ghi thêm cnn_model_data.h vào đường dẫn này")
    t.add_argument("--float-layers", type=int, default=2,
                   help="số lớp có sai số int8 lớn nhất được giữ float (0 = int8 hoàn toàn)")
    t.add_argument("--deploy", default=None,
                   help="chép model.tflite + model.meta vào thư mục này (vd firmware/cam_edge/data)")
    t.set_defaults(func=cmd_train)

    e = sub.add_parser("export", help="TFLite INT8 + header C (backend TensorFlow)")
    e.add_argument("--model", default="MLP/model_cnn")
    e.add_argument("--export-c", default=None)
    e.add_argument("--float-layers", type=int, default=2,
                   help="số lớp có sai số int8 lớn nhất được giữ float (0 = int8 hoàn toàn); "
                        "chọn theo valid: k=2 nâng valid acc 0.780 -> 0.810")
    e.add_argument("--deploy", default=None,
                   help="chép model.tflite + model.meta vào thư mục này (vd firmware/cam_edge/data)")
    e.set_defaults(func=cmd_export)

    a = ap.parse_args(argv)
    a.func(a)


if __name__ == "__main__":
    main()
