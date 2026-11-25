"""Đọc QR vận đơn bằng OpenCV + pyzbar; API read_qr(image) -> (code, ok) (TV1)

Vị trí trong hệ thống (req Mục 2.3, 4.2, 5.2):
    LOCKER_CAM (ESP32-S3-CAM) đang VERIFYING
        -> MQTT local/locker_cam/event  {"bay":1,"event":"NEED_QR","seq":42}
    Gateway
        -> HTTP GET http://<ip-cam>/capture?roi=<bay>   (JPEG độ phân giải cao)
        -> read_qr(ảnh)  -> so với mã vận đơn shipper đã nhập
        -> MQTT local/locker_cam/cmd {"method":"qrResult","params":{"bay":1,"valid":true}}
    ESP32 KHÔNG giải mã QR: chỉ chụp & phục vụ /capture. Giải mã chạy trên PC (OpenCV/pyzbar).

API:
    read_qr(image)                     -> (code, ok)        giao diện chốt với cả nhóm
    read_all_qr(image)                 -> [code, ...]       mọi mã QR trong ảnh
    verify_qr(image, expected)         -> dict              qr_code, qr_valid
    fetch_capture(cam_host, bay)       -> bytes JPEG        lấy ảnh từ ESP32-CAM
    scan_from_cam(cam_host, bay, expected, deadline_s=5) -> dict   chụp + đọc + đối chiếu, có thử lại

    image chấp nhận: np.ndarray (BGR / xám), bytes JPEG/PNG, hoặc đường dẫn file.

Bộ giải mã: pyzbar (nếu nạp được libzbar) rồi tới cv2.QRCodeDetector. Trên Windows pyzbar cần
Visual C++ 2013 Redistributable (x64); thiếu thì module tự dùng OpenCV.

CLI:
    python gateway/ai/qr_reader.py anh.jpg [--expect SPX123456]
    python gateway/ai/qr_reader.py --cam 192.168.1.50 --bay 1 --expect SPX123456 [--save out.jpg]
    python gateway/ai/qr_reader.py --selftest
"""
from __future__ import annotations

import os
import re
import time
from typing import Iterable, List, Optional, Tuple, Union

import cv2
import numpy as np

try:  # pyzbar cần libzbar (+ libiconv); trên Windows có thể thiếu DLL -> OSError/FileNotFoundError
    from pyzbar import pyzbar as _pyzbar
    from pyzbar.pyzbar import ZBarSymbol as _ZBarSymbol
except Exception:  # noqa: BLE001
    _pyzbar = None
    _ZBarSymbol = None

ImageLike = Union[np.ndarray, bytes, bytearray, str, os.PathLike]

CAPTURE_PATH = "/capture"        # endpoint webserver trên LOCKER_CAM (req Mục 2.3)
_UPSCALE_BELOW = 700             # cạnh ngắn < ngưỡng này thì phóng to 2x (QR nhỏ trong khung)
_cv_detector = cv2.QRCodeDetector()


def backend() -> str:
    """Bộ giải mã đang dùng (để log/benchmark)."""
    return "pyzbar+opencv" if _pyzbar is not None else "opencv"


# ───────────────────────────────────────────────────────────────── nạp ảnh
def _to_gray(image: ImageLike) -> np.ndarray:
    if isinstance(image, (bytes, bytearray)):
        img = cv2.imdecode(np.frombuffer(image, np.uint8), cv2.IMREAD_GRAYSCALE)
        if img is None:
            raise ValueError("không giải mã được dữ liệu ảnh (JPEG/PNG hỏng?)")
        return img
    if isinstance(image, (str, os.PathLike)):
        # imdecode thay cho imread để đọc được đường dẫn có dấu tiếng Việt trên Windows
        data = np.fromfile(os.fspath(image), dtype=np.uint8)
        img = cv2.imdecode(data, cv2.IMREAD_GRAYSCALE)
        if img is None:
            raise ValueError(f"không đọc được ảnh: {image}")
        return img
    if isinstance(image, np.ndarray):
        if image.ndim == 2:
            return image if image.dtype == np.uint8 else cv2.normalize(image, None, 0, 255, cv2.NORM_MINMAX).astype(np.uint8)
        if image.ndim == 3 and image.shape[2] == 3:
            return cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        if image.ndim == 3 and image.shape[2] == 4:
            return cv2.cvtColor(image, cv2.COLOR_BGRA2GRAY)
    raise TypeError(f"kiểu ảnh không hỗ trợ: {type(image)!r}")


