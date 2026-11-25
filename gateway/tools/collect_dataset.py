"""Thu thập dataset từ LOCKER_CAM: gọi /capture?roi=1, lưu ảnh vào dataset/<CLASS>/ (TV1)."""

import argparse
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

CLASSES = {
    "1": "EMPTY",
    "2": "BOX_OK",
    "3": "BOX_DAMAGED",
}


def fetch_jpeg(url: str, timeout: float = 5.0) -> bytes:
    with urllib.request.urlopen(url, timeout=timeout) as resp:
        return resp.read()


def save_image(out_dir: Path, label: str, data: bytes) -> Path:
    cls_dir = out_dir / label
    cls_dir.mkdir(parents=True, exist_ok=True)
    ts = int(time.time() * 1000)
    path = cls_dir / f"{label.lower()}_{ts}.jpg"
    path.write_bytes(data)
    return path


def count_existing(out_dir: Path) -> dict[str, int]:
    counts: dict[str, int] = {}
    for label in CLASSES.values():
        cls_dir = out_dir / label
        counts[label] = len(list(cls_dir.glob("*.jpg"))) if cls_dir.exists() else 0
    return counts


def run_opencv_loop(url: str, out_dir: Path) -> None:
    import cv2  # type: ignore
    import numpy as np  # type: ignore

    print("[MODE] OpenCV live preview — nhấn phím 1 (EMPTY), 2 (BOX_OK), 3 (BOX_DAMAGED), q (thoát)")
    counts = count_existing(out_dir)
    last_jpg = b""

    while True:
        try:
            last_jpg = fetch_jpeg(url)
            arr = np.frombuffer(last_jpg, dtype=np.uint8)
            frame = cv2.imdecode(arr, cv2.IMREAD_COLOR)
            if frame is not None:
                status = " | ".join(f"{k}:{v}" for k, v in counts.items())
                cv2.putText(frame, status, (10, 26), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (0, 255, 0), 2)
                cv2.putText(frame, "[1]EMPTY  [2]BOX_OK  [3]DAMAGED  [q]Quit",
                            (10, frame.shape[0] - 12), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1)
                cv2.imshow("LOCKER_CAM Dataset Collector", frame)
        except Exception as exc:
            print(f"[WARN] Lỗi lấy ảnh: {exc}")
            time.sleep(0.5)

        key = cv2.waitKey(150) & 0xFF
        if key == ord("q"):
            break
        ch = chr(key) if key < 128 else ""
        if ch in CLASSES and last_jpg:
            label = CLASSES[ch]
            saved = save_image(out_dir, label, last_jpg)
            counts[label] += 1
            print(f"[SAVED] {saved} (tổng {label}: {counts[label]})")

    cv2.destroyAllWindows()


def run_cli_loop(url: str, out_dir: Path) -> None:
    print("[MODE] Terminal (chưa cài opencv-python — mở trình duyệt xem live tại /dataset trên CAM)")
    print("Nhập 1 (EMPTY), 2 (BOX_OK), 3 (BOX_DAMAGED) rồi Enter để chụp 1 ảnh.")
    print("Thêm 'x10' (vd: 2x10) để chụp liên tiếp 10 ảnh cách nhau 0.4s. Nhập q để thoát.\n")

    counts = count_existing(out_dir)
    while True:
        summary = " | ".join(f"{k}={v}" for k, v in counts.items())
        cmd = input(f"[{summary}] Chọn [1/2/3/q]: ").strip().lower()
        if cmd in ("q", "quit", "exit"):
            break
        if not cmd or cmd[0] not in CLASSES:
            continue

        label = CLASSES[cmd[0]]
        repeat = 1
        if "x" in cmd:
            try:
                repeat = max(1, min(50, int(cmd.split("x", 1)[1])))
            except ValueError:
                repeat = 1

        for i in range(repeat):
            try:
                jpg = fetch_jpeg(url)
                saved = save_image(out_dir, label, jpg)
                counts[label] += 1
                print(f"  [{i + 1}/{repeat}] -> {saved}")
                if i + 1 < repeat:
                    time.sleep(0.4)
            except urllib.error.URLError as exc:
                print(f"[ERR] Không kết nối được {url}: {exc}")
                break


def main() -> int:
    parser = argparse.ArgumentParser(description="Thu thập dataset 3 lớp từ LOCKER_CAM")
    parser.add_argument("--ip", default="192.168.4.1", help="IP của ESP32-S3-CAM (mặc định: 192.168.4.1)")
    parser.add_argument("--out", default="dataset", help="Thư mục lưu ảnh (mặc định: dataset)")
    parser.add_argument("--full", action="store_true", help="Lấy ảnh gốc toàn khung thay vì cắt ROI")
    parser.add_argument("--cli", action="store_true", help="Ép chạy chế độ Terminal (hỗ trợ chụp hàng loạt 1x10)")
    args = parser.parse_args()

    query = "" if args.full else "?roi=1"
    url = f"http://{args.ip}/capture{query}"
    out_dir = Path(args.out)

    print(f"Target URL : {url}")
    print(f"Output dir : {out_dir.resolve()}")

    if args.cli:
        run_cli_loop(url, out_dir)
        return 0

    try:
        import cv2  # noqa: F401
        import numpy  # noqa: F401
        run_opencv_loop(url, out_dir)
    except ImportError:
        run_cli_loop(url, out_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
