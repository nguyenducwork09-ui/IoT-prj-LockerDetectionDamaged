"""eval_cnn.py – Đánh giá model TFLite INT8 (đúng file nạp lên ESP32) theo độ nghiêng của hộp.

    # Tập test tổng hợp: độ chính xác theo góc xoay thêm vào ảnh + theo góc xoay hộp (box_yaw_deg)
    python ML/eval_cnn.py --model ML/model_cnn_v2 --data ML/data_v2

    # Ảnh thật chụp từ tủ (thư mục <lớp>/*.jpg, tên lớp như dataset: empty_shelf / box_ok / box_damage ...)
    python ML/eval_cnn.py --model ML/model_cnn_v2 --data ML/data_v2 --images dataset_tu_that

Ảnh thật được tiền xử lý bằng đúng preprocessor của dataset (engine C = img2feat.c của ESP32).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")


def load_tflite(mdir: Path):
    import tensorflow as tf
    it = tf.lite.Interpreter(model_path=str(mdir / "box_cnn_int8.tflite"))
    it.allocate_tensors()
    ind, outd = it.get_input_details()[0], it.get_output_details()[0]

    def predict(X: np.ndarray) -> np.ndarray:
        P = np.empty((len(X), outd["shape"][-1]), np.float32)
        for k, x in enumerate(X.astype(np.float32)):
            xi = x[None]
            if ind["dtype"] == np.int8:
                s, zp = ind["quantization"]
                xi = np.clip(np.rint(xi / s + zp), -128, 127).astype(np.int8)
            it.set_tensor(ind["index"], xi)
            it.invoke()
            o = it.get_tensor(outd["index"])[0].astype(np.float32)
            if outd["dtype"] == np.int8:
                s, zp = outd["quantization"]
                o = (o - zp) * s
            P[k] = o
        return P
    return predict


def rotate(X: np.ndarray, deg: float) -> np.ndarray:
    import cv2
    if deg == 0:
        return X
    s = X.shape[1]
    M = cv2.getRotationMatrix2D((s / 2, s / 2), deg, 1.0)
    return np.stack([cv2.warpAffine(x[..., 0], M, (s, s), borderMode=cv2.BORDER_REFLECT)[..., None] for x in X])


def report(name: str, y: np.ndarray, p: np.ndarray, labels: list[str]) -> float:
    acc = float((p == y).mean())
    cm = np.zeros((len(labels), len(labels)), int)
    np.add.at(cm, (y, p), 1)
    print(f"{name:<28} acc {acc:.3f}   " + "  ".join(
        f"{labels[k]} {cm[k, k] / max(cm[k].sum(), 1):.2f}" for k in range(len(labels))))
    return acc


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="ML/model_cnn_v2")
    ap.add_argument("--data", default="ML/data_v2")
    ap.add_argument("--images", default=None, help="thư mục ảnh thật <lớp>/*.jpg")
    ap.add_argument("--meta", default="ML/dataset/metadata.csv")
    ap.add_argument("--angles", default="0,15,30,45")
    ap.add_argument("--split", default="test", help="split của --data để đánh giá: test hoặc valid")
    a = ap.parse_args()

    from cnnModel import load_split
    from imgToDF import ImageToDataFrame, LABEL_TO_ID, LABELS, scan_folder_dataset

    mdir, data = Path(a.model), Path(a.data)
    labels = json.loads((mdir / "config.json").read_text(encoding="utf-8"))["labels"]
    predict = load_tflite(mdir)

    if a.images:
        conv = ImageToDataFrame.load(data / "preprocessor")
        df = scan_folder_dataset(a.images)
        df = df[df.label_id >= 0]
        X = np.stack([conv.process(p)[0] for p in df.path])        # pixel [0,1] (img2feat.c như ESP32)
        X = np.clip(np.rint(X * 255.0), 0, 255).astype(np.uint8).reshape(len(X), conv.cfg.size, conv.cfg.size, 1)
        y = df.label_id.to_numpy()
        p = predict(X).argmax(1)
        report(f"ảnh thật ({len(X)})", y, p, labels)
        for path, yt, yp in zip(df.path, y, p):
            if yt != yp:
                print(f"  SAI: {path}  thật {LABELS[yt]} -> đoán {LABELS[yp]}")
        return

    X, y = load_split(data, a.split)
    print(f"Tập {a.split}: {len(X)} ảnh | model {mdir / 'box_cnn_int8.tflite'}\n")
    print("1) Xoay thêm cả ảnh (mô phỏng camera/hộp nghiêng trong mặt phẳng ảnh):")
    for ang in (float(v) for v in a.angles.split(",")):
        report(f"   xoay {ang:>4.0f}°", y, predict(rotate(X, ang)).argmax(1), labels)

    import pandas as pd
    paths = pd.read_parquet(data / f"{a.split}.parquet", columns=["path"]).path
    p0 = predict(X).argmax(1)
    for path, yt, yp in zip(paths, y, p0):
        if yt != yp:
            print(f"   SAI (0°): {path}  thật {LABELS[yt]} -> đoán {LABELS[yp]}")

    meta_path = Path(a.meta)
    meta = pd.read_csv(meta_path) if meta_path.exists() else None
    # chỉ dataset tổng hợp cũ mới có góc xoay hộp (cột filepath, box_yaw_deg)
    if meta is not None and {"filepath", "box_yaw_deg"} <= set(meta.columns):
        df = pd.DataFrame({"path": paths})
        meta["key"] = meta.filepath.str.replace("\\", "/")
        key = df.path.str.replace("\\", "/").str.split("dataset/").str[-1]
        yaw = key.map(dict(zip(meta.key, meta.box_yaw_deg)))
        off = ((yaw % 90) + 45) % 90 - 45                              # lệch so với mặt hộp thẳng camera
        p = predict(X).argmax(1)
        print("\n2) Theo góc xoay hộp quanh trục đứng (box_yaw_deg trong dataset, bỏ ngăn trống):")
        for lo, hi in ((0, 5), (5, 10), (10, 15), (15, 46)):
            m = (off.abs() >= lo) & (off.abs() < hi) & (y != LABEL_TO_ID["EMPTY"])
            if m.sum():
                report(f"   lệch {lo:>2}–{hi:<2}° ({int(m.sum())} ảnh)", y[m.to_numpy()], p[m.to_numpy()], labels)


if __name__ == "__main__":
    main()
