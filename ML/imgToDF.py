"""
imgToDF.py – Chuyển ảnh (dataset hoặc frame từ ESP32-S3-CAM OV3660) sang pandas DataFrame
đã chuẩn hóa, sẵn sàng cho mô hình học máy (MLP, ...).

Pipeline (giống hệt nhau khi huấn luyện và khi suy luận):
    ảnh (đường dẫn / JPEG bytes / ndarray)
      -> sửa hướng cảm biến (vflip / hmirror của OV3660)
      -> cắt ROI ngăn tủ (tọa độ chuẩn hóa [0,1] -> không phụ thuộc độ phân giải)
      -> ĐỊNH VỊ HỘP trong ROI:
            "background": so với ảnh ngăn trống tham chiếu (camera cố định trong tủ – chính xác nhất)
            "grabcut"   : tách tiền cảnh tự động, không cần ảnh tham chiếu (dùng cho dataset ảnh mạng)
            "none"      : bỏ qua, dùng cả ROI
      -> cắt theo khung hộp (+ lề) => GỐC TỌA ĐỘ = TÂM HỘP, x,y ∈ [-1,1] trải theo kích thước hộp
      -> đổi kích thước về size x size (mặc định 96x96 xám như đặc tả TinyML)
      -> scale [0,1] -> z-score (thống kê fit CHỈ trên tập train)
      -> DataFrame: [meta] + [g_* hình học hộp] + [p_* pixel]

Đặc trưng hình học hộp g_* (đã chuẩn hóa sẵn, so với ROI, gốc tại TÂM ROI, trục y hướng lên):
    g_found  1 nếu tìm thấy hộp, 0 nếu không (chế độ "background": 0 ≈ ngăn trống / EMPTY)
    g_cx,g_cy tâm hộp ∈ [-1,1]
    g_w,g_h  bề rộng/cao hộp ∈ (0,1] (tỉ lệ so với ROI)
    g_area   diện tích vùng hộp / diện tích ROI ∈ [0,1]
    g_fill   diện tích vùng hộp / diện tích khung bao ∈ [0,1] (hộp móp, rách -> thường thấp hơn)
    g_aspect log(w/h) của khung bao, 0 = vuông
    g_angle  góc trục chính (moment bậc 2) / 45° ∈ [-1,1)

Hai engine:
    "opencv" (mặc định): grabcut/none, xám hoặc RGB – dùng trên Gateway/PC.
    "c"               : gọi đúng file firmware/cam_edge/lib/img2feat/src/img2feat.c (qua ctypes) –
                        đặc trưng GIỐNG HỆT trên ESP32. Bắt buộc cho locate="background" và cho export-c.

Ví dụ:
    # Tạo dataset từ thư mục Roboflow
    python MLP/imgToDF.py build "MLP/Damaged Package Detection.v2i.folder" -o MLP/data

    # Xem thử khung hộp phát hiện được
    python MLP/imgToDF.py preview "MLP/Damaged Package Detection.v2i.folder/train" -o preview.jpg

    # Tủ thật: chụp 1 ảnh ngăn trống làm nền tham chiếu (tự dùng engine C)
    python MLP/imgToDF.py build dataset_tu -o MLP/data_esp --locate background --background empty_bay1.jpg

    # Sinh header tham số (config + mean/std) cho firmware ESP32
    python MLP/imgToDF.py export-c -p MLP/data_esp/preprocessor -o firmware/cam_edge/include/img2feat_params.h

    # Suy luận frame trên Gateway
    from imgToDF import ImageToDataFrame
    conv = ImageToDataFrame.load("MLP/data/preprocessor")
    row = conv.transform([jpeg_bytes])       # DataFrame 1 hàng
"""

from __future__ import annotations

import argparse
import ctypes
import json
import os
import random
import shutil
import subprocess
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Iterable, Sequence, Union

import cv2
import numpy as np
import pandas as pd

ImageSource = Union[str, Path, bytes, bytearray, np.ndarray]

IMG_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}

# Nhãn thống nhất với firmware (tinyml.cpp): EMPTY / BOX_OK / BOX_DAMAGED
LABELS = ["EMPTY", "BOX_OK", "BOX_DAMAGED"]
LABEL_TO_ID = {name: i for i, name in enumerate(LABELS)}
# Ánh xạ tên thư mục của dataset -> nhãn dự án
FOLDER_TO_LABEL = {
    "empty": "EMPTY",
    "empty_shelf": "EMPTY",       # ML/dataset (gen_box_dataset.py)
    "intact": "BOX_OK",
    "ok": "BOX_OK",
    "box_ok": "BOX_OK",
    "damaged": "BOX_DAMAGED",
    "damage": "BOX_DAMAGED",
    "box_damaged": "BOX_DAMAGED",
    "box_damage": "BOX_DAMAGED",  # ML/dataset (gen_box_dataset.py)
}

META_COLS = ["path", "split", "label", "label_id"]
GEOM_COLS = ["g_found", "g_cx", "g_cy", "g_w", "g_h", "g_area", "g_fill", "g_aspect", "g_angle"]


