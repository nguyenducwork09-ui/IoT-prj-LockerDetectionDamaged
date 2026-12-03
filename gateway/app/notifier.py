"""Dịch vụ gửi Email thông báo OTP & Cảnh báo an ninh qua SMTP chuẩn Python (Gmail App Password)."""

from __future__ import annotations

import html
import os
import smtplib
import threading
from email.message import EmailMessage
from typing import Callable, Optional

try:
    from dotenv import load_dotenv
except ImportError:
    def load_dotenv(*_args, **_kwargs) -> bool:
        return False


def _load_env() -> None:
    try:
        load_dotenv()
    except Exception:
        pass


def get_support_contact() -> tuple[str, str]:
    """Trả về (hotline, email) hiển thị cho người dùng khi cần Ban quản lý hỗ trợ."""
    _load_env()
    hotline = os.getenv("SUPPORT_HOTLINE", "1900-6868").strip() or "1900-6868"
    email = (
        os.getenv("SUPPORT_EMAIL", "").strip()
        or os.getenv("ADMIN_NOTIFY_EMAIL", "").strip()
        or os.getenv("SMTP_EMAIL", "").strip()
        or "admin@smartlocker.local"
    )
    return hotline, email


def _smtp_settings() -> dict[str, object]:
    _load_env()
    email_addr = os.getenv("SMTP_EMAIL", "").strip()
    app_pwd = os.getenv("SMTP_APP_PASSWORD", "").strip()
    default_to = os.getenv("DEFAULT_NOTIFY_EMAIL", "").strip()
    admin_to = os.getenv("ADMIN_NOTIFY_EMAIL", "").strip() or default_to or email_addr
    return {
        "host": os.getenv("SMTP_HOST", "smtp.gmail.com").strip() or "smtp.gmail.com",
        "port": int(os.getenv("SMTP_PORT", "465") or "465"),
        "user": email_addr,
        "password": app_pwd,
        "default_to": default_to,
        "admin_to": admin_to,
    }


def is_smtp_configured() -> bool:
    """Kiểm tra đã cấu hình SMTP_EMAIL và SMTP_APP_PASSWORD trong .env chưa."""
    cfg = _smtp_settings()
    user = str(cfg["user"])
    pwd = str(cfg["password"])
    return bool(user and pwd and not user.startswith("YOUR_") and not pwd.startswith("YOUR_"))


def send_email(
    to_email: str,
    subject: str,
    text_body: str,
    html_body: Optional[str] = None,
    smtp_factory: Optional[Callable[..., object]] = None,
) -> tuple[bool, str]:
    """Gửi Email qua SMTP SSL (465) hoặc STARTTLS (587), trả về (success, message)."""
    cfg = _smtp_settings()
    target = (to_email or "").strip() or str(cfg["default_to"])
    if not target or "@" not in target:
        return False, "Chưa có địa chỉ Email người nhận (hoặc DEFAULT_NOTIFY_EMAIL trong .env)"

    if not is_smtp_configured():
        return False, "Chưa cấu hình SMTP_EMAIL / SMTP_APP_PASSWORD trong .env (chế độ offline)"

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = f"Smart Locker Gateway <{cfg['user']}>"
    msg["To"] = target
    msg.set_content(text_body, subtype="plain", charset="utf-8")
    if html_body:
        msg.add_alternative(html_body, subtype="html", charset="utf-8")

    host = str(cfg["host"])
    port = int(cfg["port"])
    try:
        if smtp_factory is not None:
            client = smtp_factory(host, port, timeout=6)
        elif port == 465:
            client = smtplib.SMTP_SSL(host, port, timeout=6)
        else:
            client = smtplib.SMTP(host, port, timeout=6)

        with client as server:
            if smtp_factory is None and port != 465:
                server.ehlo()
                server.starttls()
            server.login(str(cfg["user"]), str(cfg["password"]))
            server.send_message(msg)
        return True, f"Đã gửi Email tới {target}"
    except Exception as exc:
        return False, f"Gửi Email thất bại: {exc}"