# ───────────────────────────────────────────────────────────────── tiền xử lý
def _variants(gray: np.ndarray) -> Iterable[np.ndarray]:
    """Các phiên bản ảnh thử lần lượt, rẻ trước – dừng ngay khi đọc được."""
    yield gray
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(gray)   # tăng tương phản cục bộ
    yield clahe
    if min(gray.shape[:2]) < _UPSCALE_BELOW:
        up = cv2.resize(clahe, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
        yield up
    else:
        up = clahe
    blur = cv2.GaussianBlur(up, (3, 3), 0)
    yield cv2.threshold(blur, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)[1]   # ánh sáng đều
    yield cv2.adaptiveThreshold(blur, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,     # bóng đổ / lóa đèn LED
                                cv2.THRESH_BINARY, 31, 5)
    sharp = cv2.filter2D(up, -1, np.array([[0, -1, 0], [-1, 5, -1], [0, -1, 0]], np.float32))
    yield sharp                                                                # ảnh mờ do rung / lấy nét kém


# ───────────────────────────────────────────────────────────────── giải mã
def _decode_pyzbar(img: np.ndarray) -> List[str]:
    if _pyzbar is None:
        return []
    out = []
    for sym in _pyzbar.decode(img, symbols=[_ZBarSymbol.QRCODE]):
        try:
            out.append(sym.data.decode("utf-8"))
        except UnicodeDecodeError:
            out.append(sym.data.decode("latin-1"))
    return out


def _decode_opencv(img: np.ndarray) -> List[str]:
    try:
        ok, texts, _, _ = _cv_detector.detectAndDecodeMulti(img)
        if ok:
            found = [t for t in texts if t]
            if found:
                return found
        text, _, _ = _cv_detector.detectAndDecode(img)
        return [text] if text else []
    except cv2.error:
        return []


def read_all_qr(image: ImageLike) -> List[str]:
    """Mọi mã QR đọc được (không trùng, giữ thứ tự). Rỗng nếu không có."""
    gray = _to_gray(image)
    for v in _variants(gray):
        codes = _decode_pyzbar(v) or _decode_opencv(v)
        if codes:
            return list(dict.fromkeys(c.strip() for c in codes if c.strip()))
    return []


def read_qr(image: ImageLike) -> Tuple[str, bool]:
    """GIAO DIỆN CHỐT: trả (code, ok). Không đọc được -> ("", False).
    Ảnh có nhiều QR -> trả mã đầu tiên; muốn chọn đúng mã vận đơn dùng verify_qr()."""
    try:
        codes = read_all_qr(image)
    except (ValueError, TypeError):
        return "", False
    return (codes[0], True) if codes else ("", False)


# ───────────────────────────────────────────────────────────────── đối chiếu mã vận đơn
def _norm(s: str) -> str:
    return re.sub(r"\s+", "", s).upper()


def match_tracking(code: str, expected: str) -> bool:
    """QR khớp mã vận đơn: trùng hẳn, hoặc mã vận đơn là 1 'token' trong nội dung QR
    (QR của hãng vận chuyển hay chứa thêm URL / ký tự phân tách, vd 'SPX123456|HCM|...')."""
    c, e = _norm(code), _norm(expected)
    if not c or not e:
        return False
    return c == e or e in re.split(r"[^A-Z0-9]+", c)


def verify_qr(image: ImageLike, expected: str) -> dict:
    """Đọc QR và so với mã vận đơn shipper đã nhập ở Kiosk.
    -> {"qr_code": str, "qr_valid": bool, "n_found": int}"""
    try:
        codes = read_all_qr(image)
    except (ValueError, TypeError):
        codes = []
    hit = next((c for c in codes if match_tracking(c, expected)), None)
    return {"qr_code": hit or (codes[0] if codes else ""), "qr_valid": hit is not None, "n_found": len(codes)}


# ───────────────────────────────────────────────────────────────── lấy ảnh từ ESP32-CAM
def fetch_capture(cam_host: str, bay: Optional[int] = None, timeout: float = 3.0) -> bytes:
    """GET http://<cam_host>/capture[?roi=<bay>] -> JPEG. Ném requests.RequestException nếu lỗi mạng."""
    import requests  # import muộn: read_qr() dùng offline không cần requests

    base = cam_host if cam_host.startswith(("http://", "https://")) else f"http://{cam_host}"
    params = {"roi": bay} if bay else None
    r = requests.get(base.rstrip("/") + CAPTURE_PATH, params=params, timeout=timeout)
    r.raise_for_status()
    if not r.content:
        raise ValueError("CAM trả ảnh rỗng")
    return r.content


def scan_from_cam(cam_host: str, bay: int, expected: str, deadline_s: float = 5.0,
                  timeout: float = 2.5, retry_gap_s: float = 0.3) -> dict:
    """Xử lý 1 sự kiện NEED_QR: chụp liên tục tới khi đọc được mã KHỚP hoặc hết deadline (req: tối đa 5 s).

    Trả về dict để publish qrResult + ghi Event Recorder:
        qr_code, qr_valid (True | False | "UNVERIFIED" nếu không lấy được ảnh nào),
        attempts, elapsed_ms, image (bytes JPEG của lần chụp cuối – lưu làm bằng chứng), error
    """
    t0 = time.monotonic()
    result = {"qr_code": "", "qr_valid": "UNVERIFIED", "attempts": 0, "elapsed_ms": 0,
              "image": b"", "error": ""}
    while True:
        left = deadline_s - (time.monotonic() - t0)
        if left <= 0:
            break
        result["attempts"] += 1
        try:
            jpg = fetch_capture(cam_host, bay, timeout=min(timeout, max(left, 0.5)))
        except Exception as exc:  # noqa: BLE001 – mất CAM / timeout: thử lại tới hết deadline
            result["error"] = f"{type(exc).__name__}: {exc}"
            time.sleep(min(retry_gap_s, max(deadline_s - (time.monotonic() - t0), 0)))
            continue
        result["image"], result["error"] = jpg, ""
        v = verify_qr(jpg, expected)
        result["qr_code"], result["qr_valid"] = v["qr_code"], v["qr_valid"]
        if v["qr_valid"]:
            break
        # đọc được mã nhưng sai, hoặc chưa thấy QR -> chụp lại (shipper có thể đang xoay hộp);
        # nghỉ một chút để không dồn request vào webserver của ESP32
        time.sleep(min(retry_gap_s, max(deadline_s - (time.monotonic() - t0), 0)))
    result["elapsed_ms"] = int((time.monotonic() - t0) * 1000)
    return result


# ───────────────────────────────────────────────────────────────── tự kiểm tra
def _selftest() -> int:
    """Sinh QR bằng OpenCV, làm xấu ảnh như camera thật, kiểm tra đọc được."""
    enc = cv2.QRCodeEncoder.create()
    qr = enc.encode("SPX123456|HCM|COD")
    qr = cv2.resize(qr, None, fx=6, fy=6, interpolation=cv2.INTER_NEAREST)
    qr = cv2.copyMakeBorder(qr, 40, 40, 40, 40, cv2.BORDER_CONSTANT, value=255)

    rng = np.random.default_rng(0)
    canvas = np.full((480, 640), 150, np.uint8)                      # nền hộp carton
    small = cv2.resize(qr, (180, 180))
    canvas[150:330, 230:410] = small
    m = cv2.getRotationMatrix2D((320, 240), 17, 1.0)                  # hộp đặt lệch
    cases = {
        "sạch": canvas,
        "xoay 17°": cv2.warpAffine(canvas, m, (640, 480), borderValue=150),
        "mờ": cv2.GaussianBlur(canvas, (5, 5), 1.5),
        "nhiễu": np.clip(canvas + rng.normal(0, 18, canvas.shape), 0, 255).astype(np.uint8),
        "tối": (canvas * 0.35).astype(np.uint8),
        "jpeg q=30": cv2.imencode(".jpg", canvas, [cv2.IMWRITE_JPEG_QUALITY, 30])[1].tobytes(),
    }
    print(f"backend: {backend()}")
    fails = 0
    for name, img in cases.items():
        t = time.perf_counter()
        v = verify_qr(img, "spx123456")
        ms = (time.perf_counter() - t) * 1000
        fails += not v["qr_valid"]
        print(f"  {'OK ' if v['qr_valid'] else 'FAIL'} {name:<10} -> {v['qr_code']!r:<22} {ms:6.1f} ms")
    blank = verify_qr(np.full((480, 640), 128, np.uint8), "SPX123456")
    fails += blank["qr_valid"] or blank["n_found"] != 0
    print(f"  {'OK ' if blank['n_found'] == 0 else 'FAIL'} không có QR  -> {read_qr(np.zeros((10, 10), np.uint8))}")
    wrong = verify_qr(canvas, "GHN888999")
    fails += wrong["qr_valid"]
    print(f"  {'OK ' if not wrong['qr_valid'] else 'FAIL'} sai mã      -> qr_valid={wrong['qr_valid']}")
    print("PASS" if fails == 0 else f"{fails} ca lỗi")
    return 1 if fails else 0


def _main(argv=None) -> int:
    import argparse
    import json

    ap = argparse.ArgumentParser(description="Đọc QR vận đơn (ảnh file hoặc /capture của ESP32-CAM)")
    ap.add_argument("image", nargs="?", help="đường dẫn ảnh")
    ap.add_argument("--cam", help="IP/host của LOCKER_CAM, vd 192.168.1.50")
    ap.add_argument("--bay", type=int, default=None, help="ngăn 1/2 (gửi ?roi=<bay>)")
    ap.add_argument("--expect", help="mã vận đơn cần đối chiếu")
    ap.add_argument("--deadline", type=float, default=5.0)
    ap.add_argument("--save", help="lưu ảnh chụp từ CAM ra file")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)

    if a.selftest:
        return _selftest()
    if a.cam:
        if a.expect:
            r = scan_from_cam(a.cam, a.bay or 1, a.expect, deadline_s=a.deadline)
            img = r.pop("image")
        else:
            img = fetch_capture(a.cam, a.bay)
            code, ok = read_qr(img)
            r = {"qr_code": code, "ok": ok}
        if a.save and img:
            with open(a.save, "wb") as f:
                f.write(img)
        print(json.dumps(r, ensure_ascii=False))
        return 0
    if not a.image:
        ap.error("cần đường dẫn ảnh, --cam hoặc --selftest")
    if a.expect:
        print(json.dumps(verify_qr(a.image, a.expect), ensure_ascii=False))
    else:
        print(json.dumps(dict(zip(("qr_code", "ok"), read_qr(a.image))), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
