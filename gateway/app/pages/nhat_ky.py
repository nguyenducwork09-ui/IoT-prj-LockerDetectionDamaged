"""Trang Nhật ký sự kiện tích hợp trong ứng dụng Kiosk."""

import os
import sys

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
APP_DIR = os.path.dirname(CURRENT_DIR)
GATEWAY_DIR = os.path.dirname(APP_DIR)
for p in (APP_DIR, GATEWAY_DIR):
    if p not in sys.path:
        sys.path.insert(0, p)

from app.events import render_dashboard

if __name__ == "__main__":
    render_dashboard(embedded=True)