def _format_validity(validity_sec: int) -> str:
    if validity_sec >= 3600:
        hours = validity_sec / 3600.0
        return f"{hours:.0f} giờ" if hours.is_integer() else f"{hours:.1f} giờ"
    mins = max(1, validity_sec // 60)
    return f"{mins} phút"


def send_otp_email(
    to_email: Optional[str],
    tracking_code: str,
    otp_code: str,
    validity_sec: int = 86400,
    is_reissue: bool = False,
    smtp_factory: Optional[Callable[..., object]] = None,
) -> tuple[bool, str]:
    """Gửi mã OTP 6 số cho người nhận khi hàng vào tủ hoặc khi Ban quản lý cấp lại mã."""
    hotline, support_email = get_support_contact()
    action_label = "cấp lại mã OTP mới" if is_reissue else "đã được giao vào Ngăn L1"
    validity_txt = _format_validity(validity_sec)
    subject = f"[Smart Locker] Mã OTP nhận đơn hàng {tracking_code or 'L1'}"

    text_body = (
        f"Xin chào,\n\n"
        f"Đơn hàng {tracking_code or 'L1'} của bạn {action_label} tại Tủ Giao Nhận Hàng Thông Minh.\n"
        f"Mã OTP mở tủ của bạn là: {otp_code}\n"
        f"Thời hạn hiệu lực: {validity_txt}\n\n"
        f"Vui lòng nhập mã OTP này trên màn hình Kiosk tại tủ để nhận hàng.\n"
        f"Nếu mã hết hạn hoặc cần hỗ trợ, liên hệ Ban Quản Lý: {hotline} ({support_email}).\n"
    )
    html_body = (
        '<div style="font-family:Arial,sans-serif;max-width:520px;margin:0 auto;padding:20px;'
        'background:#0f172a;color:#f1f5f9;border-radius:12px;border:1px solid #1e293b;">'
        '<h2 style="margin:0 0 12px;color:#34d399;">Smart Parcel Locker · Thông báo nhận hàng</h2>'
        f'<p style="margin:0 0 10px;color:#cbd5e1;">Đơn hàng <b>{html.escape(tracking_code or "L1")}</b> {html.escape(action_label)}.</p>'
        '<div style="background:#080d1a;border:1px solid #10b981;border-radius:10px;padding:16px;text-align:center;margin:16px 0;">'
        '<div style="font-size:12px;color:#94a3b8;text-transform:uppercase;letter-spacing:1px;">Mã OTP mở tủ (Ngăn L1)</div>'
        f'<div style="font-size:34px;font-weight:800;letter-spacing:8px;color:#34d399;font-family:monospace;margin-top:6px;">{html.escape(otp_code)}</div>'
        '</div>'
        f'<p style="margin:0 0 8px;color:#cbd5e1;">Thời hạn hiệu lực: <b>{html.escape(validity_txt)}</b></p>'
        f'<p style="margin:12px 0 0;font-size:12px;color:#94a3b8;">Hỗ trợ Ban Quản Lý: {html.escape(hotline)} · {html.escape(support_email)}</p>'
        '</div>'
    )
    return send_email(to_email or "", subject, text_body, html_body, smtp_factory=smtp_factory)


def send_alert_email(
    alert_type: str,
    tracking_code: str = "",
    details: str = "",
    smtp_factory: Optional[Callable[..., object]] = None,
) -> tuple[bool, str]:
    """Gửi Email cảnh báo sự cố/yêu cầu hỗ trợ tới Ban Quản Lý."""
    cfg = _smtp_settings()
    admin_target = str(cfg["admin_to"])
    titles = {
        "DAMAGED": "Phát hiện bưu kiện móp méo (BOX_DAMAGED)",
        "TAMPER": "KHẨN CẤP: Phát hiện dấu hiệu phá tủ (TAMPER)",
        "OTP_BRUTEFORCE": "Cảnh báo dò mã OTP sai quá 3 lần",
        "OVERDUE": "Cảnh báo bưu kiện lưu tủ quá hạn",
        "OTP_REISSUE_REQ": "Khách hàng yêu cầu cấp lại mã OTP",
    }
    title = titles.get(alert_type.upper(), f"Cảnh báo hệ thống: {alert_type}")
    subject = f"[Smart Locker ALERT] {title}"
    text_body = (
        f"Cảnh báo sự kiện: {title}\n"
        f"Ngăn tủ: L1\n"
        f"Mã vận đơn: {tracking_code or 'Không có'}\n"
        f"Chi tiết: {details or 'Kiểm tra trang Quản trị & Nhật ký để xem bằng chứng số.'}\n"
    )
    html_body = (
        '<div style="font-family:Arial,sans-serif;max-width:520px;margin:0 auto;padding:20px;'
        'background:#0f172a;color:#f1f5f9;border-radius:12px;border:1px solid #ef4444;">'
        f'<h2 style="margin:0 0 12px;color:#f87171;">{html.escape(title)}</h2>'
        f'<p style="margin:4px 0;color:#cbd5e1;"><b>Ngăn tủ:</b> L1 · <b>Mã vận đơn:</b> {html.escape(tracking_code or "Không có")}</p>'
        f'<p style="margin:8px 0 0;color:#fde68a;">{html.escape(details or "Vui lòng mở trang Quản trị & Nhật ký sự kiện để xử lý.")}</p>'
        '</div>'
    )
    return send_email(admin_target, subject, text_body, html_body, smtp_factory=smtp_factory)


def send_async(fn: Callable[..., tuple[bool, str]], *args, **kwargs) -> None:
    """Chạy gửi Email ở thread nền để không chặn luồng MQTT hoặc giao diện."""
    def _worker() -> None:
        ok, msg = fn(*args, **kwargs)
        print(f"[EMAIL] {'OK' if ok else 'SKIP'}: {msg}")

    threading.Thread(target=_worker, daemon=True, name="smtp_notify").start()
