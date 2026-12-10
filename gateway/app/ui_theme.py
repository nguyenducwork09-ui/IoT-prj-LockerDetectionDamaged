"""Hệ thống giao diện Dark Minimalist dùng chung cho Smart Locker Gateway."""

import html
import json
import os
import urllib.request
from datetime import datetime
from typing import Any, Optional


BASE_CSS = """
<style>
    /* Ẩn các thành phần thừa của Streamlit */
    #MainMenu, footer, header[data-testid="stHeader"],
    [data-testid="stToolbar"], [data-testid="stDecoration"],
    section[data-testid="stSidebar"], [data-testid="collapsedControl"] {
        display: none !important;
        visibility: hidden !important;
    }

    html, body, .stApp, [data-testid="stAppViewContainer"] {
        background-color: #080d1a !important;
        color: #f1f5f9 !important;
        font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif !important;
    }

    .block-container {
        padding-top: 1.2rem !important;
        padding-bottom: 2rem !important;
        padding-left: 2rem !important;
        padding-right: 2rem !important;
        max-width: 1320px !important;
    }

    /* Khung card container tối giản */
    [data-testid="stVerticalBlockBorderWrapper"],
    div[data-testid="stLayoutWrapper"] > div[data-testid="stVerticalBlockBorderWrapper"] {
        background-color: #0f172a !important;
        border: 1px solid #1e293b !important;
        border-radius: 14px !important;
    }

    /* Thanh Top Header */
    .kiosk-topbar {
        background: #0f172a;
        border: 1px solid #1e293b;
        border-radius: 14px;
        padding: 14px 20px;
        margin-bottom: 16px;
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 16px;
        flex-wrap: wrap;
    }
    .kiosk-brand {
        display: flex;
        align-items: center;
        gap: 14px;
    }
    .kiosk-logo {
        width: 40px;
        height: 40px;
        border-radius: 10px;
        background: #064e3b;
        border: 1.5px solid #10b981;
        color: #6ee7b7;
        font-weight: 800;
        font-size: 15px;
        letter-spacing: 0.05em;
        display: flex;
        align-items: center;
        justify-content: center;
        flex-shrink: 0;
    }
    .kiosk-title {
        font-size: 16px;
        font-weight: 800;
        color: #f8fafc;
        line-height: 1.25;
        display: flex;
        align-items: center;
        flex-wrap: wrap;
        gap: 8px;
    }
    .kiosk-sub {
        font-size: 12.5px;
        color: #94a3b8;
        margin-top: 2px;
    }

    /* Pill trạng thái */
    .gw-status-pill {
        display: inline-flex;
        align-items: center;
        gap: 6px;
        padding: 4px 11px;
        border-radius: 999px;
        font-size: 12px;
        font-weight: 700;
        letter-spacing: 0.02em;
        line-height: 1.3;
    }
    .pill-ok { background: rgba(16, 185, 129, 0.15); color: #34d399; border: 1px solid rgba(16, 185, 129, 0.35); }
    .pill-info { background: rgba(59, 130, 246, 0.15); color: #60a5fa; border: 1px solid rgba(59, 130, 246, 0.35); }
    .pill-warn { background: rgba(245, 158, 11, 0.15); color: #fbbf24; border: 1px solid rgba(245, 158, 11, 0.35); }
    .pill-danger { background: rgba(239, 68, 68, 0.18); color: #f87171; border: 1px solid rgba(239, 68, 68, 0.45); }
    .pill-neutral { background: rgba(148, 163, 184, 0.12); color: #cbd5e1; border: 1px solid rgba(148, 163, 184, 0.3); }

    /* Hộp mã vận đơn */
    .code-plate-sm {
        display: inline-block;
        font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
        font-size: 12.5px;
        font-weight: 700;
        letter-spacing: 0.04em;
        color: #e2e8f0;
        background: #080d1a;
        border: 1px solid #334155;
        border-radius: 6px;
        padding: 2px 8px;
    }

    /* Thẻ ngăn tủ & Header panel */
    .panel-header {
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 10px;
        margin-bottom: 10px;
    }
    .panel-title {
        font-size: 14px;
        font-weight: 700;
        color: #f1f5f9;
    }
    .panel-meta {
        font-size: 12px;
        color: #94a3b8;
    }
    .bay-card {
        background: #0b1222;
        border: 1px solid #1e293b;
        border-left: 4px solid #10b981;
        border-radius: 10px;
        padding: 14px 16px;
        margin-bottom: 10px;
    }
    .bay-card.bay-occupied { border-left-color: #3b82f6; }
    .bay-card.bay-warn { border-left-color: #f59e0b; }
    .bay-card.bay-danger { border-left-color: #ef4444; }

    /* Ô hiển thị mã OTP 6 số to rõ ràng chuẩn Kiosk */
    .otp-display-box {
        display: flex;
        justify-content: center;
        gap: 12px;
        margin: 20px 0 24px 0;
    }
    .otp-cell {
        width: 58px;
        height: 68px;
        border: 2px solid #334155;
        border-radius: 12px;
        background: #0b1329;
        display: flex;
        align-items: center;
        justify-content: center;
        font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
        font-variant-numeric: tabular-nums;
        font-size: 32px;
        font-weight: 800;
        color: #64748b;
        box-shadow: inset 0 2px 4px rgba(0,0,0,0.3);
        transition: border-color 0.15s ease, background-color 0.15s ease;
    }
    .otp-cell.active {
        border-color: #10b981;
        background: rgba(16, 185, 129, 0.14);
        color: #34d399;
        box-shadow: 0 0 12px rgba(16, 185, 129, 0.25);
    }

    /* Số liệu không bị giật ngang khi đếm ngược / cập nhật */
    .tabular-nums {
        font-variant-numeric: tabular-nums;
    }

    /* Khung thông báo Banner nổi bật */
    .alert-banner {
        border-radius: 12px;
        padding: 16px 20px;
        margin-bottom: 20px;
        display: flex;
        align-items: center;
        gap: 14px;
    }
    .alert-banner-ok {
        background: rgba(16, 185, 129, 0.12);
        border: 1px solid rgba(16, 185, 129, 0.4);
        color: #a7f3d0;
    }
    .alert-banner-warn {
        background: rgba(245, 158, 11, 0.12);
        border: 1px solid rgba(245, 158, 11, 0.4);
        color: #fde68a;
    }
    .alert-banner-danger {
        background: rgba(239, 68, 68, 0.15);
        border: 1px solid rgba(239, 68, 68, 0.45);
        color: #fecaca;
    }
    .alert-banner-info {
        background: rgba(59, 130, 246, 0.12);
        border: 1px solid rgba(59, 130, 246, 0.4);
        color: #bfdbfe;
    }

    /* Nút bấm Dark Minimalist - chuẩn Touch Target Kiosk (>= 48px) */
    div.stButton > button, div.stDownloadButton > button {
        border-radius: 10px !important;
        font-weight: 600 !important;
        font-size: 15px !important;
        min-height: 48px !important;
        cursor: pointer !important;
        border: 1px solid #2d3d57 !important;
        background-color: #162238 !important;
        color: #f1f5f9 !important;
        box-shadow: none !important;
        transition: border-color 0.15s ease, background-color 0.15s ease, transform 0.08s ease !important;
    }
    div.stButton > button:hover, div.stDownloadButton > button:hover {
        border-color: #10b981 !important;
        background-color: #1e2f4d !important;
        color: #ffffff !important;
    }
    div.stButton > button:active, div.stDownloadButton > button:active {
        transform: scale(0.985) !important;
    }
    div.stButton > button:focus-visible, div.stDownloadButton > button:focus-visible {
        outline: 2px solid #34d399 !important;
        outline-offset: 2px !important;
    }
    div.stButton > button[kind="primary"] {
        background-color: #059669 !important;
        border-color: #10b981 !important;
        color: #ffffff !important;
        font-weight: 700 !important;
    }
    div.stButton > button[kind="primary"]:hover {
        background-color: #047857 !important;
        border-color: #34d399 !important;
    }

    @media (prefers-reduced-motion: reduce) {
        div.stButton > button, div.stDownloadButton > button,
        .otp-cell, .stTabs [data-baseweb="tab"] {
            transition: none !important;
        }
        div.stButton > button:active, div.stDownloadButton > button:active {
            transform: none !important;
        }
    }

    /* Thanh tab gọn gàng */
    .stTabs [data-baseweb="tab-list"] {
        gap: 8px;
        background: #0f172a;
        padding: 6px 8px;
        border-radius: 12px;
        border: 1px solid #1e293b;
        margin-bottom: 16px;
        display: flex;
    }
    .stTabs [data-baseweb="tab"] {
        flex: 1;
        justify-content: center;
        border-radius: 8px;
        padding: 10px 16px;
        font-weight: 700;
        font-size: 14px;
        color: #94a3b8;
        background: transparent;
        transition: all 0.15s ease;
    }
    .stTabs [data-baseweb="tab"]:hover {
        color: #f1f5f9;
        background: rgba(255,255,255,0.03);
    }
    .stTabs [aria-selected="true"] {
        background-color: #1e293b !important;
        color: #34d399 !important;
        border: 1px solid #334155 !important;
    }
    .stTabs [data-baseweb="tab-highlight"] {
        display: none !important;
    }

    /* Input & Select */
    [data-testid="stTextInput"] input {
        background-color: #0b1329 !important;
        border: 1px solid #2d3d57 !important;
        border-radius: 10px !important;
        color: #f1f5f9 !important;
    }
    [data-testid="stTextInput"] input:focus {
        border-color: #10b981 !important;
    }
    [data-testid="stSelectbox"] > div > div {
        background-color: #0b1329 !important;
        border: 1px solid #2d3d57 !important;
        border-radius: 10px !important;
        color: #f1f5f9 !important;
    }
    [data-testid="stExpander"] {
        background-color: #0b1329 !important;
        border: 1px solid #1e293b !important;
        border-radius: 12px !important;
    }
</style>
"""


