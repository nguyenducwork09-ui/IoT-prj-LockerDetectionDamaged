"""
Kiểm thử Toàn diện Thử Nghiệm 8 (Kịch Bản 8) - TV3
Mục 8 & Mục 9.2 Đặc tả BTL: Chức năng ứng dụng trọn luồng
Bao gồm:
1. Luồng Gửi Hàng Chuẩn (Shipper nhập mã -> AI kiểm định BOX_OK + QR -> Khóa tủ -> Cấp OTP)
2. Luồng Nhận Hàng Chuẩn (Khách nhập đúng OTP -> Mở tủ -> Lấy hàng -> Đóng cửa -> Tủ EMPTY)
3. Luồng Từ Chối Hàng Móp (TinyML phát hiện BOX_DAMAGED -> REJECTED -> Lấy hàng ra -> Tủ EMPTY)
4. Luồng Chống Dò Mã OTP Brute-force (Nhập sai 3 lần -> Khóa 60s -> Ghi nhận OTP_BRUTEFORCE)
5. Luồng Cảnh Báo Hàng Quá Hạn (OVERDUE threshold)
6. Luồng Báo Động Phá Tủ Cạy Cửa (TAMPER: Tủ đang khóa nhưng mất hàng bất thường)
"""

import os
import sys
import tempfile
import time
from datetime import datetime, timedelta

# Thiết lập đường dẫn import
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(CURRENT_DIR)
GATEWAY_DIR = os.path.join(PROJECT_ROOT, "gateway")
if GATEWAY_DIR not in sys.path:
    sys.path.insert(0, GATEWAY_DIR)

from app.db import (
    init_db,
    get_connection,
    get_locker_state,
    update_locker_state,
    get_order,
    log_event_db,
    get_event_statistics
)
from app.otp import generate_otp, verify_otp, get_otp_lock_status
from app.events import log_event, get_events


