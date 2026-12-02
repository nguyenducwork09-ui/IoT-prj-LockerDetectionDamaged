"""
Module Sinh và Kiểm tra OTP cho Smart Parcel Locker (TV3)
- Sinh mã OTP 6 số ngẫu nhiên
- Băm bảo mật bằng SHA-256 kèm Salt (không lưu plaintext)
- Quản lý thời hạn sống của mã OTP (cấu hình qua OTP_VALIDITY_SEC, mặc định 24h)
- Cơ chế chống dò mã (Rate-limiting / Brute-force): Sai 3 lần khóa 60s
- Hỗ trợ kiểm tra hạn và cấp lại OTP mới từ Ban Quản Lý
"""

import hashlib
import os
import secrets
from datetime import datetime, timedelta
from .db import get_connection, get_locker_state, log_event_db


def get_default_otp_validity_sec() -> int:
    """Lấy thời hạn OTP mặc định từ biến môi trường OTP_VALIDITY_SEC (mặc định 86400s = 24h)."""
    raw = os.getenv("OTP_VALIDITY_SEC", "86400").strip()
    try:
        val = int(raw)
        return val if val > 0 else 86400
    except ValueError:
        return 86400


def generate_otp(bay_id=1, tracking_code="DEFAULT", validity_seconds=None, db_path=None):
    """
    Sinh mã OTP 6 chữ số ngẫu nhiên cho ngăn tủ khi hàng được gửi thành công.
    - Lưu bản băm SHA-256 + Salt vào SQLite.
    - Trả về mã OTP plaintext duy nhất 1 lần để gửi qua Email/Notification cho người nhận.
    """
    ttl = get_default_otp_validity_sec() if validity_seconds is None else int(validity_seconds)
    otp_code = f"{secrets.randbelow(1000000):06d}"
    salt = secrets.token_hex(8)
    otp_hash = hashlib.sha256((salt + otp_code).encode("utf-8")).hexdigest()

    now = datetime.now()
    expires_at = now + timedelta(seconds=ttl)

    conn = get_connection(db_path)
    cursor = conn.cursor()

    # Vô hiệu hóa các OTP cũ chưa sử dụng (kể cả trạng thái khóa cũ) của ngăn này
    cursor.execute(
        """
        UPDATE otp_records
        SET is_used = -1
        WHERE bay_id = ? AND is_used = 0
        """,
        (bay_id,),
    )

    cursor.execute(
        """
        INSERT INTO otp_records (
            bay_id, tracking_code, otp_hash, salt, created_at, expires_at, failed_attempts, is_used
        ) VALUES (?, ?, ?, ?, ?, ?, 0, 0)
        """,
        (
            bay_id,
            tracking_code,
            otp_hash,
            salt,
            now.strftime("%Y-%m-%d %H:%M:%S"),
            expires_at.strftime("%Y-%m-%d %H:%M:%S"),
        ),
    )

    conn.commit()
    conn.close()

    return otp_code


def get_active_otp_info(bay_id=1, db_path=None):
    """Lấy thông tin phiên OTP hiện hành (thời hạn, trạng thái hết hạn / bị khóa)."""
    conn = get_connection(db_path)
    row = conn.execute(
        """
        SELECT tracking_code, created_at, expires_at, failed_attempts, locked_until
        FROM otp_records
        WHERE bay_id = ? AND is_used = 0
        ORDER BY id DESC LIMIT 1
        """,
        (bay_id,),
    ).fetchone()
    conn.close()

    if not row:
        return None

    rec = dict(row)
    now = datetime.now()
    expires_at_dt = datetime.strptime(rec["expires_at"], "%Y-%m-%d %H:%M:%S")
    remaining_seconds = int((expires_at_dt - now).total_seconds())
    is_expired = remaining_seconds <= 0

    is_locked = False
    lock_remaining = 0
    if rec.get("locked_until"):
        locked_dt = datetime.strptime(rec["locked_until"], "%Y-%m-%d %H:%M:%S")
        if now < locked_dt:
            is_locked = True
            lock_remaining = int((locked_dt - now).total_seconds())

    return {
        "tracking_code": rec["tracking_code"],
        "created_at": rec["created_at"],
        "expires_at": rec["expires_at"],
        "remaining_seconds": max(0, remaining_seconds),
        "is_expired": is_expired,
        "failed_attempts": rec["failed_attempts"],
        "is_locked": is_locked,
        "lock_remaining_seconds": lock_remaining,
    }