STATE_DISPLAY = {
    "EMPTY": ("TỦ SẴN SÀNG", "pill-ok", "Ngăn tủ đang trống · Sẵn sàng phục vụ"),
    "OPEN_DEPOSIT": ("CỬA ĐANG MỞ", "pill-info", "Vui lòng đặt bưu kiện vào ngăn tủ"),
    "VERIFYING": ("ĐANG KIỂM ĐỊNH", "pill-info", "Hệ thống AI đang kiểm tra kiện hàng"),
    "OCCUPIED": ("ĐANG CÓ HÀNG", "pill-info", "Ngăn tủ đã khóa · Đang chờ nhận"),
    "OPEN_PICKUP": ("ĐÃ MỞ KHÓA", "pill-ok", "Xác thực thành công · Vui lòng lấy hàng"),
    "REJECTED": ("TỪ CHỐI NHẬN", "pill-warn", "Không đạt chuẩn kiểm định (móp/sai QR)"),
    "TAMPER": ("CẢNH BÁO AN NINH", "pill-danger", "Phát hiện dấu hiệu cạy tủ trái phép"),
}


def inject_base_css(st_module) -> None:
    """Áp dụng bộ CSS Dark Minimalist thống nhất."""
    st_module.markdown(BASE_CSS, unsafe_allow_html=True)