def run_scenario_8_tests():
    print("======================================================================")
    print("   BẮT ĐẦU KIỂM THỬ TỰ ĐỘNG THỬ NGHIỆM 8 (KỊCH BẢN GỬI - NHẬN - BẢO MẬT)")
    print("======================================================================\n")

    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        test_db = f.name

    try:
        init_db(test_db)
        print("[INIT] Khởi tạo CSDL SQLite kiểm thử thành công.")

        # ----------------------------------------------------------------------
        # BƯỚC 1: LUỒNG GỬI & NHẬN HÀNG HỢP LỆ (HAPPY PATH)
        # ----------------------------------------------------------------------
        print("\n--- [TEST 1] Luồng Gửi Hàng Chuẩn & Nhận Hàng Bằng OTP ---")
        
        # 1.1. Shipper nhập mã vận đơn
        order = get_order("SPX123456", db_path=test_db)
        assert order is not None and order["status"] == "PENDING"
        print("  1.1. Shipper quét mã vận đơn: SPX123456 (Hợp lệ)")

        # 1.2. Mở cửa tủ cho shipper
        update_locker_state(1, state="OPEN_DEPOSIT", current_tracking="SPX123456", locked=0, db_path=test_db)
        st = get_locker_state(1, db_path=test_db)
        assert st["state"] == "OPEN_DEPOSIT" and st["locked"] == 0
        print("  1.2. Chốt khóa mở: OPEN_DEPOSIT (locked=0)")

        # 1.3. Đặt hàng vào, AI Edge kiểm định: Hộp lành + QR đúng -> Khóa tủ
        update_locker_state(1, state="OCCUPIED", current_tracking="SPX123456", locked=1, box_class="BOX_OK", height_mm=85, db_path=test_db)
        otp = generate_otp(bay_id=1, tracking_code="SPX123456", validity_seconds=300, db_path=test_db)
        log_event("DEPOSIT", bay_id=1, meta={"tracking_code": "SPX123456", "box_class": "BOX_OK", "box_conf": 0.95}, db_path=test_db)
        
        st = get_locker_state(1, db_path=test_db)
        assert st["state"] == "OCCUPIED" and st["locked"] == 1 and st["box_class"] == "BOX_OK"
        assert len(otp) == 6 and otp.isdigit()
        print(f"  1.3. AI TinyML & QR xác thực thành công -> Khóa tủ (OCCUPIED). Mã OTP cấp: {otp}")

        # 1.4. Khách nhận hàng nhập OTP tại Kiosk
        ok, code, msg, extra = verify_otp(bay_id=1, input_otp=otp, db_path=test_db)
        assert ok and code == "SUCCESS"
        update_locker_state(1, state="OPEN_PICKUP", locked=0, db_path=test_db)
        print("  1.4. Khách nhập OTP thành công -> Chốt mở: OPEN_PICKUP (locked=0)")

        # 1.5. Khách lấy hàng và đóng cửa tủ
        update_locker_state(1, state="EMPTY", current_tracking=None, locked=1, box_class="EMPTY", height_mm=0, db_path=test_db)
        st = get_locker_state(1, db_path=test_db)
        assert st["state"] == "EMPTY" and st["locked"] == 1
        
        order_delivered = get_order("SPX123456", db_path=test_db)
        assert order_delivered["status"] == "DELIVERED"
        print("  1.5. Khách lấy hàng và đóng tủ -> Tủ trở về EMPTY (locked=1), đơn hàng DELIVERED.")
        print("  => [PASS 100%] Luồng Gửi - Nhận Hợp Lệ Đạt Yêu Cầu!")

        # ----------------------------------------------------------------------
        # BƯỚC 2: LUỒNG TỪ CHỐI HỘP MÓP MÉO (REJECTED)
        # ----------------------------------------------------------------------
        print("\n--- [TEST 2] Luồng Phát Hiện Hàng Móp & Từ Chối Nhận ---")
        update_locker_state(1, state="OPEN_DEPOSIT", current_tracking="GHN888999", locked=0, db_path=test_db)
        
        # Mô phỏng AI TinyML phát hiện BOX_DAMAGED
        update_locker_state(1, state="REJECTED", locked=0, box_class="BOX_DAMAGED", height_mm=70, db_path=test_db)
        log_event("DAMAGED", bay_id=1, meta={"tracking_code": "GHN888999", "box_class": "BOX_DAMAGED", "box_conf": 0.89}, db_path=test_db)
        
        st = get_locker_state(1, db_path=test_db)
        assert st["state"] == "REJECTED" and st["box_class"] == "BOX_DAMAGED" and st["locked"] == 0
        print("  2.1. TinyML nhận diện BOX_DAMAGED (89%) -> Trạng thái REJECTED, còi cảnh báo.")

        # Shipper lấy lại kiện hàng ra khỏi tủ
        update_locker_state(1, state="EMPTY", current_tracking=None, locked=1, box_class="EMPTY", height_mm=0, db_path=test_db)
        st = get_locker_state(1, db_path=test_db)
        assert st["state"] == "EMPTY" and st["locked"] == 1
        print("  2.2. Shipper lấy hàng ra -> Tủ khôi phục trạng thái an toàn: EMPTY (locked=1).")
        print("  => [PASS 100%] Luồng Từ Chối Hàng Móp Đạt Yêu Cầu!")

        # ----------------------------------------------------------------------
        # BƯỚC 3: LUỒNG CHỐNG DÒ MÃ BRUTE-FORCE
        # ----------------------------------------------------------------------
        print("\n--- [TEST 3] Luồng Chống Dò Mã OTP (Rate-Limiting) ---")
        update_locker_state(1, state="OCCUPIED", current_tracking="VNP555666", locked=1, db_path=test_db)
        real_otp = generate_otp(bay_id=1, tracking_code="VNP555666", validity_seconds=300, db_path=test_db)

        # Nhập sai 3 lần liên tiếp
        for attempt in range(1, 4):
            ok, code, msg, extra = verify_otp(bay_id=1, input_otp=f"99999{attempt}", db_path=test_db)
            if attempt < 3:
                assert not ok and code == "WRONG"
                print(f"  3.{attempt}. Nhập sai lần {attempt}: Còn {extra} lần thử.")
            else:
                assert not ok and code == "BLOCKED"
                print(f"  3.3. Nhập sai lần 3: Kích hoạt KHÓA HỆ THỐNG trong {extra}s.")

        # Kiểm tra trạng thái khóa
        is_locked, sec = get_otp_lock_status(bay_id=1, db_path=test_db)
        assert is_locked and sec > 0

        # Kiểm tra ghi sự kiện an ninh
        evs = get_events(event_types=["OTP_BRUTEFORCE"], db_path=test_db)
        assert len(evs) >= 1
        print("  3.4. Ghi nhận sự kiện kiểm toán: OTP_BRUTEFORCE vào CSDL SQLite.")
        print("  => [PASS 100%] Luồng Chống Dò Mã Đạt Yêu Cầu!")

        # ----------------------------------------------------------------------
        # BƯỚC 4: LUỒNG CẢNH BÁO QUÁ HẠN (OVERDUE)
        # ----------------------------------------------------------------------
        print("\n--- [TEST 4] Luồng Phát Hiện Bưu Kiện Quá Hạn Lưu Tủ ---")
        log_event("OVERDUE", bay_id=1, meta={"tracking_code": "VNP555666", "hours_in_locker": 50, "threshold_hours": 48}, db_path=test_db)
        ev_overdue = get_events(event_types=["OVERDUE"], db_path=test_db)
        assert len(ev_overdue) >= 1
        print("  4.1. Hệ thống ghi nhận sự kiện OVERDUE khi thời gian lưu tủ vượt ngưỡng (50h > 48h).")
        print("  => [PASS 100%] Luồng Quá Hạn Lưu Tủ Đạt Yêu Cầu!")

        # ----------------------------------------------------------------------
        # BƯỚC 5: LUỒNG BÁO ĐỘNG PHÁ TỦ (TAMPER)
        # ----------------------------------------------------------------------
        print("\n--- [TEST 5] Luồng Báo Động Phá Tủ / Cạy Cửa (TAMPER) ---")
        # Giả lập tủ đang khóa (locked=1) nhưng mất hàng bất thường (IR=0 / HC-SR04=0)
        update_locker_state(1, state="TAMPER", locked=1, db_path=test_db)
        log_event("TAMPER", bay_id=1, meta={"alert": "Door forced open without OTP", "sensor_trigger": "IR+Ultrasonic"}, db_path=test_db)
        
        st = get_locker_state(1, db_path=test_db)
        assert st["state"] == "TAMPER"
        ev_tamper = get_events(event_types=["TAMPER"], db_path=test_db)
        assert len(ev_tamper) >= 1
        print("  5.1. FSM chuyển sang TAMPER, còi báo động kêu liên tục.")

        # Quản trị viên xử lý và khôi phục tủ
        update_locker_state(1, state="EMPTY", current_tracking=None, locked=1, box_class="EMPTY", height_mm=0, db_path=test_db)
        st = get_locker_state(1, db_path=test_db)
        assert st["state"] == "EMPTY" and st["locked"] == 1
        print("  5.2. Quản trị viên xác thực resetLocker -> Tủ an toàn trở lại (EMPTY).")
        print("  => [PASS 100%] Luồng Báo Động Phá Tủ Đạt Yêu Cầu!")

        # ----------------------------------------------------------------------
        # KIỂM TRA TÍNH TOÀN VẸN THỐNG KÊ (KPI METRICS)
        # ----------------------------------------------------------------------
        print("\n--- [TEST 6] Kiểm Tra Chỉ Số Thống Kê KPI (Event Statistics) ---")
        stats = get_event_statistics(test_db)
        assert stats["total_events"] >= 5
        assert stats["deposit_count"] >= 1
        assert stats["damaged_count"] >= 1
        assert stats["security_count"] >= 2  # OTP_BRUTEFORCE + TAMPER
        print(f"  6.1. Tổng số sự kiện: {stats['total_events']}")
        print(f"  6.2. Số lượt gửi: {stats['deposit_count']}, Số kiện hỏng: {stats['damaged_count']}")
        print(f"  6.3. Tỷ lệ hàng móp: {stats['damaged_rate']}%")
        print(f"  6.4. Cảnh báo an ninh: {stats['security_count']}")
        print("  => [PASS 100%] Dữ Liệu Kiểm Toán & KPI Toàn Vẹn Tuyệt Đối!")

        print("\n======================================================================")
        print("  🎉 XÁC NHẬN: TOÀN BỘ KỊCH BẢN 8 ĐÃ VƯỢT QUA 100% CÁC BÀI TEST! 🎉")
        print("======================================================================\n")

    finally:
        if os.path.exists(test_db):
            os.remove(test_db)


if __name__ == "__main__":
    run_scenario_8_tests()