# --------------------------------------------------------------------------- cấu hình
@dataclass
class PreprocessConfig:
    size: int = 96                      # cạnh ảnh đầu ra (vuông)
    grayscale: bool = True              # True -> 1 kênh; False -> 3 kênh RGB
    vflip: bool = False                 # lật dọc (OV3660 thường lắp ngược -> set True nếu cần)
    hmirror: bool = False               # lật ngang
    # ROI ngăn tủ (x, y, w, h) chuẩn hóa [0,1] so với khung hình gốc, gốc ở góc trên-trái.
    # None = dùng cả ảnh. Ví dụ ROI ngăn 1 nửa trái: (0.0, 0.0, 0.5, 1.0)
    roi: tuple[float, float, float, float] | None = None
    # Định vị hộp: "grabcut" | "background" | "none"
    locate: str = "grabcut"
    box_margin: float = 0.05            # lề thêm quanh khung hộp (tỉ lệ theo kích thước hộp)
    min_box_area: float = 0.02          # vùng nhỏ hơn tỉ lệ này của ROI -> coi như không có hộp
    bg_threshold: float = 40.0          # ngưỡng |dR|+|dG|+|dB| so với ảnh nền (chế độ "background")
    # Cách đưa vùng hộp về size x size:
    # "stretch": kéo giãn (tỉ lệ hộp đã có ở g_aspect) | "center_crop" | "letterbox": giữ tỉ lệ, đệm đen
    resize_mode: str = "stretch"
    # "per_pixel": z-score từng pixel | "global": 1 mean/std chung | "per_image": z-score theo từng ảnh
    # | "none": chỉ scale về [0,1]
    standardize: str = "per_pixel"
    # "opencv" | "c" (= y hệt ESP32). locate="background" luôn chạy bằng engine "c".
    engine: str = "opencv"

    def __post_init__(self):
        if self.locate not in {"grabcut", "background", "none"}:
            raise ValueError(f"locate không hợp lệ: {self.locate}")
        if self.engine not in {"opencv", "c"}:
            raise ValueError(f"engine không hợp lệ: {self.engine}")
        if self.locate == "background":
            self.engine = "c"
        if self.engine == "c":
            if self.locate == "grabcut":
                raise ValueError("engine 'c' (ESP32) không có grabcut; dùng --locate background hoặc none")
            if not self.grayscale:
                raise ValueError("engine 'c' (ESP32) chỉ hỗ trợ ảnh xám")
            if not 1 <= self.size <= 256:
                raise ValueError("engine 'c' yêu cầu size trong [1, 256]")
        if self.resize_mode not in {"stretch", "center_crop", "letterbox"}:
            raise ValueError(f"resize_mode không hợp lệ: {self.resize_mode}")
        if self.standardize not in {"per_pixel", "global", "per_image", "none"}:
            raise ValueError(f"standardize không hợp lệ: {self.standardize}")
        if self.roi is not None:
            x, y, w, h = map(float, self.roi)
            if not (0 <= x < 1 and 0 <= y < 1 and 0 < w <= 1 - x + 1e-9 and 0 < h <= 1 - y + 1e-9):
                raise ValueError(f"ROI phải nằm trong [0,1]: {self.roi}")
            self.roi = (x, y, w, h)

    @property
    def channels(self) -> int:
        return 1 if self.grayscale else 3

    @property
    def n_pixels(self) -> int:
        return self.size * self.size * self.channels


# --------------------------------------------------------------------------- đọc ảnh & ROI
def load_image(src: ImageSource) -> np.ndarray:
    """Đọc ảnh thành mảng BGR uint8. Nhận đường dẫn, JPEG/PNG bytes (từ /capture) hoặc ndarray."""
    if isinstance(src, np.ndarray):
        img = src
        if img.ndim == 2:
            img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
        return img.astype(np.uint8, copy=False)

    if isinstance(src, (bytes, bytearray)):
        buf = np.frombuffer(src, dtype=np.uint8)
    else:
        # np.fromfile + imdecode để đọc được đường dẫn có ký tự Unicode trên Windows
        buf = np.fromfile(str(src), dtype=np.uint8)
    img = cv2.imdecode(buf, cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError(f"Không giải mã được ảnh: {src if not isinstance(src, (bytes, bytearray)) else '<bytes>'}")
    return img


def _crop_roi(img: np.ndarray, roi: tuple[float, float, float, float]) -> np.ndarray:
    h, w = img.shape[:2]
    x0, y0 = int(round(roi[0] * w)), int(round(roi[1] * h))
    x1, y1 = int(round((roi[0] + roi[2]) * w)), int(round((roi[1] + roi[3]) * h))
    x1, y1 = max(x1, x0 + 1), max(y1, y0 + 1)
    return img[y0:y1, x0:x1]


def roi_image(src: ImageSource, cfg: PreprocessConfig) -> np.ndarray:
    """Ảnh -> vùng ROI ngăn tủ (BGR), đã sửa hướng cảm biến."""
    img = load_image(src)
    if cfg.vflip and cfg.hmirror:
        img = cv2.flip(img, -1)
    elif cfg.vflip:
        img = cv2.flip(img, 0)
    elif cfg.hmirror:
        img = cv2.flip(img, 1)
    if cfg.roi is not None:
        img = _crop_roi(img, cfg.roi)
    return img


# --------------------------------------------------------------------------- định vị hộp
@dataclass
class BoxLocation:
    """Khung hộp trong ảnh ROI (pixel, gốc góc trên-trái) + thông tin hình dạng."""
    found: bool
    x0: int
    y0: int
    x1: int
    y1: int
    area: float = 0.0     # diện tích mask / diện tích ROI
    fill: float = 0.0     # diện tích mask / diện tích khung bao
    angle: float = 0.0    # độ, [-45, 45)

    def features(self, roi_w: int, roi_h: int) -> np.ndarray:
        """Đặc trưng hình học chuẩn hóa (thứ tự GEOM_COLS); gốc tại tâm ROI, y hướng lên."""
        if not self.found:
            return np.array([0, 0, 0, 1, 1, 0, 0, 0, 0], dtype=np.float32)
        bw, bh = self.x1 - self.x0, self.y1 - self.y0
        cx = (self.x0 + self.x1) / 2 / roi_w * 2 - 1
        cy = 1 - (self.y0 + self.y1) / 2 / roi_h * 2
        return np.array([1, cx, cy, bw / roi_w, bh / roi_h, self.area, self.fill,
                         np.log(max(bw, 1) / max(bh, 1)), self.angle / 45.0], dtype=np.float32)


def _work_scale(img: np.ndarray, work: int) -> tuple[np.ndarray, float]:
    h, w = img.shape[:2]
    s = min(1.0, work / max(h, w))
    if s < 1.0:
        img = cv2.resize(img, (max(1, round(w * s)), max(1, round(h * s))), interpolation=cv2.INTER_AREA)
    return img, s


def _mask_grabcut(sm: np.ndarray) -> np.ndarray:
    """Tách tiền cảnh bằng GrabCut, khởi tạo bằng khung cách viền 4% (giả định viền ảnh là nền)."""
    H, W = sm.shape[:2]
    m = max(1, round(0.04 * min(H, W)))
    if W - 2 * m < 2 or H - 2 * m < 2:
        return np.zeros((H, W), np.uint8)
    gc = np.zeros((H, W), np.uint8)
    bgd, fgd = np.zeros((1, 65), np.float64), np.zeros((1, 65), np.float64)
    try:
        cv2.grabCut(sm, gc, (m, m, W - 2 * m, H - 2 * m), bgd, fgd, 4, cv2.GC_INIT_WITH_RECT)
    except cv2.error:
        return np.zeros((H, W), np.uint8)
    return np.where((gc == cv2.GC_FGD) | (gc == cv2.GC_PR_FGD), 255, 0).astype(np.uint8)


def locate_box(img: np.ndarray, cfg: PreprocessConfig, work: int = 200) -> BoxLocation:
    """Engine opencv: tìm hộp chính trong ảnh ROI. Trả về khung bao (pixel ảnh ROI).
    (locate="background" chạy bằng engine C – xem _CEngine.)"""
    H, W = img.shape[:2]
    if cfg.locate == "none":
        return BoxLocation(False, 0, 0, W, H)
    if cfg.locate != "grabcut":
        raise RuntimeError(f"locate='{cfg.locate}' phải chạy bằng engine C")

    sm, s = _work_scale(img, work)
    mask = _mask_grabcut(sm)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)))

    n, labels, stats, _ = cv2.connectedComponentsWithStats(mask)
    h, w = mask.shape
    best, best_score = -1, -1.0
    for i in range(1, n):
        x, y, bw, bh, a = stats[i]
        if a < cfg.min_box_area * h * w:
            continue
        # ưu tiên vùng lớn và gần tâm ROI
        d = np.hypot((x + bw / 2 - w / 2) / w, (y + bh / 2 - h / 2) / h)
        score = a * (1 - d)
        if score > best_score:
            best, best_score = i, score
    if best < 0:
        return BoxLocation(False, 0, 0, W, H)

    x, y, bw, bh, a = stats[best]
    # góc trục chính theo moment bậc 2 (giống img2feat.c), đổi dấu vì trục y ảnh hướng xuống
    m = cv2.moments((labels == best).astype(np.uint8), binaryImage=True)
    ang = -0.5 * np.degrees(np.arctan2(2 * m["mu11"], m["mu20"] - m["mu02"]))
    ang = ((ang + 45) % 90) - 45                       # đưa về [-45, 45)
    inv = 1 / s
    x0, y0 = int(np.floor(x * inv)), int(np.floor(y * inv))
    x1, y1 = min(W, int(np.ceil((x + bw) * inv))), min(H, int(np.ceil((y + bh) * inv)))
    return BoxLocation(True, x0, y0, x1, y1, area=a / (h * w), fill=a / (bw * bh), angle=float(ang))


