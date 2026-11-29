"""Thu thập thống kê ESP-NOW thực tế (RTT & mất gói) từ HTTP API /espnow của LOCKER_CAM (TV2)."""

from __future__ import annotations

import argparse
import csv
import json
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any


def fetch_json(url: str, method: str = "GET", timeout: float = 3.0) -> dict[str, Any]:
    req = urllib.request.Request(url, method=method, data=b"" if method == "POST" else None)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main() -> None:
    parser = argparse.ArgumentParser(description="Đo thống kê ESP-NOW trên firmware LOCKER_CAM thật")
    parser.add_argument("--cam-ip", required=True, help="Địa chỉ IP LAN của ESP32-S3-CAM")
    parser.add_argument("--samples", type=int, default=20, help="Số lần lấy mẫu / kích lệnh latch (mặc định 20)")
    parser.add_argument("--trigger-latch", action="store_true", help="Gửi POST /espnow/latch để đo RTT ACK thực")
    parser.add_argument("--interval", type=float, default=0.5, help="Khoảng nghỉ giữa các mẫu (giây)")
    parser.add_argument("--csv", default="tests/espnow_bench/espnow_live_stats.csv", help="File CSV lưu kết quả")
    args = parser.parse_args()

    base = f"http://{args.cam_ip}"
    rows: list[dict[str, Any]] = []
    print(f"[ESPNOW-LIVE] Thu thập {args.samples} mẫu từ {base}/espnow ...")

    for i in range(args.samples):
        if args.trigger_latch:
            open_val = 1 if (i % 2 == 0) else 0
            try:
                fetch_json(f"{base}/espnow/latch?open={open_val}", method="POST")
            except urllib.error.URLError as exc:
                print(f"  [{i + 1}] Lỗi POST /espnow/latch: {exc}")
            time.sleep(0.15)

        try:
            data = fetch_json(f"{base}/espnow")
        except Exception as exc:
            print(f"  [{i + 1}] Lỗi GET /espnow: {exc}")
            time.sleep(args.interval)
            continue

        stats = data.get("stats", {})
        tx_ok = int(stats.get("tx_ok", 0))
        tx_fail = int(stats.get("tx_fail", 0))
        total_tx = tx_ok + tx_fail
        loss_pct = round((tx_fail * 100.0 / total_tx), 2) if total_tx > 0 else 0.0
        row = {
            "sample": i + 1,
            "node_alive": data.get("node_alive"),
            "channel": data.get("channel"),
            "rx_ok": stats.get("rx_ok", 0),
            "rx_bad": stats.get("rx_bad", 0),
            "tx_ok": tx_ok,
            "tx_fail": tx_fail,
            "retries": stats.get("retries", 0),
            "loss_pct": loss_pct,
            "rtt_ms": stats.get("rtt_ms", 0.0),
            "avg_rtt_ms": stats.get("avg_rtt_ms", 0.0),
        }
        rows.append(row)
        print(
            f"  [{i + 1:02d}/{args.samples}] alive={row['node_alive']} ch={row['channel']} "
            f"rx_ok={row['rx_ok']} tx_ok={tx_ok} fail={tx_fail} ({loss_pct}%) "
            f"rtt={row['rtt_ms']}ms avg={row['avg_rtt_ms']}ms"
        )
        if i + 1 < args.samples:
            time.sleep(args.interval)

    csv_path = Path(args.csv)
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    if rows:
        with csv_path.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
            writer.writeheader()
            writer.writerows(rows)
        last = rows[-1]
        print(
            f"\n=== TỔNG KẾT ===\n"
            f"tx_ok={last['tx_ok']} | tx_fail={last['tx_fail']} | loss={last['loss_pct']}% | "
            f"avg_rtt={last['avg_rtt_ms']} ms\nĐã lưu CSV: {csv_path}"
        )


if __name__ == "__main__":
    main()
