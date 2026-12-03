"""
Module Quản lý Cơ sở Dữ liệu SQLite cho Smart Parcel Locker (TV3)
Quản lý: Đơn hàng (orders), Trạng thái tủ (locker), OTP (otp_records), Sự kiện (events)
"""

import sqlite3
import os
import json
from datetime import datetime

# Đường dẫn file SQLite mặc định (nằm cùng thư mục gateway/app/locker.db)
DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "locker.db")


def get_connection(db_path=None):
    """Tạo kết nối tới SQLite, bật row_factory và WAL mode cho đa tiến trình."""
    path = db_path or DB_PATH
    conn = sqlite3.connect(path, timeout=10.0)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA journal_mode=WAL;")
    except sqlite3.OperationalError:
        pass
    return conn


def init_db(db_path=None):
    """Khởi tạo toàn bộ các bảng trong CSDL nếu chưa tồn tại."""
    conn = get_connection(db_path)
    cursor = conn.cursor()

    # 1. Bảng quản lý đơn hàng đã đăng ký gửi tới tủ
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS orders (
            tracking_code TEXT PRIMARY KEY,
            recipient_name TEXT NOT NULL,
            recipient_phone TEXT NOT NULL,
            recipient_email TEXT DEFAULT '',
            status TEXT DEFAULT 'PENDING',  -- PENDING (chờ giao), DELIVERED (đã nhận), CANCELLED
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # Bổ sung cột recipient_email nếu DB cũ đã tồn tại từ trước
    try:
        cursor.execute("ALTER TABLE orders ADD COLUMN recipient_email TEXT DEFAULT ''")
    except sqlite3.OperationalError:
        pass

    # 2. Bảng quản lý trạng thái hiện tại của tủ (1 ngăn)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS locker_state (
            bay_id INTEGER PRIMARY KEY,
            state TEXT DEFAULT 'EMPTY',      -- EMPTY, OPEN_DEPOSIT, VERIFYING, OCCUPIED, REJECTED, OPEN_PICKUP, TAMPER
            current_tracking TEXT,
            locked INTEGER DEFAULT 1,         -- 1: Đang khóa, 0: Đang mở
            box_class TEXT DEFAULT 'EMPTY',   -- EMPTY, BOX_OK, BOX_DAMAGED
            height_mm INTEGER DEFAULT 0,
            item_present INTEGER DEFAULT 0,   -- 1: Cảm biến phát hiện còn đồ trong tủ, 0: Ngăn trống
            occupied_since TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # Đảm bảo cột occupied_since & item_present tồn tại nếu DB đã tạo từ trước
    for alter_sql in (
        "ALTER TABLE locker_state ADD COLUMN occupied_since TIMESTAMP",
        "ALTER TABLE locker_state ADD COLUMN item_present INTEGER DEFAULT 0",
    ):
        try:
            cursor.execute(alter_sql)
        except sqlite3.OperationalError:
            pass  # Đã có cột

    # 3. Bảng quản lý phiên cấp OTP
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS otp_records (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            bay_id INTEGER NOT NULL,
            tracking_code TEXT NOT NULL,
            otp_hash TEXT NOT NULL,          -- Mã băm SHA-256 (tuyệt đối không lưu plaintext)
            salt TEXT NOT NULL,              -- Chuỗi salt tăng cường an toàn
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            expires_at TIMESTAMP NOT NULL,
            failed_attempts INTEGER DEFAULT 0,
            locked_until TIMESTAMP,          -- Thời điểm hết hạn khóa khi sai >= 3 lần
            is_used INTEGER DEFAULT 0        -- 1: Đã nhận hàng thành công
        )
    """)

    # 4. Bảng lưu vết sự kiện phục vụ Event Recorder (N06)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            event_type TEXT NOT NULL,        -- DEPOSIT, PICKUP, DAMAGED, QR_MISMATCH, TAMPER, OTP_BRUTEFORCE, OVERDUE, DEVICE_OFFLINE
            bay_id INTEGER DEFAULT 1,
            timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            image_path TEXT,                 -- Đường dẫn ảnh bằng chứng
            meta_json TEXT                   -- Dữ liệu chi tiết bổ sung (JSON)
        )
    """)

    # Khởi tạo mặc định ngăn 1 là EMPTY nếu chưa có
    cursor.execute("SELECT COUNT(*) FROM locker_state WHERE bay_id = 1")
    if cursor.fetchone()[0] == 0:
        cursor.execute("INSERT INTO locker_state (bay_id, state, locked) VALUES (1, 'EMPTY', 1)")

    # Nạp sẵn một số đơn hàng mẫu để test nếu bảng orders trống
    cursor.execute("SELECT COUNT(*) FROM orders")
    if cursor.fetchone()[0] == 0:
        cursor.executemany("""
            INSERT INTO orders (tracking_code, recipient_name, recipient_phone, status)
            VALUES (?, ?, ?, ?)
        """, [
            ("SPX123456", "Nguyen Van A", "0901234567", "PENDING"),
            ("GHN888999", "Tran Thi B", "0987654321", "PENDING"),
            ("VNP555666", "Le Van C", "0912345678", "PENDING")
        ])

    conn.commit()
    conn.close()