def crop_box(img: np.ndarray, loc: BoxLocation, margin: float) -> np.ndarray:
    """Cắt vùng hộp + lề -> tâm ảnh cắt trùng tâm hộp."""
    if not loc.found:
        return img
    H, W = img.shape[:2]
    bw, bh = loc.x1 - loc.x0, loc.y1 - loc.y0
    mx, my = int(round(bw * margin)), int(round(bh * margin))
    x0, y0 = max(0, loc.x0 - mx), max(0, loc.y0 - my)
    x1, y1 = min(W, loc.x1 + mx), min(H, loc.y1 + my)
    return img[y0:y1, x0:x1]


# --------------------------------------------------------------------------- đưa về size x size
def _resize(img: np.ndarray, size: int, mode: str) -> np.ndarray:
    h, w = img.shape[:2]
    interp = cv2.INTER_AREA if max(h, w) > size else cv2.INTER_LINEAR
    if mode == "stretch":
        return cv2.resize(img, (size, size), interpolation=interp)
    if mode == "center_crop":
        s = min(h, w)
        y0, x0 = (h - s) // 2, (w - s) // 2
        return cv2.resize(img[y0:y0 + s, x0:x0 + s], (size, size), interpolation=interp)
    # letterbox: giữ tỉ lệ, đệm đen, ảnh nằm giữa -> tâm hộp vẫn là gốc tọa độ
    scale = size / max(h, w)
    nw, nh = max(1, round(w * scale)), max(1, round(h * scale))
    resized = cv2.resize(img, (nw, nh), interpolation=interp)
    out = np.zeros((size, size) + img.shape[2:], dtype=img.dtype)
    y0, x0 = (size - nh) // 2, (size - nw) // 2
    out[y0:y0 + nh, x0:x0 + nw] = resized
    return out


def preprocess(src: ImageSource, cfg: PreprocessConfig) -> tuple[np.ndarray, np.ndarray, BoxLocation]:
    """Engine opencv: ảnh -> (pixel float32 (size,size,C) ∈ [0,1], đặc trưng hình học g_*, khung hộp)."""
    img = roi_image(src, cfg)
    loc = locate_box(img, cfg)
    geom = loc.features(img.shape[1], img.shape[0])
    crop = _resize(crop_box(img, loc, cfg.box_margin), cfg.size, cfg.resize_mode)
    if cfg.grayscale:
        crop = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)[..., None]
    else:
        crop = cv2.cvtColor(crop, cv2.COLOR_BGR2RGB)
    return crop.astype(np.float32) / 255.0, geom, loc


# --------------------------------------------------------------------------- engine C (giống ESP32)
_ROOT = Path(__file__).resolve().parent.parent
C_SRC_DIR = _ROOT / "firmware" / "cam_edge" / "lib" / "img2feat" / "src"
C_LIB = Path(__file__).resolve().parent / "build" / ("img2feat.dll" if os.name == "nt" else "libimg2feat.so")

_I2F_PIX_BGR888 = 3
_I2F_LOCATE = {"none": 0, "background": 1}
_I2F_RESIZE = {"stretch": 0, "center_crop": 1, "letterbox": 2}
_I2F_STD = {"none": 0, "global": 1, "per_pixel": 2, "per_image": 3}
_I2F_ERR = {-1: "tham số không hợp lệ", -2: "chưa có ảnh nền (set_background)"}


class _I2fFrame(ctypes.Structure):
    _fields_ = [("data", ctypes.c_void_p), ("width", ctypes.c_int32), ("height", ctypes.c_int32),
                ("stride", ctypes.c_int32), ("format", ctypes.c_int32)]


class _I2fConfig(ctypes.Structure):   # khớp thứ tự trường i2f_config_t trong img2feat.h
    _fields_ = [("out_size", ctypes.c_int32), ("vflip", ctypes.c_int32), ("hmirror", ctypes.c_int32),
                ("roi_x", ctypes.c_float), ("roi_y", ctypes.c_float),
                ("roi_w", ctypes.c_float), ("roi_h", ctypes.c_float),
                ("locate", ctypes.c_int32), ("box_margin", ctypes.c_float),
                ("min_box_area", ctypes.c_float), ("bg_threshold", ctypes.c_float),
                ("resize_mode", ctypes.c_int32), ("standardize", ctypes.c_int32),
                ("mean", ctypes.POINTER(ctypes.c_float)), ("std", ctypes.POINTER(ctypes.c_float))]


