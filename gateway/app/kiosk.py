"""Kiosk Streamlit: gửi hàng, nhập OTP, trạng thái tủ (TV3)"""
"""
Kiosk Streamlit: Giao diện Cảm ứng Local tại Tủ Giao Nhận Hàng (TV3)
- Tiêu chí T10 (1.0 điểm): Giao diện local trên Gateway
- Đáp ứng trọn vẹn FSM Máy Trạng Thái (Mục 4.2 Đặc tả BTL):
  EMPTY -> OPEN_DEPOSIT -> VERIFYING -> OCCUPIED / REJECTED -> OPEN_PICKUP -> EMPTY
- Chức năng Shipper: Đăng ký mã vận đơn, mở tủ, mô phỏng kiểm định AI Kép (TinyML + QR)
- Chức năng Khách nhận: Bàn phím số cảm ứng (Virtual Numpad 3x4), nhập OTP 6 số, mở tủ lấy hàng
- Cơ chế chống brute-force: Sai 3 lần khóa 60 giây có đồng hồ đếm ngược trực quan
- Chế độ Mô phỏng & Debug chuyên nghiệp: Hỗ trợ kiểm thử và quay video demo không cần phần cứng
"""

import streamlit as st
import time
import os
import sys
import json
from datetime import datetime

# Thiết lập đường dẫn import
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
GATEWAY_DIR = os.path.dirname(CURRENT_DIR)
if GATEWAY_DIR not in sys.path:
    sys.path.insert(0, GATEWAY_DIR)

from app.db import (
    init_db,
    get_connection,
    get_locker_state,
    update_locker_state,
    get_order,
    log_event_db,
    DB_PATH
)
from app.otp import generate_otp, verify_otp, get_otp_lock_status

# Khởi tạo CSDL nếu chưa có
init_db()

# Cấu hình trang Streamlit chuẩn Kiosk Cảm ứng
st.set_page_config(
    page_title="Smart Locker Kiosk - TV3",
    page_icon="📦",
    layout="centered",
    initial_sidebar_state="expanded"
)

