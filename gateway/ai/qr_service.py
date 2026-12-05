"""Xử lý sự kiện NEED_QR từ LOCKER_CAM: chụp /capture -> read_qr -> đối chiếu mã vận đơn -> qrResult (TV1)

Luồng (req Mục 2.3, 4.2, 5.2):
    CAM  -> local/locker_cam/event  {"bay":1,"event":"NEED_QR","seq":42,"capture":"http://<ip>/capture"}
    GW   -> GET http://<ip-cam>/capture?roi=1 (lặp tới 5 s) -> qr_reader.verify_qr(ảnh, mã vận đơn)
    GW   -> local/locker_cam/cmd    {"method":"qrResult","params":{"bay":1,"valid":true|false|"UNVERIFIED","code":"..."}}

Mã vận đơn cần đối chiếu: cột locker_state.current_tracking (Kiosk ghi khi shipper nhập mã, gateway/app/db.py).
Ảnh chụp được lưu làm bằng chứng; QR sai được ghi Event Recorder (QR_MISMATCH).

Dùng trong gateway/bridge/gateway_bridge.py:
    self.qr = QrService(publish=lambda t, p: self.local.publish(t, p, qos=1))
    ... khi nhận local/locker_cam/event có event == "NEED_QR":
    self.qr.handle_need_qr(data, cam_ip)
"""
from __future__ import annotations

import json
import os
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable, Optional
from urllib.parse import urlparse

_AI_DIR = Path(__file__).resolve().parent
_APP_DIR = _AI_DIR.parent / "app"
for _p in (_AI_DIR, _APP_DIR):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

TOPIC_CMD = "local/locker_cam/cmd"

try:  # opencv/numpy/requests có thể chưa cài -> vẫn trả UNVERIFIED để CAM không phải chờ hết 6 s
    import qr_reader
except Exception as exc:  # noqa: BLE001
    qr_reader = None
    _QR_IMPORT_ERR = f"{type(exc).__name__}: {exc}"
else:
    _QR_IMPORT_ERR = ""

try:
    import db as locker_db
except Exception:  # noqa: BLE001
    locker_db = None