class _I2fBox(ctypes.Structure):
    _fields_ = [("found", ctypes.c_int32), ("x0", ctypes.c_int32), ("y0", ctypes.c_int32),
                ("x1", ctypes.c_int32), ("y1", ctypes.c_int32), ("roi_w", ctypes.c_int32),
                ("roi_h", ctypes.c_int32), ("area", ctypes.c_float), ("fill", ctypes.c_float),
                ("angle", ctypes.c_float)]


_CLIB = None


def _clib() -> ctypes.CDLL:
    """Nạp img2feat (tự biên dịch bằng gcc nếu chưa có hoặc mã nguồn C mới hơn)."""
    global _CLIB
    if _CLIB is not None:
        return _CLIB
    src = C_SRC_DIR / "img2feat.c"
    newest = max(p.stat().st_mtime for p in C_SRC_DIR.glob("img2feat.*"))
    if not C_LIB.exists() or C_LIB.stat().st_mtime < newest:
        cc = shutil.which("gcc") or shutil.which("cc")
        if not cc:
            raise RuntimeError("Cần gcc để biên dịch img2feat.c cho engine C (MSYS2/MinGW trên Windows).")
        C_LIB.parent.mkdir(parents=True, exist_ok=True)
        cmd = [cc, "-O2", "-std=c99", "-shared", "-o", str(C_LIB), str(src), "-lm"]
        cmd += ["-static-libgcc"] if os.name == "nt" else ["-fPIC"]
        print("Biên dịch engine C:", " ".join(cmd), flush=True)
        subprocess.run(cmd, check=True)
    lib = ctypes.CDLL(str(C_LIB))
    P = ctypes.POINTER
    lib.i2f_ctx_size.restype = ctypes.c_size_t
    lib.i2f_init.argtypes = [ctypes.c_void_p, P(_I2fConfig)]
    lib.i2f_set_background.argtypes = [ctypes.c_void_p, P(_I2fFrame)]
    lib.i2f_get_background.argtypes = [ctypes.c_void_p, P(ctypes.c_void_p), P(ctypes.c_int32), P(ctypes.c_int32)]
    lib.i2f_load_background.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int32, ctypes.c_int32]
    lib.i2f_extract.argtypes = [ctypes.c_void_p, P(_I2fFrame), P(ctypes.c_float), ctypes.c_void_p, P(_I2fBox)]
    for fn in ("i2f_init", "i2f_set_background", "i2f_get_background", "i2f_load_background", "i2f_extract"):
        getattr(lib, fn).restype = ctypes.c_int
    _CLIB = lib
    return lib


class _CEngine:
    """Bọc img2feat.c. Trả pixel CHƯA chuẩn hóa (∈[0,1]); chuẩn hóa làm ở Python bằng cùng công thức
    float32 (x-mean)/std như C, để fit thống kê trên tập train."""

    def __init__(self, cfg: PreprocessConfig):
        self.cfg = cfg
        self.lib = _clib()
        self.ctx = ctypes.create_string_buffer(self.lib.i2f_ctx_size())
        roi = cfg.roi or (0.0, 0.0, 0.0, 0.0)
        self.ccfg = _I2fConfig(cfg.size, int(cfg.vflip), int(cfg.hmirror), *roi, _I2F_LOCATE[cfg.locate],
                               cfg.box_margin, cfg.min_box_area, cfg.bg_threshold,
                               _I2F_RESIZE[cfg.resize_mode], _I2F_STD["none"], None, None)
        self._check(self.lib.i2f_init(self.ctx, ctypes.byref(self.ccfg)))
        self.has_bg = False

    @staticmethod
    def _check(rc: int) -> None:
        if rc != 0:
            raise RuntimeError(f"img2feat lỗi {rc}: {_I2F_ERR.get(rc, '?')}")

    @staticmethod
    def _frame(img: np.ndarray) -> tuple[_I2fFrame, np.ndarray]:
        img = np.ascontiguousarray(load_image(img))
        h, w = img.shape[:2]
        return _I2fFrame(img.ctypes.data, w, h, w * 3, _I2F_PIX_BGR888), img   # giữ tham chiếu img

    def set_background(self, img: np.ndarray) -> None:
        fr, _keep = self._frame(img)
        self._check(self.lib.i2f_set_background(self.ctx, ctypes.byref(fr)))
        self.has_bg = True

    def get_background(self) -> np.ndarray:
        p, w, h = ctypes.c_void_p(), ctypes.c_int32(), ctypes.c_int32()
        self._check(self.lib.i2f_get_background(self.ctx, ctypes.byref(p), ctypes.byref(w), ctypes.byref(h)))
        return np.ctypeslib.as_array((ctypes.c_uint8 * (w.value * h.value * 3)).from_address(p.value)) \
            .reshape(h.value, w.value, 3).copy()

    def load_background(self, rgb: np.ndarray) -> None:
        rgb = np.ascontiguousarray(rgb, dtype=np.uint8)
        self._check(self.lib.i2f_load_background(self.ctx, rgb.ctypes.data, rgb.shape[1], rgb.shape[0]))
        self.has_bg = True

    def process(self, src: ImageSource) -> tuple[np.ndarray, np.ndarray, BoxLocation]:
        fr, _keep = self._frame(load_image(src))
        n = self.cfg.size
        feat = np.empty(len(GEOM_COLS) + n * n, dtype=np.float32)
        box = _I2fBox()
        self._check(self.lib.i2f_extract(self.ctx, ctypes.byref(fr),
                                         feat.ctypes.data_as(ctypes.POINTER(ctypes.c_float)), None,
                                         ctypes.byref(box)))
        loc = BoxLocation(bool(box.found), box.x0, box.y0, box.x1, box.y1, box.area, box.fill, box.angle)
        return feat[len(GEOM_COLS):].reshape(n, n, 1), feat[:len(GEOM_COLS)].copy(), loc


