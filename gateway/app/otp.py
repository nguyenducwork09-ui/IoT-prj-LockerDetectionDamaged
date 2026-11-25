"""
Module Sinh và Kiểm tra OTP cho Smart Parcel Locker (TV3)
- Sinh mã OTP 6 số ngẫu nhiên
- Băm bảo mật bằng SHA-256 kèm Salt (không lưu plaintext)
- Quản lý thời hạn sống của mã OTP
- Cơ chế chống dò mã (Rate-limiting / Brute-force): Sai 3 lần khóa 60s
"""

import hashlib
import secrets
from datetime import datetime, timedelta
from .db import get_connection, log_event_db


def generate_otp(bay_id=1, tracking_code="DEFAULT", validity_seconds=300, db_path=None):
    """
    Sinh mã OTP 6 chữ số ngẫu nhiên cho ngăn tủ khi hàng được gửi thành công.
    - Lưu bản băm SHA-256 + Salt vào SQLite.
    - Trả về mã OTP plaintext duy nhất 1 lần để hệ thống gửi Notification cho người nhận.
    """
    # 1. Sinh 6 chữ số ngẫu nhiên an toàn mật mã (cryptographically secure)
    otp_code = f"{secrets.randbelow(1000000):06d}"
    salt = secrets.token_hex(8)

    # 2. Băm SHA-256
    otp_hash = hashlib.sha256((salt + otp_code).encode("utf-8")).hexdigest()

    # 3. Tính thời hạn
    now = datetime.now()
    expires_at = now + timedelta(seconds=validity_seconds)

    # 4. Lưu vào SQLite
    conn = get_connection(db_path)
    cursor = conn.cursor()

    # Vô hiệu hóa các OTP cũ chưa sử dụng của ngăn này (nếu có)
    cursor.execute("""
        UPDATE otp_records
        SET is_used = -1
        WHERE bay_id = ? AND is_used = 0
    """, (bay_id,))

    cursor.execute("""
        INSERT INTO otp_records (
            bay_id, tracking_code, otp_hash, salt, created_at, expires_at, failed_attempts, is_used
        ) VALUES (?, ?, ?, ?, ?, ?, 0, 0)
    """, (bay_id, tracking_code, otp_hash, salt, now.strftime("%Y-%m-%d %H:%M:%S"), expires_at.strftime("%Y-%m-%d %H:%M:%S")))

    conn.commit()
    conn.close()

    return otp_code


