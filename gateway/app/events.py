"""Event Recorder và Nhật ký sự kiện Smart Locker (Dark Minimalist)."""

import json
import os
import sys
from datetime import datetime
from typing import Optional

import pandas as pd

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
GATEWAY_DIR = os.path.dirname(CURRENT_DIR)
PROJECT_ROOT = os.path.dirname(GATEWAY_DIR)
if GATEWAY_DIR not in sys.path:
    sys.path.insert(0, GATEWAY_DIR)

from app.db import get_connection, get_event_statistics, init_db
from app.ui_theme import inject_base_css, render_kpi_card, render_topbar

init_db()

EVENT_TYPES = {
    "DEPOSIT": {"label": "Gửi hàng", "pill": "pill-ok", "color": "#10b981"},
    "PICKUP": {"label": "Nhận hàng", "pill": "pill-info", "color": "#3b82f6"},
    "DAMAGED": {"label": "Hàng móp", "pill": "pill-warn", "color": "#f59e0b"},
    "QR_MISMATCH": {"label": "Sai mã QR", "pill": "pill-warn", "color": "#f59e0b"},
    "TAMPER": {"label": "Phá tủ", "pill": "pill-danger", "color": "#ef4444"},
    "OTP_BRUTEFORCE": {"label": "Dò mã OTP", "pill": "pill-danger", "color": "#ef4444"},
    "OVERDUE": {"label": "Quá hạn lưu tủ", "pill": "pill-warn", "color": "#f59e0b"},
    "DEVICE_OFFLINE": {"label": "Mất kết nối", "pill": "pill-neutral", "color": "#64748b"},
}


# ==============================================================================
# PHẦN 1: API DÙNG CHUNG CHO BRIDGE, AI VÀ KIOSK
# ==============================================================================

def log_event(event_type: str, bay_id: int = 1, image_path: str = "", meta: dict = None, db_path: str = None) -> int:
    """Ghi nhận một sự kiện vào CSDL SQLite, trả về ID vừa tạo."""
    conn = get_connection(db_path)
    cursor = conn.cursor()
    meta_json = json.dumps(meta or {}, ensure_ascii=False)
    cursor.execute(
        """
        INSERT INTO events (event_type, bay_id, image_path, meta_json, timestamp)
        VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)
        """,
        (event_type.upper(), bay_id, image_path or "", meta_json),
    )
    conn.commit()
    inserted_id = cursor.lastrowid
    conn.close()
    return inserted_id


def get_events(
    bay_id: int = None,
    event_types: list = None,
    keyword: str = None,
    time_range: str = "ALL",
    limit: int = 200,
    db_path: str = None,
) -> list:
    """Truy vấn danh sách sự kiện từ SQLite theo các bộ lọc."""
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
    """Tạo bộ dữ liệu mẫu gồm đủ 8 loại sự kiện để kiểm thử giao diện."""
    samples = [
        ("DEPOSIT", 1, "", {"tracking_code": "SPX123456", "box_class": "BOX_OK", "box_conf": 0.95, "qr_code": "SPX123456"}),
        ("PICKUP", 1, "", {"tracking_code": "SPX123456", "method": "OTP", "user": "Nguyen Van A"}),
        ("DAMAGED", 1, "", {"tracking_code": "GHN999111", "box_class": "BOX_DAMAGED", "box_conf": 0.91, "alert": "Hộp móp góc trái"}),
        ("QR_MISMATCH", 1, "", {"expected": "VNP555666", "detected": "UNKNOWN_CODE_88", "reason": "QR không khớp mã đơn"}),
        ("DEPOSIT", 1, "", {"tracking_code": "GHN888999", "box_class": "BOX_OK", "box_conf": 0.97, "qr_code": "GHN888999"}),
        ("OTP_BRUTEFORCE", 1, "", {"tracking_code": "GHN888999", "failed_attempts": 3, "lock_duration_sec": 60}),
        ("OVERDUE", 1, "", {"tracking_code": "GHN888999", "hours_in_locker": 49.5, "threshold_hours": 48}),
        ("TAMPER", 1, "", {"alert": "Tủ khóa nhưng mất hàng bất thường", "sensors": "IR=0, Ultrasonic=20cm"}),
        ("DEVICE_OFFLINE", 1, "", {"device": "LOCKER_CAM", "duration_sec": 45, "cause": "Heartbeat timeout"}),
        ("PICKUP", 1, "", {"tracking_code": "GHN888999", "method": "CoreIOT_RPC", "user": "Admin"}),
    ]
    for ev_type, bay, img, meta in samples:
        log_event(ev_type, bay_id=bay, image_path=img, meta=meta, db_path=db_path)