# --------------------------------------------------------------------------- hệ tọa độ
def feature_columns(cfg: PreprocessConfig) -> list[str]:
    """Tên cột pixel: p_<hàng>_<cột>[_<kênh>], theo thứ tự row-major (giống flatten của numpy)."""
    d = len(str(cfg.size - 1))
    if cfg.grayscale:
        return [f"p_{r:0{d}d}_{c:0{d}d}" for r in range(cfg.size) for c in range(cfg.size)]
    return [f"p_{r:0{d}d}_{c:0{d}d}_{ch}" for r in range(cfg.size) for c in range(cfg.size) for ch in "rgb"]


def pixel_coords(cfg: PreprocessConfig) -> pd.DataFrame:
    """Bảng ánh xạ cột pixel -> tọa độ GẮN VỚI HỘP.

    row, col : chỉ số pixel trong ảnh hộp đã cắt (gốc góc trên-trái)
    x, y     : gốc tại TÂM HỘP, x ∈ [-1,1] sang phải, y ∈ [-1,1] lên trên.
               Với resize_mode="stretch": cạnh hộp nằm ở |x|,|y| ≈ 1/(1+2·box_margin).
    r        : khoảng cách tới tâm hộp
    """
    n = cfg.size
    rows, cols = np.meshgrid(np.arange(n), np.arange(n), indexing="ij")
    x = (cols + 0.5) / n * 2 - 1
    y = 1 - (rows + 0.5) / n * 2
    df = pd.DataFrame({"row": rows.ravel(), "col": cols.ravel(), "x": x.ravel(), "y": y.ravel()})
    if not cfg.grayscale:
        df = df.loc[df.index.repeat(3)].reset_index(drop=True)
        df["channel"] = list("rgb") * (n * n)
    df["r"] = np.hypot(df["x"], df["y"])
    df.insert(0, "feature", feature_columns(cfg))
    return df


# --------------------------------------------------------------------------- bộ chuyển đổi chính
@dataclass
class ImageToDataFrame:
    cfg: PreprocessConfig = field(default_factory=PreprocessConfig)
    mean_: np.ndarray | None = None
    std_: np.ndarray | None = None
    _eng: _CEngine | None = field(default=None, init=False, repr=False)

    EPS = 1e-6

    @property
    def engine(self) -> _CEngine:
        if self._eng is None:
            self._eng = _CEngine(self.cfg)
        return self._eng

    def set_background(self, src: ImageSource) -> "ImageToDataFrame":
        """Đặt ảnh ngăn trống tham chiếu (đi qua cùng bước lật + ROI như ảnh thật)."""
        if self.cfg.locate != "background":
            raise ValueError("set_background chỉ dùng với locate='background'")
        self.engine.set_background(load_image(src))
        return self

    def process(self, src: ImageSource) -> tuple[np.ndarray, np.ndarray, BoxLocation]:
        """1 ảnh -> (pixel ∈[0,1] chưa chuẩn hóa, g_*, khung hộp) theo engine đã chọn."""
        if self.cfg.engine == "c":
            return self.engine.process(src)
        return preprocess(src, self.cfg)

    # ---- ảnh -> (P: pixel (N, n_pixels) ∈ [0,1], G: hình học (N, 9))
    def extract(self, sources: Iterable[ImageSource], verbose: bool = False) -> tuple[np.ndarray, np.ndarray]:
        sources = list(sources)
        P = np.empty((len(sources), self.cfg.n_pixels), dtype=np.float32)
        G = np.empty((len(sources), len(GEOM_COLS)), dtype=np.float32)
        for i, s in enumerate(sources):
            px, geom, _ = self.process(s)
            P[i], G[i] = px.reshape(-1), geom
            if verbose and (i + 1) % 100 == 0:
                print(f"  ... {i + 1}/{len(sources)}", flush=True)
        return P, G

    # ---- fit thống kê chuẩn hóa pixel (chỉ gọi trên tập train!)
    def fit(self, sources: Iterable[ImageSource] | tuple[np.ndarray, np.ndarray]) -> "ImageToDataFrame":
        P, _ = sources if isinstance(sources, tuple) else self.extract(sources)
        mode = self.cfg.standardize
        if mode == "per_pixel":
            self.mean_, self.std_ = P.mean(axis=0), P.std(axis=0)
        elif mode == "global":
            self.mean_ = np.array([P.mean()], dtype=np.float32)
            self.std_ = np.array([P.std()], dtype=np.float32)
        else:  # per_image / none: không cần thống kê từ dữ liệu
            self.mean_ = self.std_ = None
        if self.std_ is not None:
            self.std_ = np.where(self.std_ < self.EPS, 1.0, self.std_).astype(np.float32)
        return self

    def normalize(self, P: np.ndarray) -> np.ndarray:
        mode = self.cfg.standardize
        if mode == "none":
            return P
        if mode == "per_image":
            m = P.mean(axis=1, keepdims=True)
            s = P.std(axis=1, keepdims=True)
            return (P - m) / np.where(s < self.EPS, 1.0, s)
        if self.mean_ is None:
            raise RuntimeError("Chưa fit(): cần gọi fit() trên tập train hoặc load() thống kê đã lưu.")
        return (P - self.mean_) / self.std_

    # ---- ảnh -> DataFrame đã chuẩn hóa
    def transform(self, sources: Iterable[ImageSource] | tuple[np.ndarray, np.ndarray],
                  meta: pd.DataFrame | None = None) -> pd.DataFrame:
        P, G = sources if isinstance(sources, tuple) else self.extract(sources)
        parts = [pd.DataFrame(G, columns=GEOM_COLS),
                 pd.DataFrame(self.normalize(P).astype(np.float32), columns=feature_columns(self.cfg))]
        if meta is not None:
            parts.insert(0, meta.reset_index(drop=True))
        return pd.concat(parts, axis=1)

    def fit_transform(self, sources, meta: pd.DataFrame | None = None) -> pd.DataFrame:
        arrays = self.extract(sources)
        return self.fit(arrays).transform(arrays, meta)

    def inverse_image(self, row: pd.Series | np.ndarray) -> np.ndarray:
        """Đặc trưng pixel đã chuẩn hóa -> ảnh hộp uint8 (size, size[, 3]) để kiểm tra trực quan."""
        v = np.asarray(row[feature_columns(self.cfg)] if isinstance(row, pd.Series) else row, dtype=np.float32)
        if self.cfg.standardize in {"per_pixel", "global"}:
            v = v * self.std_ + self.mean_
        elif self.cfg.standardize == "per_image":
            v = (v - v.min()) / max(v.max() - v.min(), self.EPS)
        img = np.clip(v * 255, 0, 255).astype(np.uint8)
        return img.reshape(self.cfg.size, self.cfg.size, self.cfg.channels).squeeze()

    # ---- lưu / nạp (dùng lại y hệt khi suy luận frame ESP32)
    def save(self, path: str | Path) -> None:
        path = Path(path)
        path.mkdir(parents=True, exist_ok=True)
        (path / "config.json").write_text(json.dumps(asdict(self.cfg), indent=2), encoding="utf-8")
        if self.mean_ is not None:
            np.savez(path / "stats.npz", mean=self.mean_, std=self.std_)
        if self._eng is not None and self._eng.has_bg:
            # ảnh nền đã thu nhỏ (RGB) đúng dạng ctx C giữ -> nạp lại y hệt
            np.save(path / "background_work.npy", self._eng.get_background())

    @classmethod
    def load(cls, path: str | Path) -> "ImageToDataFrame":
        path = Path(path)
        raw = json.loads((path / "config.json").read_text(encoding="utf-8"))
        if raw.get("roi") is not None:
            raw["roi"] = tuple(raw["roi"])
        obj = cls(PreprocessConfig(**raw))
        if (path / "stats.npz").exists():
            st = np.load(path / "stats.npz")
            obj.mean_, obj.std_ = st["mean"], st["std"]
        if (path / "background_work.npy").exists():
            obj.engine.load_background(np.load(path / "background_work.npy"))
        return obj