# Custom CSS giao diện Kiosk hiện đại, mượt mà, tối ưu cảm ứng, chạy 100% offline
st.markdown("""
<style>
    /* Font hệ thống tối ưu cho offline */
    html, body, [class*="css"] {
        font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
    }
    
    /* Header Kiosk */
    .kiosk-hero {
        background: linear-gradient(135deg, #0f172a 0%, #1e293b 50%, #334155 100%);
        color: #ffffff;
        padding: 22px 24px;
        border-radius: 16px;
        text-align: center;
        margin-bottom: 20px;
        box-shadow: 0 10px 25px -5px rgba(15, 23, 42, 0.3);
        border: 1px solid #475569;
    }
    .kiosk-hero-title {
        font-size: 26px;
        font-weight: 800;
        letter-spacing: -0.5px;
        margin: 0;
        display: flex;
        align-items: center;
        justify-content: center;
        gap: 10px;
    }
    .kiosk-hero-sub {
        font-size: 13px;
        color: #94a3b8;
        margin-top: 6px;
        font-weight: 500;
    }

    /* Badge & Thẻ trạng thái FSM */
    .fsm-banner {
        padding: 16px 20px;
        border-radius: 12px;
        text-align: center;
        margin-bottom: 20px;
        font-weight: 700;
        display: flex;
        flex-direction: column;
        align-items: center;
        gap: 4px;
        transition: all 0.3s ease;
    }
    .fsm-empty {
        background: #f0fdf4;
        color: #166534;
        border: 2px solid #86efac;
    }
    .fsm-occupied {
        background: #fef2f2;
        color: #991b1b;
        border: 2px solid #fca5a5;
    }
    .fsm-open {
        background: #eff6ff;
        color: #1e40af;
        border: 2px solid #93c5fd;
        animation: pulse-border 2s infinite;
    }
    .fsm-rejected {
        background: #fffbeb;
        color: #92400e;
        border: 2px solid #fde68a;
    }
    .fsm-tamper {
        background: #450a0a;
        color: #fecaca;
        border: 2px solid #ef4444;
        animation: pulse-danger 1s infinite alternate;
    }
    @keyframes pulse-danger {
        from { box-shadow: 0 0 10px rgba(239, 68, 68, 0.4); }
        to { box-shadow: 0 0 25px rgba(239, 68, 68, 0.9); }
    }
    @keyframes pulse-border {
        0% { box-shadow: 0 0 0 0 rgba(59, 130, 246, 0.4); }
        70% { box-shadow: 0 0 0 10px rgba(59, 130, 246, 0); }
        100% { box-shadow: 0 0 0 0 rgba(59, 130, 246, 0); }
    }

    /* Khung mã OTP số trực quan */
    .otp-display-container {
        display: flex;
        justify-content: center;
        align-items: center;
        gap: 10px;
        margin: 18px 0;
    }
    .otp-box {
        width: 46px;
        height: 56px;
        background: #ffffff;
        border: 2px solid #cbd5e1;
        border-radius: 10px;
        display: flex;
        align-items: center;
        justify-content: center;
        font-family: monospace;
        font-size: 28px;
        font-weight: 700;
        color: #0f172a;
        box-shadow: 0 2px 4px rgba(0,0,0,0.04);
        transition: all 0.2s ease;
    }
    .otp-box.active {
        border-color: #2563eb;
        background: #eff6ff;
        color: #1d4ed8;
        transform: translateY(-2px);
        box-shadow: 0 4px 10px rgba(37, 99, 235, 0.2);
    }

    /* Numpad ảo 3x4 cảm ứng */
    div.stButton > button {
        height: 54px !important;
        font-size: 20px !important;
        font-weight: 700 !important;
        border-radius: 10px !important;
        border: 1px solid #cbd5e1 !important;
        background: #ffffff !important;
        color: #1e293b !important;
        box-shadow: 0 2px 4px rgba(0,0,0,0.03) !important;
        transition: all 0.15s ease !important;
    }
    div.stButton > button:hover {
        border-color: #3b82f6 !important;
        color: #2563eb !important;
        background: #f8fafc !important;
        transform: translateY(-1px) !important;
    }
    div.stButton > button:active {
        transform: translateY(1px) !important;
    }

    /* Thẻ quy trình AI Scanner */
    .ai-scan-card {
        background: #f8fafc;
        border: 1px solid #e2e8f0;
        border-radius: 12px;
        padding: 16px;
        margin: 12px 0;
    }
</style>
""", unsafe_allow_html=True)

# Khởi tạo Session State
if "otp_input" not in st.session_state:
    st.session_state.otp_input = ""
if "last_otp_generated" not in st.session_state:
    st.session_state.last_otp_generated = ""

# Lấy trạng thái hiện tại của ngăn tủ
state = get_locker_state(1)
if not state:
    st.error("Lỗi: Không kết nối được CSDL ngăn tủ!")
    st.stop()

# --- SIDEBAR: QUẢN TRỊ TRẠNG THÁI HỆ THỐNG ---
st.sidebar.markdown("### 🖥️ Giám Sát Cổng Gateway")
st.sidebar.caption("Trạng thái thiết bị phần cứng & Cơ sở dữ liệu")

c_sb1, c_sb2 = st.sidebar.columns(2)
with c_sb1:
    st.sidebar.metric("Trạng thái FSM", state["state"])
with c_sb2:
    lock_status_text = "🔒 ĐÓNG (1)" if state["locked"] == 1 else "🔓 MỞ (0)"
    st.sidebar.metric("Chốt Khóa Cơ", lock_status_text)

st.sidebar.write(f"**Bưu kiện hiện tại:** `{state['current_tracking'] or 'Không có'}`")
st.sidebar.write(f"**AI Đánh giá:** `{state['box_class']}`")

is_locked, remaining_sec = get_otp_lock_status(1)
if is_locked:
    st.sidebar.error(f"⛔ Khóa chống dò mã: Còn {remaining_sec}s")

if st.sidebar.button("🔄 Làm mới dữ liệu", use_container_width=True):
    st.rerun()

st.sidebar.markdown("---")
st.sidebar.info("💡 **Khám phá thêm:** Chuyển sang trang **`1_🛡️_Event_Recorder`** ở menu bên trái để kiểm tra chứng cứ số & nhật ký kiểm toán (N06)!")