def render_kiosk_header(st_module, fsm_state: str, locker_no: str = "L1") -> None:
    """Vẽ thanh header Kiosk tối giản, hiện logo, trạng thái tủ và giờ đồng bộ."""
    state_label, pill_cls, state_desc = STATE_DISPLAY.get(
        fsm_state, (fsm_state, "pill-neutral", "")
    )
    now_str = datetime.now().strftime("%H:%M:%S")
    html_str = (
        '<div class="kiosk-topbar">'
        '<div class="kiosk-brand">'
        '<div class="kiosk-logo">SL</div>'
        '<div>'
        '<div class="kiosk-title">TỦ GIAO NHẬN HÀNG THÔNG MINH</div>'
        f'<div class="kiosk-sub">Ngăn {html.escape(locker_no)} · {html.escape(state_desc)}</div>'
        '</div></div>'
        '<div style="display:flex; align-items:center; gap:10px; flex-wrap:wrap;">'
        f'<span class="panel-meta tabular-nums">Cập nhật {now_str}</span>'
        f'<span class="gw-status-pill {pill_cls}">● {html.escape(state_label)}</span>'
        '</div>'
        '</div>'
    )
    st_module.markdown(html_str, unsafe_allow_html=True)


def render_topbar(st_module, fsm_state: str, subtitle: str, updated_label: str = "Trực tuyến") -> None:
    """Vẽ thanh header trên cùng cho trang Quản trị & Nhật ký sự kiện."""
    if fsm_state == "TAMPER":
        pill_cls, pill_txt = "pill-danger", "Báo động phá tủ"
    elif fsm_state == "REJECTED":
        pill_cls, pill_txt = "pill-warn", "Cần xử lý"
    elif fsm_state == "OCCUPIED":
        pill_cls, pill_txt = "pill-info", "Đang lưu hàng"
    else:
        pill_cls, pill_txt = "pill-ok", "Hoạt động bình thường"

    html_str = (
        '<div class="kiosk-topbar">'
        '<div class="kiosk-brand">'
        '<div class="kiosk-logo">SL</div>'
        '<div>'
        '<div class="kiosk-title">'
        '<span>Smart Locker · Quản Trị & Nhật Ký</span>'
        f'<span class="gw-status-pill {pill_cls}">● {pill_txt}</span>'
        '</div>'
        f'<div class="kiosk-sub">{html.escape(subtitle)}</div>'
        '</div></div>'
        f'<div class="panel-meta">{html.escape(updated_label)}</div>'
        '</div>'
    )
    st_module.markdown(html_str, unsafe_allow_html=True)