class QrService:
    def __init__(
        self,
        publish: Callable[[str, str], Any],
        cam_host: str = "",
        db_path: Optional[str] = None,
        evidence_dir: Optional[str] = None,
        deadline_s: float = 5.0,
        skip_qr: Optional[bool] = None,
    ) -> None:
        self.publish = publish
        self.cam_host = cam_host or os.getenv("CAM_HOST", "")          # ghi đè IP CAM nếu cần
        self.db_path = db_path or os.getenv("LOCKER_DB_PATH") or None    # None -> gateway/app/locker.db
        self.evidence_dir = Path(evidence_dir or os.getenv("QR_EVIDENCE_DIR", "gateway/evidence"))
        self.deadline_s = deadline_s
        self.skip_qr = (
            skip_qr
            if skip_qr is not None
            else (os.getenv("QR_SKIP", "1").strip().lower() not in ("0", "false", "no", "off"))
        )
        self._lock = threading.Lock()
        self._done_seq: set[int] = set()
        if self.skip_qr:
            print("[QR] Đang bỏ qua kiểm tra QR (QR_SKIP=1) -> chỉ dựa vào TinyML (UNVERIFIED)")
        elif qr_reader is None:
            print(f"[QR] Không nạp được qr_reader ({_QR_IMPORT_ERR}) -> mọi yêu cầu trả UNVERIFIED")
        else:
            print(f"[QR] Sẵn sàng, bộ giải mã: {qr_reader.backend()}")

    # ------------------------------------------------------------------ API
    def handle_need_qr(self, event: dict[str, Any], cam_ip: str = "") -> None:
        """Gọi từ callback MQTT – không chặn: đọc QR chạy ở thread riêng."""
        seq = int(event.get("seq", 0))
        with self._lock:
            if seq and seq in self._done_seq:      # QoS1 có thể gửi trùng
                return
            self._done_seq.add(seq)
            if len(self._done_seq) > 256:
                self._done_seq = {seq}
        threading.Thread(target=self._run, args=(event, cam_ip), daemon=True, name=f"qr-{seq}").start()

    # ------------------------------------------------------------------ nội bộ
    def _cam_host(self, event: dict[str, Any], cam_ip: str) -> str:
        if self.cam_host:
            return self.cam_host
        url = str(event.get("capture", ""))
        if url:
            host = urlparse(url).netloc
            if host and not host.startswith("0.0.0.0"):
                return host
        return cam_ip

    def _expected_code(self, bay: int) -> str:
        if locker_db is None:
            return ""
        try:
            st = locker_db.get_locker_state(bay, db_path=self.db_path) or {}
        except Exception as exc:  # noqa: BLE001
            print(f"[QR] Lỗi đọc CSDL: {exc}")
            return ""
        return str(st.get("current_tracking") or "")

    def _reply(self, bay: int, valid: Any, code: str = "") -> None:
        payload = json.dumps({"method": "qrResult", "params": {"bay": bay, "valid": valid, "code": code}},
                             ensure_ascii=False)
        self.publish(TOPIC_CMD, payload)

    def _save_evidence(self, jpg: bytes, seq: int, tag: str) -> str:
        if not jpg:
            return ""
        try:
            self.evidence_dir.mkdir(parents=True, exist_ok=True)
            path = self.evidence_dir / f"qr_{time.strftime('%Y%m%d_%H%M%S')}_{seq}_{tag}.jpg"
            path.write_bytes(jpg)
            return str(path)
        except OSError as exc:
            print(f"[QR] Không lưu được ảnh: {exc}")
            return ""

    def _log_event(self, event_type: str, bay: int, image: str, meta: dict[str, Any]) -> None:
        if locker_db is None:
            return
        try:
            locker_db.log_event_db(event_type, bay_id=bay, image_path=image, meta=meta, db_path=self.db_path)
        except Exception as exc:  # noqa: BLE001
            print(f"[QR] Lỗi ghi sự kiện: {exc}")

    def _run(self, event: dict[str, Any], cam_ip: str) -> None:
        bay = int(event.get("bay", 1))
        seq = int(event.get("seq", 0))
        host = self._cam_host(event, cam_ip)
        expected = self._expected_code(bay)

        if self.skip_qr:
            print(f"[QR] seq={seq} ngăn {bay}: bỏ qua QR (QR_SKIP=1) -> UNVERIFIED")
            self._reply(bay, "UNVERIFIED", expected)
            return

        if qr_reader is None or not host:
            print(f"[QR] seq={seq}: thiếu qr_reader hoặc IP CAM -> UNVERIFIED")
            self._reply(bay, "UNVERIFIED")
            return
        if not expected:
            # Không biết mã vận đơn (shipper không nhập qua Kiosk) -> không đối chiếu được
            print(f"[QR] seq={seq}: không có current_tracking cho ngăn {bay} -> UNVERIFIED")
            self._reply(bay, "UNVERIFIED")
            return

        r = qr_reader.scan_from_cam(host, bay, expected, deadline_s=self.deadline_s)
        valid = r["qr_valid"]
        tag = "ok" if valid is True else ("unverified" if valid == "UNVERIFIED" else "mismatch")
        image = self._save_evidence(r["image"], seq, tag)
        print(f"[QR] seq={seq} ngăn {bay}: mong đợi {expected!r}, đọc {r['qr_code']!r} -> {valid} "
              f"({r['attempts']} lần chụp, {r['elapsed_ms']} ms){' | ' + r['error'] if r['error'] else ''}")

        if valid is False:
            self._log_event("QR_MISMATCH", bay, image, {
                "expected": expected,
                "detected": r["qr_code"] or "(không đọc được)",
                "attempt": int(event.get("attempt", 1)),
                "reason": "QR trên hộp không khớp mã đã nhập" if r["qr_code"] else "Không đọc được QR trên hộp",
            })
        self._reply(bay, valid, r["qr_code"])