# --------------------------------------------------------------------------- kiểm tra trực quan
def draw_box(img: np.ndarray, loc: BoxLocation) -> np.ndarray:
    out = img.copy()
    t = max(2, round(max(img.shape[:2]) / 120))
    if loc.found:
        cv2.rectangle(out, (loc.x0, loc.y0), (loc.x1 - 1, loc.y1 - 1), (0, 0, 255), t)
        c = ((loc.x0 + loc.x1) // 2, (loc.y0 + loc.y1) // 2)
        cv2.drawMarker(out, c, (0, 255, 255), cv2.MARKER_CROSS, 6 * t, t)   # gốc tọa độ = tâm hộp
    else:
        cv2.putText(out, "NO BOX", (10, 40), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (0, 0, 255), 3)
    return out


def preview(sources: Sequence[ImageSource], conv: ImageToDataFrame, out: str | Path,
            cols: int = 6, tile: int = 200) -> Path:
    """Lưu ảnh lưới: mỗi ô = ảnh ROI có khung hộp (đỏ) + tâm (vàng), bên dưới là ảnh hộp đã cắt."""
    tiles = []
    for s in sources:
        img = roi_image(s, conv.cfg)
        px, _, loc = conv.process(s)
        top = cv2.resize(draw_box(img, loc), (tile, tile))
        bot = cv2.resize((px * 255).astype(np.uint8).squeeze(), (tile, tile), interpolation=cv2.INTER_NEAREST)
        if bot.ndim == 2:
            bot = cv2.cvtColor(bot, cv2.COLOR_GRAY2BGR)
        else:
            bot = cv2.cvtColor(bot, cv2.COLOR_RGB2BGR)
        tiles.append(np.vstack([top, bot]))
    while len(tiles) % cols:
        tiles.append(np.zeros_like(tiles[0]))
    grid = np.vstack([np.hstack(tiles[i:i + cols]) for i in range(0, len(tiles), cols)])
    out = Path(out)
    ok, buf = cv2.imencode(out.suffix or ".jpg", grid)
    buf.tofile(str(out))
    return out


# --------------------------------------------------------------------------- dataset dạng thư mục
def _manifest_paths(root: Path, manifest: str | None) -> set[str] | None:
    """Tập đường dẫn (tương đối root, chữ thường, dấu /) được phép dùng, đọc từ cột `path` của manifest.

    manifest = "auto": dùng <root>/metadata.csv nếu có; "none": quét mọi ảnh; còn lại: đường dẫn file CSV.
    Cần thiết khi chép dataset mới đè lên thư mục cũ: ảnh cũ còn sót (và trên Windows box_ok/BOX_OK
    là CÙNG một thư mục) sẽ bị bỏ qua thay vì trộn vào tập train.
    """
    if manifest in (None, "none"):
        return None
    path = root / "metadata.csv" if manifest == "auto" else Path(manifest)
    if not path.is_file():
        if manifest == "auto":
            return None
        raise FileNotFoundError(f"Không thấy manifest {path}")
    col = pd.read_csv(path, usecols=["path"])["path"].astype(str)
    return {s.replace("\\", "/").lower() for s in col}


def scan_folder_dataset(root: str | Path, manifest: str | None = "auto") -> pd.DataFrame:
    """Quét dataset dạng <root>/<split>/<class>/*.jpg (Roboflow folder, hoặc collect_dataset.py).

    Nếu không có cấp split (<root>/<class>/*.jpg) thì split = "train".
    Nếu có manifest (mặc định <root>/metadata.csv) thì chỉ lấy ảnh có tên trong đó.
    """
    root = Path(root)
    allowed = _manifest_paths(root, manifest)
    records = []
    skipped = 0
    for p in sorted(root.rglob("*")):
        if p.suffix.lower() not in IMG_EXTS or not p.is_file():
            continue
        if allowed is not None and p.relative_to(root).as_posix().lower() not in allowed:
            skipped += 1
            continue
        parts = p.relative_to(root).parts
        if len(parts) >= 3:
            split, cls_name = parts[-3], parts[-2]
        elif len(parts) == 2:
            split, cls_name = "train", parts[0]
        else:
            continue
        label = FOLDER_TO_LABEL.get(cls_name.lower(), cls_name.upper())
        records.append({"path": str(p), "split": split.lower(), "label": label,
                        "label_id": LABEL_TO_ID.get(label, -1)})
    if allowed is not None:
        print(f"manifest: dùng {len(records)}/{len(allowed)} ảnh trong metadata, "
              f"bỏ qua {skipped} ảnh không có tên trong metadata", flush=True)
        if len(records) < len(allowed):
            print(f"  CẢNH BÁO: thiếu {len(allowed) - len(records)} ảnh có trong metadata", flush=True)
    if not records:
        raise FileNotFoundError(f"Không tìm thấy ảnh trong {root}")
    df = pd.DataFrame(records, columns=META_COLS)
    df["split"] = df["split"].replace({"val": "valid", "validation": "valid"})
    return df


def save_df(df: pd.DataFrame, path: Path) -> Path:
    try:
        path = path.with_suffix(".parquet")
        df.to_parquet(path, index=False)
    except ImportError:
        path = path.with_suffix(".pkl")
        df.to_pickle(path)
    return path


def load_df(path: str | Path) -> pd.DataFrame:
    path = Path(path)
    return pd.read_parquet(path) if path.suffix == ".parquet" else pd.read_pickle(path)


def build_dataset(root: str | Path, out_dir: str | Path, cfg: PreprocessConfig,
                  fit_split: str = "train", background: ImageSource | None = None,
                  manifest: str | None = "auto") -> dict[str, pd.DataFrame]:
    """Quét thư mục -> định vị hộp -> fit chuẩn hóa trên `fit_split` -> transform mọi split -> lưu file."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    meta = scan_folder_dataset(root, manifest)
    bad = meta[meta["label_id"] < 0]
    if len(bad):
        raise ValueError(f"Thư mục lớp không ánh xạ được nhãn: {sorted(bad['label'].unique())} "
                         f"-> thêm vào FOLDER_TO_LABEL")
    if fit_split not in set(meta["split"]):
        raise ValueError(f"Không có split '{fit_split}' để fit; các split: {sorted(meta['split'].unique())}")

    conv = ImageToDataFrame(cfg)
    if background is not None:
        conv.set_background(background)
    results: dict[str, pd.DataFrame] = {}
    # fit trước trên train để tránh rò rỉ thống kê từ valid/test
    order = [fit_split] + sorted(s for s in meta["split"].unique() if s != fit_split)
    for split in order:
        m = meta[meta["split"] == split].reset_index(drop=True)
        print(f"[{split}] xử lý {len(m)} ảnh (locate={cfg.locate}) ...", flush=True)
        arrays = conv.extract(m["path"], verbose=True)
        if split == fit_split:
            conv.fit(arrays)
        df = conv.transform(arrays, m)
        results[split] = df
        out = save_df(df, out_dir / split)
        print(f"[{split:>5}] {len(df):4d} ảnh -> {out}   nhãn: {df['label'].value_counts().to_dict()}   "
              f"tìm thấy hộp: {df['g_found'].mean():.0%}")

    conv.save(out_dir / "preprocessor")
    pixel_coords(cfg).to_csv(out_dir / "pixel_coords.csv", index=False)
    print(f"Đã lưu cấu hình + thống kê chuẩn hóa: {out_dir / 'preprocessor'}")
    print(f"Bảng tọa độ pixel (gốc = tâm hộp, [-1,1]): {out_dir / 'pixel_coords.csv'}")
    return results


# --------------------------------------------------------------------------- xuất tham số cho ESP32
def preproc_fingerprint(conv: ImageToDataFrame) -> int:
    """CRC32 của cấu hình + mean/std (không tính ROI vì ROI được chỉnh lúc chạy).
    Model và img2feat_params.h phải cùng fingerprint, firmware kiểm tra lúc biên dịch."""
    import zlib
    d = asdict(conv.cfg)
    d.pop("roi", None)
    h = zlib.crc32(json.dumps(d, sort_keys=True).encode())
    for a in (conv.mean_, conv.std_):
        if a is not None:
            h = zlib.crc32(np.ascontiguousarray(a, dtype=np.float32).tobytes(), h)
    return h & 0xFFFFFFFF


def export_c(conv: ImageToDataFrame, out: str | Path, force: bool = False) -> Path:
    """Sinh header C chứa cấu hình + mean/std để firmware dùng img2feat y như lúc huấn luyện."""
    cfg = conv.cfg
    if cfg.engine != "c" and not force:
        raise ValueError("Preprocessor dùng engine 'opencv' -> đặc trưng trên ESP32 sẽ KHÁC lúc train. "
                         "Build lại với --engine c (hoặc --locate background), hoặc thêm --force.")
    if not cfg.grayscale or cfg.locate == "grabcut":
        raise ValueError("ESP32 chỉ hỗ trợ ảnh xám và locate none/background")
    if cfg.standardize in {"per_pixel", "global"} and conv.mean_ is None:
        raise ValueError("Preprocessor chưa có thống kê mean/std (chưa fit)")

    def cf(x: float) -> str:   # literal float C hợp lệ: 1 -> "1.0f", 0.05 -> "0.0500000007f"
        s = f"{float(np.float32(x)):.9g}"
        return (s if any(ch in s for ch in ".e") else s + ".0") + "f"

    def arr(name: str, v: np.ndarray) -> str:
        body = ",\n".join("    " + ", ".join(cf(x) for x in v[i:i + 8]) for i in range(0, len(v), 8))
        return f"static const float {name}[{len(v)}] = {{\n{body}\n}};\n"

    roi = cfg.roi or (0.0, 0.0, 0.0, 0.0)
    has_stats = cfg.standardize in {"per_pixel", "global"}
    lines = [
        "/* TỰ SINH bởi MLP/imgToDF.py export-c – KHÔNG sửa tay. */",
        "#pragma once",
        '#include "img2feat.h"',
        "",
        f"#define I2F_PARAM_OUT_SIZE   {cfg.size}",
        f"#define I2F_PARAM_N_FEATURES {len(GEOM_COLS) + cfg.size * cfg.size}"
        "   /* [g_found..g_angle][p_00_00..] – cùng thứ tự cột DataFrame */",
        f"#define I2F_PARAM_HASH       0x{preproc_fingerprint(conv):08X}u   /* phải khớp MLP_MODEL_PREPROC_HASH */",
        "",
        "/* Chứa mảng static lớn: chỉ #include file này trong ĐÚNG 1 file .c/.cpp */",
        "",
        "/* Nhãn mô hình (label_id -> tên), thống nhất với tinyml.cpp */",
        f"static const char *const I2F_PARAM_LABELS[{len(LABELS)}] = {{"
        + ", ".join(f'"{s}"' for s in LABELS) + "};",
        "",
    ]
    if has_stats:
        lines += [arr("i2f_param_mean", conv.mean_.astype(np.float32).ravel()),
                  arr("i2f_param_std", conv.std_.astype(np.float32).ravel())]
    lines += [
        "/* ROI có thể ghi đè lúc chạy (ROI chỉnh trên Webserver /roi), mọi tham số khác giữ nguyên. */",
        "static inline void i2f_param_config(i2f_config_t *c)",
        "{",
        f"    c->out_size = {cfg.size};",
        f"    c->vflip = {int(cfg.vflip)};",
        f"    c->hmirror = {int(cfg.hmirror)};",
        f"    c->roi_x = {cf(roi[0])}; c->roi_y = {cf(roi[1])}; c->roi_w = {cf(roi[2])}; c->roi_h = {cf(roi[3])};",
        f"    c->locate = {_I2F_LOCATE[cfg.locate]};          /* {cfg.locate} */",
        f"    c->box_margin = {cf(cfg.box_margin)};",
        f"    c->min_box_area = {cf(cfg.min_box_area)};",
        f"    c->bg_threshold = {cf(cfg.bg_threshold)};",
        f"    c->resize_mode = {_I2F_RESIZE[cfg.resize_mode]};     /* {cfg.resize_mode} */",
        f"    c->standardize = {_I2F_STD[cfg.standardize]};     /* {cfg.standardize} */",
        f"    c->mean = {'i2f_param_mean' if has_stats else 'NULL'};",
        f"    c->std = {'i2f_param_std' if has_stats else 'NULL'};",
        "}",
        "",
    ]
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines), encoding="utf-8")
    return out


# --------------------------------------------------------------------------- CLI
def _parse_roi(s: str | None):
    if not s:
        return None
    vals = [float(v) for v in s.split(",")]
    if len(vals) != 4:
        raise argparse.ArgumentTypeError("ROI dạng x,y,w,h (chuẩn hóa 0..1)")
    return tuple(vals)


def _cfg_from_args(a) -> PreprocessConfig:
    return PreprocessConfig(size=a.size, grayscale=not a.rgb, vflip=a.vflip, hmirror=a.hmirror,
                            roi=a.roi, locate=a.locate, box_margin=a.box_margin,
                            min_box_area=a.min_box_area, bg_threshold=a.bg_threshold,
                            resize_mode=a.resize_mode, standardize=a.standardize, engine=a.engine)


def main(argv: Sequence[str] | None = None) -> None:
    # console Windows (cp1252) không in được tiếng Việt
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="Ảnh -> DataFrame chuẩn hóa cho học máy")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def add_cfg_args(p):
        p.add_argument("--size", type=int, default=96)
        p.add_argument("--rgb", action="store_true", help="giữ 3 kênh màu (mặc định: xám)")
        p.add_argument("--vflip", action="store_true")
        p.add_argument("--hmirror", action="store_true")
        p.add_argument("--roi", type=_parse_roi, default=None, help="ROI ngăn tủ x,y,w,h chuẩn hóa 0..1")
        p.add_argument("--locate", default="grabcut", choices=["grabcut", "background", "none"])
        p.add_argument("--background", default=None, help="ảnh ngăn trống (bắt buộc với --locate background)")
        p.add_argument("--box-margin", type=float, default=0.05)
        p.add_argument("--min-box-area", type=float, default=0.02)
        p.add_argument("--bg-threshold", type=float, default=40.0)
        p.add_argument("--engine", default="opencv", choices=["opencv", "c"],
                       help="'c' = chạy đúng mã img2feat.c của ESP32")
        p.add_argument("--resize-mode", default="stretch", choices=["stretch", "center_crop", "letterbox"])
        p.add_argument("--standardize", default="per_pixel",
                       choices=["per_pixel", "global", "per_image", "none"])

    b = sub.add_parser("build", help="tạo DataFrame từ dataset dạng thư mục")
    b.add_argument("root")
    b.add_argument("-o", "--out", default="MLP/data")
    b.add_argument("--fit-split", default="train")
    b.add_argument("--manifest", default="auto",
                   help="auto = chỉ dùng ảnh liệt kê trong <root>/metadata.csv nếu có; none = quét mọi ảnh; "
                        "hoặc đường dẫn CSV có cột path (tương đối root)")
    add_cfg_args(b)

    v = sub.add_parser("preview", help="vẽ khung hộp phát hiện được lên ảnh để kiểm tra")
    v.add_argument("root", help="thư mục ảnh (quét đệ quy) hoặc 1 file ảnh")
    v.add_argument("-o", "--out", default="preview.jpg")
    v.add_argument("-n", type=int, default=24, help="số ảnh ngẫu nhiên")
    v.add_argument("--seed", type=int, default=0)
    add_cfg_args(v)

    e = sub.add_parser("export-c", help="sinh header tham số cho firmware ESP32")
    e.add_argument("-p", "--preprocessor", default="MLP/data/preprocessor")
    e.add_argument("-o", "--out", default="firmware/cam_edge/include/img2feat_params.h")
    e.add_argument("--force", action="store_true")

    t = sub.add_parser("transform", help="chuyển ảnh lẻ bằng preprocessor đã lưu")
    t.add_argument("images", nargs="+")
    t.add_argument("-p", "--preprocessor", default="MLP/data/preprocessor")
    t.add_argument("-o", "--out", default=None, help="file đầu ra (.parquet/.csv); bỏ trống = in ra")

    a = ap.parse_args(argv)
    if a.cmd == "build":
        build_dataset(a.root, a.out, _cfg_from_args(a), a.fit_split, a.background, a.manifest)
    elif a.cmd == "preview":
        conv = ImageToDataFrame(_cfg_from_args(a))
        if a.background:
            conv.set_background(a.background)
        root = Path(a.root)
        paths = [root] if root.is_file() else [p for p in sorted(root.rglob("*")) if p.suffix.lower() in IMG_EXTS]
        random.Random(a.seed).shuffle(paths)
        print(f"-> {preview(paths[:a.n], conv, a.out)}")
    elif a.cmd == "export-c":
        print(f"-> {export_c(ImageToDataFrame.load(a.preprocessor), a.out, a.force)}")
    else:
        conv = ImageToDataFrame.load(a.preprocessor)
        df = conv.transform(a.images, pd.DataFrame({"path": a.images}))
        if a.out:
            out = Path(a.out)
            if out.suffix == ".csv":
                df.to_csv(out, index=False)
            else:
                out = save_df(df, out)
            print(f"-> {out}")
        else:
            print(df.iloc[:, :12])


if __name__ == "__main__":
    main()
