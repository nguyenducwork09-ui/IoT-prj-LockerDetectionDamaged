"""Trang Quản trị & Nhật ký sự kiện Smart Locker (N06 - Dark Minimalist)."""

import html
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

from app.db import (
    add_order,
    get_all_orders,
    get_connection,
    get_event_statistics,
    get_locker_state,
    get_order,
    init_db,
    reset_sample_orders,
    update_locker_state,
    update_order_status,
)
from app.notifier import (
    get_support_contact,
    is_smtp_configured,
    send_email,
    send_otp_email,
)
from app.otp import (
    get_active_otp_info,
    get_default_otp_validity_sec,
    reissue_otp,
)
from app.ui_theme import (
    STATE_DISPLAY,
    fetch_cam_snapshot,
    inject_base_css,
    publish_cam_cmd,
    publish_node_cmd,
    render_camera_svg,
    render_kpi_card,
    render_topbar,
)

init_db()

EVENT_TYPES = {
    "DEPOSIT": {"label": "Gửi hàng", "pill": "pill-ok", "color": "#10b981"},
    "PICKUP": {"label": "Nhận hàng", "pill": "pill-info", "color": "#3b82f6"},
    "LOCK": {"label": "Đóng tủ từ xa", "pill": "pill-info", "color": "#2563eb"},
    "DAMAGED": {"label": "Hàng móp", "pill": "pill-warn", "color": "#f59e0b"},
    "QR_MISMATCH": {"label": "Sai mã QR", "pill": "pill-warn", "color": "#f59e0b"},
    "TAMPER": {"label": "Phá tủ", "pill": "pill-danger", "color": "#ef4444"},
    "OTP_BRUTEFORCE": {"label": "Dò mã OTP", "pill": "pill-danger", "color": "#ef4444"},
    "OTP_REISSUE_REQ": {"label": "Yêu cầu cấp OTP", "pill": "pill-warn", "color": "#f59e0b"},
    "OTP_REISSUE": {"label": "Cấp lại OTP", "pill": "pill-info", "color": "#3b82f6"},
    "OVERDUE": {"label": "Quá hạn lưu tủ", "pill": "pill-warn", "color": "#f59e0b"},
    "DEVICE_OFFLINE": {"label": "Mất kết nối", "pill": "pill-neutral", "color": "#64748b"},
}

