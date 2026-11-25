"""Event Recorder (N06); API log_event(type, image, meta) (TV3)"""
"""
Event Recorder (N06 - Điểm Nâng Cao +1.0) & Audit Dashboard (TV3)
- Ghi nhận và lưu vết 8 loại sự kiện giao nhận và an ninh theo Mục 7 Đặc tả BTL
- Cung cấp API log_event(...) chuẩn cho toàn bộ hệ thống (Bridge, AI, Kiosk)
- Giao diện Dashboard Quản trị & Giám định Bằng chứng số:
  + Thống kê KPI: Lượt gửi/nhận, Tỷ lệ hàng móp, Thời gian lưu tủ TB, Cảnh báo an ninh
  + Biểu đồ phân bổ sự kiện & xu hướng theo ngày (Native Streamlit, chạy 100% offline)
  + Bộ lọc đa năng: Loại sự kiện, Khoảng thời gian, Ngăn tủ, Tìm kiếm mã vận đơn
  + Dòng thời gian chứng cứ số (Timeline) kèm khung preview ảnh AI TinyML / QR Code
  + Chế độ xem phóng to chi tiết phục vụ đối soát tranh chấp giữa Shipper & Khách nhận
  + Xuất báo cáo CSV chuẩn định dạng UTF-8 BOM cho Microsoft Excel
"""

import os
import sys
import json
import sqlite3
import pandas as pd
from datetime import datetime, timedelta

# Thiết lập đường dẫn import
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
GATEWAY_DIR = os.path.dirname(CURRENT_DIR)
if GATEWAY_DIR not in sys.path:
    sys.path.insert(0, GATEWAY_DIR)

from app.db import get_connection, init_db, get_event_statistics, DB_PATH

# Đảm bảo database đã sẵn sàng
init_db()

# Danh mục 8 loại sự kiện theo Mục 7 tài liệu đặc tả
EVENT_TYPES = {
    "DEPOSIT": {
        "label": "Gửi hàng thành công",
        "color": "#16a34a",
        "bg_color": "#dcfce7",
        "icon": "📥",
        "severity": "SUCCESS"
    },
    "PICKUP": {
        "label": "Nhận hàng thành công",
        "color": "#0284c7",
        "bg_color": "#e0f2fe",
        "icon": "📤",
        "severity": "INFO"
    },
    "DAMAGED": {
        "label": "Phát hiện hàng móp/hỏng",
        "color": "#ea580c",
        "bg_color": "#ffedd5",
        "icon": "⚠️",
        "severity": "WARNING"
    },
    "QR_MISMATCH": {
        "label": "Sai mã QR vận đơn",
        "color": "#db2777",
        "bg_color": "#fce7f3",
        "icon": "❌",
        "severity": "WARNING"
    },
    "TAMPER": {
        "label": "Cảnh báo phá tủ / cạy cửa",
        "color": "#dc2626",
        "bg_color": "#fee2e2",
        "icon": "🚨",
        "severity": "CRITICAL"
    },
    "OTP_BRUTEFORCE": {
        "label": "Dò mã OTP sai > 3 lần",
        "color": "#7c3aed",
        "bg_color": "#f3e8ff",
        "icon": "⛔",
        "severity": "CRITICAL"
    },
    "OVERDUE": {
        "label": "Hàng lưu tủ quá hạn",
        "color": "#d97706",
        "bg_color": "#fef3c7",
        "icon": "⏳",
        "severity": "WARNING"
    },
    "DEVICE_OFFLINE": {
        "label": "Thiết bị mất kết nối",
        "color": "#475569",
        "bg_color": "#f1f5f9",
        "icon": "🔌",
        "severity": "SECONDARY"
    }
}


# ==============================================================================
# PHẦN 1: CORE API DÙNG CHUNG CHO TOÀN BỘ HỆ THỐNG
# ==============================================================================

