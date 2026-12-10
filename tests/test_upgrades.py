"""Kiểm thử 3 nâng cấp mới: Offline-CAM CoreIOT Unlock Sync, OTP Expiration/Reissue, và SMTP Email Notifier."""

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

from app.db import add_order, get_connection, get_locker_state, get_order, init_db, is_bay_physically_occupied, update_locker_state
from app.events import get_events
from app.notifier import send_alert_email, send_otp_email
from app.otp import generate_otp, get_active_otp_info, get_default_otp_validity_sec, reissue_otp, verify_otp
from gateway_bridge import DEV_LOCKER, LockerGatewayBridge


class _FakeSMTP:
    """Mock SMTP server để kiểm tra payload Email thực tế mà không cần Internet/Gmail thật."""

    sent_messages: list[dict] = []

    def __init__(self, host, port, timeout=6):
        self.host = host
        self.port = port
        self.logged_in = None

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def login(self, user, pwd):
        self.logged_in = (user, pwd)

    def send_message(self, msg):
        _FakeSMTP.sent_messages.append({
            "to": msg["To"],
            "from": msg["From"],
            "subject": msg["Subject"],
            "body": msg.get_body(preferencelist=("plain",)).get_content(),
            "logged_in": self.logged_in,
        })


def test_upgrades():
    print("=== KIỂM THỬ 3 NÂNG CẤP (SYNC COREIOT - OTP EXPIRE/REISSUE - EMAIL SMTP) ===")

    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        test_db = f.name
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as fb:
        buf_db = fb.name

    _FakeSMTP.sent_messages.clear()
    prev_env = {k: os.environ.get(k) for k in ("OFFLINE_BUFFER_DB", "SMTP_EMAIL", "SMTP_APP_PASSWORD", "ADMIN_NOTIFY_EMAIL", "OTP_VALIDITY_SEC")}
    os.environ["OFFLINE_BUFFER_DB"] = buf_db
    os.environ["SMTP_EMAIL"] = "locker.demo@gmail.com"
    os.environ["SMTP_APP_PASSWORD"] = "abcd efgh ijkl mnop"
    os.environ["ADMIN_NOTIFY_EMAIL"] = "admin.bql@gmail.com"
    os.environ["OTP_VALIDITY_SEC"] = "86400"

    try:
        init_db(test_db)

        # ----------------------------------------------------------------------
        # TEST 1: DB migration recipient_email + SMTP Notifier (OTP & Alert)
        # ----------------------------------------------------------------------
        add_order("EMAIL001", "Thanh Hai", "0909111222", "hai.receiver@gmail.com", db_path=test_db)
        order = get_order("EMAIL001", db_path=test_db)
        assert order is not None and order["recipient_email"] == "hai.receiver@gmail.com"
        assert get_default_otp_validity_sec() == 86400

        ok_mail, msg_mail = send_otp_email(
            order["recipient_email"], "EMAIL001", "654321", 86400, smtp_factory=_FakeSMTP
        )
        assert ok_mail, msg_mail
        assert len(_FakeSMTP.sent_messages) == 1
        sent = _FakeSMTP.sent_messages[0]
        assert sent["to"] == "hai.receiver@gmail.com"
        assert "654321" in sent["body"] and "EMAIL001" in sent["subject"]

        ok_alert, msg_alert = send_alert_email(
            "TAMPER", "EMAIL001", "Cửa bị cạy lúc đang khóa", smtp_factory=_FakeSMTP
        )
        assert ok_alert, msg_alert
        assert _FakeSMTP.sent_messages[-1]["to"] == "admin.bql@gmail.com"
        assert "TAMPER" in _FakeSMTP.sent_messages[-1]["subject"] or "phá tủ" in _FakeSMTP.sent_messages[-1]["subject"]
        print("[PASS] Nâng cấp 3: Cột recipient_email & Gmail SMTP Notifier hoạt động chuẩn xác.")

        # ----------------------------------------------------------------------
        # TEST 2: OTP Hết Hạn -> get_active_otp_info -> Admin cấp lại OTP mới
        # ----------------------------------------------------------------------
        update_locker_state(1, state="OCCUPIED", current_tracking="EMAIL001", locked=1, db_path=test_db)
        expired_otp = generate_otp(1, tracking_code="EMAIL001", validity_seconds=-5, db_path=test_db)
        info = get_active_otp_info(1, db_path=test_db)
        assert info is not None and info["is_expired"] is True

        ok_exp, code_exp, _, _ = verify_otp(1, expired_otp, db_path=test_db)
        assert not ok_exp and code_exp == "EXPIRED"

        new_otp, tr_code, _ = reissue_otp(1, db_path=test_db)
        assert tr_code == "EMAIL001" and len(new_otp) == 6
        info_new = get_active_otp_info(1, db_path=test_db)
        assert info_new is not None and info_new["is_expired"] is False
        assert len(get_events(event_types=["OTP_REISSUE"], db_path=test_db)) == 1

        ok_re, code_re, _, _ = verify_otp(1, new_otp, db_path=test_db)
        assert ok_re and code_re == "SUCCESS"
        print("[PASS] Nâng cấp 2: Phát hiện OTP hết hạn & Admin cấp lại OTP mới thành công.")

        # ----------------------------------------------------------------------
        # TEST 3: CoreIOT RPC unlockLocker / resetLocker khi LOCKER_CAM offline
        # ----------------------------------------------------------------------
        add_order("RPC999", "Khach Remote", "0908000111", "remote@gmail.com", db_path=test_db)
        update_locker_state(1, state="OCCUPIED", current_tracking="RPC999", locked=1, db_path=test_db)

        sent_telemetry = []
        rpc_resps = []
        offline_pubs = []
        bridge = LockerGatewayBridge(start_ota=False, db_path=test_db, overdue_sec=60)
        bridge.coreiot.send_telemetry = lambda dev, vals, ts_ms=None: sent_telemetry.append((dev, dict(vals)))
        bridge.coreiot.send_rpc_response = lambda dev, rid, data: rpc_resps.append((dev, rid, dict(data)))
        bridge.local.publish = lambda topic, payload, qos=1, retain=False: offline_pubs.append((topic, payload))

        bridge._on_coreiot_rpc(DEV_LOCKER, 100, "reserveLocker", {"tracking_code": "RPC999", "fragile": False})
        assert ("cmnd/locker_node/Latch", "1") in offline_pubs
        assert get_locker_state(1, db_path=test_db)["state"] == "OPEN_DEPOSIT"

        offline_pubs.clear()
        update_locker_state(1, state="OCCUPIED", current_tracking="RPC999", locked=1, db_path=test_db)
        bridge._on_coreiot_rpc(DEV_LOCKER, 101, "unlockLocker", {"bay": 1})
        st_open = get_locker_state(1, db_path=test_db)
        assert st_open["state"] == "OPEN_PICKUP" and st_open["locked"] == 0
        assert ("cmnd/locker_node/Latch", "1") in offline_pubs
        assert get_order("RPC999", db_path=test_db)["status"] == "DELIVERED"
        assert any(rid == 101 and d.get("state") == "OPEN_PICKUP" for _, rid, d in rpc_resps)

        offline_pubs.clear()
        bridge._on_coreiot_rpc(DEV_LOCKER, 102, "resetLocker", {})
        st_empty = get_locker_state(1, db_path=test_db)
        assert ("cmnd/locker_node/Latch", "0") in offline_pubs
        assert st_empty["state"] == "EMPTY" and st_empty["locked"] == 1 and st_empty["current_tracking"] is None
        print("[PASS] Nâng cấp 1: CoreIOT RPC reserveLocker/unlockLocker/resetLocker đồng bộ DB và điều khiển YoloUNO khi CAM offline.")

        # ----------------------------------------------------------------------
        # TEST 4: Cảm biến hiện diện (item_present) chặn đóng tủ nếu chưa lấy đồ
        # ----------------------------------------------------------------------
        update_locker_state(1, state="OPEN_PICKUP", current_tracking="EMAIL001", locked=0, height_mm=85, item_present=1, db_path=test_db)
        assert is_bay_physically_occupied(get_locker_state(1, db_path=test_db)) is True

        # Cảm biến YoloUNO báo vẫn còn hàng -> phải chặn đóng
        bridge._handle_node_sensor({"Locker": {"Height": 8.5, "Ir": 1, "Present": 1, "Latch": 1, "CamHbMs": 500}})
        assert is_bay_physically_occupied(get_locker_state(1, db_path=test_db)) is True

        # Người dùng nhấc hộp hàng ra -> cảm biến báo Present=0, Height=0 -> mới cho phép đóng
        bridge._handle_node_sensor({"Locker": {"Height": 0.0, "Ir": 0, "Present": 0, "Latch": 1, "CamHbMs": 500}})
        assert is_bay_physically_occupied(get_locker_state(1, db_path=test_db)) is False
        print("[PASS] Bảo vệ chống đóng tủ khi chưa lấy đồ (YoloUNO Present -> DB -> Kiosk) hoạt động chuẩn xác.")

        # ----------------------------------------------------------------------
        # TEST 5: Mở tủ khẩn cấp (CoreIOT unlockLocker) khi CAM đang EMPTY
        # ----------------------------------------------------------------------
        pub_topics = []
        bridge.local.publish = lambda topic, payload, qos=1, retain=False: pub_topics.append((topic, payload))
        bridge._handle_lwt("LOCKER_CAM", "online")
        bridge._handle_cam_state({"state": "EMPTY", "box_class": "EMPTY", "height_cm": 0.0})
        bridge._on_coreiot_rpc(DEV_LOCKER, 103, "unlockLocker", {"bay": 1})
        assert ("cmnd/locker_node/Latch", "1") in pub_topics
        bridge._on_coreiot_rpc(DEV_LOCKER, 104, "resetLocker", {})
        assert ("cmnd/locker_node/Latch", "0") in pub_topics
        print("[PASS] Mở tủ khẩn cấp khi CAM ở EMPTY tự kích hoạt dự phòng cmnd/locker_node/Latch=1/0.")

        # ----------------------------------------------------------------------
        # TEST 6: Đóng tủ từ xa (lockLocker) khi tủ trống và khi còn hàng
        # ----------------------------------------------------------------------
        pub_topics.clear()
        rpc_resps.clear()
        bridge._handle_node_sensor({"Locker": {"Height": 0.0, "Ir": 0, "Present": 0, "Latch": 1, "CamHbMs": 500}})
        bridge._on_coreiot_rpc(DEV_LOCKER, 105, "lockLocker", {"bay": 1})
        assert ("cmnd/locker_node/Latch", "0") in pub_topics
        assert get_locker_state(1, db_path=test_db)["state"] == "EMPTY"
        assert get_locker_state(1, db_path=test_db)["locked"] == 1
        assert any(rid == 105 and d.get("locked") is True and d.get("state") == "EMPTY" for _, rid, d in rpc_resps)

        # Trường hợp vẫn còn hàng trong tủ -> đóng chốt khóa & giữ/chuyển về OCCUPIED
        pub_topics.clear()
        rpc_resps.clear()
        update_locker_state(1, state="OPEN_PICKUP", current_tracking="EMAIL001", locked=0, height_mm=90, item_present=1, db_path=test_db)
        bridge._handle_cam_state({"state": "OPEN_PICKUP", "box_class": "BOX_OK", "height_cm": 9.0})
        bridge._handle_node_sensor({"Locker": {"Height": 9.0, "Ir": 1, "Present": 1, "Latch": 1, "CamHbMs": 500}})
        bridge._on_coreiot_rpc(DEV_LOCKER, 106, "closeLocker", {"bay": 1})
        assert ("cmnd/locker_node/Latch", "0") in pub_topics
        assert get_locker_state(1, db_path=test_db)["state"] == "OCCUPIED"
        assert get_locker_state(1, db_path=test_db)["locked"] == 1
        assert any(rid == 106 and d.get("locked") is True and d.get("state") == "OCCUPIED" for _, rid, d in rpc_resps)
        print("[PASS] Đóng tủ từ xa (lockLocker/closeLocker) khóa Latch=0 và đồng bộ DB/CoreIOT chuẩn xác.")

        bridge.buffer.close()
        print("\n🎉 TẤT CẢ 3 NÂNG CẤP ĐÃ VƯỢT QUA BÀI TEST TỰ ĐỘNG 100%! 🎉")
    finally:
        for k, v in prev_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        for p in (test_db, buf_db):
            if os.path.exists(p):
                os.remove(p)


if __name__ == "__main__":
    test_upgrades()