def render_kpi_card(
    label: str,
    value_html: str,
    subtext: str = "",
    progress_pct: Optional[float] = None,
) -> str:
    """Tạo HTML một dòng (không thụt lề) cho thẻ KPI để tránh lỗi CommonMark code block."""
    bar_html = ""
    if progress_pct is not None:
        clamped = max(0.0, min(100.0, float(progress_pct)))
        bar_html = (
            '<div style="width:100%; height:5px; background:#1e293b; border-radius:99px; '
            'margin-top:8px; overflow:hidden;">'
            f'<div style="height:100%; background:#10b981; border-radius:99px; width:{clamped:.0f}%;"></div>'
            '</div>'
        )
    return (
        '<div style="background:#0f172a; border:1px solid #1e293b; border-radius:12px; '
        'padding:14px 16px; min-height:104px; display:flex; flex-direction:column; justify-content:space-between;">'
        '<div>'
        f'<div style="font-size:11px; font-weight:700; letter-spacing:0.06em; text-transform:uppercase; color:#64748b; margin-bottom:6px;">{html.escape(label)}</div>'
        f'<div style="font-size:21px; font-weight:700; color:#f8fafc; line-height:1.2;">{value_html}</div>'
        '</div>'
        f'<div>{bar_html}<div style="font-size:12px; color:#94a3b8; margin-top:6px;">{html.escape(subtext)}</div></div>'
        '</div>'
    )


def render_otp_display(otp_code: str) -> str:
    """Vẽ 6 ô hiển thị OTP kích thước to cho màn hình cảm ứng."""
    clean_code = str(otp_code or "")
    parts = ['<div class="otp-display-box">']
    for i in range(6):
        if i < len(clean_code):
            parts.append(f'<div class="otp-cell active">{html.escape(clean_code[i])}</div>')
        else:
            parts.append('<div class="otp-cell">•</div>')
    parts.append("</div>")
    return "".join(parts)