# --- MÀN HÌNH CHÍNH KIOSK ---
st.markdown("""
<div class="kiosk-hero">
    <div class="kiosk-hero-title">📦 SMART PARCEL LOCKER</div>
    <div class="kiosk-hero-sub">Hệ Thống Tủ Giao Nhận Hàng Thông Minh AIoT • Kiosk Cảm Ứng Local (T10)</div>
</div>
""", unsafe_allow_html=True)

# Hiển thị Banner Trực Quan Theo Máy Trạng Thái FSM (Mục 4.2)
fsm_state = state["state"]

if fsm_state == "EMPTY":
    st.markdown("""
        <div class="fsm-banner fsm-empty">
            <span style="font-size: 18px;">🟢 TỦ ĐANG TRỐNG (EMPTY) - SẴN SÀNG PHỤC VỤ</span>
            <span style="font-size: 13px; font-weight: normal; opacity: 0.9;">Shipper có thể đăng ký gửi hàng mới • Khách có thể nhập mã OTP nhận hàng</span>
        </div>
    """, unsafe_allow_html=True)
elif fsm_state == "OPEN_DEPOSIT":
    st.markdown("""
        <div class="fsm-banner fsm-open">
            <span style="font-size: 18px;">🔓 CHỐT KHÓA ĐÃ MỞ (OPEN_DEPOSIT)</span>
            <span style="font-size: 13px; font-weight: normal;">Shipper vui lòng đặt kiện hàng vào tủ và xác nhận để kích hoạt AI kiểm định</span>
        </div>
    """, unsafe_allow_html=True)
elif fsm_state == "VERIFYING":
    st.markdown("""
        <div class="fsm-banner fsm-open">
            <span style="font-size: 18px;">🔍 ĐANG KIỂM ĐỊNH AI KÉP (VERIFYING)</span>
            <span style="font-size: 13px; font-weight: normal;">Đang chụp ảnh, nhận diện hộp móp méo (TinyML) và đối soát QR vận đơn...</span>
        </div>
    """, unsafe_allow_html=True)
elif fsm_state == "OCCUPIED":
    st.markdown("""
        <div class="fsm-banner fsm-occupied">
            <span style="font-size: 18px;">🔴 TỦ ĐANG CHỨA BƯU KIỆN (OCCUPIED)</span>
            <span style="font-size: 13px; font-weight: normal;">Tủ đã khóa an toàn. Quý khách vui lòng nhập mã OTP 6 số để nhận bưu kiện</span>
        </div>
    """, unsafe_allow_html=True)
elif fsm_state == "OPEN_PICKUP":
    st.markdown("""
        <div class="fsm-banner fsm-open">
            <span style="font-size: 18px;">🎉 MÃ OTP CHÍNH XÁC - CỬA TỦ ĐÃ MỞ (OPEN_PICKUP)</span>
            <span style="font-size: 13px; font-weight: normal;">Quý khách vui lòng lấy bưu kiện ra và bấm nút xác nhận hoàn tất bên dưới</span>
        </div>
    """, unsafe_allow_html=True)
elif fsm_state == "REJECTED":
    st.markdown("""
        <div class="fsm-banner fsm-rejected">
            <span style="font-size: 18px;">⚠️ TỪ CHỐI NHẬN HÀNG (REJECTED)</span>
            <span style="font-size: 13px; font-weight: normal;">Phát hiện bưu kiện bị móp méo hoặc sai mã vận đơn. Vui lòng lấy lại bưu kiện!</span>
        </div>
    """, unsafe_allow_html=True)
elif fsm_state == "TAMPER":
    st.markdown("""
        <div class="fsm-banner fsm-tamper">
            <span style="font-size: 18px;">🚨 BÁO ĐỘNG AN NINH: CẠY CỬA TRÁI PHÉP (TAMPER)</span>
            <span style="font-size: 13px; font-weight: normal;">Tủ đang khóa nhưng bưu kiện bị mất bất thường. Đang bật còi và gửi cảnh báo Cloud!</span>
        </div>
    """, unsafe_allow_html=True)

# 3 Tab điều hướng chính
tab_pickup, tab_deposit, tab_sim = st.tabs([
    "🔑 KHÁCH NHẬN HÀNG",
    "🚚 SHIPPER GỬI HÀNG",
    "⚙️ MÔ PHỎNG & DEBUG"
])