def get_locker_state(bay_id=1, db_path=None):
    """Lấy trạng thái hiện tại của tủ."""
    conn = get_connection(db_path)
    row = conn.execute("SELECT * FROM locker_state WHERE bay_id = ?", (bay_id,)).fetchone()
    conn.close()
    return dict(row) if row else None


def update_locker_state(bay_id=1, state=None, current_tracking=None, locked=None, box_class=None, height_mm=None, item_present=None, occupied_since=None, db_path=None):
    """Cập nhật trạng thái của tủ."""
    conn = get_connection(db_path)
    updates = []
    params = []

    if state is not None:
        updates.append("state = ?")
        params.append(state)
        if state == "OCCUPIED" and occupied_since is None:
            updates.append("occupied_since = CURRENT_TIMESTAMP")
        elif state == "EMPTY":
            updates.append("occupied_since = NULL")
            if current_tracking is None:
                updates.append("current_tracking = NULL")
            if item_present is None:
                updates.append("item_present = 0")
    if current_tracking is not None:
        updates.append("current_tracking = ?")
        params.append(current_tracking)
    if locked is not None:
        updates.append("locked = ?")
        params.append(locked)
    if box_class is not None:
        updates.append("box_class = ?")
        params.append(box_class)
    if height_mm is not None:
        updates.append("height_mm = ?")
        params.append(height_mm)
    if item_present is not None:
        updates.append("item_present = ?")
        params.append(1 if item_present else 0)
    if occupied_since is not None:
        updates.append("occupied_since = ?")
        params.append(occupied_since)

    updates.append("updated_at = CURRENT_TIMESTAMP")
    params.append(bay_id)

    query = f"UPDATE locker_state SET {', '.join(updates)} WHERE bay_id = ?"
    conn.execute(query, params)
    conn.commit()
    conn.close()


def is_bay_physically_occupied(state_row) -> bool:
    """Kiểm tra bên trong ngăn tủ còn bưu kiện hay không (cảm biến IR/siêu âm)."""
    if not state_row:
        return False
    return int(state_row.get("item_present") or 0) == 1 or int(state_row.get("height_mm") or 0) > 20


def get_order(tracking_code, db_path=None):
    """Kiểm tra đơn hàng có tồn tại và hợp lệ không."""
    conn = get_connection(db_path)
    row = conn.execute("SELECT * FROM orders WHERE tracking_code = ?", (tracking_code,)).fetchone()
    conn.close()
    return dict(row) if row else None


def reset_sample_orders(db_path=None):
    """Khôi phục trạng thái PENDING cho các đơn hàng mẫu phục vụ kiểm thử."""
    conn = get_connection(db_path)
    conn.executemany("""
        INSERT INTO orders (tracking_code, recipient_name, recipient_phone, status)
        VALUES (?, ?, ?, 'PENDING')
        ON CONFLICT(tracking_code) DO UPDATE SET status = 'PENDING'
    """, [
        ("SPX123456", "Nguyen Van A", "0901234567"),
        ("GHN888999", "Tran Thi B", "0987654321"),
        ("VNP555666", "Le Van C", "0912345678")
    ])
    conn.commit()
    conn.close()


def add_order(tracking_code, recipient_name, recipient_phone="0900000000", recipient_email="", db_path=None):
    """Thêm đơn hàng mới vào danh sách chờ giao."""
    conn = get_connection(db_path)
    conn.execute("""
        INSERT INTO orders (tracking_code, recipient_name, recipient_phone, recipient_email, status)
        VALUES (?, ?, ?, ?, 'PENDING')
        ON CONFLICT(tracking_code) DO UPDATE SET
            recipient_name = excluded.recipient_name,
            recipient_phone = excluded.recipient_phone,
            recipient_email = excluded.recipient_email,
            status = 'PENDING'
    """, (tracking_code.strip().upper(), recipient_name.strip(), recipient_phone.strip(), (recipient_email or "").strip()))
    conn.commit()
    conn.close()