def generate_svg_preview(event_type: str, meta: dict) -> str:
    """Tạo khung preview ảnh ROI tối giản (Dark theme) khi chưa có ảnh chụp thật."""
    box_class = meta.get("box_class", "BOX_OK")
    conf = meta.get("box_conf", 0.95)
    tracking = meta.get("tracking_code", meta.get("expected", ""))

    if event_type in ("DAMAGED", "TAMPER", "OTP_BRUTEFORCE") or box_class == "BOX_DAMAGED":
        stroke = "#ef4444"
        tag = f"{event_type} · {float(conf)*100:.0f}%" if "box_conf" in meta else event_type
    elif event_type == "DEPOSIT":
        stroke = "#10b981"
        tag = f"BOX_OK · {float(conf)*100:.0f}%"
    elif event_type in ("QR_MISMATCH", "OVERDUE"):
        stroke = "#f59e0b"
        tag = event_type
    else:
        stroke = "#3b82f6"
        tag = event_type

    return f"""
    <svg viewBox="0 0 240 140" width="100%" xmlns="http://www.w3.org/2000/svg"
         style="background:#090d16; border-radius:6px; border:1px solid #1e293b; display:block;">
        <rect x="34" y="22" width="172" height="98" rx="4" fill="{stroke}" fill-opacity="0.09" stroke="{stroke}" stroke-width="1.6"/>
        <rect x="34" y="10" width="124" height="16" rx="3" fill="{stroke}"/>
        <text x="40" y="21" fill="#ffffff" font-family="sans-serif" font-size="9.5" font-weight="700">{tag}</text>
        <rect x="74" y="42" width="92" height="58" rx="4" fill="#131c2e" stroke="#334155"/>
        <text x="120" y="75" fill="#e2e8f0" font-family="monospace" font-size="11" font-weight="bold" text-anchor="middle">{(tracking or "NO_CODE")[:11]}</text>
    </svg>
    """


def _resolve_image_path(raw_path: Optional[str]) -> Optional[str]:
    """Chuẩn hóa đường dẫn ảnh bằng chứng nếu lưu tương đối."""
    if not raw_path:
        return None
    if os.path.exists(raw_path):
        return raw_path
    for base in (GATEWAY_DIR, PROJECT_ROOT, CURRENT_DIR):
        candidate = os.path.join(base, raw_path)
        if os.path.exists(candidate):
            return candidate
    return None


# ==============================================================================
# PHẦN 2: GIAO DIỆN NHẬT KÝ SỰ KIỆN (DARK MINIMALIST THEME)
# ==============================================================================