# ==============================================================================
# TAB 1: KHÁCH NHẬN HÀNG (OTP VIRTUAL NUMPAD & PICKUP WORKFLOW)
# ==============================================================================
with tab_pickup:
    # 1. Trường hợp khách đang ở bước mở tủ lấy hàng
    if fsm_state == "OPEN_PICKUP":
        st.success("🎉 **Xác thực thành công! Chốt khóa tủ đã nhả.**")
        st.markdown(f"""
        <div style="background:#f0fdf4; border:1px solid #bbf7d0; border-radius:12px; padding:18px; margin-bottom:16px;">
            <h4 style="margin:0 0 8px 0; color:#166534;">📦 Thông Tin Bưu Kiện Đã Nhận:</h4>
            <p style="margin:4px 0; color:#1e293b;">• Mã vận đơn: <b>{state['current_tracking']}</b></p>
            <p style="margin:4px 0; color:#1e293b;">• Vị trí: <b>Ngăn 1 (Bay 1)</b></p>
            <p style="margin:4px 0; color:#1e293b;">• Phương thức mở: <b>Xác thực OTP 6 số tại Kiosk</b></p>
        </div>
        """, unsafe_allow_html=True)

        if st.button("✅ TÔI ĐÃ LẤY HÀNG VÀ ĐÓNG CỬA TỦ", type="primary", use_container_width=True):
            # Cập nhật tủ về trạng thái EMPTY và khóa chốt
            update_locker_state(1, state="EMPTY", current_tracking=None, locked=1, box_class="EMPTY", height_mm=0)
            st.session_state.otp_input = ""
            st.balloons()
            st.success("Cảm ơn quý khách! Cửa tủ đã khóa an toàn và sẵn sàng cho đơn hàng tiếp theo.")
            time.sleep(1.5)
            st.rerun()

    # 2. Trường hợp tủ trống
    elif fsm_state == "EMPTY":
        st.info("ℹ️ Ngăn tủ hiện tại đang trống. Không có bưu kiện nào đang chờ nhận.")
        st.markdown("""
        *Nếu bạn là Shipper, vui lòng chuyển sang tab **`🚚 SHIPPER GỬI HÀNG`** để đặt kiện hàng mới vào tủ.*
        """)

    # 3. Trường hợp tủ đang chứa hàng (OCCUPIED) hoặc nhập mã
    else:
        # Kiểm tra trạng thái phạt khóa 60s
        is_locked, remaining_sec = get_otp_lock_status(1)
        if is_locked:
            st.error(f"⛔ **Hệ thống đang tạm khóa do nhập sai OTP quá 3 lần!**")
            st.warning(f"⏳ Vui lòng chờ **{remaining_sec} giây** nữa để thử lại.")
            time.sleep(1)
            st.rerun()
        else:
            st.markdown("#### Bàn Phím Cảm Ứng Nhập Mã OTP (6 Chữ Số)")
            st.caption("Mã OTP đã được gửi đến tin nhắn / Notification của người nhận bưu kiện.")

            # Hiển thị 6 ô mã PIN trực quan
            otp_str = st.session_state.otp_input
            boxes_html = '<div class="otp-display-container">'
            for i in range(6):
                if i < len(otp_str):
                    boxes_html += f'<div class="otp-box active">{otp_str[i]}</div>'
                else:
                    boxes_html += '<div class="otp-box">•</div>'
            boxes_html += '</div>'
            st.markdown(boxes_html, unsafe_allow_html=True)

            # Bàn phím số Numpad cảm ứng 3x4
            col1, col2, col3 = st.columns(3)
            with col1:
                if st.button("1", key="num_1", use_container_width=True):
                    if len(st.session_state.otp_input) < 6:
                        st.session_state.otp_input += "1"
                        st.rerun()
                if st.button("4", key="num_4", use_container_width=True):
                    if len(st.session_state.otp_input) < 6:
                        st.session_state.otp_input += "4"
                        st.rerun()
                if st.button("7", key="num_7", use_container_width=True):
                    if len(st.session_state.otp_input) < 6:
                        st.session_state.otp_input += "7"
                        st.rerun()
                if st.button("❌ Xóa Hết", key="num_clear", use_container_width=True):
                    st.session_state.otp_input = ""
                    st.rerun()

            with col2:
                if st.button("2", key="num_2", use_container_width=True):
                    if len(st.session_state.otp_input) < 6:
                        st.session_state.otp_input += "2"
                        st.rerun()
                if st.button("5", key="num_5", use_container_width=True):
                    if len(st.session_state.otp_input) < 6:
                        st.session_state.otp_input += "5"
                        st.rerun()
                if st.button("8", key="num_8", use_container_width=True):
                    if len(st.session_state.otp_input) < 6:
                        st.session_state.otp_input += "8"
                        st.rerun()
                if st.button("0", key="num_0", use_container_width=True):
                    if len(st.session_state.otp_input) < 6:
                        st.session_state.otp_input += "0"
                        st.rerun()

            with col3:
                if st.button("3", key="num_3", use_container_width=True):
                    if len(st.session_state.otp_input) < 6:
                        st.session_state.otp_input += "3"
                        st.rerun()
                if st.button("6", key="num_6", use_container_width=True):
                    if len(st.session_state.otp_input) < 6:
                        st.session_state.otp_input += "6"
                        st.rerun()
                if st.button("9", key="num_9", use_container_width=True):
                    if len(st.session_state.otp_input) < 6:
                        st.session_state.otp_input += "9"
                        st.rerun()
                if st.button("⌫ Xóa", key="num_back", use_container_width=True):
                    if len(st.session_state.otp_input) > 0:
                        st.session_state.otp_input = st.session_state.otp_input[:-1]
                        st.rerun()

            st.markdown("<div style='height: 12px;'></div>", unsafe_allow_html=True)
            # Nút xác nhận mở tủ
            if st.button("🔓 XÁC NHẬN MỞ TỦ LẤY HÀNG", type="primary", use_container_width=True):
                if len(st.session_state.otp_input) != 6:
                    st.warning("⚠️ Vui lòng nhập đủ 6 chữ số mã OTP!")
                else:
                    ok, code, msg, extra = verify_otp(1, st.session_state.otp_input)
                    if ok:
                        st.success(f"🎉 {msg}")
                        update_locker_state(1, state="OPEN_PICKUP", locked=0)
                        st.session_state.otp_input = ""
                        time.sleep(1)
                        st.rerun()
                    else:
                        if code == "BLOCKED":
                            st.error(f"⛔ {msg}")
                        elif code == "WRONG":
                            st.warning(f"⚠️ {msg}")
                        else:
                            st.error(f"❌ {msg}")
                        st.session_state.otp_input = ""