def log_event(event_type: str, bay_id: int = 1, image_path: str = "", meta: dict = None, db_path: str = None) -> int:
    """
    API chuẩn để các module khác (Bridge, AI, Kiosk) gọi ghi nhận sự kiện.
    Trả về ID của bản ghi sự kiện vừa tạo trong CSDL SQLite.
    """
    conn = get_connection(db_path)
    cursor = conn.cursor()
    meta_clean = meta or {}
    meta_json = json.dumps(meta_clean, ensure_ascii=False)

    cursor.execute("""
        INSERT INTO events (event_type, bay_id, image_path, meta_json, timestamp)
        VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)
    """, (event_type.upper(), bay_id, image_path or "", meta_json))

    conn.commit()
    inserted_id = cursor.lastrowid
    conn.close()
    return inserted_id


def get_events(bay_id: int = None, event_types: list = None, keyword: str = None, time_range: str = "ALL", limit: int = 200, db_path: str = None) -> list:
    """Truy vấn danh sách sự kiện từ SQLite theo các bộ lọc đa chiều."""
    conn = get_connection(db_path)
    query = "SELECT * FROM events WHERE 1=1"
    params = []

    if bay_id is not None:
        query += " AND bay_id = ?"
        params.append(bay_id)

    if event_types:
        placeholders = ",".join(["?"] * len(event_types))
        query += f" AND event_type IN ({placeholders})"
        params.extend(event_types)

    if keyword:
        query += " AND (meta_json LIKE ? OR event_type LIKE ?)"
        params.extend([f"%{keyword}%", f"%{keyword}%"])

    if time_range == "TODAY":
        query += " AND date(timestamp) = date('now', 'localtime')"
    elif time_range == "3_DAYS":
        query += " AND timestamp >= datetime('now', '-3 days', 'localtime')"
    elif time_range == "7_DAYS":
        query += " AND timestamp >= datetime('now', '-7 days', 'localtime')"

    query += " ORDER BY id DESC LIMIT ?"
    params.append(limit)

    rows = conn.execute(query, params).fetchall()
    conn.close()

    events = []
    for r in rows:
        item = dict(r)
        try:
            item["meta"] = json.loads(item["meta_json"]) if item["meta_json"] else {}
        except Exception:
            item["meta"] = {}
        events.append(item)
    return events


def seed_sample_events(db_path: str = None):
    """Tạo bộ dữ liệu sự kiện mẫu phong phú bao gồm đủ 8 loại phục vụ chấm BTL."""
    samples = [
        ("DEPOSIT", 1, "", {"tracking_code": "SPX123456", "shipper": "Shopee Express", "box_class": "BOX_OK", "box_conf": 0.95, "qr_code": "SPX123456"}),
        ("PICKUP", 1, "", {"tracking_code": "SPX123456", "method": "OTP", "user": "Nguyen Van A"}),
        ("DAMAGED", 1, "", {"tracking_code": "GHN999111", "box_class": "BOX_DAMAGED", "box_conf": 0.91, "alert": "Hộp móp góc trái trên"}),
        ("QR_MISMATCH", 1, "", {"expected": "VNP555666", "detected": "UNKNOWN_CODE_88", "reason": "QR trên hộp không khớp mã đã nhập"}),
        ("DEPOSIT", 1, "", {"tracking_code": "GHN888999", "shipper": "Giao Hang Nhanh", "box_class": "BOX_OK", "box_conf": 0.97, "qr_code": "GHN888999"}),
        ("OTP_BRUTEFORCE", 1, "", {"tracking_code": "GHN888999", "failed_attempts": 3, "lock_duration_sec": 60, "ip": "192.168.1.100"}),
        ("OVERDUE", 1, "", {"tracking_code": "GHN888999", "hours_in_locker": 49.5, "threshold_hours": 48}),
        ("TAMPER", 1, "", {"alert": "Tủ đang khóa nhưng phát hiện mất hàng bất thường", "sensors": "IR=0, Ultrasonic=45cm"}),
        ("DEVICE_OFFLINE", 1, "", {"device": "LOCKER_CAM", "duration_sec": 45, "cause": "Heartbeat timeout"}),
        ("PICKUP", 1, "", {"tracking_code": "GHN888999", "method": "CoreIOT_RPC_Admin", "user": "Quan Tri Vien Tran B"})
    ]
    for ev_type, bay, img, meta in samples:
        log_event(ev_type, bay_id=bay, image_path=img, meta=meta, db_path=db_path)