def reissue_otp(bay_id=1, tracking_code=None, validity_seconds=None, db_path=None):
    """Ban quản lý cấp lại OTP mới (gỡ khóa/hết hạn), trả về (otp_code, tracking_code, expires_at)."""
    code = tracking_code
    if not code:
        st = get_locker_state(bay_id, db_path=db_path) or {}
        code = st.get("current_tracking") or "PARCEL_L1"

    new_otp = generate_otp(bay_id=bay_id, tracking_code=code, validity_seconds=validity_seconds, db_path=db_path)
    info = get_active_otp_info(bay_id=bay_id, db_path=db_path) or {}
    log_event_db(
        "OTP_REISSUE",
        bay_id=bay_id,
        meta={"tracking_code": code, "expires_at": info.get("expires_at", ""), "issued_by": "Admin"},
        db_path=db_path,
    )
    return new_otp, code, info.get("expires_at", "")


def verify_otp(bay_id=1, input_otp="", db_path=None):
    """
    Xác thực mã OTP người nhận nhập tại màn hình Kiosk.
    Trả về tuple: (success: bool, status_code: str, message: str, extra: any)
    """
    conn = get_connection(db_path)
    cursor = conn.cursor()

    cursor.execute(
        """
        SELECT * FROM otp_records
        WHERE bay_id = ? AND is_used = 0
        ORDER BY id DESC LIMIT 1
        """,
        (bay_id,),
    )
    record = cursor.fetchone()

    if not record:
        conn.close()
        return False, "NOT_FOUND", "Không tìm thấy phiên nhận hàng hợp lệ.", None

    record = dict(record)
    now = datetime.now()

    if record["locked_until"]:
        locked_until_dt = datetime.strptime(record["locked_until"], "%Y-%m-%d %H:%M:%S")
        if now < locked_until_dt:
            remaining_seconds = int((locked_until_dt - now).total_seconds())
            conn.close()
            return False, "LOCKED", f"Hệ thống đang bị tạm khóa. Vui lòng thử lại sau {remaining_seconds} giây.", remaining_seconds

    expires_at_dt = datetime.strptime(record["expires_at"], "%Y-%m-%d %H:%M:%S")
    if now > expires_at_dt:
        conn.close()
        return False, "EXPIRED", "Mã OTP đã hết hạn sử dụng. Vui lòng liên hệ Ban quản lý hoặc gửi yêu cầu cấp lại mã.", None

    input_clean = str(input_otp).strip()
    input_hash = hashlib.sha256((record["salt"] + input_clean).encode("utf-8")).hexdigest()

    if input_hash == record["otp_hash"]:
        cursor.execute(
            """
            UPDATE otp_records
            SET is_used = 1, failed_attempts = 0
            WHERE id = ?
            """,
            (record["id"],),
        )
        cursor.execute(
            """
            UPDATE orders
            SET status = 'DELIVERED'
            WHERE tracking_code = ?
            """,
            (record["tracking_code"],),
        )
        conn.commit()
        conn.close()

        log_event_db(
            "PICKUP",
            bay_id=bay_id,
            meta={"tracking_code": record["tracking_code"], "method": "OTP"},
            db_path=db_path,
        )
        return True, "SUCCESS", "Xác thực mã OTP thành công! Đang mở tủ...", record["tracking_code"]

    failed_count = record["failed_attempts"] + 1
    if failed_count >= 3:
        locked_until = now + timedelta(seconds=60)
        cursor.execute(
            """
            UPDATE otp_records
            SET failed_attempts = ?, locked_until = ?
            WHERE id = ?
            """,
            (failed_count, locked_until.strftime("%Y-%m-%d %H:%M:%S"), record["id"]),
        )
        conn.commit()
        conn.close()

        log_event_db(
            "OTP_BRUTEFORCE",
            bay_id=bay_id,
            meta={"failed_attempts": failed_count, "tracking_code": record["tracking_code"]},
            db_path=db_path,
        )
        return False, "BLOCKED", "Nhập sai quá 3 lần! Tủ bị khóa nhập trong 60 giây.", 60

    cursor.execute(
        """
        UPDATE otp_records
        SET failed_attempts = ?
        WHERE id = ?
        """,
        (failed_count, record["id"]),
    )
    conn.commit()
    conn.close()

    remaining_attempts = 3 - failed_count
    return False, "WRONG", f"Mã OTP không chính xác. Bạn còn {remaining_attempts} lần thử.", remaining_attempts


def get_otp_lock_status(bay_id=1, db_path=None):
    """Kiểm tra xem ngăn tủ có đang bị khóa do nhập sai OTP hay không."""
    conn = get_connection(db_path)
    cursor = conn.cursor()
    cursor.execute(
        """
        SELECT locked_until FROM otp_records
        WHERE bay_id = ? AND is_used = 0
        ORDER BY id DESC LIMIT 1
        """,
        (bay_id,),
    )
    row = cursor.fetchone()
    conn.close()

    if row and row["locked_until"]:
        locked_until_dt = datetime.strptime(row["locked_until"], "%Y-%m-%d %H:%M:%S")
        now = datetime.now()
        if now < locked_until_dt:
            return True, int((locked_until_dt - now).total_seconds())
    return False, 0
