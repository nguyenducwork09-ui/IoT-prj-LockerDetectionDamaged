"""
Trang Quản trị Event Recorder (N06) tích hợp trong hệ thống Kiosk
Cho phép truy cập trực tiếp từ menu sidebar của Streamlit mà không cần mở 2 cổng server riêng biệt.
"""

import os
import sys

# Đảm bảo đường dẫn import
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
APP_DIR = os.path.dirname(CURRENT_DIR)
GATEWAY_DIR = os.path.dirname(APP_DIR)
for p in [APP_DIR, GATEWAY_DIR]:
    if p not in sys.path:
        sys.path.insert(0, p)

from app.events import render_dashboard

if __name__ == "__main__":
    render_dashboard()