# ==============================================================================
# TAB 2: SHIPPER GỬI HÀNG (FULL DEPOSIT WORKFLOW & AI VERIFY SIMULATION)
# ==============================================================================
with tab_deposit:
    # Giai đoạn 1: Tủ đang EMPTY -> Nhập mã vận đơn
    if fsm_state == "EMPTY":
        st.markdown("#### 1. Đăng Ký Gửi Bưu Kiện Mới")
        st.write("Vui lòng chọn hoặc nhập mã vận đơn in trên kiện hàng:")

        conn = get_connection()
        pending_orders = conn.execute("SELECT tracking_code, recipient_name FROM orders WHERE status = 'PENDING'").fetchall()
        conn.close()

        order_options = ["Nhập mã tự do..."] + [f"{r['tracking_code']} - {r['recipient_name']}" for r in pending_orders]
        selected_option = st.selectbox("Chọn nhanh đơn hàng đã đăng ký trong hệ thống:", order_options)

        if selected_option != "Nhập mã tự do...":
            default_tracking = selected_option.split(" ")[0]
        else:
            default_tracking = ""

        tracking_input = st.text_input("Mã vận đơn (Tracking Code):", value=default_tracking, placeholder="Ví dụ: SPX123456").strip().upper()

        if st.button("🚪 XÁC NHẬN MỞ CỬA TỦ ĐỂ GỬI HÀNG", type="primary", use_container_width=True):
            if not tracking_input:
                st.warning("Vui lòng nhập mã vận đơn!")
            else:
                order = get_order(tracking_input)
                if not order:
                    st.error(f"❌ Mã vận đơn '{tracking_input}' không tồn tại trong danh sách đơn hàng đã đăng ký!")
                elif order["status"] == "DELIVERED":
                    st.warning(f"⚠️ Đơn hàng '{tracking_input}' đã hoàn tất giao trước đó!")
                else:
                    update_locker_state(1, state="OPEN_DEPOSIT", current_tracking=tracking_input, locked=0)
                    log_event_db("DEPOSIT", bay_id=1, meta={"tracking_code": tracking_input, "stage": "DOOR_OPENED"})
                    st.success(f"✅ Mã vận đơn hợp lệ! Cửa tủ đã mở. Vui lòng đặt bưu kiện vào tủ.")
                    time.sleep(1)
                    st.rerun()

    # Giai đoạn 2: Tủ đang OPEN_DEPOSIT -> Shipper đặt hàng và kích hoạt kiểm định
    elif fsm_state == "OPEN_DEPOSIT":
        st.markdown("#### 2. Đặt Hàng Vào Ngăn Tủ")
        current_code = state["current_tracking"] or "SPX123456"

        st.markdown(f"""
        <div class="ai-scan-card">
            <h4 style="margin: 0 0 6px 0; color: #1e3a8a;">🚪 Cửa Tủ Đang Mở - Ngăn 1</h4>
            <p style="margin: 4px 0;">Mã đơn đang thao tác: <b>{current_code}</b></p>
            <p style="margin: 4px 0; color: #64748b; font-size: 13px;">Theo đặc tả Mục 4.2: Tủ có 60 giây chờ đặt hàng. Cảm biến IR và HC-SR04 sẽ xác nhận có hàng ổn định trong 2 giây.</p>
        </div>
        """, unsafe_allow_html=True)

        st.markdown("##### Chọn tình huống kiểm thử cảm biến & AI:")
        col_dep1, col_dep2 = st.columns(2)

        with col_dep1:
            if st.button("📦 Đặt Kiện Hàng Nguyên Vẹn\n(Kích hoạt AI kiểm tra)", type="primary", use_container_width=True):
                # Chuyển trạng thái sang OCCUPIED, cấp OTP
                update_locker_state(1, state="OCCUPIED", current_tracking=current_code, locked=1, box_class="BOX_OK", height_mm=85)
                otp_code = generate_otp(1, tracking_code=current_code, validity_seconds=300)
                st.session_state.last_otp_generated = otp_code
                log_event_db("DEPOSIT", bay_id=1, meta={
                    "tracking_code": current_code,
                    "box_class": "BOX_OK",
                    "box_conf": 0.95,
                    "qr_valid": True
                })
                st.success(f"✅ AI Kiểm định: Hộp nguyên vẹn (95%) & QR hợp lệ! Đã khóa chốt.")
                st.info(f"📱 Mã OTP cấp tự động cho người nhận: **{otp_code}**")
                time.sleep(2)
                st.rerun()

        with col_dep2:
            if st.button("⚠️ Đặt Kiện Hàng Bị Móp Méo\n(Mô phỏng phát hiện lỗi)", use_container_width=True):
                # Chuyển sang REJECTED
                update_locker_state(1, state="REJECTED", current_tracking=current_code, locked=0, box_class="BOX_DAMAGED", height_mm=70)
                log_event_db("DAMAGED", bay_id=1, meta={
                    "tracking_code": current_code,
                    "box_class": "BOX_DAMAGED",
                    "box_conf": 0.89,
                    "alert": "Hộp móp méo góc trên bên phải"
                })
                st.error("⚠️ AI TinyML phát hiện hộp bị móp méo (89%)! Kích hoạt từ chối nhận hàng.")
                time.sleep(1.5)
                st.rerun()

        st.markdown("<br>", unsafe_allow_html=True)
        if st.button("↩️ Hủy gửi hàng & Khóa lại tủ (EMPTY)", use_container_width=True):
            update_locker_state(1, state="EMPTY", current_tracking=None, locked=1, box_class="EMPTY", height_mm=0)
            st.rerun()

    # Giai đoạn 3: Tủ bị REJECTED -> Shipper lấy lại hàng
    elif fsm_state == "REJECTED":
        st.markdown("#### ⚠️ Kiện Hàng Bị Từ Chối")
        st.error(f"Hệ thống từ chối nhận đơn **{state['current_tracking']}** do AI phát hiện hộp bị móp méo.")
        st.write("Vui lòng lấy kiện hàng ra khỏi tủ để hoàn tất quy trình từ chối.")

        if st.button("✅ Tôi đã lấy lại kiện hàng và đóng cửa tủ", type="primary", use_container_width=True):
            update_locker_state(1, state="EMPTY", current_tracking=None, locked=1, box_class="EMPTY", height_mm=0)
            st.success("Tủ đã khóa lại và trở về trạng thái sẵn sàng (EMPTY).")
            time.sleep(1)
            st.rerun()

    # Giai đoạn 4: Tủ đang có hàng (OCCUPIED)
    else:
        st.warning("⛔ Ngăn tủ hiện tại đang có bưu kiện hoặc đang phục vụ khách nhận hàng.")
        st.write("Vui lòng đợi khách nhận hàng lấy bưu kiện ra hoặc quản trị viên mở ngăn khác.")