def generate_svg_preview(event_type: str, meta: dict) -> str:
    """Tạo ảnh vector SVG giả lập màn hình camera AI Edge phục vụ đối soát trực quan."""
    box_class = meta.get("box_class", "BOX_OK")
    conf = meta.get("box_conf", 0.95)
    tracking = meta.get("tracking_code", meta.get("expected", "NO_CODE"))

    if event_type == "DAMAGED" or box_class == "BOX_DAMAGED":
        stroke_color = "#ef4444"
        badge_text = f"AI: BOX_DAMAGED ({conf*100:.0f}%)"
        box_style = "stroke-dasharray: 6 3;"
    elif event_type == "DEPOSIT":
        stroke_color = "#22c55e"
        badge_text = f"AI: BOX_OK ({conf*100:.0f}%)"
        box_style = ""
    elif event_type == "QR_MISMATCH":
        stroke_color = "#ec4899"
        badge_text = "QR MISMATCH"
        box_style = ""
    elif event_type == "TAMPER":
        stroke_color = "#dc2626"
        badge_text = "ALARM: TAMPER DETECTED"
        box_style = ""
    else:
        stroke_color = "#3b82f6"
        badge_text = f"{event_type}"
        box_style = ""

    svg = f"""
    <svg width="220" height="150" viewBox="0 0 220 150" xmlns="http://www.w3.org/2000/svg" style="background:#0f172a; border-radius:8px; border:1px solid #334155;">
        <!-- Camera grid overlay -->
        <line x1="20" y1="50" x2="200" y2="50" stroke="#1e293b" stroke-width="1"/>
        <line x1="20" y1="100" x2="200" y2="100" stroke="#1e293b" stroke-width="1"/>
        <line x1="75" y1="20" x2="75" y2="130" stroke="#1e293b" stroke-width="1"/>
        <line x1="145" y1="20" x2="145" y2="130" stroke="#1e293b" stroke-width="1"/>

        <!-- Bounding Box TinyML ROI -->
        <rect x="45" y="30" width="130" height="90" fill="none" stroke="{stroke_color}" stroke-width="2.5" {box_style} rx="4"/>
        
        <!-- ROI Corner brackets -->
        <path d="M 40 40 L 40 30 L 50 30" fill="none" stroke="{stroke_color}" stroke-width="3"/>
        <path d="M 180 40 L 180 30 L 170 30" fill="none" stroke="{stroke_color}" stroke-width="3"/>
        <path d="M 40 110 L 40 120 L 50 120" fill="none" stroke="{stroke_color}" stroke-width="3"/>
        <path d="M 180 110 L 180 120 L 170 120" fill="none" stroke="{stroke_color}" stroke-width="3"/>

        <!-- Package representation -->
        <rect x="65" y="45" width="90" height="60" fill="#334155" opacity="0.7" rx="3"/>
        <text x="110" y="80" fill="#94a3b8" font-family="monospace" font-size="11" text-anchor="middle">{tracking[:10]}</text>

        <!-- Detection Badge -->
        <rect x="45" y="12" width="130" height="18" fill="{stroke_color}" rx="3"/>
        <text x="110" y="25" fill="#ffffff" font-family="sans-serif" font-size="10" font-weight="bold" text-anchor="middle">{badge_text}</text>
    </svg>
    """
    return svg


# ==============================================================================
# PHẦN 2: GIAO DIỆN STREAMLIT AUDIT DASHBOARD (N06)
# ==============================================================================

