"""Đo độ trễ đầu-cuối RPC (Gateway/Dashboard -> CAM -> rpc_resp / động cơ) (TV2 - Thử nghiệm 2)."""

from __future__ import annotations

import argparse
import csv
import json
import os
import statistics
import threading
import time
from pathlib import Path
from typing import Any

import paho.mqtt.client as mqtt
from dotenv import load_dotenv

TOPIC_CMD = "local/locker_cam/cmd"
TOPIC_RESP = "local/locker_cam/rpc_resp"


def percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = (len(ordered) - 1) * pct
    lo = int(idx)
    hi = min(lo + 1, len(ordered) - 1)
    frac = idx - lo
    return ordered[lo] * (1.0 - frac) + ordered[hi] * frac


def run_benchmark(args: argparse.Namespace) -> int:
    load_dotenv()
    host = args.host or os.getenv("LOCAL_MQTT_HOST", "127.0.0.1")
    port = args.port or int(os.getenv("LOCAL_MQTT_PORT", "1883"))
    user = args.user if args.user is not None else os.getenv("LOCAL_MQTT_USER", "")
    pw = args.password if args.password is not None else os.getenv("LOCAL_MQTT_PASS", "")

    connected_evt = threading.Event()
    lock = threading.Lock()
    pending: dict[int, tuple[float, threading.Event, dict[str, Any]]] = {}

    client = mqtt.Client(
        callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
        client_id=f"rpc_latency_bench_{int(time.time())}",
    )
    if user:
        client.username_pw_set(user, pw)

    def on_connect(
        cl: mqtt.Client,
        _ud: Any,
        _flags: mqtt.ConnectFlags,
        reason_code: mqtt.ReasonCode,
        _props: Any,
    ) -> None:
        if reason_code.is_failure:
            print(f"[MQTT] Kết nối thất bại: {reason_code}")
            return
        cl.subscribe(TOPIC_RESP, qos=1)
        connected_evt.set()

    def on_message(_cl: mqtt.Client, _ud: Any, msg: mqtt.MQTTMessage) -> None:
        if msg.topic != TOPIC_RESP:
            return
        t_recv = time.perf_counter()
        try:
            doc = json.loads(msg.payload.decode("utf-8"))
            req_id = int(doc.get("id", 0))
        except Exception:
            return
        with lock:
            item = pending.get(req_id)
            if item is not None:
                t_send, evt, resp_box = item
                resp_box["t_recv"] = t_recv
                resp_box["t_send"] = t_send
                resp_box["doc"] = doc
                evt.set()

    client.on_connect = on_connect
    client.on_message = on_message
    client.connect(host, port, keepalive=30)
    client.loop_start()

    if not connected_evt.wait(timeout=5.0):
        print(f"[ERROR] Không kết nối được Mosquitto tại {host}:{port}")
        client.loop_stop()
        client.disconnect()
        return 1

    time.sleep(0.2)
    rows: list[dict[str, Any]] = []
    ok_rtts: list[float] = []
    timeouts = 0
    base_id = int(time.time() * 1000) % 1_000_000

    params: dict[str, Any] = {}
    if args.method == "reserveLocker":
        params = {"fragile": False}

    print(f"[BENCH] Bắt đầu đo {args.count} lần RPC '{args.method}' tới {host}:{port}...")
    for i in range(args.count):
        req_id = base_id + i + 1
        evt = threading.Event()
        resp_box: dict[str, Any] = {}
        t_send = time.perf_counter()
        with lock:
            pending[req_id] = (t_send, evt, resp_box)

        payload = json.dumps({"method": args.method, "params": params, "id": req_id})
        client.publish(TOPIC_CMD, payload, qos=1)

        got = evt.wait(timeout=args.timeout)
        with lock:
            pending.pop(req_id, None)

        if got:
            rtt_ms = (resp_box["t_recv"] - resp_box["t_send"]) * 1000.0
            doc = resp_box["doc"]
            ok_rtts.append(rtt_ms)
            rows.append({
                "seq": i + 1,
                "id": req_id,
                "method": args.method,
                "status": doc.get("result", "ok"),
                "state": doc.get("state", ""),
                "rtt_ms": round(rtt_ms, 2),
            })
            print(f"  [{i + 1:02d}/{args.count}] id={req_id} -> {doc.get('result')} state={doc.get('state')} rtt={rtt_ms:.2f} ms")
        else:
            timeouts += 1
            rows.append({
                "seq": i + 1,
                "id": req_id,
                "method": args.method,
                "status": "timeout",
                "state": "",
                "rtt_ms": "",
            })
            print(f"  [{i + 1:02d}/{args.count}] id={req_id} -> TIMEOUT (> {args.timeout * 1000:.0f} ms)")

        if i + 1 < args.count and args.interval > 0:
            time.sleep(args.interval)

    client.loop_stop()
    client.disconnect()

    csv_path = Path(args.csv)
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=["seq", "id", "method", "status", "state", "rtt_ms"])
        writer.writeheader()
        writer.writerows(rows)

    print("\n=== KẾT QUẢ ĐO ĐỘ TRỄ RPC (Mục 8 - Thử nghiệm 2) ===")
    print(f"Tổng gửi: {args.count} | Thành công: {len(ok_rtts)} | Timeout: {timeouts}")
    if ok_rtts:
        p50 = percentile(ok_rtts, 0.50)
        p95 = percentile(ok_rtts, 0.95)
        avg = statistics.mean(ok_rtts)
        mn = min(ok_rtts)
        mx = max(ok_rtts)
        passed = p95 <= 1500.0 and timeouts == 0
        print(f"RTT (ms): min={mn:.2f} | avg={avg:.2f} | p50={p50:.2f} | p95={p95:.2f} | max={mx:.2f}")
        print(f"Chỉ tiêu (<= 1500 ms): {'PASS' if passed else 'FAIL'}")
    else:
        print("Chỉ tiêu (<= 1500 ms): FAIL (không có phản hồi)")
    print(f"Đã lưu CSV: {csv_path}")
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Đo độ trễ RPC LAN -> LOCKER_CAM (TV2)")
    parser.add_argument("--host", default="", help="IP Mosquitto (mặc định đọc .env / 127.0.0.1)")
    parser.add_argument("--port", type=int, default=0, help="Cổng Mosquitto (mặc định .env / 1883)")
    parser.add_argument("--user", default=None, help="MQTT username")
    parser.add_argument("--pass", dest="password", default=None, help="MQTT password")
    parser.add_argument("--count", type=int, default=20, help="Số lần gửi RPC (mặc định 20)")
    parser.add_argument(
        "--method",
        default="capture",
        choices=["capture", "resetLocker", "reserveLocker", "unlockLocker"],
        help="Lệnh RPC gửi tới CAM",
    )
    parser.add_argument("--interval", type=float, default=0.3, help="Khoảng nghỉ giữa các lần gửi (giây)")
    parser.add_argument("--timeout", type=float, default=3.0, help="Timeout chờ rpc_resp (giây)")
    parser.add_argument("--csv", default="tests/rpc_latency_results.csv", help="File CSV xuất kết quả")
    raise SystemExit(run_benchmark(parser.parse_args()))


if __name__ == "__main__":
    main()
