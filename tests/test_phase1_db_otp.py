"""
Unit test kiểm thử Giai đoạn 1: Cơ sở dữ liệu và Cơ chế OTP (TV3)
Kiểm tra:
1. Khởi tạo DB & các bảng (orders, locker_state, otp_records, events)
2. Sinh mã OTP 6 số ngẫu nhiên & băm SHA-256 (không lưu plaintext)
3. Xác thực OTP thành công
4. Xác thực sai 1 lần, 2 lần -> hiển thị số lần còn lại
5. Xác thực sai 3 lần -> kích hoạt khóa 60s & ghi sự kiện OTP_BRUTEFORCE
6. Kiểm tra chặn thao tác khi đang bị khóa
"""

import os
import sys
import tempfile
import sqlite3

# Thêm thư mục gốc dự án vào sys.path để import
current_dir = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.dirname(current_dir)
sys.path.insert(0, os.path.join(project_root, "gateway"))

from app.db import init_db, get_connection, get_order, get_locker_state, update_locker_state
from app.otp import generate_otp, verify_otp, get_otp_lock_status


def test_phase_1():
    print("=== BẮT ĐẦU KIỂM THỬ GIAI ĐOẠN 1 (DB & OTP) ===")
    
    # Tạo database tạm để test độc lập
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        test_db_path = f.name

    try:
        # 1. Khởi tạo DB
        init_db(test_db_path)
        print("[PASS] Khởi tạo DB thành công.")

        # Kiểm tra bảng orders mẫu
        order = get_order("SPX123456", db_path=test_db_path)
        assert order is not None, "Đơn hàng mẫu SPX123456 phải tồn tại!"
        assert order["status"] == "PENDING"
        print(f"[PASS] Kiểm tra đơn hàng mẫu: {order['tracking_code']} - {order['recipient_name']}")

        # Kiểm tra trạng thái tủ
        state = get_locker_state(1, db_path=test_db_path)
        assert state["state"] == "EMPTY"
        assert state["locked"] == 1
        print("[PASS] Trạng thái tủ khởi tạo là EMPTY và đang KHÓA.")

        # 2. Sinh mã OTP
        otp = generate_otp(bay_id=1, tracking_code="SPX123456", validity_seconds=300, db_path=test_db_path)
        assert len(otp) == 6 and otp.isdigit(), "Mã OTP phải gồm 6 chữ số!"
        print(f"[PASS] Sinh OTP thành công: {otp}")

        # Kiểm tra an toàn: Trong DB không có plaintext OTP
        conn = get_connection(test_db_path)
        row = conn.execute("SELECT otp_hash, salt FROM otp_records WHERE tracking_code = 'SPX123456'").fetchone()
        conn.close()
        assert row is not None
        assert row["otp_hash"] != otp, "DB không được chứa plaintext OTP!"
        print("[PASS] Bảo mật: DB chỉ lưu bản băm SHA-256 + Salt.")

        # 3. Test nhập sai lần 1
        ok, code, msg, extra = verify_otp(bay_id=1, input_otp="000000", db_path=test_db_path)
        assert not ok and code == "WRONG" and extra == 2
        print(f"[PASS] Nhập sai lần 1: Còn {extra} lần thử.")

        # Test nhập sai lần 2
        ok, code, msg, extra = verify_otp(bay_id=1, input_otp="111111", db_path=test_db_path)
        assert not ok and code == "WRONG" and extra == 1
        print(f"[PASS] Nhập sai lần 2: Còn {extra} lần thử.")

        # Test nhập sai lần 3 -> Khóa 60s
        ok, code, msg, extra = verify_otp(bay_id=1, input_otp="222222", db_path=test_db_path)
        assert not ok and code == "BLOCKED" and extra == 60
        print(f"[PASS] Nhập sai lần 3: Đã khóa nhập trong {extra} giây.")

        # Kiểm tra trạng thái khóa
        is_locked, sec = get_otp_lock_status(bay_id=1, db_path=test_db_path)
        assert is_locked and sec > 0
        print(f"[PASS] Xác nhận trạng thái khóa: Đang khóa (còn {sec}s).")

        # Thử nhập khi đang bị khóa
        ok, code, msg, extra = verify_otp(bay_id=1, input_otp=otp, db_path=test_db_path)
        assert not ok and code == "LOCKED"
        print("[PASS] Thử nhập OTP đúng trong lúc bị khóa: Bị chặn chuẩn xác.")

        # Kiểm tra sự kiện OTP_BRUTEFORCE đã được ghi vào bảng events
        conn = get_connection(test_db_path)
        event = conn.execute("SELECT * FROM events WHERE event_type = 'OTP_BRUTEFORCE'").fetchone()
        conn.close()
        assert event is not None, "Phải ghi nhận sự kiện OTP_BRUTEFORCE vào events!"
        print(f"[PASS] Sự kiện ghi nhận tự động: {event['event_type']} tại bay {event['bay_id']}.")

        # 4. Sinh một OTP mới để test luồng nhập thành công
        otp2 = generate_otp(bay_id=1, tracking_code="SPX123456", validity_seconds=300, db_path=test_db_path)
        ok, code, msg, extra = verify_otp(bay_id=1, input_otp=otp2, db_path=test_db_path)
        assert ok and code == "SUCCESS"
        print(f"[PASS] Nhập đúng OTP: {msg} (Mã đơn: {extra})")

        # Kiểm tra trạng thái đơn hàng đã đổi thành DELIVERED
        order_updated = get_order("SPX123456", db_path=test_db_path)
        assert order_updated["status"] == "DELIVERED"
        print("[PASS] Đơn hàng tự động cập nhật trạng thái: DELIVERED.")

        print("\n🎉 TẤT CẢ CÁC BÀI TEST GIAI ĐOẠN 1 ĐÃ VƯỢT QUA 100%! 🎉")

    finally:
        if os.path.exists(test_db_path):
            os.remove(test_db_path)


if __name__ == "__main__":
    test_phase_1()