def render_dashboard():
    import streamlit as st

    # Cấu hình an toàn cho Streamlit
    try:
        st.set_page_config(
            page_title="AIoT Locker - Event Recorder & Audit",
            page_icon="🛡️",
            layout="wide",
            initial_sidebar_state="expanded"
        )
    except Exception:
        pass  # Đã cấu hình ở trang chính Kiosk

    # Custom CSS cho Audit Dashboard phong cách Enterprise
    st.markdown("""
    <style>
        html, body, [class*="css"] {
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
        }
        .admin-header {
            background: linear-gradient(135deg, #091e3a 0%, #173357 50%, #204066 100%);
            color: #ffffff;
            padding: 22px 28px;
            border-radius: 14px;
            margin-bottom: 24px;
            border: 1px solid #2d5584;
            box-shadow: 0 4px 20px rgba(9, 30, 58, 0.25);
        }
        .admin-title {
            font-size: 24px;
            font-weight: 800;
            margin: 0;
            display: flex;
            align-items: center;
            gap: 10px;
        }
        .admin-sub {
            font-size: 13px;
            color: #93c5fd;
            margin-top: 5px;
            font-weight: 500;
        }

        /* Thẻ sự kiện timeline */
        .timeline-card {
            background: #ffffff;
            border: 1px solid #e2e8f0;
            border-radius: 12px;
            padding: 16px 20px;
            margin-bottom: 14px;
            box-shadow: 0 1px 3px rgba(0,0,0,0.04);
            transition: all 0.2s ease;
        }
        .timeline-card:hover {
            border-color: #94a3b8;
            box-shadow: 0 4px 12px rgba(0,0,0,0.08);
        }

        .event-badge {
            display: inline-flex;
            align-items: center;
            gap: 6px;
            padding: 4px 12px;
            border-radius: 20px;
            font-size: 12px;
            font-weight: 700;
        }
    </style>
    """, unsafe_allow_html=True)

    # --- SIDEBAR: BỘ LỌC DỮ LIỆU ĐA CHIỀU ---
    st.sidebar.markdown("### 🔍 Bộ Lọc Sự Kiện")

    # 1. Chọn loại sự kiện
    selected_types = st.sidebar.multiselect(
        "Phân loại sự kiện (8 loại Mục 7):",
        options=list(EVENT_TYPES.keys()),
        format_func=lambda x: f"{EVENT_TYPES[x]['icon']} {EVENT_TYPES[x]['label']}",
        default=list(EVENT_TYPES.keys())
    )

    # Phím tắt chọn nhanh
    col_f1, col_f2 = st.sidebar.columns(2)
    with col_f1:
        if st.sidebar.button("🚨 Chỉ An Ninh"):
            selected_types = ["DAMAGED", "TAMPER", "OTP_BRUTEFORCE", "QR_MISMATCH"]
    with col_f2:
        if st.sidebar.button("📦 Chỉ Giao Nhận"):
            selected_types = ["DEPOSIT", "PICKUP", "OVERDUE"]

    # 2. Bộ lọc thời gian
    time_filter = st.sidebar.selectbox(
        "Khoảng thời gian:",
        options=["ALL", "TODAY", "3_DAYS", "7_DAYS"],
        format_func=lambda x: {
            "ALL": "Toàn bộ lịch sử",
            "TODAY": "Hôm nay",
            "3_DAYS": "3 ngày gần nhất",
            "7_DAYS": "7 ngày qua"
        }.get(x, x)
    )

    # 3. Lọc theo ngăn tủ
    bay_choice = st.sidebar.selectbox("Ngăn tủ (Bay ID):", ["Tất cả ngăn", "Ngăn 1 (Bay 1)"])
    bay_filter = 1 if bay_choice == "Ngăn 1 (Bay 1)" else None

    # 4. Tìm kiếm từ khóa
    keyword_filter = st.sidebar.text_input("Tìm kiếm mã đơn / mô tả:", placeholder="Ví dụ: SPX123456").strip()

    st.sidebar.markdown("---")
    st.sidebar.markdown("### 🛠️ Quản Trị Dữ Liệu Demo")
    if st.sidebar.button("✨ Nạp 10 Sự Kiện Mẫu Phong Phú", use_container_width=True):
        seed_sample_events()
        st.sidebar.success("Đã nạp 10 sự kiện mẫu đủ 8 loại!")
        st.rerun()

    if st.sidebar.button("🗑️ Xóa Sạch Bảng Sự Kiện", use_container_width=True):
        conn = get_connection()
        conn.execute("DELETE FROM events")
        conn.commit()
        conn.close()
        st.sidebar.warning("Đã xóa toàn bộ nhật ký!")
        st.rerun()


    # --- HEADER DASHBOARD ---
    st.markdown("""
    <div class="admin-header">
        <div class="admin-title">🛡️ EVENT RECORDER & AUDIT DASHBOARD</div>
        <div class="admin-sub">Hệ thống Giám định Chứng cứ số, Quản trị Rủi ro & Đối soát Tranh chấp AIoT (Yếu tố Nâng cao N06: +1.0 Điểm)</div>
    </div>
    """, unsafe_allow_html=True)

    # Lấy số liệu thống kê thời gian thực từ CSDL
    stats = get_event_statistics()

    # Hiển thị 4 thẻ KPI nổi bật
    kpi1, kpi2, kpi3, kpi4 = st.columns(4)
    with kpi1:
        st.metric(
            label="📦 Lượt Gửi Hàng (DEPOSIT)",
            value=f"{stats['deposit_count']}",
            delta=f"Hoàn thành: {stats['pickup_count']} đơn"
        )
    with kpi2:
        st.metric(
            label="⚠️ Tỷ lệ Hàng Móp (TinyML)",
            value=f"{stats['damaged_rate']}%",
            delta=f"{stats['damaged_count']} kiện hỏng",
            delta_color="inverse"
        )
    with kpi3:
        st.metric(
            label="⏱️ Lưu Tủ Trung Bình",
            value=f"{stats['avg_storage_minutes']} phút",
            delta="Mục tiêu: < 48 giờ"
        )
    with kpi4:
        st.metric(
            label="🚨 Cảnh Báo An Ninh",
            value=f"{stats['security_count']}",
            delta="Phá tủ / Dò OTP" if stats['security_count'] > 0 else "An toàn",
            delta_color="inverse"
        )

    st.markdown("<div style='height: 10px;'></div>", unsafe_allow_html=True)

    # --- KHU VỰC BIỂU ĐỒ PHÂN TÍCH (OFFLINE NATIVE CHARTS) ---
    with st.expander("📊 Báo Cáo Phân Tích & Biểu Đồ Thống Kê (Nhấn để xem)", expanded=True):
        chart_col1, chart_col2 = st.columns(2)

        # Lấy dữ liệu toàn bộ để vẽ biểu đồ
        all_raw_events = get_events(limit=500)

        with chart_col1:
            st.markdown("##### 📌 Phân Bổ Theo Loại Sự Kiện")
            if all_raw_events:
                type_counts = {}
                for e in all_raw_events:
                    et = e["event_type"]
                    lbl = EVENT_TYPES.get(et, {}).get("label", et)
                    type_counts[lbl] = type_counts.get(lbl, 0) + 1
                df_pie = pd.DataFrame(list(type_counts.items()), columns=["Loại Sự Kiện", "Số Lượng"]).set_index("Loại Sự Kiện")
                st.bar_chart(df_pie, use_container_width=True)
            else:
                st.caption("Chưa có dữ liệu để lập biểu đồ.")

        with chart_col2:
            st.markdown("##### 📈 Tần Suất Sự Kiện Theo Ngày")
            if all_raw_events:
                daily_counts = {}
                for e in all_raw_events:
                    day = e["timestamp"].split(" ")[0] if e["timestamp"] else "N/A"
                    daily_counts[day] = daily_counts.get(day, 0) + 1
                df_daily = pd.DataFrame(list(daily_counts.items()), columns=["Ngày", "Lượt Sự Kiện"]).set_index("Ngày")
                st.line_chart(df_daily, use_container_width=True)
            else:
                st.caption("Chưa có dữ liệu theo ngày.")

    st.markdown("<hr style='margin: 18px 0; border: none; border-top: 1px solid #e2e8f0;'>", unsafe_allow_html=True)

    # --- TRUY VẤN VÀ HIỂN THỊ DÒNG THỜI GIAN SỰ KIỆN ---
    filtered_events = get_events(
        bay_id=bay_filter,
        event_types=selected_types,
        keyword=keyword_filter,
        time_range=time_filter
    )

    header_col1, header_col2 = st.columns([3, 1])
    with header_col1:
        st.subheader(f"📋 Dòng Thời Gian Sự Kiện ({len(filtered_events)} kết quả)")
    with header_col2:
        if filtered_events:
            df_export = pd.DataFrame([{
                "ID": e["id"],
                "Thời gian": e["timestamp"],
                "Loại sự kiện": e["event_type"],
                "Ngăn": e["bay_id"],
                "Chi tiết meta": json.dumps(e["meta"], ensure_ascii=False)
            } for e in filtered_events])
            # Chuẩn hóa UTF-8 BOM cho Excel
            csv_bytes = df_export.to_csv(index=False).encode("utf-8-sig")
            st.download_button(
                label="📥 Xuất Báo Cáo CSV (Excel)",
                data=csv_bytes,
                file_name=f"event_audit_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
                mime="text/csv",
                use_container_width=True
            )

    if not filtered_events:
        st.info("Không có bản ghi sự kiện nào phù hợp với bộ lọc hiện tại. Nhấn '✨ Nạp 10 Sự Kiện Mẫu Phong Phú' ở thanh bên trái để xem dữ liệu demo.")
    else:
        for ev in filtered_events:
            info = EVENT_TYPES.get(ev["event_type"], {
                "label": ev["event_type"],
                "color": "#475569",
                "bg_color": "#f1f5f9",
                "icon": "📌"
            })
            meta = ev["meta"]

            with st.container():
                st.markdown(f"""
                <div class="timeline-card">
                    <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 10px;">
                        <div>
                            <span class="event-badge" style="background-color: {info['bg_color']}; color: {info['color']}; border: 1px solid {info['color']}40;">
                                {info['icon']} <b>{info['label']}</b> ({ev['event_type']})
                            </span>
                            <span style="margin-left: 10px; font-weight: 600; font-size: 13px; color: #334155;">
                                📍 Ngăn {ev['bay_id']}
                            </span>
                        </div>
                        <span style="color: #64748b; font-size: 13px; font-family: monospace;">
                            🕒 {ev['timestamp']} | Event #{ev['id']}
                        </span>
                    </div>
                </div>
                """, unsafe_allow_html=True)

                col_details, col_evidence = st.columns([2.5, 1])

                with col_details:
                    # Liệt kê các thẻ dữ liệu meta
                    detail_items = []
                    if "tracking_code" in meta:
                        detail_items.append(f"Mã vận đơn: <b>{meta['tracking_code']}</b>")
                    if "box_class" in meta:
                        detail_items.append(f"TinyML Phân loại: <b>{meta['box_class']}</b>")
                    if "box_conf" in meta:
                        detail_items.append(f"Độ tin cậy: <b>{float(meta['box_conf'])*100:.1f}%</b>")
                    if "qr_code" in meta:
                        detail_items.append(f"Mã QR đọc được: <b>{meta['qr_code']}</b>")
                    if "user" in meta:
                        detail_items.append(f"Người nhận / Tác nhân: <b>{meta['user']}</b>")
                    if "method" in meta:
                        detail_items.append(f"Phương thức mở: <b>{meta['method']}</b>")
                    if "failed_attempts" in meta:
                        detail_items.append(f"Số lần nhập sai: <b style='color:red;'>{meta['failed_attempts']}/3</b>")
                    if "alert" in meta:
                        detail_items.append(f"Cảnh báo: <b style='color:#dc2626;'>{meta['alert']}</b>")

                    if detail_items:
                        st.markdown("<p style='font-size:14px; margin:4px 0;'>" + " &nbsp;•&nbsp; ".join(detail_items) + "</p>", unsafe_allow_html=True)

                    # Chi tiết JSON mở rộng
                    with st.expander("🔍 Xem Chứng Cứ Dữ Liệu Số (JSON Payload)"):
                        st.json(meta)

                with col_evidence:
                    # Hiển thị ảnh chụp thực tế hoặc SVG mô phỏng Camera
                    if ev["image_path"] and os.path.exists(ev["image_path"]):
                        st.image(ev["image_path"], caption=f"Ảnh thật #{ev['id']}", use_container_width=True)
                    else:
                        svg_code = generate_svg_preview(ev["event_type"], meta)
                        st.markdown(svg_code, unsafe_allow_html=True)
                        st.caption("📷 Mô phỏng Camera AI Edge & Bounding Box")

                st.markdown("<div style='height: 10px;'></div>", unsafe_allow_html=True)


if __name__ == "__main__":
    render_dashboard()