def get_all_orders(status_filter=None, db_path=None):
    """Lấy danh sách đơn hàng phục vụ trang Quản trị Admin."""
    conn = get_connection(db_path)
    if status_filter and status_filter != "ALL":
        rows = conn.execute(
            "SELECT tracking_code, recipient_name, recipient_phone, recipient_email, status, created_at FROM orders WHERE status = ? ORDER BY created_at DESC",
            (status_filter,),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT tracking_code, recipient_name, recipient_phone, recipient_email, status, created_at FROM orders ORDER BY created_at DESC"
        ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def update_order_status(tracking_code, status, db_path=None):
    """Cập nhật trạng thái đơn hàng (PENDING / DELIVERED / CANCELLED)."""
    conn = get_connection(db_path)
    conn.execute(
        "UPDATE orders SET status = ? WHERE tracking_code = ?",
        (status.strip().upper(), tracking_code.strip().upper()),
    )
    conn.commit()
    conn.close()


def log_event_db(event_type, bay_id=1, image_path="", meta=None, db_path=None):
    """Ghi nhận sự kiện vào CSDL SQLite."""
    conn = get_connection(db_path)
    meta_str = json.dumps(meta, ensure_ascii=False) if meta else "{}"
    conn.execute("""
        INSERT INTO events (event_type, bay_id, image_path, meta_json)
        VALUES (?, ?, ?, ?)
    """, (event_type, bay_id, image_path, meta_str))
    conn.commit()
    conn.close()


def get_event_statistics(db_path=None):
    """
    Tính toán các chỉ số KPI vận hành phục vụ Event Recorder (N06):
    - Tổng số sự kiện, số lượt gửi (DEPOSIT), số lượt nhận (PICKUP)
    - Tỷ lệ hàng móp méo (DAMAGED / DEPOSIT)
    - Số cảnh báo an ninh (TAMPER, OTP_BRUTEFORCE)
    - Thời gian lưu tủ trung bình (phút) giữa DEPOSIT và PICKUP
    """
    conn = get_connection(db_path)
    events = conn.execute("SELECT * FROM events ORDER BY id ASC").fetchall()
    conn.close()

    total_events = len(events)
    deposit_count = 0
    pickup_count = 0
    damaged_count = 0
    security_count = 0

    deposit_times = {}  # tracking_code -> timestamp
    storage_durations = []  # minutes

    for row in events:
        ev_type = row["event_type"]
        meta = {}
        if row["meta_json"]:
            try:
                meta = json.loads(row["meta_json"])
            except Exception:
                meta = {}

        if ev_type == "DEPOSIT":
            deposit_count += 1
            code = meta.get("tracking_code")
            if code and row["timestamp"]:
                try:
                    deposit_times[code] = datetime.strptime(row["timestamp"], "%Y-%m-%d %H:%M:%S")
                except Exception:
                    pass
        elif ev_type == "PICKUP":
            pickup_count += 1
            code = meta.get("tracking_code")
            if code and code in deposit_times and row["timestamp"]:
                try:
                    pickup_time = datetime.strptime(row["timestamp"], "%Y-%m-%d %H:%M:%S")
                    diff_min = max(1.0, (pickup_time - deposit_times[code]).total_seconds() / 60.0)
                    storage_durations.append(diff_min)
                except Exception:
                    pass
        elif ev_type == "DAMAGED":
            damaged_count += 1
        elif ev_type in ["TAMPER", "OTP_BRUTEFORCE"]:
            security_count += 1

    damaged_rate = (damaged_count / deposit_count * 100.0) if deposit_count > 0 else 0.0
    avg_storage_min = (sum(storage_durations) / len(storage_durations)) if storage_durations else 45.0  # Mặc định demo 45 phút

    return {
        "total_events": total_events,
        "deposit_count": deposit_count,
        "pickup_count": pickup_count,
        "damaged_count": damaged_count,
        "damaged_rate": round(damaged_rate, 1),
        "security_count": security_count,
        "avg_storage_minutes": round(avg_storage_min, 1)
    }


if __name__ == "__main__":
    init_db()
    print("Database đã được khởi tạo thành công tại:", DB_PATH)
    state = get_locker_state(1)
    print("Trạng thái tủ hiện tại:", state)
    order = get_order("SPX123456")
    print("Đơn hàng mẫu SPX123456:", order)
