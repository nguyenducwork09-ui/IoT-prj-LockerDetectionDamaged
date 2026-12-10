"""Giao diện Kiosk cảm ứng tối giản cho Smart Parcel Locker (TV3)."""

import os
import sys

import streamlit as st

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
GATEWAY_DIR = os.path.dirname(CURRENT_DIR)
if GATEWAY_DIR not in sys.path:
    sys.path.insert(0, GATEWAY_DIR)

from app.db import (
    add_order,
    get_connection,
    get_locker_state,
    get_order,
    init_db,
    is_bay_physically_occupied,
    log_event_db,
    reset_sample_orders,
    update_locker_state,
)
from app.notifier import (
    get_support_contact,
    send_alert_email,
    send_async,
    send_otp_email,
)
from app.otp import (
    generate_otp,
    get_active_otp_info,
    get_default_otp_validity_sec,
    get_otp_lock_status,
    verify_otp,
)
from app.ui_theme import (
    fetch_cam_snapshot,
    inject_base_css,
    publish_cam_cmd,
    publish_kiosk_event,
    render_kiosk_header,
    render_otp_display,
)

@st.cache_resource
def _ensure_db_initialized() -> bool:
    """Khởi tạo schema SQLite một lần duy nhất cho mỗi tiến trình Kiosk."""
    init_db()
    return True


@st.cache_data(ttl=2)
def _get_pending_orders() -> list[tuple[str, str]]:
    """Lấy danh sách đơn hàng PENDING (cache ngắn 2s để giảm truy vấn SQLite)."""
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT tracking_code, recipient_name FROM orders WHERE status = 'PENDING'"
        ).fetchall()
        return [(r["tracking_code"], r["recipient_name"]) for r in rows]
    finally:
        conn.close()


_ensure_db_initialized()

st.set_page_config(
    page_title="Smart Locker Kiosk",
    page_icon="📦",
    layout="centered",
    initial_sidebar_state="collapsed",
)

inject_base_css(st)


def _set_flash(level: str, message: str) -> None:
    """Lưu thông báo phản hồi tức thì qua lượt rerun (thay thế time.sleep)."""
    st.session_state["kiosk_flash"] = (level, message)


def _consume_flash() -> None:
    """Hiển thị thông báo phản hồi ngay lập tức nếu có."""
    flash = st.session_state.pop("kiosk_flash", None)
    if not flash:
        return
    level, message = flash
    if level == "success":
        st.success(message)
        st.toast(message, icon="✅")
    elif level == "warning":
        st.warning(message)
        st.toast(message, icon="⚠️")
    elif level == "error":
        st.error(message)
        st.toast(message, icon="🚨")
    else:
        st.info(message)