EVENT_GROUPS = {
    "ALL": ("Tất cả sự kiện", None),
    "DELIVERY": ("Giao & nhận hàng (DEPOSIT / PICKUP / LOCK / Cấp OTP)", ["DEPOSIT", "PICKUP", "LOCK", "OTP_REISSUE"]),
    "ISSUE": ("Bất thường & Hỗ trợ (Hàng móp / Sai QR / Quá hạn / Yêu cầu OTP)", ["DAMAGED", "QR_MISMATCH", "OVERDUE", "OTP_REISSUE_REQ"]),
    "SECURITY": ("An ninh & Thiết bị (Phá tủ / Dò OTP / Mất kết nối)", ["TAMPER", "OTP_BRUTEFORCE", "DEVICE_OFFLINE"]),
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
            parsed = json.loads(item["meta_json"]) if item["meta_json"] else {}
        except Exception:
            parsed = {}
        if not isinstance(parsed, dict):
            parsed = {"raw": str(parsed)} if parsed else {}
        item["meta"] = parsed
        events.append(item)
    return events


def seed_sample_events(db_path: str = None):
    """Tạo bộ dữ liệu mẫu gồm đủ 8 loại sự kiện để kiểm thử giao diện."""
    samples = [
        ("DEPOSIT", 1, "", {"tracking_code": "SPX123456", "box_class": "BOX_OK", "box_conf": 0.95, "qr_code": "SPX123456", "qr_valid": True}),
        ("PICKUP", 1, "", {"tracking_code": "SPX123456", "method": "OTP", "user": "Nguyen Van A"}),
        ("DAMAGED", 1, "", {"tracking_code": "GHN999111", "box_class": "BOX_DAMAGED", "box_conf": 0.91, "alert": "Hộp móp góc trái"}),
        ("QR_MISMATCH", 1, "", {"expected": "VNP555666", "detected": "UNKNOWN_CODE_88", "reason": "QR không khớp mã đơn"}),
        ("DEPOSIT", 1, "", {"tracking_code": "GHN888999", "box_class": "BOX_OK", "box_conf": 0.97, "qr_code": "GHN888999", "qr_valid": True}),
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
    tracking = html.escape(str(meta.get("tracking_code", meta.get("expected", "")) or "NO_CODE")[:11])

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

    return (
        '<svg viewBox="0 0 240 132" width="100%" xmlns="http://www.w3.org/2000/svg" '
        'style="background:#080d1a; border-radius:8px; border:1px solid #1e293b; display:block;">'
        f'<rect x="30" y="22" width="180" height="92" rx="4" fill="{stroke}" fill-opacity="0.08" stroke="{stroke}" stroke-width="1.5"/>'
        f'<rect x="30" y="10" width="128" height="16" rx="3" fill="{stroke}"/>'
        f'<text x="36" y="21" fill="#ffffff" font-family="sans-serif" font-size="9" font-weight="700">{html.escape(tag)}</text>'
        '<rect x="74" y="42" width="92" height="54" rx="4" fill="#131c2e" stroke="#334155"/>'
        f'<text x="120" y="73" fill="#e2e8f0" font-family="monospace" font-size="11" font-weight="bold" text-anchor="middle">{tracking}</text>'
        '</svg>'
    )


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


def _format_event_summary(event_type: str, meta: dict) -> str:
    """Chuyển metadata kỹ thuật thành mô tả tiếng Việt ngắn gọn cho Admin."""
    parts = []
    if "box_class" in meta:
        conf_txt = f" ({float(meta['box_conf'])*100:.0f}%)" if "box_conf" in meta else ""
        parts.append(f"AI: <b style='color:#f1f5f9;'>{html.escape(str(meta['box_class']))}{conf_txt}</b>")
    if meta.get("qr_valid") is True:
        parts.append("QR: <span style='color:#34d399;'>Khớp vận đơn</span>")
    elif event_type == "QR_MISMATCH":
        exp = html.escape(str(meta.get("expected", "?")))
        det = html.escape(str(meta.get("detected", "?")))
        parts.append(f"Mong đợi <b>{exp}</b> · Đọc được <span style='color:#fbbf24;'>{det}</span>")
    if "method" in meta:
        parts.append(f"Mở bằng: <b style='color:#f1f5f9;'>{html.escape(str(meta['method']))}</b>")
    if "user" in meta:
        parts.append(f"Người nhận: {html.escape(str(meta['user']))}")
    if "failed_attempts" in meta:
        parts.append(f"Sai OTP: <b style='color:#f87171;'>{meta['failed_attempts']}/3</b> (khóa {meta.get('lock_duration_sec', 60)}s)")
    if "hours_in_locker" in meta:
        parts.append(f"Lưu tủ: <b style='color:#fbbf24;'>{meta['hours_in_locker']} giờ</b>")
    if "device" in meta:
        parts.append(f"Thiết bị: <b>{html.escape(str(meta['device']))}</b> ({html.escape(str(meta.get('cause', '')))})")
    if "issued_by" in meta:
        parts.append(f"Cấp bởi: <b style='color:#f1f5f9;'>{html.escape(str(meta['issued_by']))}</b>")
    if "expires_at" in meta:
        parts.append(f"Hạn mới: <b>{html.escape(str(meta['expires_at']))}</b>")
    if "expired_at" in meta:
        parts.append(f"Hết hạn lúc: <b style='color:#fbbf24;'>{html.escape(str(meta['expired_at']))}</b>")
    if "alert" in meta:
        parts.append(f"<span style='color:#f87171;'>{html.escape(str(meta['alert']))}</span>")
    if "stage" in meta and meta["stage"] == "DOOR_OPENED":
        parts.append("Đã mở cửa chờ đặt hàng")

    if not parts:
        return html.escape(json.dumps(meta, ensure_ascii=False))
    return " &nbsp;·&nbsp; ".join(parts)


# ==============================================================================
# PHẦN 2: GIAO DIỆN QUẢN TRỊ & NHẬT KÝ SỰ KIỆN
# ==============================================================================

def render_dashboard(embedded: bool = False):
    import streamlit as st

    try:
        st.set_page_config(
            page_title="Smart Locker · Quản Trị & Nhật Ký",
            page_icon="SL",
            layout="wide",
            initial_sidebar_state="collapsed",
        )
    except Exception:
        pass

    inject_base_css(st)

    if "admin_cam_ip" not in st.session_state:
        st.session_state.admin_cam_ip = os.getenv("CAM_HOST", "").strip()
    if "admin_cam_img" not in st.session_state:
        st.session_state.admin_cam_img = None
    if "admin_cam_err" not in st.session_state:
        st.session_state.admin_cam_err = ""
    if "ev_visible_count" not in st.session_state:
        st.session_state.ev_visible_count = 20

    @st.cache_data(ttl=2)
    def _cached_locker_state() -> dict:
        return get_locker_state(1) or {
            "state": "EMPTY", "locked": 1, "box_class": "EMPTY", "height_mm": 0, "current_tracking": ""
        }

    @st.cache_data(ttl=2)
    def _cached_stats() -> dict:
        return get_event_statistics()

    @st.cache_data(ttl=2)
    def _cached_orders(status_filter: str = "ALL") -> list:
        return get_all_orders(status_filter)

    @st.cache_data(ttl=2)
    def _cached_events(
        event_types_tuple: Optional[tuple] = None,
        keyword: str = "",
        time_range: str = "ALL",
        limit: int = 200,
    ) -> list:
        return get_events(
            bay_id=None,
            event_types=list(event_types_tuple) if event_types_tuple else None,
            keyword=keyword or None,
            time_range=time_range,
            limit=limit,
        )

    @st.dialog("Bằng chứng số & Chi tiết sự kiện", width="large")
    def _open_evidence_modal(ev_data: dict):
        info_m = EVENT_TYPES.get(ev_data["event_type"], {"label": ev_data["event_type"], "pill": "pill-neutral"})
        st.markdown(
            '<div class="panel-header">'
            f'<div><span class="gw-status-pill {info_m["pill"]}">{html.escape(info_m["label"])}</span>'
            f'<span class="panel-meta" style="margin-left:8px;">Ngăn L{ev_data["bay_id"]} · {html.escape(ev_data["event_type"])}</span></div>'
            f'<span class="panel-meta" style="font-family:monospace;">#{ev_data["id"]} · {html.escape(str(ev_data["timestamp"]))}</span>'
            '</div>',
            unsafe_allow_html=True,
        )
        resolved = _resolve_image_path(ev_data.get("image_path"))
        if resolved:
            st.image(resolved, width="stretch")
        else:
            st.markdown(generate_svg_preview(ev_data["event_type"], ev_data["meta"]), unsafe_allow_html=True)
            st.caption("Sự kiện chưa có ảnh JPEG từ ESP32-CAM (đang hiển thị mô phỏng ROI).")
        st.markdown("**Dữ liệu chi tiết (JSON):**")
        st.json(ev_data["meta"])

    # Thanh điều khiển Live Telemetry (theo chuẩn Real-Time Operations)
    ctrl_l, ctrl_r = st.columns([5.2, 1.3], gap="small")
    with ctrl_r:
        live_telemetry = st.toggle("Live (5s)", value=True, key="ev_live_toggle")

    @st.fragment(run_every=5 if live_telemetry else None)
    def _render_live_header_and_kpis():
        lkr = _cached_locker_state()
        f_state = lkr.get("state", "EMPTY")
        s_label, _, _ = STATE_DISPLAY.get(f_state, (f_state, "pill-neutral", ""))
        st_stats = _cached_stats()
        o_all = _cached_orders("ALL")
        p_count = sum(1 for o in o_all if o["status"] == "PENDING")
        now_str = datetime.now().strftime("%H:%M:%S")
        mode_str = "Live 5s" if live_telemetry else "Tạm dừng"

        render_topbar(
            st,
            fsm_state=f_state,
            subtitle="PC IoT Gateway · Giám sát ngăn tủ, Quản lý đơn hàng & Bằng chứng sự kiện",
            updated_label=f"{mode_str} · {now_str} · {st_stats['total_events']} sự kiện · {p_count} đơn chờ",
        )

        if embedded:
            _, nav_r = st.columns([5.2, 1.1])
            with nav_r:
                if st.button("← Quay lại Kiosk", key="btn_back_kiosk", width="stretch"):
                    st.switch_page("kiosk.py")

        k1, k2, k3, k4 = st.columns(4, gap="small")
        l_txt = "Đang khóa" if lkr.get("locked", 1) == 1 else "Đang mở"
        t_txt = lkr.get("current_tracking") or "Không có"
        with k1:
            st.markdown(
                render_kpi_card("TRẠNG THÁI NGĂN L1", s_label, f"{l_txt} · Đơn: {t_txt}"),
                unsafe_allow_html=True,
            )
        with k2:
            st.markdown(
                render_kpi_card(
                    "GIAO NHẬN",
                    f"{st_stats['deposit_count']} gửi · {st_stats['pickup_count']} nhận",
                    f"Lưu tủ TB: {st_stats['avg_storage_minutes']} phút",
                ),
                unsafe_allow_html=True,
            )
        with k3:
            st.markdown(
                render_kpi_card(
                    "TỶ LỆ HÀNG MÓP",
                    f"{st_stats['damaged_rate']}%",
                    f"{st_stats['damaged_count']} kiện phát hiện lỗi",
                    progress_pct=st_stats["damaged_rate"],
                ),
                unsafe_allow_html=True,
            )
        with k4:
            sec_sub = "Phá tủ / Dò OTP sai" if st_stats["security_count"] > 0 else "Chưa ghi nhận bất thường"
            st.markdown(
                render_kpi_card("CẢNH BÁO AN NINH", str(st_stats["security_count"]), sec_sub),
                unsafe_allow_html=True,
            )

    _render_live_header_and_kpis()

    locker = _cached_locker_state()
    fsm_state = locker.get("state", "EMPTY")
    state_label, state_pill, _ = STATE_DISPLAY.get(fsm_state, (fsm_state, "pill-neutral", ""))
    lock_txt = "Đang khóa" if locker.get("locked", 1) == 1 else "Đang mở"
    track_txt = locker.get("current_tracking") or "Không có"

    st.markdown("<div style='height:12px;'></div>", unsafe_allow_html=True)

    tab_events, tab_admin, tab_analytics = st.tabs([
        "Nhật ký & Bằng chứng",
        "Quản lý Đơn & Ngăn tủ",
        "Thống kê & Báo cáo",
    ])

    # ==========================================================================
    # TAB 1: NHẬT KÝ SỰ KIỆN & BẰNG CHỨNG SỐ
    # ==========================================================================
    with tab_events:
        with st.container(border=True):
            f1, f2, f3, f4 = st.columns([1.6, 1.3, 1.1, 1.4], gap="small")
            with f1:
                group_key = st.selectbox(
                    "Nhóm sự kiện",
                    options=list(EVENT_GROUPS.keys()),
                    format_func=lambda k: EVENT_GROUPS[k][0],
                )
            with f2:
                group_types = EVENT_GROUPS[group_key][1] or list(EVENT_TYPES.keys())
                type_choice = st.selectbox(
                    "Loại cụ thể",
                    options=["ALL"] + group_types,
                    format_func=lambda k: "Tất cả trong nhóm" if k == "ALL" else f"{EVENT_TYPES[k]['label']} ({k})",
                )
            with f3:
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
            with f4:
                keyword_filter = st.text_input("Tìm mã đơn / từ khóa", placeholder="VD: SPX123456").strip()

        active_types = [type_choice] if type_choice != "ALL" else EVENT_GROUPS[group_key][1]
        filtered_events = _cached_events(
            event_types_tuple=tuple(active_types) if active_types else None,
            keyword=keyword_filter,
            time_range=time_filter,
        )

        # Thanh công cụ danh sách
        t1, t2, t3, t4 = st.columns([2.6, 1.1, 1.1, 1.0], gap="small")
        with t1:
            st.markdown(f"<div style='padding-top:10px; font-weight:700;'>Danh sách sự kiện ({len(filtered_events)} bản ghi)</div>", unsafe_allow_html=True)
        with t2:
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
        with t3:
            if st.button("Nạp mẫu (8 loại)", key="ev_seed", width="stretch"):
                seed_sample_events()
                st.cache_data.clear()
                st.rerun()
        with t4:
            if st.button("Xóa nhật ký", key="ev_clear", width="stretch"):
                conn = get_connection()
                conn.execute("DELETE FROM events")
                conn.commit()
                conn.close()
                st.cache_data.clear()
                st.rerun()

        if not filtered_events:
            st.info("Chưa có sự kiện nào khớp bộ lọc. Bạn có thể bấm 'Nạp mẫu (8 loại)' để xem đầy đủ 8 tình huống kiểm toán hoặc thao tác gửi/nhận trên Kiosk.")
        else:
            visible_limit = st.session_state.ev_visible_count
            visible_events = filtered_events[:visible_limit]
            for ev in visible_events:
                info = EVENT_TYPES.get(ev["event_type"], {"label": ev["event_type"], "pill": "pill-neutral"})
                meta = ev["meta"] if isinstance(ev.get("meta"), dict) else {}
                tracking = meta.get("tracking_code") or meta.get("expected") or ""
                plate_html = f'<span class="code-plate-sm">{html.escape(str(tracking))}</span>' if tracking else ""
                summary_html = _format_event_summary(ev["event_type"], meta)

                with st.container(border=True):
                    col_info, col_img = st.columns([3.5, 1], gap="medium")
                    with col_info:
                        header_html = (
                            '<div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px; margin-bottom:8px;">'
                            f'<div style="display:flex; align-items:center; gap:8px; flex-wrap:wrap;">'
                            f'<span class="gw-status-pill {info["pill"]}">{html.escape(info["label"])}</span>'
                            f'{plate_html}'
                            f'<span class="panel-meta">Ngăn L{ev["bay_id"]} · {html.escape(ev["event_type"])}</span>'
                            '</div>'
                            f'<span class="panel-meta" style="font-family:monospace;">#{ev["id"]} · {html.escape(str(ev["timestamp"]))}</span>'
                            '</div>'
                            f'<div style="font-size:13.5px; color:#94a3b8; line-height:1.55;">{summary_html}</div>'
                        )
                        st.markdown(header_html, unsafe_allow_html=True)

                    with col_img:
                        resolved_path = _resolve_image_path(ev.get("image_path"))
                        if resolved_path:
                            st.image(resolved_path, width="stretch")
                        else:
                            st.markdown(generate_svg_preview(ev["event_type"], meta), unsafe_allow_html=True)
                        if st.button("Xem chi tiết", key=f"ev_zoom_{ev['id']}", width="stretch"):
                            _open_evidence_modal(ev)

            if len(filtered_events) > visible_limit:
                remaining_ev = len(filtered_events) - visible_limit
                if st.button(f"Xem thêm 20 sự kiện (còn {remaining_ev} bản ghi)", key="ev_load_more", width="stretch"):
                    st.session_state.ev_visible_count += 20
                    st.rerun()

    # ==========================================================================
    # TAB 2: QUẢN LÝ ĐƠN HÀNG & ĐIỀU KHIỂN NGĂN TỦ (ADMIN OPERATIONS)
    # ==========================================================================
    with tab_admin:
        adm_left, adm_right = st.columns([1, 1.3], gap="medium")

        with adm_left:
            with st.container(border=True):
                st.markdown('<div class="panel-header"><span class="panel-title">Giám sát & Điều khiển Ngăn L1</span><span class="panel-meta">20×20×20 cm</span></div>', unsafe_allow_html=True)

                card_mod = ""
                if fsm_state in ("OCCUPIED", "VERIFYING"):
                    card_mod = "bay-occupied"
                elif fsm_state == "REJECTED":
                    card_mod = "bay-warn"
                elif fsm_state == "TAMPER":
                    card_mod = "bay-danger"

                height_cm = round((locker.get("height_mm") or 0) / 10.0, 1)
                box_cls = locker.get("box_class") or "EMPTY"
                occupied_since = locker.get("occupied_since") or "—"
                otp_info = get_active_otp_info(1)
                if otp_info:
                    if otp_info["is_locked"]:
                        otp_badge = f"<span style='color:#f87171;'>Đang khóa {otp_info['lock_remaining_seconds']}s (sai 3 lần)</span>"
                    elif otp_info["is_expired"]:
                        otp_badge = f"<span style='color:#fbbf24;'>Đã hết hạn ({html.escape(otp_info['expires_at'])})</span>"
                    else:
                        rem_m = max(1, otp_info["remaining_seconds"] // 60)
                        otp_badge = f"<span style='color:#34d399;'>Còn hạn ~{rem_m} phút (đến {html.escape(otp_info['expires_at'])})</span>"
                else:
                    otp_badge = "<span style='color:#64748b;'>Chưa cấp OTP</span>"

                bay_html = (
                    f'<div class="bay-card {card_mod}">'
                    '<div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:8px;">'
                    '<span style="font-size:18px; font-weight:800; color:#f8fafc;">Ngăn L1</span>'
                    f'<span class="gw-status-pill {state_pill}">{html.escape(state_label)}</span>'
                    '</div>'
                    f'<div style="font-size:13px; color:#cbd5e1; margin-bottom:6px;">Đơn hiện tại: <b>{html.escape(track_txt)}</b></div>'
                    f'<div style="font-size:12.5px; color:#94a3b8; display:flex; justify-content:space-between;">'
                    f'<span>AI: <b style="color:#e2e8f0;">{html.escape(box_cls)}</b></span>'
                    f'<span>Cao: <b style="color:#e2e8f0;">{height_cm} cm</b></span>'
                    f'<span>Chốt: <b style="color:#e2e8f0;">{lock_txt}</b></span>'
                    '</div>'
                    f'<div style="font-size:12px; color:#94a3b8; margin-top:6px;">Trạng thái OTP: {otp_badge}</div>'
                    f'<div style="font-size:11.5px; color:#64748b; margin-top:4px;">Lưu tủ từ: {html.escape(str(occupied_since))}</div>'
                    '</div>'
                )
                st.markdown(bay_html, unsafe_allow_html=True)

                b1, b2, b3, b4 = st.columns(4, gap="small")
                with b1:
                    if st.button("Mở tủ từ xa", key="adm_unlock", width="stretch"):
                        update_locker_state(1, state="OPEN_PICKUP", locked=0)
                        ok_m, msg_m = publish_cam_cmd("unlockLocker", {})
                        if fsm_state != "OCCUPIED":
                            # Khi CAM không ở OCCUPIED (VD đang EMPTY/TAMPER), gửi thêm lệnh mở chốt dự phòng thẳng tới YoloUNO
                            ok_n, msg_n = publish_node_cmd("Latch", "1")
                            publish_node_cmd("Buzzer", "1,1")
                            publish_node_cmd("Color", "00FF66")
                            if ok_n:
                                msg_m = f"{msg_m} + {msg_n}"
                        log_event("PICKUP", bay_id=1, meta={"tracking_code": locker.get("current_tracking") or "ADMIN", "method": "Admin_Remote"})
                        st.toast(msg_m)
                        st.cache_data.clear()
                        st.rerun()
                with b2:
                    can_reissue = fsm_state == "OCCUPIED" or bool(locker.get("current_tracking"))
                    if st.button("Cấp lại OTP", key="adm_reissue_otp", disabled=not can_reissue, width="stretch"):
                        new_otp, tr_code, exp_at = reissue_otp(1, tracking_code=locker.get("current_tracking"))
                        ord_row = get_order(tr_code) or {}
                        ok_mail, mail_msg = send_otp_email(
                            ord_row.get("recipient_email"),
                            tr_code,
                            new_otp,
                            get_default_otp_validity_sec(),
                            is_reissue=True,
                        )
                        st.session_state["adm_last_reissue"] = (tr_code, new_otp, exp_at, ok_mail, mail_msg)
                        st.cache_data.clear()
                        st.rerun()
                with b3:
                    if st.button("Reset EMPTY", key="adm_reset", width="stretch"):
                        update_locker_state(1, state="EMPTY", current_tracking=None, locked=1, box_class="EMPTY", height_mm=0, item_present=0)
                        _, msg_m = publish_cam_cmd("resetLocker", {})
                        publish_node_cmd("Latch", "0")
                        publish_node_cmd("Color", "00FF00")
                        st.toast(msg_m)
                        st.cache_data.clear()
                        st.rerun()
                with b4:
                    if st.button("Làm mới", key="adm_refresh", width="stretch"):
                        st.cache_data.clear()
                        st.rerun()

                if "adm_last_reissue" in st.session_state:
                    r_code, r_otp, r_exp, r_ok, r_msg = st.session_state["adm_last_reissue"]
                    st.info(f"OTP mới đơn **{r_code}**: **{r_otp}** (hạn đến {r_exp}) — {r_msg}")

                st.markdown("---")
                st.markdown('<div class="panel-title" style="margin-bottom:6px;">Thông báo Email (Gmail SMTP)</div>', unsafe_allow_html=True)
                _, sup_email = get_support_contact()
                if is_smtp_configured():
                    st.caption(f"Đã cấu hình SMTP (gửi về Email người nhận hoặc `{sup_email}`).")
                else:
                    st.caption("Chưa cấu hình `SMTP_EMAIL` / `SMTP_APP_PASSWORD` trong `.env` (đang chạy offline).")
                test_mail_to = st.text_input("Email test thử:", value=sup_email, key="adm_test_email_to")
                if st.button("Gửi Email kiểm tra SMTP", key="adm_send_test_email", width="stretch"):
                    ok_t, msg_t = send_email(
                        test_mail_to,
                        "[Smart Locker] Kiểm tra kết nối SMTP",
                        "Đây là email kiểm tra từ hệ thống Smart Parcel Locker Gateway.",
                    )
                    if ok_t:
                        st.success(msg_t)
                    else:
                        st.warning(msg_t)

                st.markdown("---")
                st.markdown('<div class="panel-title" style="margin-bottom:8px;">Camera ESP32-S3-CAM</div>', unsafe_allow_html=True)
                cam_in = st.text_input("Địa chỉ IP Camera:", value=st.session_state.admin_cam_ip, placeholder="VD: 192.168.1.50")
                use_roi = st.checkbox("Cắt khung ROI", value=True, key="adm_cam_roi")
                if st.button("Chụp ảnh kiểm tra (/capture)", key="adm_cam_snap", width="stretch"):
                    st.session_state.admin_cam_ip = cam_in.strip()
                    img_bytes, err = fetch_cam_snapshot(st.session_state.admin_cam_ip, use_roi=use_roi)
                    st.session_state.admin_cam_img = img_bytes
                    st.session_state.admin_cam_err = err

                if st.session_state.admin_cam_img:
                    st.image(st.session_state.admin_cam_img, width="stretch")
                else:
                    st.markdown(render_camera_svg(locker, show_roi=use_roi), unsafe_allow_html=True)
                if st.session_state.admin_cam_err:
                    st.caption(f"Trạng thái Camera: {st.session_state.admin_cam_err}")

        with adm_right:
            with st.container(border=True):
                st.markdown('<div class="panel-header"><span class="panel-title">Đăng ký đơn hàng mới</span><span class="panel-meta">Shipper dùng mã này tại Kiosk</span></div>', unsafe_allow_html=True)
                with st.form("adm_add_order_form", clear_on_submit=True):
                    oc1, oc2 = st.columns(2, gap="small")
                    with oc1:
                        new_code = st.text_input("Mã vận đơn", placeholder="VD: SPX999888")
                        new_phone = st.text_input("Số điện thoại", placeholder="0901234567")
                    with oc2:
                        new_name = st.text_input("Tên người nhận", placeholder="VD: Nguyen Van D")
                        new_email = st.text_input("Email người nhận (nhận OTP)", placeholder="khachhang@gmail.com")
                    if st.form_submit_button("Thêm đơn hàng (PENDING)", type="primary", width="stretch"):
                        if new_code.strip() and new_name.strip():
                            add_order(new_code, new_name, new_phone or "0900000000", new_email or "")
                            st.success(f"Đã thêm đơn {new_code.strip().upper()} vào danh sách chờ giao.")
                            st.cache_data.clear()
                            st.rerun()
                        else:
                            st.warning("Vui lòng nhập đủ mã vận đơn và tên người nhận.")

            with st.container(border=True):
                st.markdown('<div class="panel-header"><span class="panel-title">Danh sách đơn hàng</span><span class="panel-meta">Quản lý trạng thái đơn</span></div>', unsafe_allow_html=True)
                status_filter = st.selectbox(
                    "Lọc theo trạng thái đơn",
                    options=["ALL", "PENDING", "DELIVERED", "CANCELLED"],
                    format_func=lambda s: {"ALL": "Tất cả đơn", "PENDING": "Chờ giao (PENDING)", "DELIVERED": "Đã giao (DELIVERED)", "CANCELLED": "Đã hủy (CANCELLED)"}.get(s, s),
                )
                filtered_orders = _cached_orders(status_filter)
                if filtered_orders:
                    st.dataframe(filtered_orders, width="stretch", hide_index=True)

                    codes = [o["tracking_code"] for o in filtered_orders]
                    ac1, ac2, ac3 = st.columns([1.4, 1, 1], gap="small")
                    with ac1:
                        target_code = st.selectbox("Chọn đơn thao tác:", options=codes, label_visibility="collapsed")
                    with ac2:
                        if st.button("Đặt về PENDING", key="ord_reopen", width="stretch"):
                            update_order_status(target_code, "PENDING")
                            st.cache_data.clear()
                            st.rerun()
                    with ac3:
                        if st.button("Hủy đơn", key="ord_cancel", width="stretch"):
                            update_order_status(target_code, "CANCELLED")
                            st.cache_data.clear()
                            st.rerun()
                else:
                    st.caption("Không có đơn hàng nào thuộc trạng thái này.")

                if st.button("Khôi phục 3 đơn mẫu (SPX123456, GHN888999, VNP555666)", key="adm_reset_samples", width="stretch"):
                    reset_sample_orders()
                    st.cache_data.clear()
                    st.rerun()

    # ==========================================================================
    # TAB 3: THỐNG KÊ & BÁO CÁO ĐỐI SOÁT
    # ==========================================================================
    with tab_analytics:
        all_raw = _cached_events(limit=500)
        if not all_raw:
            st.info("Chưa có dữ liệu sự kiện để thống kê. Hãy nạp dữ liệu mẫu hoặc thực hiện giao nhận tại Kiosk.")
            return

        c1, c2 = st.columns(2, gap="medium")
        counts = {}
        raw_type_counts = {k: 0 for k in EVENT_TYPES}
        daily = {}

        for e in all_raw:
            etype = e["event_type"]
            raw_type_counts[etype] = raw_type_counts.get(etype, 0) + 1
            lbl = EVENT_TYPES.get(etype, {}).get("label", etype)
            counts[lbl] = counts.get(lbl, 0) + 1
            day = e["timestamp"].split(" ")[0] if e.get("timestamp") else "N/A"
            daily[day] = daily.get(day, 0) + 1

        with c1:
            with st.container(border=True):
                st.markdown('<div class="panel-title" style="margin-bottom:8px;">Phân bố theo loại sự kiện</div>', unsafe_allow_html=True)
                df_bar = pd.DataFrame(list(counts.items()), columns=["Loại sự kiện", "Số lượng"]).set_index("Loại sự kiện")
                st.bar_chart(df_bar, width="stretch")

        with c2:
            with st.container(border=True):
                st.markdown('<div class="panel-title" style="margin-bottom:8px;">Tần suất hoạt động theo ngày</div>', unsafe_allow_html=True)
                df_line = pd.DataFrame(sorted(daily.items()), columns=["Ngày", "Số lượt"]).set_index("Ngày")
                st.line_chart(df_line, width="stretch")

        with st.container(border=True):
            st.markdown('<div class="panel-title" style="margin-bottom:8px;">Bảng tổng hợp 8 nhóm sự kiện kiểm toán</div>', unsafe_allow_html=True)
            summary_rows = [
                {
                    "Mã sự kiện": k,
                    "Tên hiển thị": EVENT_TYPES[k]["label"],
                    "Số lượng": raw_type_counts.get(k, 0),
                }
                for k in EVENT_TYPES
            ]
            st.dataframe(summary_rows, width="stretch", hide_index=True)


if __name__ == "__main__":
    render_dashboard(embedded=False)