# ==============================================================================
# TAB 3: MÔ PHỎNG & DEBUG (HỖ TRỢ TEST KỊCH BẢN 8 & QUAY VIDEO DEMO)
# ==============================================================================
with tab_sim:
    st.markdown("#### Bảng Điều Khiển Mô Phỏng Kịch Bản (Dành Cho TV3 & Demo BTL)")
    st.info("Tab này giúp TV3 kiểm thử độc lập mọi kịch bản của Mục 4.8 và Thử nghiệm 8 mà không cần cắm mạch phần cứng.")

    col_sim_a, col_sim_b = st.columns(2)

    with col_sim_a:
        st.markdown("##### 🚀 Kịch Bản 1: Giao Hàng Thành Công")
        if st.button("🟢 Tạo đơn & Gửi hàng hợp lệ (Cấp OTP)", use_container_width=True):
            tracking = "SPX123456"
            update_locker_state(1, state="OCCUPIED", current_tracking=tracking, locked=1, box_class="BOX_OK", height_mm=85)
            new_otp = generate_otp(1, tracking_code=tracking, validity_seconds=300)
            st.session_state.last_otp_generated = new_otp
            log_event_db("DEPOSIT", bay_id=1, meta={"tracking_code": tracking, "box_class": "BOX_OK", "box_conf": 0.94})
            st.success(f"Mã OTP cấp mới: **{new_otp}**")
            st.rerun()

        if st.session_state.last_otp_generated:
            st.info(f"💡 OTP sinh gần nhất: `{st.session_state.last_otp_generated}`")

        st.markdown("##### ⚠️ Kịch Bản 2: Phát Hiện Hộp Móp (REJECTED)")
        if st.button("🟡 Giả lập Hàng Móp", use_container_width=True):
            update_locker_state(1, state="REJECTED", locked=0, box_class="BOX_DAMAGED", height_mm=72)
            log_event_db("DAMAGED", bay_id=1, meta={"box_class": "BOX_DAMAGED", "box_conf": 0.91})
            st.warning("Đã kích hoạt REJECTED!")
            st.rerun()

    with col_sim_b:
        st.markdown("##### 🚨 Kịch Bản 3: Báo Động Phá Tủ (TAMPER)")
        if st.button("🔴 Kích hoạt Cạy Cửa Bất Thường", use_container_width=True):
            update_locker_state(1, state="TAMPER", locked=1)
            log_event_db("TAMPER", bay_id=1, meta={"alert": "Locker door forced open without OTP", "sensor": "IR+Ultrasonic"})
            st.error("Đã kích hoạt TAMPER!")
            st.rerun()

        st.markdown("##### 🔄 Kịch Bản 4: Reset Toàn Bộ")
        if st.button("🔄 Đưa tủ về trạng thái EMPTY", use_container_width=True):
            update_locker_state(1, state="EMPTY", current_tracking=None, locked=1, box_class="EMPTY", height_mm=0)
            st.session_state.otp_input = ""
            st.success("Đã reset về EMPTY!")
            st.rerun()

    st.markdown("---")
    st.markdown("##### 📋 Trực Quan Dữ Liệu SQLite Thời Gian Thực")
    conn = get_connection()
    c_tab1, c_tab2 = st.columns(2)
    with c_tab1:
        st.caption("Danh sách đơn hàng (`orders`)")
        st.dataframe(conn.execute("SELECT tracking_code, recipient_name, status FROM orders").fetchall(), use_container_width=True)
    with c_tab2:
        st.caption("5 sự kiện mới nhất (`events`)")
        st.dataframe(conn.execute("SELECT event_type, timestamp, meta_json FROM events ORDER BY id DESC LIMIT 5").fetchall(), use_container_width=True)
    conn.close()