def verify_otp(bay_id=1, input_otp="", db_path=None):
    """
    Xác thực mã OTP người nhận nhập tại màn hình Kiosk.
    Trả về tuple: (success: bool, status_code: str, message: str, extra: any)
    - status_code:
        + 'SUCCESS': Đúng mã, mở tủ.
        + 'WRONG': Sai mã, trả về số lần thử còn lại.
        + 'BLOCKED': Sai quá 3 lần, bị khóa 60 giây.
        + 'LOCKED': Đang trong thời gian phạt 60 giây, trả về số giây còn lại.
        + 'EXPIRED': Mã hết hạn.
        + 'NOT_FOUND': Không có đơn hàng nào đang chờ nhận tại tủ này.
    """
    conn = get_connection(db_path)
    cursor = conn.cursor()

    # Lấy phiên OTP đang hoạt động của ngăn tủ
    cursor.execute("""
        SELECT * FROM otp_records
        WHERE bay_id = ? AND is_used = 0
        ORDER BY id DESC LIMIT 1
    """, (bay_id,))
    record = cursor.fetchone()

    if not record:
        conn.close()
        return False, "NOT_FOUND", "Không tìm thấy phiên nhận hàng hợp lệ.", None

    record = dict(record)
    now = datetime.now()

    # 1. Kiểm tra xem hệ thống có đang trong thời gian bị phạt khóa 60s không
    if record["locked_until"]:
        locked_until_dt = datetime.strptime(record["locked_until"], "%Y-%m-%d %H:%M:%S")
        if now < locked_until_dt:
            remaining_seconds = int((locked_until_dt - now).total_seconds())
            conn.close()
            return False, "LOCKED", f"Hệ thống đang bị tạm khóa. Vui lòng thử lại sau {remaining_seconds} giây.", remaining_seconds

    # 2. Kiểm tra hạn sử dụng của OTP
    expires_at_dt = datetime.strptime(record["expires_at"], "%Y-%m-%d %H:%M:%S")
    if now > expires_at_dt:
        conn.close()
        return False, "EXPIRED", "Mã OTP đã hết hạn sử dụng. Vui lòng liên hệ ban quản lý.", None

    # 3. Tính toán mã băm đối chiếu
    input_clean = str(input_otp).strip()
    input_hash = hashlib.sha256((record["salt"] + input_clean).encode("utf-8")).hexdigest()

    if input_hash == record["otp_hash"]:
        # Khớp OTP -> Đánh dấu hoàn tất
        cursor.execute("""
            UPDATE otp_records
            SET is_used = 1, failed_attempts = 0
            WHERE id = ?
        """, (record["id"],))

        # Cập nhật đơn hàng đã giao
        cursor.execute("""
            UPDATE orders
            SET status = 'DELIVERED'
            WHERE tracking_code = ?
        """, (record["tracking_code"],))

        conn.commit()
        conn.close()

        # Ghi sự kiện PICKUP
        log_event_db("PICKUP", bay_id=bay_id, meta={
            "tracking_code": record["tracking_code"],
            "method": "OTP"
        }, db_path=db_path)

        return True, "SUCCESS", "Xác thực mã OTP thành công! Đang mở tủ...", record["tracking_code"]

    else:
        # Sai OTP -> Tăng biến đếm lần sai
        failed_count = record["failed_attempts"] + 1

        if failed_count >= 3:
            # Khóa 60 giây
            locked_until = now + timedelta(seconds=60)
            cursor.execute("""
                UPDATE otp_records
                SET failed_attempts = ?, locked_until = ?
                WHERE id = ?
            """, (failed_count, locked_until.strftime("%Y-%m-%d %H:%M:%S"), record["id"]))
            conn.commit()
            conn.close()

            # Ghi sự kiện OTP_BRUTEFORCE phục vụ cảnh báo & Event Recorder
            log_event_db("OTP_BRUTEFORCE", bay_id=bay_id, meta={
                "failed_attempts": failed_count,
                "tracking_code": record["tracking_code"]
            }, db_path=db_path)

            return False, "BLOCKED", "Nhập sai quá 3 lần! Tủ bị khóa nhập trong 60 giây.", 60
        else:
            # Cập nhật số lần sai
            cursor.execute("""
                UPDATE otp_records
                SET failed_attempts = ?
                WHERE id = ?
            """, (failed_count, record["id"]))
            conn.commit()
            conn.close()

            remaining_attempts = 3 - failed_count
            return False, "WRONG", f"Mã OTP không chính xác. Bạn còn {remaining_attempts} lần thử.", remaining_attempts


def get_otp_lock_status(bay_id=1, db_path=None):
    """Kiểm tra xem ngăn tủ có đang bị khóa do nhập sai OTP hay không."""
    conn = get_connection(db_path)
    cursor = conn.cursor()
    cursor.execute("""
        SELECT locked_until FROM otp_records
        WHERE bay_id = ? AND is_used = 0
        ORDER BY id DESC LIMIT 1
    """, (bay_id,))
    row = cursor.fetchone()
    conn.close()

    if row and row["locked_until"]:
        locked_until_dt = datetime.strptime(row["locked_until"], "%Y-%m-%d %H:%M:%S")
        now = datetime.now()
        if now < locked_until_dt:
            return True, int((locked_until_dt - now).total_seconds())
    return False, 0