def render_camera_svg(state: dict[str, Any], show_roi: bool = True) -> str:
    """Vẽ khung mô phỏng góc nhìn camera từ trên xuống (Dark theme) khi chưa nối ESP32-CAM."""
    fsm = state.get("state", "EMPTY")
    tracking = html.escape(str(state.get("current_tracking") or ""))
    box_cls = state.get("box_class", "EMPTY")
    occupied = fsm in ("OCCUPIED", "VERIFYING", "OPEN_PICKUP", "REJECTED")

    if fsm in ("REJECTED", "TAMPER") or box_cls == "BOX_DAMAGED":
        roi_color = "#ef4444"
        tag_text = f"L1 · {'Hộp móp' if box_cls == 'BOX_DAMAGED' else fsm}"
    elif occupied:
        roi_color = "#3b82f6"
        tag_text = "L1 · Có hàng"
    else:
        roi_color = "#10b981"
        tag_text = "L1 · Trống"

    roi_overlay = ""
    if show_roi:
        if occupied or box_cls in ("BOX_OK", "BOX_DAMAGED"):
            plate = (
                f'<rect x="200" y="252" width="160" height="26" rx="4" fill="#0b1220" stroke="#475569" stroke-width="1.2"/>'
                f'<text x="280" y="269" fill="#f8fafc" font-family="monospace" font-size="12" font-weight="bold" text-anchor="middle">{tracking or "NO_CODE"}</text>'
                if tracking
                else ""
            )
            box_stroke = "#ef4444" if box_cls == "BOX_DAMAGED" else "#d97706"
            box_svg = (
                f'<rect x="175" y="95" width="210" height="145" rx="6" fill="#785a3c" stroke="{box_stroke}" stroke-width="2"/>'
                '<line x1="175" y1="165" x2="385" y2="165" stroke="#92704d" stroke-width="1.5" stroke-dasharray="6 4"/>'
                '<rect x="235" y="112" width="90" height="36" rx="3" fill="#f8fafc" stroke="#cbd5e1"/>'
                '<rect x="242" y="119" width="22" height="22" fill="#0f172a"/>'
                '<rect x="246" y="123" width="14" height="14" fill="#f8fafc"/>'
                '<rect x="249" y="126" width="8" height="8" fill="#0f172a"/>'
                f'<text x="272" y="134" fill="#0f172a" font-family="monospace" font-size="10" font-weight="bold">{(tracking or "QR")[:8]}</text>'
                f'{plate}'
            )
        else:
            box_svg = (
                '<circle cx="280" cy="175" r="7" fill="#10b981" opacity="0.9"/>'
                '<circle cx="280" cy="175" r="18" fill="#10b981" opacity="0.18"/>'
            )

        roi_overlay = (
            f'<rect x="120" y="54" width="320" height="236" rx="4" fill="{roi_color}" fill-opacity="0.08" stroke="{roi_color}" stroke-width="1.8"/>'
            f'<rect x="120" y="34" width="132" height="20" rx="3" fill="{roi_color}"/>'
            f'<text x="128" y="48" fill="#ffffff" font-family="sans-serif" font-size="10.5" font-weight="700">{html.escape(tag_text)}</text>'
            f'{box_svg}'
        )

    return (
        '<svg viewBox="0 0 560 320" width="100%" xmlns="http://www.w3.org/2000/svg" '
        'style="background:#090d16; border-radius:8px; border:1px solid #1e293b; display:block;">'
        '<rect x="65" y="24" width="430" height="278" rx="6" fill="#0f172a" stroke="#1e293b" stroke-width="1.5"/>'
        '<rect x="85" y="38" width="390" height="252" rx="4" fill="#131c2e"/>'
        f'{roi_overlay}'
        '<rect x="366" y="10" width="182" height="22" rx="4" fill="#0b1220" stroke="#1e293b"/>'
        '<circle cx="378" cy="21" r="3.5" fill="#10b981"/>'
        '<text x="388" y="25" fill="#94a3b8" font-family="monospace" font-size="10">preview · chưa nối CAM</text>'
        '</svg>'
    )


def fetch_cam_snapshot(cam_ip: str, use_roi: bool = True, timeout_s: float = 1.8) -> tuple[Optional[bytes], str]:
    """Lấy ảnh JPEG trực tiếp từ endpoint /capture của ESP32-S3-CAM."""
    host = (cam_ip or "").strip().replace("http://", "").replace("https://", "").rstrip("/")
    if not host:
        return None, "Chưa nhập IP Camera"
    suffix = "?roi=1" if use_roi else ""
    url = f"http://{host}/capture{suffix}"
    try:
        req = urllib.request.Request(url, headers={"Cache-Control": "no-cache"})
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            if resp.status == 200:
                return resp.read(), ""
            return None, f"HTTP {resp.status}"
    except Exception as exc:
        return None, str(exc)


