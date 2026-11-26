"""Hệ thống giao diện Dark Minimalist dùng chung cho Smart Locker Gateway."""

import json
import os
import urllib.request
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
        max-width: 1180px !important;
    }

    /* Khung card container tối giản */
    [data-testid="stVerticalBlockBorderWrapper"],
    div[data-testid="stLayoutWrapper"] > div[data-testid="stVerticalBlockBorderWrapper"] {
        background-color: #0f172a !important;
        border: 1px solid #1e293b !important;
        border-radius: 16px !important;
    }

    /* Thanh Top Header Kiosk */
    .kiosk-topbar {
        background: #0f172a;
        border: 1px solid #1e293b;
        border-radius: 16px;
        padding: 14px 22px;
        margin-bottom: 18px;
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 16px;
    }
    .kiosk-brand {
        display: flex;
        align-items: center;
        gap: 14px;
    }
    .kiosk-logo {
        width: 42px;
        height: 42px;
        border-radius: 10px;
        background: #064e3b;
        border: 1.5px solid #10b981;
        color: #6ee7b7;
        font-weight: 800;
        font-size: 16px;
        letter-spacing: 0.05em;
        display: flex;
        align-items: center;
        justify-content: center;
        flex-shrink: 0;
    }
    .kiosk-title {
        font-size: 17px;
        font-weight: 800;
        color: #f8fafc;
        line-height: 1.2;
    }
    .kiosk-sub {
        font-size: 12.5px;
        color: #94a3b8;
        margin-top: 3px;
    }

    /* Pill trạng thái */
    .gw-status-pill {
        display: inline-flex;
        align-items: center;
        gap: 6px;
        padding: 6px 14px;
        border-radius: 999px;
        font-size: 13px;
        font-weight: 700;
        letter-spacing: 0.03em;
    }
    .pill-ok { background: rgba(16, 185, 129, 0.15); color: #34d399; border: 1px solid rgba(16, 185, 129, 0.35); }
    .pill-info { background: rgba(59, 130, 246, 0.15); color: #60a5fa; border: 1px solid rgba(59, 130, 246, 0.35); }
    .pill-warn { background: rgba(245, 158, 11, 0.15); color: #fbbf24; border: 1px solid rgba(245, 158, 11, 0.35); }
    .pill-danger { background: rgba(239, 68, 68, 0.18); color: #f87171; border: 1px solid rgba(239, 68, 68, 0.45); }
    .pill-neutral { background: rgba(148, 163, 184, 0.12); color: #cbd5e1; border: 1px solid rgba(148, 163, 184, 0.3); }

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
        font-size: 32px;
        font-weight: 800;
        color: #475569;
        box-shadow: inset 0 2px 4px rgba(0,0,0,0.3);
    }
    .otp-cell.active {
        border-color: #10b981;
        background: rgba(16, 185, 129, 0.12);
        color: #34d399;
        box-shadow: 0 0 12px rgba(16, 185, 129, 0.25);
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

    /* Nút bấm cảm ứng Touch-friendly */
    div.stButton > button {
        border-radius: 12px !important;
        font-weight: 700 !important;
        font-size: 15px !important;
        min-height: 52px !important;
        border: 1px solid #2d3d57 !important;
        background-color: #162238 !important;
        color: #f1f5f9 !important;
        box-shadow: 0 2px 4px rgba(0,0,0,0.2) !important;
        transition: all 0.15s ease !important;
    }
    div.stButton > button:hover {
        border-color: #10b981 !important;
        background-color: #1e2f4d !important;
        color: #ffffff !important;
        transform: translateY(-1px);
    }
    div.stButton > button[kind="primary"] {
        background-color: #059669 !important;
        border-color: #10b981 !important;
        color: #ffffff !important;
        font-size: 16px !important;
        font-weight: 800 !important;
        box-shadow: 0 4px 12px rgba(5, 150, 105, 0.3) !important;
    }
    div.stButton > button[kind="primary"]:hover {
        background-color: #047857 !important;
        border-color: #34d399 !important;
        transform: translateY(-1px);
    }

    /* Thanh điều hướng 2 chế độ to rõ */
    .stTabs [data-baseweb="tab-list"] {
        gap: 12px;
        background: #0f172a;
        padding: 8px 10px;
        border-radius: 14px;
        border: 1px solid #1e293b;
        margin-bottom: 22px;
        display: flex;
    }
    .stTabs [data-baseweb="tab"] {
        flex: 1;
        justify-content: center;
        border-radius: 10px;
        padding: 12px 20px;
        font-weight: 700;
        font-size: 15px;
        color: #94a3b8;
        background: transparent;
        transition: all 0.2s ease;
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
        border: 1.5px solid #2d3d57 !important;
        border-radius: 10px !important;
        color: #f1f5f9 !important;
        font-size: 16px !important;
        padding: 10px 14px !important;
    }
    [data-testid="stTextInput"] input:focus {
        border-color: #10b981 !important;
        box-shadow: 0 0 8px rgba(16, 185, 129, 0.25) !important;
    }
    [data-testid="stSelectbox"] > div > div {
        background-color: #0b1329 !important;
        border: 1.5px solid #2d3d57 !important;
        border-radius: 10px !important;
        color: #f1f5f9 !important;
    }

    /* Expander cho phần Admin/Cài đặt kỹ thuật */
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
    """Áp dụng bộ CSS Dark Minimalist chuẩn Kiosk."""
    st_module.markdown(BASE_CSS, unsafe_allow_html=True)


def render_kiosk_header(st_module, fsm_state: str, locker_no: str = "L1") -> None:
    """Vẽ thanh header Kiosk tối giản, chỉ hiện logo và trạng thái tủ."""
    state_label, pill_cls, state_desc = STATE_DISPLAY.get(
        fsm_state, (fsm_state, "pill-neutral", "")
    )
    st_module.markdown(
        f"""
        <div class="kiosk-topbar">
            <div class="kiosk-brand">
                <div class="kiosk-logo">SL</div>
                <div>
                    <div class="kiosk-title">TỦ GIAO NHẬN HÀNG THÔNG MINH</div>
                    <div class="kiosk-sub">Ngăn {locker_no} · {state_desc}</div>
                </div>
            </div>
            <div>
                <span class="gw-status-pill {pill_cls}">● {state_label}</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_topbar(st_module, fsm_state: str, subtitle: str, updated_label: str = "Trực tuyến") -> None:
    """Vẽ thanh header trên cùng cho trang Quản trị Nhật ký sự kiện."""
    if fsm_state == "TAMPER":
        pill_cls, pill_txt = "pill-danger", "Báo động"
    elif fsm_state == "REJECTED":
        pill_cls, pill_txt = "pill-warn", "Cần xử lý"
    else:
        pill_cls, pill_txt = "pill-ok", "Hoạt động bình thường"

    st_module.markdown(
        f"""
        <div class="kiosk-topbar">
            <div class="kiosk-brand">
                <div class="kiosk-logo">SL</div>
                <div>
                    <div class="kiosk-title">
                        <span>Smart Locker · Nhật Ký Kiểm Toán</span>
                        <span class="gw-status-pill {pill_cls}" style="margin-left:8px; font-size:11.5px; padding:3px 10px;">● {pill_txt}</span>
                    </div>
                    <div class="kiosk-sub">{subtitle}</div>
                </div>
            </div>
            <div style="font-size:12px; color:#94a3b8;">{updated_label}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_kpi_card(
    label: str,
    value_html: str,
    subtext: str = "",
    progress_pct: Optional[float] = None,
) -> str:
    """Tạo HTML cho một thẻ KPI quản trị (dành cho events.py)."""
    bar_html = ""
    if progress_pct is not None:
        clamped = max(0.0, min(100.0, float(progress_pct)))
        bar_html = f'<div style="width:100%; height:5px; background:#1e293b; border-radius:99px; margin-top:8px; overflow:hidden;"><div style="height:100%; background:#10b981; border-radius:99px; width:{clamped:.0f}%"></div></div>'
    return f"""
    <div style="background:#0f172a; border:1px solid #1e293b; border-radius:12px; padding:14px 16px; min-height:104px; display:flex; flex-direction:column; justify-content:space-between;">
        <div>
            <div style="font-size:11px; font-weight:700; letter-spacing:0.06em; text-transform:uppercase; color:#64748b; margin-bottom:6px;">{label}</div>
            <div style="font-size:22px; font-weight:700; color:#f8fafc; line-height:1.2;">{value_html}</div>
        </div>
        <div>
            {bar_html}
            <div style="font-size:12px; color:#94a3b8; margin-top:6px;">{subtext}</div>
        </div>
    </div>
    """


def render_otp_display(otp_code: str) -> str:
    """Vẽ 6 ô hiển thị OTP kích thước to cho màn hình cảm ứng."""
    clean_code = str(otp_code or "")
    html = '<div class="otp-display-box">'
    for i in range(6):
        if i < len(clean_code):
            html += f'<div class="otp-cell active">{clean_code[i]}</div>'
        else:
            html += '<div class="otp-cell">•</div>'
    html += '</div>'
    return html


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


def publish_cam_cmd(method: str, params: Optional[dict[str, Any]] = None) -> tuple[bool, str]:
    """Gửi lệnh MQTT tới LOCKER_CAM qua Mosquitto LAN nếu broker đang chạy."""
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
    payload = json.dumps({"method": method, "params": params or {}, "id": int(os.getpid()) % 10000 + 100})

    try:
        client = mqtt.Client(callback_api_version=mqtt.CallbackAPIVersion.VERSION2, client_id="kiosk_cmd_pub")
        if user:
            client.username_pw_set(user, pwd)
        client.connect(host, port, keepalive=5)
        info = client.publish("local/locker_cam/cmd", payload, qos=1)
        info.wait_for_publish(timeout=1.5)
        client.disconnect()
        return True, f"Đã gửi lệnh {method} qua MQTT ({host}:{port})"
    except Exception as exc:
        return False, f"Chế độ offline (chưa nối Mosquitto: {exc})"
