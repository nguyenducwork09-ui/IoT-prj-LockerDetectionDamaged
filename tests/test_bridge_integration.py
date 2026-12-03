"""Kiểm thử tích hợp Gateway Bridge <-> DB <-> OTP <-> Event Recorder <-> CoreIOT Telemetry."""

import os
import sys
import tempfile
import time

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(CURRENT_DIR)
GATEWAY_DIR = os.path.join(PROJECT_ROOT, "gateway")
BRIDGE_DIR = os.path.join(GATEWAY_DIR, "bridge")
for p in (GATEWAY_DIR, BRIDGE_DIR):
    if p not in sys.path:
        sys.path.insert(0, p)

from app.db import get_locker_state, get_order, update_locker_state
from app.events import get_events
from app.otp import verify_otp
from gateway_bridge import DEV_CAM, DEV_LOCKER, LockerGatewayBridge


def test_bridge_db_otp_events_integration():
    print("=== BẮT ĐẦU KIỂM THỬ TÍCH HỢP BRIDGE <-> DB <-> OTP <-> EVENTS ===")

    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        test_db = f.name
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as fb:
        buf_db = fb.name

    os.environ["OFFLINE_BUFFER_DB"] = buf_db
    sent_telemetry: list[tuple[str, dict]] = []
    sent_attrs: list[tuple[str, dict]] = []
    published_local: list[tuple[str, str]] = []

    try:
        bridge = LockerGatewayBridge(start_ota=False, db_path=test_db, overdue_sec=1)
        bridge.coreiot.send_telemetry = lambda dev, vals, ts_ms=None: sent_telemetry.append((dev, dict(vals)))
        bridge.coreiot.send_attributes = lambda dev, attrs: sent_attrs.append((dev, dict(attrs)))
        bridge.local.publish = lambda topic, payload, qos=1, retain=False: published_local.append((topic, payload))

        # 1. Shipper đăng ký mã trên Kiosk -> DB có current_tracking = SPX123456
        update_locker_state(1, state="OPEN_DEPOSIT", current_tracking="SPX123456", locked=0, db_path=test_db)
        bridge._handle_cam_state({"state": "OPEN_DEPOSIT", "box_class": "EMPTY", "height_cm": 0.0})

        # 2. CAM chuyển sang OCCUPIED (BOX_OK) -> Bridge phải tự sync DB, sinh OTP thật, gửi otp_code lên CoreIOT & ghi DEPOSIT
        bridge._handle_cam_state({
            "state": "OCCUPIED",
            "box_class": "BOX_OK",
            "box_conf": 0.94,
            "qr_valid": True,
            "height_cm": 8.5,
            "espnow_ok": True,
        })
        st = get_locker_state(1, db_path=test_db)
        assert st["state"] == "OCCUPIED" and st["locked"] == 1 and st["current_tracking"] == "SPX123456"
        assert st["height_mm"] == 85

        locker_tel = [vals for dev, vals in sent_telemetry if dev == DEV_LOCKER][-1]
        assert locker_tel.get("current_tracking") == "SPX123456"
        otp_code = locker_tel.get("otp_code", "")
        assert len(otp_code) == 6 and otp_code.isdigit(), f"Bridge phải gửi otp_code 6 số, nhận: {otp_code!r}"

        evs = get_events(event_types=["DEPOSIT"], db_path=test_db)
        assert len(evs) == 1 and evs[0]["meta"]["tracking_code"] == "SPX123456"
        print(f"[PASS] CAM -> OCCUPIED tự sinh OTP={otp_code}, đẩy CoreIOT & ghi DEPOSIT.")

        # 3. Khách nhập OTP vừa sinh -> verify_otp hợp lệ
        ok, code, _, _ = verify_otp(1, otp_code, db_path=test_db)
        assert ok and code == "SUCCESS"
        assert get_order("SPX123456", db_path=test_db)["status"] == "DELIVERED"
        print("[PASS] OTP do Bridge sinh xác thực chuẩn trên Kiosk/otp.py.")

        # 4. Overdue watchdog sau 1 giây -> gửi overdue=True & ghi OVERDUE
        time.sleep(1.1)
        assert bridge.check_overdue() is True
        assert any(dev == DEV_LOCKER and vals.get("overdue") is True for dev, vals in sent_telemetry)
        assert len(get_events(event_types=["OVERDUE"], db_path=test_db)) == 1
        print("[PASS] Kiểm tra quá hạn tự gửi telemetry overdue=True & ghi OVERDUE.")

        # 5. CoreIOT RPC unlockLocker (khi CAM online) -> OPEN_PICKUP -> EMPTY tự ghi PICKUP + xóa tracking trên DB
        bridge._handle_lwt(DEV_CAM, "online")
        update_locker_state(1, state="OCCUPIED", current_tracking="GHN888999", locked=1, db_path=test_db)
        bridge._on_coreiot_rpc(DEV_LOCKER, 77, "unlockLocker", {})
        assert bridge._last_unlock_source == "CoreIOT_RPC"
        bridge._handle_cam_state({"state": "OPEN_PICKUP", "box_class": "BOX_OK", "height_cm": 8.0})
        bridge._handle_cam_state({"state": "EMPTY", "box_class": "EMPTY", "height_cm": 0.0})

        st_empty = get_locker_state(1, db_path=test_db)
        assert st_empty["state"] == "EMPTY" and st_empty["current_tracking"] is None
        assert get_order("GHN888999", db_path=test_db)["status"] == "DELIVERED"
        assert len(get_events(event_types=["PICKUP"], db_path=test_db)) >= 2
        print("[PASS] CoreIOT RPC mở tủ & đóng về EMPTY tự ghi PICKUP + DELIVERED.")

        # 6. CAM báo hộp móp dễ vỡ -> REJECTED + ghi DAMAGED
        update_locker_state(1, state="OPEN_DEPOSIT", current_tracking="VNP555666", locked=0, db_path=test_db)
        bridge._handle_cam_state({"state": "OPEN_DEPOSIT", "box_class": "EMPTY"})
        bridge._handle_cam_state({"state": "REJECTED", "box_class": "BOX_DAMAGED", "box_conf": 0.91, "fragile": True, "height_cm": 7.0})
        assert get_locker_state(1, db_path=test_db)["state"] == "REJECTED"
        assert len(get_events(event_types=["DAMAGED"], db_path=test_db)) == 1
        print("[PASS] CAM -> REJECTED (BOX_DAMAGED) tự sync DB & ghi DAMAGED.")

        # 7. CAM báo TAMPER -> sync DB & ghi TAMPER
        bridge._handle_cam_state({"state": "TAMPER", "box_class": "EMPTY", "height_cm": 0.0})
        assert get_locker_state(1, db_path=test_db)["state"] == "TAMPER"
        assert len(get_events(event_types=["TAMPER"], db_path=test_db)) == 1
        print("[PASS] CAM -> TAMPER tự sync DB & ghi TAMPER.")

        # 8. LWT Offline -> gửi device_status=OFFLINE & ghi DEVICE_OFFLINE
        bridge._handle_lwt(DEV_CAM, "offline")
        assert any(dev == DEV_CAM and vals.get("device_status") == "OFFLINE" for dev, vals in sent_telemetry)
        assert len(get_events(event_types=["DEVICE_OFFLINE"], db_path=test_db)) == 1
        print("[PASS] LWT Offline tự gửi device_status=OFFLINE & ghi DEVICE_OFFLINE.")

        print("\n🎉 TOÀN BỘ TEST TÍCH HỢP BRIDGE <-> DB <-> OTP <-> EVENTS ĐÃ PASS 100%! 🎉")
    finally:
        bridge.buffer.close()
        for p in (test_db, buf_db):
            if os.path.exists(p):
                os.remove(p)


if __name__ == "__main__":
    test_bridge_db_otp_events_integration()