def _publish_local_mqtt(
    topic: str,
    payload_dict: dict[str, Any],
    action_label: str,
    fallback_latch: Optional[str] = None,
    fallback_color: Optional[str] = None,
) -> tuple[bool, str]:
    """Gửi gói JSON qua Mosquitto LAN; nếu CAM đang offline thì tự dự phòng xuống YoloUNO."""
    try:
        import time
        import paho.mqtt.client as mqtt
    except ImportError:
        return False, "Chưa cài paho-mqtt"

    try:
        from dotenv import load_dotenv
        load_dotenv()
    except Exception:
        pass

    host = os.getenv("LOCAL_MQTT_HOST", "127.0.0.1")
    port = int(os.getenv("LOCAL_MQTT_PORT", "1883"))
    user = os.getenv("LOCAL_MQTT_USER", "")
    pwd = os.getenv("LOCAL_MQTT_PASS", "")
    payload = json.dumps(payload_dict, ensure_ascii=False)

    try:
        cam_status = {"online": False}
        client = mqtt.Client(callback_api_version=mqtt.CallbackAPIVersion.VERSION2, client_id="kiosk_cmd_pub")
        if user:
            client.username_pw_set(user, pwd)
        if fallback_latch is not None:
            def _on_lwt(_c, _u, m):
                if m.topic == "local/locker_cam/lwt":
                    cam_status["online"] = m.payload.decode("utf-8", errors="replace").strip().lower() == "online"
            client.on_message = _on_lwt

        client.connect(host, port, keepalive=5)
        if fallback_latch is not None:
            client.subscribe("local/locker_cam/lwt", qos=1)
            client.loop_start()
            time.sleep(0.2)
            client.loop_stop()

        info = client.publish(topic, payload, qos=1)
        info.wait_for_publish(timeout=1.5)

        used_fallback = False
        if fallback_latch is not None and not cam_status["online"]:
            used_fallback = True
            client.publish("cmnd/locker_node/Latch", str(fallback_latch), qos=1).wait_for_publish(timeout=1.5)
            client.publish("cmnd/locker_node/Buzzer", "1,1", qos=1).wait_for_publish(timeout=1.5)
            if fallback_color:
                client.publish("cmnd/locker_node/Color", fallback_color, qos=1).wait_for_publish(timeout=1.5)

        client.disconnect()
        suffix = " + YoloUNO Latch" if used_fallback else ""
        return True, f"Đã gửi {action_label}{suffix} qua MQTT ({host}:{port})"
    except Exception as exc:
        return False, f"Chế độ offline (chưa nối Mosquitto: {exc})"


def publish_cam_cmd(
    method: str,
    params: Optional[dict[str, Any]] = None,
    fallback_latch: Optional[str] = None,
    fallback_color: Optional[str] = None,
) -> tuple[bool, str]:
    """Gửi lệnh MQTT tới LOCKER_CAM qua Mosquitto LAN (tự gửi thẳng YoloUNO nếu CAM offline)."""
    payload = {"method": method, "params": params or {}, "id": int(os.getpid()) % 10000 + 100}
    return _publish_local_mqtt(
        "local/locker_cam/cmd",
        payload,
        f"lệnh {method}",
        fallback_latch=fallback_latch,
        fallback_color=fallback_color,
    )


def publish_node_cmd(cmnd: str, value: str = "") -> tuple[bool, str]:
    """Gửi lệnh bảo trì/dự phòng trực tiếp tới YoloUNO (Tasmota) qua cmnd/locker_node/<cmnd>."""
    try:
        import paho.mqtt.client as mqtt
    except ImportError:
        return False, "Chưa cài paho-mqtt"

    try:
        from dotenv import load_dotenv
        load_dotenv()
    except Exception:
        pass

    host = os.getenv("LOCAL_MQTT_HOST", "127.0.0.1")
    port = int(os.getenv("LOCAL_MQTT_PORT", "1883"))
    user = os.getenv("LOCAL_MQTT_USER", "")
    pwd = os.getenv("LOCAL_MQTT_PASS", "")
    try:
        client = mqtt.Client(callback_api_version=mqtt.CallbackAPIVersion.VERSION2, client_id="kiosk_node_pub")
        if user:
            client.username_pw_set(user, pwd)
        client.connect(host, port, keepalive=5)
        info = client.publish(f"cmnd/locker_node/{cmnd}", str(value), qos=1)
        info.wait_for_publish(timeout=1.5)
        client.disconnect()
        return True, f"Đã gửi cmnd/locker_node/{cmnd}={value}"
    except Exception as exc:
        return False, f"Chế độ offline (chưa nối Mosquitto: {exc})"


def publish_kiosk_event(event_type: str, meta: Optional[dict[str, Any]] = None) -> tuple[bool, str]:
    """Gửi sự kiện phát sinh tại Kiosk (như OTP_BRUTEFORCE) lên Gateway Bridge qua MQTT LAN."""
    payload = {"event": event_type, "bay": 1, **(meta or {})}
    return _publish_local_mqtt("local/kiosk/event", payload, f"sự kiện {event_type}")