def _init_session_state() -> None:
    """Khởi tạo biến trạng thái phiên làm việc Kiosk."""
    defaults = {
        "otp_input": "",
        "last_otp_generated": "",
        "fragile_flag": False,
        "damaged_warning": False,
        "qr_status": "UNVERIFIED",
        "cam_ip": os.getenv("CAM_HOST", "").strip(),
        "cam_snapshot": None,
        "cam_snapshot_err": "",
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v


def _reset_bay_to_empty() -> None:
    """Đưa ngăn tủ về trạng thái trống an toàn và gửi lệnh reset tới CAM."""
    update_locker_state(1, state="EMPTY", current_tracking=None, locked=1, box_class="EMPTY", height_mm=0, item_present=0)
    publish_cam_cmd("resetLocker", {}, fallback_latch="0", fallback_color="00FF00")
    st.session_state.otp_input = ""
    st.session_state.fragile_flag = False
    st.session_state.damaged_warning = False
    st.session_state.qr_status = "UNVERIFIED"
    _get_pending_orders.clear()


def _try_finish_bay_and_close() -> bool:
    """Chỉ cho phép đóng tủ về EMPTY khi cảm biến xác nhận đồ đã được lấy ra khỏi ngăn."""
    latest = get_locker_state(1)
    if is_bay_physically_occupied(latest):
        h_cm = round(((latest or {}).get("height_mm") or 0) / 10.0, 1)
        _set_flash(
            "error",
            f"⛔ Không thể đóng tủ! Cảm biến phát hiện vẫn còn đồ bên trong (cao ~{h_cm} cm). Vui lòng lấy hết hàng ra trước.",
        )
        return False
    _reset_bay_to_empty()
    return True


def _format_ttl_vi(seconds: int) -> str:
    """Định dạng thời gian hiệu lực còn lại của OTP dễ đọc."""
    sec = max(0, int(seconds))
    if sec >= 3600:
        h, rem = divmod(sec, 3600)
        m = rem // 60
        return f"{h} giờ {m} phút"
    m, s = divmod(sec, 60)
    return f"{m} phút {s} giây" if m > 0 else f"{s} giây"


def _otp_signature(info: dict | None) -> tuple | None:
    if not info:
        return None
    return (info.get("created_at"), bool(info.get("is_expired")), bool(info.get("is_locked")))


_init_session_state()

state = get_locker_state(1)
if not state:
    st.error("Không kết nối được cơ sở dữ liệu tủ.")
    st.stop()

fsm_state = state["state"]
current_tracking = state.get("current_tracking") or ""
item_still_inside = is_bay_physically_occupied(state)
active_otp_info = get_active_otp_info(1)
rendered_otp_sig = _otp_signature(active_otp_info)


# ==============================================================================
# 0. TỰ ĐỒNG BỘ TRẠNG THÁI TỪ BRIDGE / COREIOT / ADMIN MỖI 2 GIÂY
# ==============================================================================
@st.fragment(run_every="2s")
def _sync_external_db_changes() -> None:
    latest = get_locker_state(1)
    if not latest:
        return
    latest_otp_sig = _otp_signature(get_active_otp_info(1))
    if (
        latest["state"] != fsm_state
        or (latest.get("current_tracking") or "") != current_tracking
        or is_bay_physically_occupied(latest) != item_still_inside
        or latest_otp_sig != rendered_otp_sig
    ):
        _get_pending_orders.clear()
        st.rerun(scope="app")


_sync_external_db_changes()


# ==============================================================================
# 1. HEADER CHUẨN KIOSK (CHỈ HIỆN LOGO VÀ TRẠNG THÁI TỦ)
# ==============================================================================
render_kiosk_header(st, fsm_state=fsm_state, locker_no="L1")
_consume_flash()


# ==============================================================================
# 2. XỬ LÝ CẢNH BÁO ĐẶC BIỆT (PHÁ TỦ / CẠY CỬA TRÁI PHÉP)
# ==============================================================================
if fsm_state == "TAMPER":
    st.markdown(
        """
        <div class="alert-banner alert-banner-danger" role="alert" aria-live="assertive">
            <div>
                <div style="font-size:17px; font-weight:800;">🚨 CẢNH BÁO AN NINH: PHÁT HIỆN DẤU HIỆU PHÁ TỦ!</div>
                <div style="font-size:13.5px; margin-top:4px;">Cửa tủ bị mở trái phép khi không có mã OTP hợp lệ. Còi báo động đang kích hoạt.</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    if st.button("Xác nhận kiểm tra an ninh & Reset tủ về bình thường", type="primary", width="stretch"):
        _reset_bay_to_empty()
        st.rerun()
    st.stop()


# ==============================================================================
# 3. ĐIỀU HƯỚNG 2 CHỨC NĂNG CHÍNH CỦA KIOSK
# ==============================================================================
tab_pickup, tab_deposit = st.tabs([
    "🔑  KHÁCH NHẬN HÀNG (MÃ OTP)",
    "📦  SHIPPER GỬI HÀNG",
])


# ==============================================================================
# TAB A: KHÁCH NHẬN HÀNG (BÀN PHÍM SỐ CẢM ỨNG & NHẬP OTP)
# ==============================================================================
with tab_pickup:
    with st.container(border=True):
        if fsm_state == "OPEN_PICKUP":
            st.markdown(
                f"""
                <div class="alert-banner alert-banner-ok">
                    <div>
                        <div style="font-size:18px; font-weight:800;">🎉 XÁC THỰC THÀNH CÔNG · CỬA TỦ ĐÃ MỞ!</div>
                        <div style="font-size:14px; margin-top:4px;">Mã vận đơn: <b>{current_tracking}</b></div>
                        <div style="font-size:13px; margin-top:6px; color:#d1fae5;">Quý khách vui lòng lấy kiện hàng ra khỏi ngăn tủ trước khi đóng cửa lại.</div>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            if item_still_inside:
                st.warning("📦 Cảm biến vẫn đang phát hiện bưu kiện bên trong tủ. Tủ sẽ không khóa lại cho tới khi bạn lấy hết đồ ra ngoài.")
            else:
                st.success("✅ Ngăn tủ đã trống. Quý khách có thể bấm nút bên dưới để đóng khóa tủ.")

            if st.button("TÔI ĐÃ LẤY HÀNG VÀ ĐÓNG CỬA TỦ", type="primary", key="btn_finish_pickup", width="stretch"):
                _try_finish_bay_and_close()
                st.rerun()

        elif fsm_state == "EMPTY":
            st.markdown(
                """
                <div style="text-align:center; padding:36px 16px;">
                    <div style="font-size:44px; margin-bottom:12px;">📭</div>
                    <div style="font-size:18px; font-weight:800; color:#f8fafc; margin-bottom:6px;">Ngăn tủ hiện đang trống</div>
                    <div style="font-size:14px; color:#94a3b8; max-width:440px; margin:0 auto;">
                        Hiện tại chưa có bưu kiện nào đang chờ nhận tại ngăn này. Quý khách vui lòng kiểm tra lại tin nhắn thông báo hoặc liên hệ shipper.
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

        elif fsm_state in ("OPEN_DEPOSIT", "VERIFYING"):
            st.markdown(
                """
                <div class="alert-banner alert-banner-info">
                    <div style="font-size:14.5px;">Shipper đang thực hiện gửi hàng vào ngăn tủ. Quý khách vui lòng đợi trong giây lát.</div>
                </div>
                """,
                unsafe_allow_html=True,
            )

        elif fsm_state == "REJECTED":
            st.markdown(
                """
                <div class="alert-banner alert-banner-warn">
                    <div style="font-size:14.5px;">Kiện hàng gửi không đạt kiểm định và đang chờ shipper lấy lại. Ngăn tủ chưa có hàng để nhận.</div>
                </div>
                """,
                unsafe_allow_html=True,
            )

        else:
            # Tủ đang OCCUPIED -> Kiểm tra khóa brute-force & hạn OTP trước khi hiện bàn phím
            is_locked, _ = get_otp_lock_status(1)
            if is_locked:
                @st.fragment(run_every="1s")
                def _render_otp_lock_countdown() -> None:
                    still_locked, rem_sec = get_otp_lock_status(1)
                    if not still_locked:
                        st.rerun(scope="app")
                        return
                    st.markdown(
                        f"""
                        <div class="alert-banner alert-banner-danger" role="alert" aria-live="polite">
                            <div>
                                <div style="font-size:17px; font-weight:800;">⛔ HỆ THỐNG TẠM KHÓA DO NHẬP SAI QUÁ 3 LẦN!</div>
                                <div style="font-size:14px; margin-top:4px;">Để đảm bảo an toàn, vui lòng thử lại sau: <b class="tabular-nums" style="font-size:18px; color:#ffffff;">{rem_sec} giây</b>.</div>
                            </div>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )

                _render_otp_lock_countdown()

            elif active_otp_info and active_otp_info["is_expired"]:
                hotline, support_email = get_support_contact()
                st.markdown(
                    f"""
                    <div class="alert-banner alert-banner-warn" role="alert">
                        <div>
                            <div style="font-size:17px; font-weight:800;">⌛ MÃ OTP ĐÃ HẾT HẠN SỬ DỤNG</div>
                            <div style="font-size:14px; margin-top:4px;">Mã nhận đơn <b>{current_tracking or 'L1'}</b> đã quá hạn lúc <b>{active_otp_info['expires_at']}</b>.</div>
                            <div style="font-size:13.5px; margin-top:8px; color:#fef3c7;">
                                Liên hệ Ban Quản Lý: <b>Hotline {hotline}</b> · Email: <b>{support_email}</b>
                            </div>
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
                req_c1, req_c2 = st.columns(2, gap="small")
                with req_c1:
                    if st.button("📩 YÊU CẦU CẤP LẠI OTP / MỞ TỦ", type="primary", key="btn_req_reissue", width="stretch"):
                        log_event_db(
                            "OTP_REISSUE_REQ",
                            bay_id=1,
                            meta={
                                "tracking_code": current_tracking,
                                "expired_at": active_otp_info["expires_at"],
                                "alert": "Khách tại Kiosk yêu cầu cấp lại OTP",
                            },
                        )
                        publish_kiosk_event("OTP_REISSUE_REQ", {"tracking_code": current_tracking})
                        send_async(
                            send_alert_email,
                            "OTP_REISSUE_REQ",
                            current_tracking,
                            f"Khách hàng đang đứng trước Kiosk yêu cầu cấp lại OTP (mã cũ hết hạn lúc {active_otp_info['expires_at']}).",
                        )
                        _set_flash("success", f"Đã gửi yêu cầu tới Ban Quản Lý! Quý khách chờ nhận mã OTP mới qua Email hoặc gọi {hotline}.")
                        st.rerun()
                with req_c2:
                    if st.button("🔄 Kiểm tra mã OTP mới", key="btn_recheck_otp", width="stretch"):
                        st.rerun()

            else:
                @st.fragment
                def _render_otp_numpad() -> None:
                    ttl_hint = (
                        f"Hiệu lực còn: {_format_ttl_vi(active_otp_info['remaining_seconds'])}"
                        if active_otp_info
                        else "Mã OTP đã được gửi qua Email / Thông báo"
                    )
                    st.markdown(
                        f"""
                        <div style="text-align:center; margin-bottom:14px;">
                            <div style="font-size:16px; font-weight:700; color:#f8fafc;">Nhập mã OTP 6 chữ số để mở tủ</div>
                            <div style="font-size:13px; color:#94a3b8; margin-top:2px;">{ttl_hint}</div>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )

                    # Hiển thị 6 ô số OTP
                    st.markdown(render_otp_display(st.session_state.otp_input), unsafe_allow_html=True)

                    # Bàn phím số Numpad 3x4 to rõ
                    c1, c2, c3 = st.columns(3, gap="small")
                    keypad = [
                        ("1", c1), ("2", c2), ("3", c3),
                        ("4", c1), ("5", c2), ("6", c3),
                        ("7", c1), ("8", c2), ("9", c3),
                    ]
                    for digit, col in keypad:
                        with col:
                            if st.button(digit, key=f"kiosk_num_{digit}", width="stretch"):
                                if len(st.session_state.otp_input) < 6:
                                    st.session_state.otp_input += digit
                                    st.rerun()

                    with c1:
                        if st.button("XÓA HẾT", key="kiosk_clear", width="stretch"):
                            st.session_state.otp_input = ""
                            st.rerun()
                    with c2:
                        if st.button("0", key="kiosk_num_0", width="stretch"):
                            if len(st.session_state.otp_input) < 6:
                                st.session_state.otp_input += "0"
                                st.rerun()
                    with c3:
                        if st.button("⌫ XÓA", key="kiosk_back", width="stretch"):
                            if st.session_state.otp_input:
                                st.session_state.otp_input = st.session_state.otp_input[:-1]
                                st.rerun()

                    st.markdown("<div style='height:12px;'></div>", unsafe_allow_html=True)
                    if st.button("MỞ TỦ NHẬN HÀNG", type="primary", key="btn_submit_otp", width="stretch"):
                        if len(st.session_state.otp_input) != 6:
                            st.warning("Vui lòng nhập đủ 6 chữ số mã OTP.")
                        else:
                            ok, code, msg, extra = verify_otp(1, st.session_state.otp_input)
                            st.session_state.otp_input = ""
                            if ok:
                                update_locker_state(1, state="OPEN_PICKUP", locked=0)
                                publish_cam_cmd("unlockLocker", {}, fallback_latch="1", fallback_color="00FF66")
                                _set_flash("success", msg)
                                st.rerun(scope="app")
                            elif code == "WRONG":
                                st.error(f"Mã OTP không chính xác! Bạn còn {extra} lần thử.")
                            elif code == "EXPIRED":
                                _set_flash("warning", msg)
                                st.rerun(scope="app")
                            elif code == "BLOCKED":
                                publish_kiosk_event("OTP_BRUTEFORCE", {"tracking_code": current_tracking, "failed_attempts": 3})
                                send_async(send_alert_email, "OTP_BRUTEFORCE", current_tracking, "Khách nhập sai OTP 3 lần liên tiếp tại Kiosk.")
                                _set_flash("error", f"Đã nhập sai quá 3 lần! Tủ bị tạm khóa trong {extra} giây.")
                                st.rerun(scope="app")
                            else:
                                st.error(msg)

                _render_otp_numpad()


# ==============================================================================
# TAB B: SHIPPER GỬI HÀNG (ĐĂNG KÝ MÃ VẬN ĐƠN & KIỂM ĐỊNH AI)
# ==============================================================================
with tab_deposit:
    with st.container(border=True):
        if fsm_state == "EMPTY":
            st.markdown(
                """
                <div style="margin-bottom:14px;">
                    <div style="font-size:16px; font-weight:700; color:#f8fafc;">Đăng ký gửi bưu kiện mới</div>
                    <div style="font-size:13px; color:#94a3b8; margin-top:2px;">Nhập mã vận đơn bưu kiện để mở chốt cửa tủ</div>
                </div>
                """,
                unsafe_allow_html=True,
            )

            pending_orders = _get_pending_orders()

            order_options = ["Nhập mã thủ công..."] + [
                f"{code} — {name}" for code, name in pending_orders
            ]
            selected = st.selectbox("Chọn đơn hàng có sẵn trong hệ thống:", order_options)
            default_code = selected.split(" — ")[0] if selected != "Nhập mã thủ công..." else ""

            tracking_input = (
                st.text_input("Mã vận đơn bưu kiện:", value=default_code, placeholder="Ví dụ: SPX123456")
                .strip()
                .upper()
            )
            fragile_chk = st.checkbox(
                "Kiện hàng dễ vỡ (Hệ thống sẽ từ chối nếu phát hiện hộp móp méo)",
                value=st.session_state.fragile_flag,
            )

            st.markdown("<div style='height:8px;'></div>", unsafe_allow_html=True)
            if st.button("MỞ CỬA TỦ ĐẶT HÀNG", type="primary", key="btn_open_deposit_box", width="stretch"):
                if not tracking_input:
                    st.warning("Vui lòng nhập hoặc chọn mã vận đơn.")
                else:
                    order = get_order(tracking_input)
                    if not order:
                        st.error(f"Mã vận đơn '{tracking_input}' chưa được đăng ký trong hệ thống.")
                    elif order["status"] == "DELIVERED":
                        st.warning(f"Đơn hàng '{tracking_input}' đã được nhận trước đó.")
                    else:
                        st.session_state.fragile_flag = fragile_chk
                        update_locker_state(1, state="OPEN_DEPOSIT", current_tracking=tracking_input, locked=0)
                        log_event_db(
                            "DEPOSIT",
                            bay_id=1,
                            meta={"tracking_code": tracking_input, "stage": "DOOR_OPENED", "fragile": fragile_chk},
                        )
                        publish_cam_cmd("reserveLocker", {"fragile": fragile_chk}, fallback_latch="1", fallback_color="0066FF")
                        _get_pending_orders.clear()
                        _set_flash("success", "Chốt khóa đã mở! Vui lòng đặt bưu kiện vào ngăn tủ.")
                        st.rerun()

        elif fsm_state in ("OPEN_DEPOSIT", "VERIFYING"):
            code_now = current_tracking or "SPX123456"
            is_fragile = bool(st.session_state.fragile_flag)
            fragile_badge = (
                '<span class="gw-status-pill pill-warn">HÀNG DỄ VỠ</span>'
                if is_fragile
                else '<span class="gw-status-pill pill-neutral">HÀNG THƯỜNG</span>'
            )

            st.markdown(
                f"""
                <div class="alert-banner alert-banner-info">
                    <div>
                        <div style="font-size:16.5px; font-weight:800;">🚪 CỬA TỦ ĐANG MỞ · VUI LÒNG ĐẶT BƯU KIỆN VÀO</div>
                        <div style="font-size:14px; margin-top:4px;">Đơn hàng: <b style="color:#ffffff;">{code_now}</b> · {fragile_badge}</div>
                    </div>
                </div>
                <div style="font-size:13px; color:#94a3b8; margin-bottom:16px;">
                    Trên sa bàn thực tế, cảm biến sẽ tự kích hoạt camera quét mã QR và kiểm định ngoại quan sau 2 giây. Trong môi trường kiểm thử máy tính, vui lòng chọn kết quả bên dưới:
                </div>
                """,
                unsafe_allow_html=True,
            )

            d1, d2 = st.columns(2, gap="small")
            with d1:
                if st.button("XÁC NHẬN HỘP LÀNH (BOX_OK)", type="primary", key="btn_sim_ok", width="stretch"):
                    update_locker_state(1, state="OCCUPIED", current_tracking=code_now, locked=1, box_class="BOX_OK", height_mm=85, item_present=1)
                    otp_code = generate_otp(1, tracking_code=code_now)
                    st.session_state.last_otp_generated = otp_code
                    st.session_state.qr_status = "MATCH"
                    log_event_db(
                        "DEPOSIT",
                        bay_id=1,
                        meta={"tracking_code": code_now, "box_class": "BOX_OK", "box_conf": 0.95, "qr_valid": True},
                    )
                    order_info = get_order(code_now) or {}
                    ok_mail, mail_msg = send_otp_email(
                        order_info.get("recipient_email"),
                        code_now,
                        otp_code,
                        get_default_otp_validity_sec(),
                    )
                    mail_note = f" ({mail_msg})" if ok_mail else ""
                    _set_flash("success", f"Gửi hàng thành công! Đã khóa tủ. Mã OTP người nhận: {otp_code}{mail_note}")
                    st.rerun()

                if st.button("BÁO SAI MÃ QR (QR_MISMATCH)", key="btn_sim_qr_err", width="stretch"):
                    update_locker_state(1, state="REJECTED", current_tracking=code_now, locked=0, box_class="BOX_OK", height_mm=82, item_present=1)
                    st.session_state.qr_status = "MISMATCH"
                    log_event_db(
                        "QR_MISMATCH",
                        bay_id=1,
                        meta={"expected": code_now, "detected": "UNKNOWN_QR", "reason": "Mã QR không khớp vận đơn"},
                    )
                    _set_flash("warning", "Mã QR không khớp — chuyển trạng thái REJECTED.")
                    st.rerun()

            with d2:
                if st.button("PHÁT HIỆN HỘP MÓP (BOX_DAMAGED)", key="btn_sim_dmg", width="stretch"):
                    if is_fragile:
                        update_locker_state(1, state="REJECTED", current_tracking=code_now, locked=0, box_class="BOX_DAMAGED", height_mm=70, item_present=1)
                        log_event_db(
                            "DAMAGED",
                            bay_id=1,
                            meta={"tracking_code": code_now, "box_class": "BOX_DAMAGED", "box_conf": 0.91, "fragile": True, "alert": "Từ chối hàng dễ vỡ bị móp"},
                        )
                        send_async(send_alert_email, "DAMAGED", code_now, "Từ chối hàng dễ vỡ bị móp tại Kiosk.")
                        _set_flash("error", "Hàng dễ vỡ bị móp — từ chối nhận hàng (REJECTED)!")
                    else:
                        update_locker_state(1, state="OCCUPIED", current_tracking=code_now, locked=1, box_class="BOX_DAMAGED", height_mm=72, item_present=1)
                        otp_code = generate_otp(1, tracking_code=code_now)
                        st.session_state.last_otp_generated = otp_code
                        st.session_state.damaged_warning = True
                        st.session_state.qr_status = "MATCH"
                        log_event_db(
                            "DAMAGED",
                            bay_id=1,
                            meta={"tracking_code": code_now, "box_class": "BOX_DAMAGED", "box_conf": 0.89, "damaged_warning": True, "alert": "Hộp móp (hàng thường - đã ghi nhận chứng cứ)"},
                        )
                        log_event_db(
                            "DEPOSIT",
                            bay_id=1,
                            meta={"tracking_code": code_now, "box_class": "BOX_DAMAGED", "box_conf": 0.89, "damaged_warning": True, "qr_valid": True},
                        )
                        order_info = get_order(code_now) or {}
                        send_async(send_otp_email, order_info.get("recipient_email"), code_now, otp_code, get_default_otp_validity_sec())
                        send_async(send_alert_email, "DAMAGED", code_now, "Hộp móp (hàng thường) - đã lưu bằng chứng.")
                        _set_flash("warning", f"Hộp móp (hàng thường): Đã khóa tủ và lưu chứng cứ. Mã OTP: {otp_code}")
                    st.rerun()

                if st.button("HỦY GỬI & ĐÓNG TỦ", key="btn_cancel_deposit", width="stretch"):
                    _reset_bay_to_empty()
                    st.rerun()

        elif fsm_state == "REJECTED":
            st.markdown(
                f"""
                <div class="alert-banner alert-banner-warn">
                    <div>
                        <div style="font-size:16.5px; font-weight:800;">⚠️ TỪ CHỐI NHẬN KIỆN HÀNG!</div>
                        <div style="font-size:14px; margin-top:4px;">Kiện hàng <b>{current_tracking}</b> không đạt tiêu chuẩn (hộp móp méo đối với hàng dễ vỡ hoặc sai mã QR).</div>
                        <div style="font-size:13px; margin-top:6px; color:#fef3c7;">Shipper vui lòng lấy kiện hàng ra khỏi ngăn tủ để hoàn tất.</div>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            if item_still_inside:
                st.warning("📦 Cảm biến vẫn đang phát hiện kiện hàng bên trong. Shipper vui lòng nhấc kiện hàng ra khỏi ngăn trước khi đóng.")
            if st.button("TÔI ĐÃ LẤY LẠI HÀNG VÀ ĐÓNG CỬA TỦ", type="primary", key="btn_finish_rejected", width="stretch"):
                _try_finish_bay_and_close()
                st.rerun()

        else:
            # Tủ đang OCCUPIED
            st.markdown(
                f"""
                <div style="text-align:center; padding:32px 16px;">
                    <div style="font-size:40px; margin-bottom:10px;">🔒</div>
                    <div style="font-size:17px; font-weight:800; color:#f8fafc;">Ngăn tủ hiện đang chứa bưu kiện</div>
                    <div style="font-size:14px; color:#94a3b8; margin-top:4px;">
                        Đơn hàng <b>{current_tracking}</b> đang chờ người nhận tới lấy. Không thể gửi thêm đơn mới.
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )


# ==============================================================================
# 4. KHU VỰC KỸ THUẬT & KIỂM THỬ MÔ PHỎNG (ẨN KÍN DƯỚI CÙNG CHO DEMO)
# ==============================================================================
st.markdown("<div style='height:24px;'></div>", unsafe_allow_html=True)
with st.expander("🛠️ Bảng điều khiển giả lập & Kết nối Camera (Dành cho kiểm thử / Demo)", expanded=False):
    s_col1, s_col2 = st.columns(2, gap="medium")
    with s_col1:
        st.caption("Kết nối phần cứng ESP32-S3-CAM")
        cam_in = st.text_input("IP Camera ESP32:", value=st.session_state.cam_ip, placeholder="VD: 192.168.1.50")
        sub1, sub2 = st.columns(2, gap="small")
        with sub1:
            if st.button("Lưu IP & Chụp", key="admin_save_cam", width="stretch"):
                st.session_state.cam_ip = cam_in.strip()
                img, err = fetch_cam_snapshot(st.session_state.cam_ip)
                st.session_state.cam_snapshot = img
                st.session_state.cam_snapshot_err = err
                if img:
                    st.success("Chụp ảnh thành công!")
                else:
                    st.warning(f"Lỗi: {err}")
        with sub2:
            if st.button("Reset tủ về EMPTY", key="admin_reset_empty", width="stretch"):
                _reset_bay_to_empty()
                st.rerun()

        if st.session_state.cam_snapshot:
            st.image(st.session_state.cam_snapshot, caption="Ảnh thực tế từ ESP32-CAM", width="stretch")

    with s_col2:
        st.caption("Giả lập nhanh trạng thái")
        if st.button("Giả lập tủ có hàng + Cấp OTP", key="admin_sim_occ", width="stretch"):
            tr = "SPX123456"
            update_locker_state(1, state="OCCUPIED", current_tracking=tr, locked=1, box_class="BOX_OK", height_mm=85, item_present=1)
            otp = generate_otp(1, tracking_code=tr)
            st.session_state.last_otp_generated = otp
            log_event_db("DEPOSIT", bay_id=1, meta={"tracking_code": tr, "box_class": "BOX_OK", "box_conf": 0.95, "qr_valid": True})
            order_info = get_order(tr) or {}
            send_async(send_otp_email, order_info.get("recipient_email"), tr, otp, get_default_otp_validity_sec())
            st.rerun()

        if st.button("Mô phỏng đã lấy đồ ra (Cảm biến = Trống)", key="admin_sim_empty_sensor", width="stretch"):
            update_locker_state(1, height_mm=0, item_present=0)
            st.rerun()

        if st.button("Giả lập cảnh báo phá tủ (TAMPER)", key="admin_sim_tamper", width="stretch"):
            update_locker_state(1, state="TAMPER", locked=1)
            log_event_db("TAMPER", bay_id=1, meta={"alert": "Mất hàng bất thường", "sensor": "IR+Ultrasonic"})
            st.rerun()

        if st.session_state.last_otp_generated:
            st.info(f"Mã OTP cấp gần nhất: **{st.session_state.last_otp_generated}**")

        if st.button("Khôi phục đơn mẫu về PENDING", key="admin_reset_orders", width="stretch"):
            reset_sample_orders()
            st.success("Đã khôi phục các đơn mẫu.")