def render_dashboard(embedded: bool = False):
    import streamlit as st

    try:
        st.set_page_config(
            page_title="Smart Locker · Nhật ký sự kiện",
            page_icon="SL",
            layout="wide",
            initial_sidebar_state="collapsed",
        )
    except Exception:
        pass

    inject_base_css(st)

    @st.dialog("Chi tiết bằng chứng sự kiện", width="large")
    def _open_evidence_modal(ev_data: dict):
        info_m = EVENT_TYPES.get(ev_data["event_type"], {"label": ev_data["event_type"], "pill": "pill-neutral"})
        st.markdown(
            f"""
            <div class="panel-header">
                <div>
                    <span class="gw-status-pill {info_m['pill']}">{info_m['label']}</span>
                    <span class="panel-meta" style="margin-left:8px;">Ngăn L{ev_data['bay_id']} · {ev_data['event_type']}</span>
                </div>
                <span class="panel-meta" style="font-family:monospace;">#{ev_data['id']} · {ev_data['timestamp']}</span>
            </div>
            """,
            unsafe_allow_html=True,
        )
        resolved = _resolve_image_path(ev_data.get("image_path"))
        if resolved:
            st.image(resolved, width="stretch")
        else:
            st.markdown(generate_svg_preview(ev_data["event_type"], ev_data["meta"]), unsafe_allow_html=True)
            st.caption("Sự kiện phát sinh ở chế độ mô phỏng hoặc chưa đính kèm ảnh từ camera.")
        st.json(ev_data["meta"])

    stats = get_event_statistics()
    top_state = "TAMPER" if stats["security_count"] > 0 else "EMPTY"
    render_topbar(
        st,
        fsm_state=top_state,
        subtitle="PC IoT Gateway · Nhật ký sự kiện & Bằng chứng số",
        updated_label=f"Tổng {stats['total_events']} sự kiện",
    )

    if embedded:
        _, nav_r = st.columns([5.2, 1.1])
        with nav_r:
            if st.button("← Quay lại Kiosk", key="btn_back_kiosk", width="stretch"):
                st.switch_page("kiosk.py")

    # 4 thẻ KPI tổng quan
    m1, m2, m3, m4 = st.columns(4, gap="small")
    with m1:
        st.markdown(
            render_kpi_card("LƯỢT GỬI HÀNG", str(stats["deposit_count"]), f"Đã lấy: {stats['pickup_count']} đơn"),
            unsafe_allow_html=True,
        )
    with m2:
        st.markdown(
            render_kpi_card(
                "TỶ LỆ HÀNG MÓP",
                f"{stats['damaged_rate']}%",
                f"{stats['damaged_count']} kiện phát hiện lỗi",
                progress_pct=stats["damaged_rate"],
            ),
            unsafe_allow_html=True,
        )
    with m3:
        st.markdown(
            render_kpi_card("LƯU TỦ TRUNG BÌNH", f"{stats['avg_storage_minutes']} phút", "Ngưỡng cảnh báo: 48 giờ"),
            unsafe_allow_html=True,
        )
    with m4:
        sec_sub = "Phá tủ / Dò mã OTP" if stats["security_count"] > 0 else "Chưa ghi nhận bất thường"
        st.markdown(
            render_kpi_card("CẢNH BÁO AN NINH", str(stats["security_count"]), sec_sub),
            unsafe_allow_html=True,
        )

    st.markdown("<div style='height:10px;'></div>", unsafe_allow_html=True)

    # Bộ lọc ngang gọn gàng
    with st.container(border=True):
        f1, f2, f3, f4, f5 = st.columns([2.2, 1.1, 1.3, 0.9, 0.9], gap="small")
        with f1:
            selected_types = st.multiselect(
                "Loại sự kiện",
                options=list(EVENT_TYPES.keys()),
                format_func=lambda x: f"{EVENT_TYPES[x]['label']} ({x})",
                default=list(EVENT_TYPES.keys()),
            )
        with f2:
            time_filter = st.selectbox(
                "Thời gian",
                options=["ALL", "TODAY", "3_DAYS", "7_DAYS"],
                format_func=lambda x: {
                    "ALL": "Tất cả",
                    "TODAY": "Hôm nay",
                    "3_DAYS": "3 ngày qua",
                    "7_DAYS": "7 ngày qua",
                }.get(x, x),
            )
        with f3:
            keyword_filter = st.text_input("Tìm mã đơn / chi tiết", placeholder="SPX123456").strip()
        with f4:
            st.markdown("<div style='height:27px;'></div>", unsafe_allow_html=True)
            if st.button("Nạp mẫu (8 loại)", key="ev_seed", width="stretch"):
                seed_sample_events()
                st.rerun()
        with f5:
            st.markdown("<div style='height:27px;'></div>", unsafe_allow_html=True)
            if st.button("Xóa nhật ký", key="ev_clear", width="stretch"):
                conn = get_connection()
                conn.execute("DELETE FROM events")
                conn.commit()
                conn.close()
                st.rerun()

    filtered_events = get_events(
        bay_id=None,
        event_types=selected_types,
        keyword=keyword_filter,
        time_range=time_filter,
    )

    with st.expander("Biểu đồ thống kê sự kiện", expanded=False):
        c1, c2 = st.columns(2, gap="medium")
        all_raw = get_events(limit=500)
        with c1:
            if all_raw:
                counts = {}
                for e in all_raw:
                    lbl = EVENT_TYPES.get(e["event_type"], {}).get("label", e["event_type"])
                    counts[lbl] = counts.get(lbl, 0) + 1
                df_bar = pd.DataFrame(list(counts.items()), columns=["Loại", "Số lượng"]).set_index("Loại")
                st.bar_chart(df_bar, width="stretch")
        with c2:
            if all_raw:
                daily = {}
                for e in all_raw:
                    day = e["timestamp"].split(" ")[0] if e["timestamp"] else "N/A"
                    daily[day] = daily.get(day, 0) + 1
                df_line = pd.DataFrame(list(daily.items()), columns=["Ngày", "Số lượt"]).set_index("Ngày")
                st.line_chart(df_line, width="stretch")

    # Header danh sách + Xuất CSV
    h1, h2 = st.columns([4.2, 1])
    with h1:
        st.markdown(f"**Dòng thời gian sự kiện ({len(filtered_events)} bản ghi)**")
    with h2:
        if filtered_events:
            df_export = pd.DataFrame([
                {
                    "ID": e["id"],
                    "Thoi_gian": e["timestamp"],
                    "Loai_su_kien": e["event_type"],
                    "Ngan": e["bay_id"],
                    "Duong_dan_anh": e["image_path"],
                    "Chi_tiet": json.dumps(e["meta"], ensure_ascii=False),
                }
                for e in filtered_events
            ])
            st.download_button(
                label="Xuất CSV",
                data=df_export.to_csv(index=False).encode("utf-8-sig"),
                file_name=f"locker_events_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
                mime="text/csv",
                width="stretch",
            )

    if not filtered_events:
        st.info("Chưa có sự kiện nào phù hợp với bộ lọc. Bấm 'Nạp mẫu (8 loại)' để xem nhanh hoặc thao tác trên Kiosk.")
        return

    for ev in filtered_events:
        info = EVENT_TYPES.get(ev["event_type"], {"label": ev["event_type"], "pill": "pill-neutral"})
        meta = ev["meta"]

        parts = []
        if "tracking_code" in meta:
            parts.append(f"Mã đơn: <b style='color:#f1f5f9;'>{meta['tracking_code']}</b>")
        if "box_class" in meta:
            parts.append(f"AI: <b style='color:#f1f5f9;'>{meta['box_class']}</b>")
        if "box_conf" in meta:
            parts.append(f"Tin cậy: <b style='color:#f1f5f9;'>{float(meta['box_conf'])*100:.0f}%</b>")
        if "qr_code" in meta:
            parts.append(f"QR: <b style='color:#f1f5f9;'>{meta['qr_code']}</b>")
        if "expected" in meta:
            parts.append(f"Mong đợi: <b style='color:#f1f5f9;'>{meta['expected']}</b>")
        if "detected" in meta:
            parts.append(f"Đọc được: <b style='color:#fbbf24;'>{meta['detected']}</b>")
        if "method" in meta:
            parts.append(f"Phương thức: <b style='color:#f1f5f9;'>{meta['method']}</b>")
        if "failed_attempts" in meta:
            parts.append(f"Sai OTP: <b style='color:#f87171;'>{meta['failed_attempts']}/3</b>")
        if "hours_in_locker" in meta:
            parts.append(f"Lưu tủ: <b style='color:#fbbf24;'>{meta['hours_in_locker']}h</b>")
        if "device" in meta:
            parts.append(f"Thiết bị: <b style='color:#f1f5f9;'>{meta['device']}</b>")
        if "alert" in meta:
            parts.append(f"Ghi chú: <span style='color:#f87171;'>{meta['alert']}</span>")

        summary_html = " · ".join(parts) if parts else json.dumps(meta, ensure_ascii=False)

        with st.container(border=True):
            col_info, col_img = st.columns([3.3, 1], gap="medium")
            with col_info:
                st.markdown(
                    f"""
                    <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:8px;">
                        <div>
                            <span class="gw-status-pill {info['pill']}">{info['label']}</span>
                            <span class="panel-meta" style="margin-left:8px;">Ngăn L{ev['bay_id']} · {ev['event_type']}</span>
                        </div>
                        <span class="panel-meta" style="font-family:monospace;">#{ev['id']} · {ev['timestamp']}</span>
                    </div>
                    <div style="font-size:13px; color:#94a3b8; margin-bottom:10px; line-height:1.5;">{summary_html}</div>
                    """,
                    unsafe_allow_html=True,
                )
                with st.expander("Dữ liệu JSON"):
                    st.json(meta)

            with col_img:
                resolved_path = _resolve_image_path(ev.get("image_path"))
                if resolved_path:
                    st.image(resolved_path, width="stretch")
                else:
                    st.markdown(generate_svg_preview(ev["event_type"], meta), unsafe_allow_html=True)
                if st.button("Xem ảnh lớn", key=f"ev_zoom_{ev['id']}", width="stretch"):
                    _open_evidence_modal(ev)


if __name__ == "__main__":
    render_dashboard(embedded=False)
