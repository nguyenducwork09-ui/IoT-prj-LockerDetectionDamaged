<div align="center">

**ĐẠI HỌC QUỐC GIA TP. HỒ CHÍ MINH**
**TRƯỜNG ĐẠI HỌC BÁCH KHOA**
**KHOA KHOA HỌC VÀ KỸ THUẬT MÁY TÍNH**

---

# BÁO CÁO BÀI TẬP LỚN
## MÔN HỌC: INTERNET OF THINGS (IoT)

### ĐỀ TÀI
# TỦ GIAO NHẬN HÀNG THÔNG MINH AIOT — KIỂM ĐỊNH KIỆN HÀNG BẰNG EDGE AI, MẠNG ESP-NOW VÀ IOT GATEWAY ĐỒNG BỘ COREIOT

**Giảng viên hướng dẫn:** TS. Lê Trọng Nhân
**Lớp:** `[Mã lớp]` — **Nhóm:** `[Mã nhóm]`

</div>

| STT | Họ và tên | MSSV | Email |
| :---: | :--- | :---: | :--- |
| 1 | `[Họ và tên Thành viên 1 — Nhóm trưởng]` | `[MSSV 1]` | `[email1]@hcmut.edu.vn` |
| 2 | `[Họ và tên Thành viên 2]` | `[MSSV 2]` | `[email2]@hcmut.edu.vn` |
| 3 | `[Họ và tên Thành viên 3]` | `[MSSV 3]` | `[email3]@hcmut.edu.vn` |

<div align="center">

*TP. Hồ Chí Minh, tháng `[…]` năm `2026`*

</div>

---

# THÔNG TIN NỘP BÀI

| Hạng mục | Đường dẫn / Thông tin |
| :--- | :--- |
| **Kho mã nguồn GitHub** | `https://github.com/nguyenducwork09-ui/IoT-prj-LockerDetectionDamaged` |
| **Video demo** | `[https://... — Chèn link YouTube/Drive sau khi quay video demo]` |
| **Dashboard CoreIOT (public link, nếu có)** | `[https://app.coreiot.io/dashboard/... — Chèn link public nếu mở]` |
| **Ngày nộp** | `[dd/mm/2026]` |

---

# BẢNG PHÂN CÔNG CÔNG VIỆC

| STT | Họ và tên | MSSV | Công việc phụ trách | Đóng góp |
| :---: | :--- | :---: | :--- | :---: |
| 1 | `[Họ và tên TV1]` *(Nhóm trưởng)* | `[MSSV 1]` | Thiết kế phần cứng ngăn tủ & camera; thu thập dữ liệu, huấn luyện và xuất mô hình TinyML phân loại tình trạng hộp (`T04`, `T05`); phát triển firmware `LOCKER_CAM` trên ESP32-S3-CAM gồm điều khiển OV3660, máy trạng thái FSM, MQTT LAN và Webserver cục bộ (`T07`); xây dựng mô-đun AI đọc mã QR vận đơn trên PC Gateway (`T09`); đo đạc đánh giá AI & QR. | **33%** |
| 2 | `[Họ và tên TV2]` | `[MSSV 2]` | Đấu nối phần cứng và phát triển firmware `LOCKER_NODE` trên OhStem Yolo UNO chạy Tasmota32-S3 tùy biến (`xdrv_120_locker.ino`, `berry/autoexec.be`); thiết kế giao thức truyền thông trực tiếp ESP-NOW (`common/protocol.h`, `espnow_link.cpp`) có CRC-8, ACK và tự phục hồi (`T06`); xây dựng hạ tầng PC Gateway gồm Mosquitto Broker, cầu nối `gateway_bridge.py`, đồng bộ CoreIOT Gateway API (`T08`, `T15`), bộ đệm ngoại tuyến SQLite (`offline_buffer.py`), và cơ chế cập nhật firmware OTA từ xa cho cả hai node (`T14`). | **34%** |
| 3 | `[Họ và tên TV3]` | `[MSSV 3]` | Thiết kế cơ sở dữ liệu SQLite (`db.py`), thuật toán sinh/xác thực OTP an toàn (`otp.py`), dịch vụ gửi thông báo Email SMTP (`notifier.py`); phát triển giao diện Kiosk cục bộ trên Gateway (`kiosk.py` — `T10`); cấu hình nền tảng CoreIOT gồm Device Profile, Dashboard giám sát – điều khiển (`T11`), RuleChain tự động hóa 5 luật `R1–R5` (`T12`) và cảnh báo Notification (`T13`); xây dựng giao diện Quản trị & Nhật ký sự kiện thiết kế riêng Event Recorder (`events.py` — `N06`). | **33%** |
| | | | **Tổng cộng** | **100%** |

---

# BẢNG TỰ ĐÁNH GIÁ CÁC YẾU TỐ CÔNG NGHỆ

## Bảng A. Các yếu tố công nghệ (tối đa 8 điểm)

| Mã | Yếu tố công nghệ | Điểm | Hiện thực | Mục báo cáo | Minh chứng |
| :---: | :--- | :---: | :---: | :---: | :--- |
| **Nhóm 1 – Cảm biến** | | | | | |
| T01 | Cảm biến sử dụng giao tiếp I2C trên Tasmota | 0.5 | Không | Mục 2.3.1 | Không sử dụng (hệ thống ưu tiên cảm biến siêu âm HC-SR04 và hồng ngoại IR LM393 qua GPIO để đo chiều cao và phát hiện kiện hàng mỏng sát đáy tủ). |
| T02 | Cảm biến sử dụng giao tiếp Modbus RS485 | 1.0 | Không | Mục 2.3.1 | Không sử dụng (khoảng cách giữa các cảm biến nội tủ ngắn `< 30 cm`, không cần đường truyền công nghiệp RS485). |
| T03 | Cảm biến sử dụng kết nối BLE với thiết bị khác | 1.5 | Không | Mục 2.3.2 | Không sử dụng (chọn ESP-NOW thay thế cho liên kết biên độ trễ thấp không cần ghép cặp BLE). |
| **Nhóm 2 – Trí tuệ nhân tạo trên thiết bị (TinyML)** | | | | | |
| T04 | Thông tin được nội suy từ AI (TinyML chạy trên thiết bị) | 1.0 | **Có** | Mục 3.5.3 | `firmware/cam_edge/src/tinyml.cpp`, `lib/cnn_infer/`, `ML/model_cnn_v2/cnn_model_data.h`; `[Video demo mm:ss]` |
| T05 | Công cụ thu thập dữ liệu, huấn luyện và export ra model TinyML | 1.0 | **Có** | Mục 3.5.1, 3.5.2 | `gateway/tools/collect_dataset.py`, `ML/imgToDF.py`, `ML/cnnModel.py`, `ML/model_cnn_v2/metrics.json`; `[Video demo mm:ss]` |
| **Nhóm 3 – Giao tiếp và giao diện cục bộ** | | | | | |
| T06 | Giao tiếp không dây sử dụng ESP-NOW | 1.5 | **Có** | Mục 3.3 | `common/protocol.h`, `firmware/node_tasmota/xdrv_120_locker.ino`, `firmware/cam_edge/src/espnow_link.cpp`; `[Video demo mm:ss]` |
| T07 | Webserver trên thiết bị (tự hiện thực – hiển thị, điều khiển local) | 1.0 | **Có** | Mục 3.2.3 | `firmware/cam_edge/src/web_server.cpp` (`/`, `/roi`, `/dataset`, `/capture`, `/wifi`, `/mqtt`, `/espnow`, `/fsm`); `[Video demo mm:ss]` |
| **Nhóm 4 – IoT Gateway cục bộ** | | | | | |
| T08 | IoT Gateway hiện thực trên PC (hoặc Raspberry Pi): tổng hợp dữ liệu, gửi lên CoreIOT, nhận lệnh điều khiển từ CoreIOT và phân phối cho các thiết bị trong mạng local | 1.0 | **Có** | Mục 3.4 | `gateway/bridge/gateway_bridge.py`, `gateway/bridge/offline_buffer.py`, `gateway/mosquitto/mosquitto.conf`; `[Video demo mm:ss]` |
| T09 | Chức năng AI chạy trên IoT Gateway local để phân tích dữ liệu, phát hiện (detect) và gửi kết quả lên server | 1.0 | **Có** | Mục 3.4, 3.5.3 | `gateway/ai/qr_reader.py`, `gateway/ai/qr_service.py` (phát hiện & giải mã QR vận đơn từ webcam Kiosk & ảnh `/capture`); `[Video demo mm:ss]` |
| T10 | Giao diện giám sát – điều khiển trên IoT Gateway local | 1.0 | **Có** | Mục 3.4 | `gateway/app/kiosk.py` (Streamlit cổng `8501`: gửi hàng, nhập OTP, giám sát trạng thái tủ & camera); `[Video demo mm:ss]` |
| **Nhóm 5 – Nền tảng CoreIOT** | | | | | |
| T11 | Sử dụng template để phát triển ứng dụng, thiết kế dashboard, giám sát và điều khiển từ xa | 1.0 | **Có** | Mục 3.6.1 | `coreiot/dashboard.json` (4 widget giám sát, biểu đồ, cảnh báo và nút điều khiển RPC); `[Ảnh / Video demo mm:ss]` |
| T12 | Sử dụng RuleChain để phát triển tính năng thông minh | 1.0 | **Có** | Mục 3.6.2 | `coreiot/rulechain.json` (5 nhánh luật tự động `R1–R5` viết bằng TBEL); `[Ảnh / Video demo mm:ss]` |
| T13 | Gửi cảnh báo bằng notification khi dữ liệu vượt ngưỡng | 0.5 | **Có** | Mục 3.6.2 | CoreIOT Alarms/Notification (`BOX_DAMAGED_ALARM`, `TAMPER_ALARM`, `PACKAGE_OVERDUE_ALARM`, `DEVICE_OFFLINE_ALARM`) + Email SMTP (`gateway/app/notifier.py`); `[Video demo mm:ss]` |
| T14 | Cập nhật firmware OTA cho thiết bị | 2.0 | **Có** | Mục 3.6.3 | `gateway/bridge/ota_server.py` + CoreIOT RPC `otaUpgrade` cho `LOCKER_NODE` (Tasmota) và CoreIOT OTA Packages cho `LOCKER_CAM` (`ota.cpp`); `[Video demo mm:ss]` |
| T15 | IoT Gateway trên CoreIOT đồng bộ với IoT Gateway local | 2.0 | **Có** | Mục 3.4 | `gateway/bridge/coreiot_client.py` (CoreIOT MQTT Gateway API `v1/gateway/*`, quản lý 3 thiết bị con `LOCKER_01`, `LOCKER_NODE`, `LOCKER_CAM`, đồng bộ telemetry & RPC hai chiều); `[Video demo mm:ss]` |

## Bảng B. Các tính năng nâng cao (tối đa 1 điểm)

| Mã | Tính năng nâng cao | Điểm | Hiện thực | Mục báo cáo | Minh chứng |
| :---: | :--- | :---: | :---: | :---: | :--- |
| N01 | Trợ lý ảo – LLM | 1.0 | Không | — | — |
| N02 | Giọng nói – Âm thanh | 1.0 | Không | — | — |
| N03 | Màn hình hiển thị dựa trên LVGL | 1.0 | Không | — | — |
| N04 | AI chạy bằng GPU của thiết bị | 1.0 | Không | — | — |
| N05 | Ứng dụng mobile được thiết kế riêng | 1.0 | Không | — | — |
| N06 | Giao diện dashboard thiết kế riêng, có khả năng phát hiện (detect) và ghi nhận (record) các sự kiện | 1.0 | **Có** | Mục 3.7 | `gateway/app/events.py` (Streamlit cổng `8502`, Dark Minimalist, tự động phát hiện & lưu 10 loại sự kiện kèm ảnh bằng chứng, KPI, lọc nâng cao, cấp lại OTP, điều khiển tủ & xuất CSV); `[Video demo mm:ss]` |
| N07 | Tự triển khai (deploy) ThingsBoard trên máy local | 1.0 | Không | — | — |

> **Tổng điểm tự đánh giá:** **Công nghệ: `8.0 / 8.0`** *(tổng trọng số các yếu tố `T04–T15` đã hiện thực là `14.0` điểm, quy về mức trần tối đa `8.0` điểm)* — **Nâng cao: `1.0 / 1.0`** (`N06`).

---

# MỤC LỤC

- [THÔNG TIN NỘP BÀI](#thông-tin-nộp-bài)
- [BẢNG PHÂN CÔNG CÔNG VIỆC](#bảng-phân-công-công-việc)
- [BẢNG TỰ ĐÁNH GIÁ CÁC YẾU TỐ CÔNG NGHỆ](#bảng-tự-đánh-giá-các-yếu-tố-công-nghệ)
- [DANH MỤC TỪ VIẾT TẮT](#danh-mục-từ-viết-tắt)
- [CHƯƠNG 1. GIỚI THIỆU](#chương-1-giới-thiệu)
  - [1.1. Phát biểu vấn đề](#11-phát-biểu-vấn-đề)
  - [1.2. Các giải pháp liên quan](#12-các-giải-pháp-liên-quan)
  - [1.3. Mục tiêu đề tài](#13-mục-tiêu-đề-tài)
  - [1.4. Đề xuất tính năng hệ thống](#14-đề-xuất-tính-năng-hệ-thống)
  - [1.5. Phạm vi và giới hạn](#15-phạm-vi-và-giới-hạn)
  - [1.6. Cấu trúc báo cáo](#16-cấu-trúc-báo-cáo)
- [CHƯƠNG 2. PHÂN TÍCH HỆ THỐNG](#chương-2-phân-tích-hệ-thống)
  - [2.1. Kiến trúc tổng thể](#21-kiến-trúc-tổng-thể)
  - [2.2. Phân rã chức năng](#22-phân-rã-chức-năng)
  - [2.3. Phân lớp tính năng](#23-phân-lớp-tính-năng)
  - [2.4. Ánh xạ tính năng – yếu tố công nghệ](#24-ánh-xạ-tính-năng--yếu-tố-công-nghệ)
  - [2.5. Công nghệ mới](#25-công-nghệ-mới)
  - [2.6. Danh sách thiết bị phần cứng](#26-danh-sách-thiết-bị-phần-cứng)
- [CHƯƠNG 3. HIỆN THỰC HỆ THỐNG](#chương-3-hiện-thực-hệ-thống)
  - [3.1. Phần cứng và sơ đồ kết nối](#31-phần-cứng-và-sơ-đồ-kết-nối)
  - [3.2. Firmware trên thiết bị](#32-firmware-trên-thiết-bị)
  - [3.3. Truyền thông giữa các thiết bị](#33-truyền-thông-giữa-các-thiết-bị)
  - [3.4. IoT Gateway](#34-iot-gateway)
  - [3.5. Trí tuệ nhân tạo](#35-trí-tuệ-nhân-tạo)
  - [3.6. Nền tảng CoreIOT](#36-nền-tảng-coreiot)
  - [3.7. Các tính năng nâng cao](#37-các-tính-năng-nâng-cao)
- [CHƯƠNG 4. ĐO ĐẠC VÀ THỬ NGHIỆM HỆ THỐNG](#chương-4-đo-đạc-và-thử-nghiệm-hệ-thống)
  - [4.1. Môi trường và kịch bản thử nghiệm](#41-môi-trường-và-kịch-bản-thử-nghiệm)
  - [4.2. Kết quả đo đạc](#42-kết-quả-đo-đạc)
  - [4.3. Đánh giá](#43-đánh-giá)
- [CHƯƠNG 5. KẾT LUẬN VÀ HƯỚNG MỞ RỘNG](#chương-5-kết-luận-và-hướng-mở-rộng)
  - [5.1. Kết quả đạt được](#51-kết-quả-đạt-được)
  - [5.2. Hạn chế](#52-hạn-chế)
  - [5.3. Hướng mở rộng](#53-hướng-mở-rộng)
- [CHƯƠNG 6. HƯỚNG DẪN SỬ DỤNG MÃ NGUỒN](#chương-6-hướng-dẫn-sử-dụng-mã-nguồn)
  - [6.1. Đường dẫn và cấu trúc thư mục](#61-đường-dẫn-và-cấu-trúc-thư-mục)
  - [6.2. Yêu cầu môi trường](#62-yêu-cầu-môi-trường)
  - [6.3. Cài đặt và cấu hình](#63-cài-đặt-và-cấu-hình)
  - [6.4. Biên dịch, nạp và vận hành](#64-biên-dịch-nạp-và-vận-hành)
- [TÀI LIỆU THAM KHẢO](#tài-liệu-tham-khảo)
- [PHỤ LỤC](#phụ-lục)

---

# DANH MỤC TỪ VIẾT TẮT

| Từ viết tắt | Ý nghĩa |
| :--- | :--- |
| **AIoT** | Artificial Intelligence of Things (Trí tuệ nhân tạo vạn vật) |
| **AP / STA** | Access Point / Station (Chế độ điểm phát / máy trạm Wi-Fi) |
| **API** | Application Programming Interface (Giao diện lập trình ứng dụng) |
| **ARQ** | Automatic Repeat reQuest (Cơ chế yêu cầu gửi lại tự động) |
| **BLE** | Bluetooth Low Energy |
| **CNN** | Convolutional Neural Network (Mạng nơ-ron tích chập) |
| **CRC** | Cyclic Redundancy Check (Mã kiểm tra dư thừa vòng) |
| **CSV** | Comma-Separated Values (Định dạng bảng dữ liệu phân tách bằng dấu phẩy) |
| **DHCP** | Dynamic Host Configuration Protocol (Giao thức cấp phát IP động) |
| **FSM** | Finite State Machine (Máy trạng thái hữu hạn) |
| **GPIO** | General-Purpose Input/Output (Chân vào/ra đa năng) |
| **HTTP** | Hypertext Transfer Protocol |
| **I2C** | Inter-Integrated Circuit |
| **IoT** | Internet of Things (Internet vạn vật) |
| **IR** | Infrared (Hồng ngoại) |
| **ISR** | Interrupt Service Routine (Trình phục vụ ngắt) |
| **JSON** | JavaScript Object Notation |
| **LAN** | Local Area Network (Mạng cục bộ) |
| **LWT** | Last Will and Testament (Bản tin di chúc của giao thức MQTT) |
| **MAC** | Media Access Control (Địa chỉ vật lý thiết bị mạng) |
| **MLP** | Multi-Layer Perceptron (Mạng nơ-ron đa tầng) |
| **MQTT** | Message Queuing Telemetry Transport |
| **NVS** | Non-Volatile Storage (Bộ nhớ không bay hơi trên Flash ESP32) |
| **OPI / QIO** | Octal Peripheral Interface / Quad I/O (Giao tiếp bộ nhớ PSRAM / Flash) |
| **OTA** | Over-The-Air (Cập nhật firmware từ xa qua mạng) |
| **OTP** | One-Time Password (Mật khẩu dùng một lần) |
| **PSRAM** | Pseudo-Static Random-Access Memory (RAM mở rộng ngoài chip) |
| **QR** | Quick Response (Mã phản hồi nhanh hai chiều) |
| **ROI** | Region of Interest (Vùng quan tâm trên ảnh) |
| **RPC** | Remote Procedure Call (Gọi thủ tục điều khiển từ xa) |
| **RTOS** | Real-Time Operating System (Hệ điều hành thời gian thực) |
| **SMTP** | Simple Mail Transfer Protocol (Giao thức gửi thư điện tử) |
| **TBEL** | ThingsBoard Expression Language (Ngôn ngữ kịch bản trên CoreIOT/ThingsBoard) |
| **TFLM** | TensorFlow Lite for Microcontrollers |
| **TinyML** | Tiny Machine Learning (Học máy nhúng trên vi điều khiển tài nguyên thấp) |
| **TMĐT** | Thương mại điện tử |

---

# CHƯƠNG 1. GIỚI THIỆU

## 1.1. Phát biểu vấn đề

Sự bùng nổ của thương mại điện tử (TMĐT) trong những năm gần đây đã kéo theo áp lực ngày càng lớn lên khâu giao hàng chặng cuối (last-mile delivery). Theo báo cáo chính thức của Cục Thương mại điện tử và Kinh tế số (Bộ Công Thương) trong Sách trắng Thương mại điện tử Việt Nam [1], quy mô thị trường TMĐT bán lẻ Việt Nam năm 2023 đạt khoảng 20,5 tỷ USD với tốc độ tăng trưởng duy trì ở mức 20–25%/năm, đưa hàng triệu đơn hàng mỗi ngày đến các khu chung cư, ký túc xá đại học và tòa nhà văn phòng. Ở khâu giao hàng chặng cuối, nhiều nghiên cứu quốc tế chỉ ra chi phí giao nhận chặng cuối có thể chiếm từ 40% đến hơn 50% tổng chi phí logistics, trong đó tỷ lệ giao hàng thất bại ngay lần đầu (first-attempt delivery failure) do người nhận vắng mặt là nguyên nhân gây lãng phí thời gian, nhiên liệu và phát sinh khiếu nại nhiều nhất [2].

Tại Việt Nam, các nghiên cứu thực tiễn gần đây khẳng định mô hình tủ giao nhận hàng thông minh (Smart Parcel Locker) là giải pháp tất yếu cho bài toán logistics đô thị. Theo Đào Minh Thu [3], tại các khu chung cư cao cấp và đô thị nén ở Hà Nội, TP. Hồ Chí Minh với mật độ cư dân cao và hệ thống kiểm soát an ninh đa lớp, bưu tá tốn nhiều thời gian chờ đợi hoặc phải quay đầu giao lại nhiều lần; bài viết nhấn mạnh nhu cầu cấp thiết phải trang bị camera giám sát và hệ thống lưu trữ bằng chứng số nhằm minh bạch hóa quá trình giao – nhận khi xảy ra tranh chấp. Tương tự, khảo sát định lượng bằng mô hình PLS-SEM của Bùi Thị Thu và Nguyễn Đức Dương [4] đối với nhóm sinh viên tại các cụm đại học cho thấy bốn yếu tố gồm *sự tiện lợi, bảo mật quyền riêng tư, độ tin cậy* và *chất lượng dịch vụ* giúp giảm đáng kể chi phí giao dịch cảm nhận, qua đó thúc đẩy ý định sử dụng tủ nhận hàng tự động. Trên phương diện quy hoạch và kinh tế vận hành, Deutsch và Golany [5] chứng minh mạng lưới tủ giao nhận giúp cân bằng chi phí hạ tầng với sự thuận tiện của người nhận để giải quyết bài toán chặng cuối, trong khi Seghezzi và cộng sự mô hình hóa cho thấy tủ giao nhận giúp cắt giảm rõ rệt chi phí giao hàng tại các khu vực đô thị mật độ cao so với giao tận cửa truyền thống.

Tuy nhiên, tại đa số khu ký túc xá, chung cư và tòa nhà làm việc ở Việt Nam hiện nay, khi người nhận bận học hoặc đi làm, bưu tá vẫn phải để hàng tại quầy lễ tân hoặc khu vực gửi đồ không giám sát. Cách làm này tồn tại bốn bất cập rõ rệt:
1. **Nguy cơ thất lạc và lấy nhầm hàng:** Hàng hóa không có cơ chế khóa và xác thực người nhận bằng mã dùng một lần (OTP), dễ bị thất lạc hoặc lấy nhầm.
2. **Tranh chấp tình trạng kiện hàng khi giao nhận:** Khi người nhận mở hàng phát hiện hộp bị móp méo, rách vỡ, rất khó xác định hư hại xảy ra *trước* hay *sau* thời điểm bưu tá đặt hàng vào điểm nhận do không có ảnh bằng chứng và đánh giá tự động ngay tại thời điểm ký gửi.
3. **Thiếu cảnh báo an ninh và quản trị tập trung:** Không phát hiện được hành vi cạy phá tủ (tamper), dò mã trái phép, hay bưu kiện nằm lưu kho quá hạn gây chiếm dụng ngăn tủ.
4. **Phụ thuộc hoàn toàn vào kết nối Internet liên tục:** Nhiều hệ thống khóa thông minh thương mại bị tê liệt hoàn toàn khi mạng Internet chập chờn hoặc mất điện đột ngột.

Từ thực tiễn đó, nhu cầu xây dựng một **hệ thống Tủ giao nhận hàng thông minh AIoT (Smart Parcel Locker)** có khả năng kiểm định ngoại quan kiện hàng tự động ngay tại biên (Edge AI), xác thực vận đơn bằng mã QR, cấp mã OTP an toàn, đồng thời duy trì hoạt động chốt khóa và giám sát cảm biến tin cậy cả khi mất mạng Internet là hoàn toàn cấp thiết và giàu tính ứng dụng.

## 1.2. Các giải pháp liên quan

Hiện nay đã có nhiều sản phẩm thương mại và công trình nghiên cứu liên quan đến tủ giao nhận hàng thông minh và kiểm định kiện hàng bằng thị giác máy tính:

1. **Hệ thống tủ khóa thương mại Amazon Hub Locker [6]:** Giải pháp phổ biến toàn cầu cho phép bưu tá quét mã vạch đơn hàng để mở ngăn tủ phù hợp, hệ thống tự động gửi mã nhận hàng qua ứng dụng/email cho khách hàng. Ưu điểm là quy trình khép kín, độ tin cậy công nghiệp cao; tuy nhiên hệ thống tập trung vào khâu lưu giữ và xác thực mã lấy hàng, chưa tích hợp kiểm định ngoại quan hư hại kiện hàng (hộp móp/rách) bằng Edge AI bên trong từng ngăn tủ, đồng thời chi phí đầu tư và đóng kín hệ sinh thái cao.
2. **Các hệ thống tủ giao nhận thông minh tại Việt Nam (Viettel Post Smart Locker, iLogic, SantaPocket) [7]:** Cho phép gửi và nhận bưu kiện không tiếp xúc 24/7 tại chung cư, siêu thị và trường học bằng ứng dụng di động và mã QR/OTP. Điểm mạnh là phù hợp hạ tầng nội địa và hỗ trợ đa đơn vị vận chuyển; tuy nhiên các tủ này chủ yếu xác nhận trạng thái đóng/mở cửa bằng công tắc hành trình, chưa có cảm biến kép đo chiều cao/hiện diện vật thể kết hợp AI nhận diện hộp hư hại ngay trong ngăn tủ để phân biệt trách nhiệm hàng dễ vỡ/hàng thường.
3. **Các hệ thống Smart Locker IoT trong nghiên cứu học thuật (LockerSwarm, Ooi & Tan, Do & Nguyen) [8], [9], [10]:** Sa-ngiampak và cộng sự [8] đề xuất *LockerSwarm* phục vụ chia sẻ quyền truy cập tủ trong đô thị thông minh; Ooi và Tan [9] phát triển tủ giao nhận mô-đun giao tiếp MQTT tránh nghẽn kết nối; gần đây, Do và Nguyen [10] kết hợp MQTT với mô hình học máy trong hệ thống tủ giao nhận chặng cuối. Dù vậy, các nghiên cứu này chủ yếu tập trung vào quản lý mở khóa và dự báo/phân tích dữ liệu ở tầng máy chủ, chưa triển khai mô hình **TinyML** chạy trực tiếp bên trong từng ngăn tủ để kiểm định móp méo kèm ảnh bằng chứng, cũng như chưa tích hợp truyền thông dự phòng **ESP-NOW** tại biên và bộ đệm ngoại tuyến khi mất Internet.
4. **Hệ thống phát hiện hư hại bưu kiện bằng thị giác máy tính trên Cloud/Server [11]:** Sử dụng các mạng học sâu (CNN / Few-shot Learning) chạy trên máy chủ có GPU để đánh giá chất lượng và phân loại thùng carton nguyên vẹn hay móp méo trong kho vận. Độ chính xác cao nhưng yêu cầu tài nguyên tính toán lớn hoặc băng thông truyền ảnh liên tục lên máy chủ, chi phí phần cứng đắt đỏ và không phù hợp để nhúng trực tiếp vào từng tủ giao nhận phân tán.

| Tiêu chí so sánh | Amazon Hub / Smart Locker thương mại [6], [7] | Nghiên cứu IoT Smart Locker [8]–[10] | AI kiểm định kho vận trên Server [11] | **Hệ thống nhóm đề xuất (AIoT Smart Parcel Locker)** |
| :--- | :---: | :---: | :---: | :---: |
| Xác thực gửi/nhận (QR + OTP) | Có | Có (chủ yếu OTP/App) | Không | **Có (QR vận đơn + OTP 6 số băm SHA-256)** |
| Kiểm định ngoại quan kiện hàng | Không | Không | Có (trên Server GPU) | **Có (TinyML MobileNetV2 INT8 chạy ngay trên ESP32-S3-CAM)** |
| Phân loại chính sách hàng dễ vỡ (`fragile`) | Không | Không | Không | **Có (Từ chối nếu dễ vỡ; nhận có cảnh báo + ảnh bằng chứng nếu hàng thường)** |
| Chống mất mạng Internet / nội bộ | Phụ thuộc Cloud | Phụ thuộc mạng Cloud/LAN | Phụ thuộc LAN/Cloud | **ESP-NOW tại biên + SQLite Offline Buffer trên PC Gateway** |
| Giám sát đa thiết bị, RuleChain & OTA | Độc quyền nhà sản xuất | Hiếm hỗ trợ đầy đủ | Không | **Chuẩn CoreIOT Gateway API (`T15`), RuleChain `R1–R5` (`T12`), OTA 2 node (`T14`)** |
| Nhật ký sự kiện kèm ảnh bằng chứng | Giới hạn nội bộ | Không | Một phần | **Dashboard Event Recorder thiết kế riêng (`N06`) lưu 10 loại sự kiện + ảnh** |

**Khoảng trống đề tài hướng đến:** Kết hợp sức mạnh suy luận cục bộ **TinyML** ngay trên vi điều khiển chi phí thấp (ESP32-S3-CAM), truyền thông biên độ trễ thấp không cần Router (**ESP-NOW**) với kiến trúc **IoT Gateway cục bộ** (hỗ trợ đọc QR, Kiosk, bộ đệm ngoại tuyến, Event Recorder) và nền tảng **CoreIOT** để tạo thành một giải pháp tủ giao nhận khép kín, minh bạch bằng chứng, an toàn khi mất mạng và có thể bảo trì từ xa qua OTA.

## 1.3. Mục tiêu đề tài

**Mục tiêu tổng quát:** Thiết kế, chế tạo và kiểm chứng thành công một nguyên mẫu hoàn chỉnh **Tủ giao nhận hàng thông minh AIoT (1 ngăn tủ)** gồm 2 thiết bị biên (`LOCKER_NODE` và `LOCKER_CAM`), 1 IoT Gateway cục bộ trên PC và nền tảng giám sát đám mây CoreIOT, đáp ứng trọn vẹn chu trình gửi hàng – kiểm định AI – lưu kho – cảnh báo an ninh – nhận hàng bằng OTP.

**Các mục tiêu cụ thể, đo lường được (sẽ được kiểm chứng ở Chương 4):**
1. **Độ chính xác mô hình TinyML (`T04`, `T05`):** Phân loại 3 lớp (`EMPTY`, `BOX_OK`, `BOX_DAMAGED`) chạy định dạng INT8 trên ESP32-S3-CAM đạt độ chính xác trên tập kiểm thử **`> 85%`** (mục tiêu kỳ vọng **`≥ 90%`**), kích thước mô hình gọn dưới `1 MB` Flash, thời gian suy luận trên thiết bị **`< 2.0 giây`** mỗi khung hình.
2. **Độ tin cậy giao tiếp biên ESP-NOW (`T06`):** Tỉ lệ mất gói sau cơ chế truyền lại Stop-and-Wait ARQ **`< 1%`** trong phạm vi lắp đặt tủ (`1–5 m`), độ trễ vòng khứ hồi (RTT) trung bình **`< 30 ms`**.
3. **Độ chính xác cảm biến phát hiện hiện diện:** Sai số đo chiều cao bưu kiện bằng HC-SR04 (sau lọc trung vị 5 mẫu) **`≤ ±10 mm`** trong dải `20–250 mm`, kết hợp cảm biến hồng ngoại IR LM393 nhận diện được kiện hàng dẹt `< 20 mm` với thời gian chống rung `2.0 giây`.
4. **Độ trễ điều khiển từ xa (RPC):** Thời gian từ lúc bấm lệnh trên CoreIOT Dashboard (`T11`, `T15`) qua Gateway (`T08`) tới lúc động cơ chốt cửa trên `LOCKER_NODE` bắt đầu quay đạt **`< 2.0 giây`** trong điều kiện mạng ổn định.
5. **Tỉ lệ đọc mã QR vận đơn (`T09`):** Đạt **`≥ 90%`** trong điều kiện ánh sáng phòng tiêu chuẩn với mã QR in rõ nét.
6. **Khả năng chịu lỗi khi mất kết nối:** Khi mất Internet, PC Gateway tự động lưu đệm 100% telemetry/sự kiện vào SQLite và gửi bù thành công sau khi có mạng lại; khi mất nhịp tim CAM quá `10 giây`, `LOCKER_NODE` tự động khóa chốt an toàn và kích hoạt cảnh báo.
7. **Bảo trì từ xa bằng OTA (`T14`):** Cập nhật thành công firmware từ xa qua CoreIOT/HTTP server cho cả `LOCKER_NODE` (Tasmota) và `LOCKER_CAM` (ESP32-S3-CAM) mà không cần cắm cáp nạp trực tiếp.

## 1.4. Đề xuất tính năng hệ thống

Toàn bộ yêu cầu nghiệp vụ của hệ thống được cụ thể hóa thành **10 tính năng định danh từ `F01` đến `F10`** trong Bảng 1.1 để làm cơ sở thiết kế ở Chương 2 và kiểm chứng ở Chương 4, Chương 5.

**Bảng 1.1. Danh sách tính năng của hệ thống**

| Mã | Mô tả tính năng | Thiết bị thực hiện | Mức ưu tiên |
| :---: | :--- | :--- | :---: |
| **F01** | **Đo chiều cao và phát hiện hiện diện kiện hàng trong tủ:** Lấy mẫu HC-SR04 và IR LM393 mỗi `100 ms`, lọc trung vị 5 mẫu, chốt trạng thái `present = (IR == 1) \|\| (height_mm > 20)` khi ổn định liên tục `≥ 2000 ms`, hiển thị trạng thái bằng 8 LED WS2812B và phát còi báo động. | `LOCKER_NODE` (Yolo UNO) | Bắt buộc |
| **F02** | **Điều khiển đóng/mở chốt cửa an toàn và bảo vệ mất liên lạc:** Điều khiển động cơ bước 28BYJ-48 xoay `90°` (`1024` nửa bước, không chặn vòng lặp, tự ngắt điện cuộn dây khi dừng); tự động khóa chốt, nháy LED tím và phát cảnh báo `CAM_HEARTBEAT_LOST` nếu mất nhịp tim ESP-NOW từ CAM quá `10 giây`. | `LOCKER_NODE` (Tasmota + Berry) | Bắt buộc |
| **F03** | **Truyền thông trực tiếp tại biên giữa hai vi điều khiển:** Trao đổi gói tin nhị phân `11 byte` qua ESP-NOW (kênh `6`) có mã kiểm lỗi `CRC-8`, cơ chế `seq` + `MSG_ACK` (chờ `50 ms`, gửi lại tối đa 3 lần), chống thực thi lặp và tự học địa chỉ MAC đối phương, hoạt động độc lập cả khi mất Router. | `LOCKER_NODE` ⇄ `LOCKER_CAM` | Bắt buộc |
| **F04** | **Kiểm định ngoại quan kiện hàng bằng TinyML và quản lý FSM tủ:** Chạy mô hình MobileNetV2 INT8 trên vùng ROI từ camera OV3660 để phân loại `EMPTY / BOX_OK / BOX_DAMAGED` (thử lại tối đa 3 lần khi độ tin cậy `< 0.70`); quản lý máy trạng thái 7 trạng thái lưu bền vững trong NVS, áp dụng chính sách *nhận có điều kiện* theo thuộc tính `fragile`. | `LOCKER_CAM` (ESP32-S3-CAM) | Bắt buộc |
| **F05** | **Webserver cục bộ cấu hình và chẩn đoán trên thiết bị:** Cung cấp giao diện web trực tiếp trên `LOCKER_CAM` (cổng `80`) để xem ảnh live `/capture`, căn khung vùng quan tâm `/roi`, xem trước/thu thập ảnh `/dataset`, kiểm thử phân loại `/classify`, cấu hình Wi-Fi (`/wifi`), MQTT (`/mqtt`), theo dõi thống kê ESP-NOW (`/espnow`) và nạp thử cục bộ. | `LOCKER_CAM` | Bắt buộc |
| **F06** | **Xác thực mã QR vận đơn và lưu ảnh bằng chứng:** Quét mã QR đơn hàng bằng webcam trên Kiosk (hoặc ảnh `/capture` từ CAM) qua OpenCV/`pyzbar`, đối chiếu trạng thái `PENDING` trong CSDL SQLite, mở tủ gửi hàng kèm thuộc tính `fragile` và lưu ảnh bằng chứng vào thư mục `gateway/evidence/`. | PC Gateway (`qr_reader.py`, `qr_service.py`) | Bắt buộc |
| **F07** | **Giao diện Kiosk người dùng, quản lý OTP bảo mật và gửi Email:** Cung cấp giao diện Kiosk Streamlit (cổng `8501`) phục vụ Shipper gửi hàng và Khách hàng nhập OTP 6 số (băm SHA-256 kèm salt, cấu hình hạn sử dụng, khóa tạm `60 giây` sau 3 lần nhập sai, hỗ trợ yêu cầu cấp lại OTP) và tự động gửi Email SMTP (Gmail cổng `465`). | PC Gateway (`kiosk.py`, `otp.py`, `notifier.py`, `db.py`) | Bắt buộc |
| **F08** | **Đồng bộ IoT Gateway hai chiều với CoreIOT và lưu đệm ngoại tuyến:** Gom dữ liệu từ Mosquitto LAN (`LOCKER_NODE`, `LOCKER_CAM`), ánh xạ thành 3 thiết bị logic (`LOCKER_01`, `LOCKER_NODE`, `LOCKER_CAM`) gửi lên CoreIOT qua MQTT Gateway API (`v1/gateway/*`), nhận 12 loại lệnh RPC phân phối xuống thiết bị biên, và lưu đệm SQLite (`offline_buffer.db`) gửi bù khi mất Internet. | PC Gateway (`gateway_bridge.py`, `coreiot_client.py`, `offline_buffer.py`) | Bắt buộc |
| **F09** | **Giám sát, cảnh báo thông minh và cập nhật firmware OTA từ xa trên CoreIOT:** Cung cấp Dashboard giám sát & nút điều khiển RPC (`dashboard.json`); vận hành RuleChain 5 luật `R1–R5` (`rulechain.json`) sinh Alarm/Notification cho hàng móp, giao hàng thành công, quá hạn lưu tủ, phá tủ và mất kết nối; cập nhật firmware OTA cho cả hai node. | CoreIOT + PC Gateway (`ota_server.py`) + 2 Node | Bắt buộc |
| **F10** | **Bảng điều khiển Quản trị & Nhật ký sự kiện thiết kế riêng (Event Recorder):** Tự động phát hiện và ghi nhận 10 loại sự kiện nghiệp vụ & an ninh (`DEPOSIT`, `PICKUP`, `DAMAGED`, `QR_MISMATCH`, `TAMPER`, `OTP_BRUTEFORCE`, `OTP_REISSUE_REQ`, `OTP_REISSUE`, `OVERDUE`, `DEVICE_OFFLINE`) kèm ảnh bằng chứng, bộ lọc đa chiều, thẻ KPI, quản trị đơn hàng/cấp lại OTP và xuất CSV. | PC Gateway (`events.py`, cổng `8502`) | Mở rộng (`N06`) |

## 1.5. Phạm vi và giới hạn

Để đảm bảo hoàn thành trọn vẹn toàn bộ chuỗi công nghệ từ phần cứng nhúng, Edge AI đến Gateway và Cloud trong khuôn khổ một học kỳ của môn học, đề tài xác định rõ phạm vi và giới hạn sau:
* **Quy mô cơ khí:** Xây dựng nguyên mẫu **1 ngăn tủ** (`bay_id = 1`) sử dụng khung mô hình thử nghiệm trong phòng thí nghiệm với cơ cấu chốt xoay động cơ bước 28BYJ-48 (chưa triển khai tủ thép công nghiệp nhiều ngăn và khóa chốt solenoid 12V chịu lực cao).
* **Nguồn điện và kết nối:** Các node và PC Gateway sử dụng nguồn cấp lưới điện 5V/USB (chưa tích hợp bộ lưu điện UPS/pin dự phòng và mô-đun 4G/LTE).
* **Bài toán AI:** Mô hình TinyML tập trung phân loại 3 trạng thái ngoại quan cơ bản (`EMPTY`, `BOX_OK`, `BOX_DAMAGED`) dựa trên ảnh xám `96×96` trong vùng ROI cố định dưới nguồn chiếu sáng hỗ trợ từ dải LED bên trong tủ; chưa mở rộng sang nhận diện loại hàng hóa bên trong hộp hay phát hiện hàng ướt/chất lỏng.
* **Tích hợp nghiệp vụ:** Danh sách đơn hàng vận đơn (`orders`) được quản lý trong CSDL SQLite cục bộ có hỗ trợ thêm mới từ trang Quản trị (chưa kết nối trực tiếp API thương mại của các đơn vị giao vận bên ngoài như GHN, GHTK hay sàn TMĐT).

## 1.6. Cấu trúc báo cáo

Phần còn lại của báo cáo được tổ chức thành 5 chương cùng tài liệu tham khảo và phụ lục. **Chương 2** trình bày phân tích kiến trúc tổng thể, phân rã chức năng, lựa chọn công nghệ theo 5 lớp và bảng ánh xạ tính năng – yếu tố công nghệ. **Chương 3** đi sâu vào phần hiện thực chi tiết từ đấu nối phần cứng, firmware trên hai vi điều khiển, giao thức ESP-NOW, IoT Gateway, quy trình huấn luyện – triển khai AI, nền tảng CoreIOT cho tới giao diện Event Recorder nâng cao. **Chương 4** trình bày môi trường, kịch bản thử nghiệm, kết quả đo đạc thực tế cùng phân tích các sự cố phát sinh và cách khắc phục. **Chương 5** tổng kết các kết quả đạt được so với mục tiêu, chỉ ra các hạn chế trung thực và đề xuất hướng mở rộng. Cuối cùng, **Chương 6** cung cấp hướng dẫn chi tiết cách cài đặt, cấu hình, biên dịch và vận hành mã nguồn đồng bộ với kho GitHub của nhóm.

---

# CHƯƠNG 2. PHÂN TÍCH HỆ THỐNG

## 2.1. Kiến trúc tổng thể

Hệ thống áp dụng **mô hình kiến trúc kết hợp (Hybrid Edge + Local IoT Gateway)**:
1. **Tại biên (Edge Layer):** Hai vi điều khiển `LOCKER_NODE` (Yolo UNO) và `LOCKER_CAM` (ESP32-S3-CAM) giao tiếp trực tiếp với nhau qua sóng vô tuyến **ESP-NOW** để đảm bảo độ trễ thấp (`~5–20 ms`), độ tin cậy cao và duy trì vòng lặp cảm biến – suy luận AI – chốt khóa ngay cả khi mất mạng Wi-Fi/Router. Trong đó, máy trạng thái FSM trên `LOCKER_CAM` đóng vai trò **nguồn sự thật duy nhất (Single Source of Truth)** điều phối mọi hành động đóng/mở chốt của tủ.
2. **Tại tầng cục bộ (Local IoT Gateway Layer):** Máy tính Gateway (PC/Laptop) chạy Broker **Mosquitto MQTT** nội bộ, cầu nối Python (`gateway_bridge.py`), dịch vụ AI đọc QR, ứng dụng Kiosk & Event Recorder, đồng thời đồng bộ hai chiều với **CoreIOT Gateway** qua giao thức MQTT Gateway API (`v1/gateway/*`).

**Lý do lựa chọn mô hình qua IoT Gateway thay vì kết nối thiết bị trực tiếp lên Cloud:**
* **Giảm tải cho vi điều khiển biên:** `LOCKER_NODE` và `LOCKER_CAM` chỉ cần kết nối MQTT không mã hóa TLS trong mạng LAN nội bộ, tránh tốn RAM/CPU cho bắt tay TLS tới Cloud trong khi `LOCKER_CAM` đang chạy suy luận TinyML và WebServer.
* **Khả năng chịu lỗi khi mất Internet:** PC Gateway sở hữu bộ đệm ngoại tuyến SQLite (`offline_buffer.db`) giúp lưu trữ toàn bộ sự kiện, ảnh bằng chứng và cho phép Kiosk vẫn xác thực OTP cục bộ khi rớt Internet.
* **Tổng hợp ngữ nghĩa & mở rộng dễ dàng:** Gateway hợp nhất dữ liệu vật lý từ `LOCKER_NODE` (chiều cao, IR, chốt) và `LOCKER_CAM` (trạng thái FSM, kết quả AI) thành thiết bị nghiệp vụ `LOCKER_01`, đồng thời quản lý tập trung các thiết bị con trên một thực thể Gateway duy nhất trên CoreIOT (`T15`).

```text
+---------------------------------------------------------------------------------------------------+
|                                   TẦNG ĐÁM MÂY (COREIOT CLOUD)                                    |
|  +-----------------------+    +-------------------------+    +---------------------------------+  |
|  |  Dashboard (T11)      |    | RuleChain R1-R5 (T12)   |    | OTA Packages & Alarms (T13,T14) |  |
|  |  (3 Devices:          |    | - R1: Box Damaged       |    | - Notification & Email Alert    |  |
|  |   LOCKER_01,          |    | - R2: Package Delivered |    | - FW Version Tracking           |  |
|  |   LOCKER_NODE,        |    | - R3: Overdue           |    |                                 |  |
|  |   LOCKER_CAM)         |    | - R4: Tamper / R5: Off  |    |                                 |  |
|  +-----------+-----------+    +------------+------------+    +----------------+----------------+  |
+--------------|-----------------------------|----------------------------------|-------------------+
               |   Telemetry / Attributes (Upstream)  ^   |  RPC Commands / OTA (Downstream)
               |   MQTT Gateway API: v1/gateway/*     |   v  app.coreiot.io:1883
+--------------|--------------------------------------+---|-----------------------------------------+
|              |                  TẦNG IOT GATEWAY CỤC BỘ (PC / LAPTOP)                             |
|  +-----------v------------------------------------------v-----------+   +----------------------+  |
|  |              Gateway Bridge (T08, T15)                           |   | HTTP OTA Server :8000|  |
|  |  gateway_bridge.py + coreiot_client.py + offline_buffer.py (SQL) |   | (T14 cho Tasmota)    |  |
|  +------------------+-----------------------------+-----------------+   +----------+-----------+  |
|                     | MQTT LAN (1883, Auth)       | SQLite (locker.db)             | HTTP GET     |
|  +------------------v------------------+  +-------v-----------------------------+  | (.bin)       |
|  | Eclipse Mosquitto 2.0.15 (Docker)   |  | Ứng dụng cục bộ & AI trên Gateway   |  |              |
|  | - tele/locker_node/*, cmnd/...      |  | - Kiosk UI :8501 (T10) + OTP/SMTP   |  |              |
|  | - local/locker_cam/state & cmd      |  | - Event Recorder UI :8502 (N06)     |  |              |
|  +--------+-------------------+--------+  | - AI QR Reader: OpenCV+pyzbar (T09) |  |              |
|           |                   |           +-----------------+-------------------+  |              |
+-----------|-------------------|-----------------------------|----------------------|--------------+
            | MQTT LAN          | MQTT LAN                    | HTTP GET /capture    | HTTP OTA
            | (Wi-Fi 2.4 GHz)   | (Wi-Fi 2.4 GHz)             | (Port 80, ảnh JPEG)  |
+-----------v----------+        |        +--------------------v-------------------+  |
|     LOCKER_CAM       |        |        |              LOCKER_NODE               |<-+
|  (ESP32-S3-CAM N16R8)|<=======+=======>|       (OhStem Yolo UNO ESP32-S3)       |
|                      |   ESP-NOW (T06) |         Tasmota32-S3 + Berry           |
| - Camera OV3660      |  (11B, CRC-8,   | - HC-SR04 (GPIO 7/8) + IR (GPIO 5)     |
| - TinyML CNN (T04)   |   ACK, Kênh 6)  | - Stepper 28BYJ-48 + ULN2003 (Chốt)    |
| - FSM 7 trạng thái   |                 | - 8x WS2812B LED (GPIO 17)             |
| - WebServer :80 (T07)|                 | - Buzzer 5V qua 2SC1815 (GPIO 18)      |
+----------------------+                 +----------------------------------------+
```

*Hình 2.1. Sơ đồ kiến trúc tổng thể hệ thống Tủ giao nhận hàng thông minh AIoT.*

## 2.2. Phân rã chức năng

Các tính năng `F01–F10` ở Mục 1.4 được phân rã theo 6 nhóm chức năng con chuẩn của hệ thống IoT (Thu thập – Xử lý – Truyền thông – Lưu trữ – Hiển thị – Điều khiển) như thể hiện ở Hình 2.2.

```text
HỆ THỐNG TỦ GIAO NHẬN HÀNG THÔNG MINH AIOT
├── 1. Thu thập dữ liệu (Sensing & Capture)
│   ├── [F01] Đo khoảng cách siêu âm HC-SR04 (10 Hz) & phát hiện vật cản hồng ngoại IR LM393
│   ├── [F04] Chụp khung hình lòng tủ OV3660 (SVGA 800x600) và cắt vùng ROI
│   └── [F06] Thu ảnh vận đơn từ webcam Kiosk hoặc HTTP /capture trên LOCKER_CAM
│
├── 2. Xử lý thông minh & Nghiệp vụ (Processing & AI)
│   ├── [F01] Lọc trung vị trượt 5 mẫu (median5) và chống rung trạng thái 2000 ms
│   ├── [F04] Tiền xử lý ảnh img2feat (96x96 xám) & suy luận TinyML MobileNetV2 INT8 (T04, T05)
│   ├── [F04] Máy trạng thái hữu hạn 7 trạng thái (FSM) & logic nhận hàng có điều kiện (fragile)
│   ├── [F06] Phát hiện và giải mã mã QR vận đơn bằng OpenCV / pyzbar trên Gateway (T09)
│   ├── [F07] Sinh OTP 6 chữ số ngẫu nhiên mật mã học, băm SHA-256 + salt, khóa chống dò mã
│   └── [F09] Thực thi 5 luật thông minh R1-R5 trên CoreIOT RuleChain (T12)
│
├── 3. Truyền thông & Đồng bộ (Communication)
│   ├── [F03] Liên kết biên ESP-NOW 11 byte: CRC-8, Stop-and-Wait ARQ, Heartbeat, Auto-MAC (T06)
│   ├── [F08] Giao tiếp nội bộ MQTT LAN có xác thực (Mosquitto) & HTTP REST (/capture, OTA)
│   └── [F08] Đồng bộ hai chiều CoreIOT MQTT Gateway API v1/gateway/* (T08, T15)
│
├── 4. Lưu trữ bền vững (Storage & Persistence)
│   ├── [F04/F05] Lưu cấu hình Wi-Fi, MQTT, khung ROI và trạng thái FSM vào Flash NVS
│   ├── [F07/F10] Lưu đơn hàng, trạng thái tủ, mã OTP băm và nhật ký sự kiện vào SQLite (locker.db)
│   ├── [F06/F10] Lưu ảnh bằng chứng giao nhận/cảnh báo JPEG cục bộ (gateway/evidence/)
│   └── [F08] Lưu đệm telemetry & sự kiện khi mất Internet vào SQLite (offline_buffer.db)
│
├── 5. Hiển thị & Cảnh báo (Presentation & Alerting)
│   ├── [F01/F02] Chỉ thị trực quan 8 LED WS2812B & còi Buzzer 5V tại tủ
│   ├── [F05] Webserver cục bộ trên LOCKER_CAM (T07)
│   ├── [F07] Giao diện Kiosk người dùng Streamlit cổng 8501 (T10) & Email SMTP (T13)
│   ├── [F09] CoreIOT Dashboard giám sát/điều khiển (T11) & CoreIOT Alarms (T13)
│   └── [F10] Giao diện Quản trị & Event Recorder cổng 8502 thiết kế riêng (N06)
│
└── 6. Điều khiển chấp hành & Bảo trì (Actuation & Maintenance)
    ├── [F02] Điều khiển chốt cửa 28BYJ-48 không chặn (90 độ, ngắt cuộn dây) & Watchdog Berry
    ├── [F08/F09] Phân phối 12 lệnh RPC điều khiển từ CoreIOT / Kiosk / Admin tới thiết bị biên
    └── [F09] Cập nhật firmware OTA từ xa cho cả LOCKER_NODE và LOCKER_CAM (T14)
```

*Hình 2.2. Sơ đồ phân rã chức năng của hệ thống.*

## 2.3. Phân lớp tính năng

### 2.3.1. Lớp cảm biến

* **Yêu cầu:** Phát hiện tin cậy sự có mặt của cả kiện hàng kích thước thông thường lẫn phong bì/hộp mỏng sát đáy tủ; đo được chiều cao tương đối của kiện hàng; chụp được ảnh rõ nét toàn bộ mặt trên kiện hàng để AI kiểm định.
* **Phương án công nghệ và lý do lựa chọn:**
  * *Phát hiện hiện diện & chiều cao:* Cân nhắc giữa cảm biến cân tải trọng (Loadcell HX711), cảm biến khoảng cách laser I2C (VL53L0X — `T01`), cảm biến công nghiệp RS485 (`T02`) và bộ đôi **HC-SR04 + IR LM393 (GPIO)**. Nhóm lựa chọn **HC-SR04 (gắn trần tủ hướng xuống) kết hợp IR LM393 (gắn sát đáy tủ)** vì: (1) chi phí thấp, phổ biến, dễ thay thế; (2) khắc phục điểm mù lẫn nhau — HC-SR04 đo tốt chiều cao kiện hàng `> 20 mm` nhưng dễ bỏ sót gói hàng dẹt, trong khi IR LM393 bắt chính xác vật cản mỏng ngay sát mặt sàn; (3) khoảng cách lắp đặt trong lòng tủ `< 30 cm` không cần giao tiếp Modbus RS485 (`T02`). Vì lý do kỹ thuật này, nhóm chủ động không sử dụng các mục `T01`, `T02`, `T03` thuộc Nhóm 1.
  * *Tần suất lấy mẫu và xử lý nhiễu:* Lấy mẫu ở chu kỳ **`100 ms` (`10 Hz`)** nhằm tuân thủ khuyến nghị khoảng nghỉ tối thiểu `60 ms` của datasheet HC-SR04 để tránh dội âm trong hộp tủ kín, kết hợp bộ lọc trung vị trượt 5 mẫu (`median5`) và bộ lọc chống rung thời gian **`2000 ms`** trước khi chốt thay đổi trạng thái.
  * *Cảm biến hình ảnh:* Sử dụng cảm biến **OV3660** tích hợp trên ESP32-S3-CAM chụp độ phân giải SVGA (`800×600`, RGB888/JPEG) cho bài toán TinyML và ảnh bằng chứng; đồng thời sử dụng **Webcam tích hợp trên PC Kiosk** để quét mã QR vận đơn ở mặt ngoài tủ, tách biệt rõ góc nhìn trong tủ và ngoài tủ.

### 2.3.2. Lớp giao tiếp

* **Giao tiếp biên giữa hai thiết bị (`LOCKER_NODE` ⇄ `LOCKER_CAM`):**
  * So sánh các phương án: UART có dây (phức tạp đi dây giữa cụm cảm biến đáy và cụm camera nóc, dễ nhiễu), BLE (`T03` — yêu cầu quá trình quảng bá/ghép cặp và tiêu tốn RAM đáng kể trên ESP32-S3 đang chạy Wi-Fi + TFLM), Wi-Fi MQTT qua Router (tê liệt nếu mất Router), và **ESP-NOW (`T06`)**.
  * **Phương án chọn:** **ESP-NOW** [12] truyền trực tiếp từ MAC sang MAC trên băng tần `2.4 GHz` (kênh cố định `ESPNOW_CHANNEL = 6`), không cần Router trung gian, độ trễ truyền một chiều chỉ vài mili-giây và dùng chung phần cứng radio với Wi-Fi STA. Để khắc phục đặc tính không đảm bảo thứ tự ở tầng vật lý, nhóm tự thiết kế tầng giao vận gọn nhẹ trong `common/protocol.h` với cấu trúc gói tin `11 byte` nén chặt (`__attribute__((packed))`), mã kiểm lỗi **`CRC-8`** (đa thức `0x07`), số thứ tự **`seq`**, gói xác nhận **`MSG_ACK`** (Stop-and-Wait ARQ, timeout `50 ms`, gửi lại tối đa 3 lần) và gói **`MSG_HEARTBEAT`** chu kỳ `2 giây`.
* **Giao tiếp mạng cục bộ (Thiết bị biên ⇄ PC Gateway):**
  * **MQTT LAN (TCP cổng `1883`):** Qua Broker **Eclipse Mosquitto 2.0.15** bắt buộc xác thực tên đăng nhập/mật khẩu (`allow_anonymous false`). Sử dụng cơ chế **LWT (Last Will and Testament)** trên `tele/locker_node/LWT` để phát hiện tức thời thiết bị mất nguồn.
  * **HTTP REST (TCP cổng `80` và `8000`):** Dùng HTTP `GET /capture` (cổng `80` trên CAM) để truyền ảnh JPEG dung lượng vài chục KB tránh nghẽn kênh điều khiển MQTT; dùng HTTP cổng `8000` trên PC Gateway (`ota_server.py`) phục vụ file `.bin` cập nhật OTA cho Tasmota.
* **Cấu trúc Topic MQTT và Payload JSON chính:**

| Chiều truyền | Topic MQTT | Cấu trúc JSON tiêu biểu |
| :--- | :--- | :--- |
| `LOCKER_NODE` → Gateway | `tele/locker_node/SENSOR` | `{"Locker":{"Height":125.4,"Ir":1,"Present":1,"Latch":0,"CamHbMs":420}}` |
| `LOCKER_NODE` → Gateway | `tele/locker_node/ALERT` | `{"alert":"CAM_HEARTBEAT_LOST","cam_hb_ms":11200}` |
| Gateway → `LOCKER_NODE` | `cmnd/locker_node/<CMD>` | `Latch 0`, `OtaUrl http://<IP>:8000/...`, `Upgrade 1`, `Buzzer 5,3,2` |
| `LOCKER_CAM` → Gateway | `local/locker_cam/state` | `{"state":"OCCUPIED","box_class":"BOX_OK","ai_conf":0.94,"fragile":false,"damaged_warning":false,"tracking":"SPX001","ip":"192.168.1.11"}` |
| Gateway → `LOCKER_CAM` | `local/locker_cam/cmd` | `{"cmd":"reserveLocker","tracking":"SPX001","fragile":true}` / `{"cmd":"unlockLocker"}` / `{"cmd":"resetLocker"}` |
| PC Gateway ⇄ CoreIOT | `v1/gateway/telemetry`, `v1/gateway/attributes`, `v1/gateway/rpc` | `{"LOCKER_01":[{"ts":...,"values":{"state":"OCCUPIED","height_mm":125.4}}]}` |

### 2.3.3. Lớp IoT Gateway

* **Nền tảng phần cứng:** PC/Laptop chạy Windows (hỗ trợ đầy đủ chạy trên Raspberry Pi/Linux do mã nguồn thuần Python và Docker).
* **Kiến trúc phần mềm 4 trụ cột:**
  1. **Tổng hợp và phân phối (`T08`):** `gateway_bridge.py` đăng ký lắng nghe cả `LOCKER_NODE` và `LOCKER_CAM` trên Mosquitto LAN, tổng hợp thành bản ghi thống nhất cho `LOCKER_01`, ghi nhận sự kiện vào `locker.db`, và phân phối lệnh RPC từ Cloud/Kiosk xuống đúng thiết bị đích.
  2. **Đồng bộ CoreIOT Gateway (`T15`):** `coreiot_client.py` sử dụng một Access Token duy nhất của thiết bị kiểu *Gateway* trên CoreIOT (`LOCKER_GATEWAY`) để tự động kết nối (`v1/gateway/connect`) và quản lý đồng bộ 3 thiết bị con: `LOCKER_01` (nghiệp vụ tủ), `LOCKER_NODE` (phần cứng cảm biến/chấp hành) và `LOCKER_CAM` (camera/AI/OTA) [13]. Khi mất Internet, `offline_buffer.py` lưu toàn bộ gói tin vào `offline_buffer.db` và tự động đẩy bù (flush) theo thứ tự FIFO ngay khi kết nối phục hồi.
  3. **Giao diện cục bộ (`T10`):** Ứng dụng web Kiosk xây dựng bằng **Streamlit** (`kiosk.py`, cổng `8501`) giúp Shipper quét QR gửi hàng và Khách hàng nhập OTP lấy hàng ngay tại tủ.
  4. **Trí tuệ nhân tạo trên Gateway (`T09`) & Event Recorder (`N06`):** Dịch vụ `qr_service.py` chạy song song để phát hiện mã QR và lưu bằng chứng; giao diện `events.py` (cổng `8502`) giám sát và ghi nhận sự kiện thời gian thực.

### 2.3.4. Lớp trí tuệ nhân tạo

Hệ thống triển khai **kiến trúc AI phân tầng (2 tầng AI bổ trợ cho nhau)**:
* **Tầng 1 — TinyML trên thiết bị biên (`T04`, `T05`):** Giải quyết bài toán phân loại ngoại quan kiện hàng thành 3 lớp (`EMPTY`, `BOX_OK`, `BOX_DAMAGED`). Chạy trực tiếp trên chip ESP32-S3-CAM nhờ thư viện **TensorFlow Lite for Microcontrollers (TFLM)** kết hợp tập lệnh tối ưu **ESP-NN** [14]. Dữ liệu đầu vào là ảnh xám `96×96` cắt từ vùng ROI; đầu ra là xác suất 3 lớp và độ tin cậy `confidence`. Nhờ chạy ngay tại biên, hệ thống vẫn kiểm định được hàng ngay cả khi mạng LAN chậm và tránh gửi liên tục ảnh thô lên Cloud.
* **Tầng 2 — Thị giác máy tính trên IoT Gateway (`T09`):** Giải quyết bài toán phát hiện và giải mã mã QR vận đơn (`qr_reader.py`, `qr_service.py`). Sử dụng **OpenCV** (`QRCodeDetector` kèm tiền xử lý cân bằng độ tương phản/nhị phân hóa thích nghi) kết hợp thư viện **`pyzbar`** (tùy chọn tăng độ nhạy khi mã nghiêng/mờ) chạy trên PC Gateway để đọc mã vận đơn từ webcam Kiosk hoặc ảnh chụp `/capture`, đối chiếu CSDL và gửi kết quả xác thực kèm ảnh bằng chứng lên hệ thống.

### 2.3.5. Lớp ứng dụng và nền tảng CoreIOT

* **Giám sát và điều khiển từ xa (`T11`):** Cấu hình thực thể Gateway và 3 thiết bị con trên nền tảng **CoreIOT (ThingsBoard)** (`app.coreiot.io`); xây dựng Dashboard từ template (`coreiot/dashboard.json`) gồm 4 widget chính: thẻ trạng thái thuộc tính/telemetry trực quan, biểu đồ chuỗi thời gian chiều cao bưu kiện và độ tin cậy AI, bảng danh sách cảnh báo (Alarms), và các nút điều khiển RPC (`unlockLocker`, `resetLocker`, `otaUpgrade`...).
* **Tự động hóa thông minh (`T12`) và cảnh báo (`T13`):** Thiết kế RuleChain riêng (`coreiot/rulechain.json`) gồm 5 nhánh luật `R1–R5` sử dụng các node lọc `TbMsgTypeFilterNode`, `TbJsFilterNode` (ngôn ngữ TBEL), chuyển đổi thực thể nguồn `TbChangeOriginatorNode` và tạo cảnh báo `TbCreateAlarmNode`, kết hợp cơ chế gửi Email thông báo tức thời qua Gmail SMTP (SSL cổng `465`).
* **Cập nhật firmware OTA (`T14`):** Hỗ trợ đồng bộ cả 2 loại nền tảng firmware trong cùng hệ thống: (1) Cập nhật OTA cho `LOCKER_NODE` (Tasmota) thông qua lệnh RPC `otaUpgrade` từ CoreIOT điều khiển tải `.bin` từ `ota_server.py`; (2) Cập nhật OTA cho `LOCKER_CAM` thông qua tính năng **OTA Packages** gốc của CoreIOT (`fw_title`, `fw_version`, cập nhật trạng thái `fw_state`).
* **Ứng dụng nâng cao thiết kế riêng (`N06`):** Dashboard quản trị và Event Recorder (`gateway/app/events.py`, cổng `8502`) theo dõi xuyên suốt 10 loại sự kiện, lưu kèm ảnh bằng chứng, hiển thị KPI và cho phép thao tác xử lý sự cố (cấp lại OTP, mở khóa khẩn cấp, xuất CSV).

## 2.4. Ánh xạ tính năng – yếu tố công nghệ

Bảng 2.1 liên kết chặt chẽ từng tính năng đề xuất ở Chương 1 với các yếu tố công nghệ đăng ký chấm điểm ở Bảng A và Bảng B.

**Bảng 2.1. Ánh xạ tính năng với các yếu tố công nghệ**

| Tính năng | Mô tả ngắn | Mã công nghệ | Thiết bị / Thành phần |
| :---: | :--- | :---: | :--- |
| **F01** | Đo chiều cao HC-SR04 (median5), phát hiện IR LM393, đèn WS2812B & còi báo | `T06`, `T08` | `LOCKER_NODE` → `LOCKER_CAM` → Gateway |
| **F02** | Điều khiển chốt bước 28BYJ-48 không chặn & Watchdog Berry mất CAM | `T06`, `T12`, `T13` | `LOCKER_NODE` (Tasmota + Berry) → CoreIOT |
| **F03** | Truyền thông trực tiếp ESP-NOW 11 byte, CRC-8, ACK, Heartbeat, Auto-MAC | `T06` | `LOCKER_NODE` ⇄ `LOCKER_CAM` |
| **F04** | Phân loại hộp TinyML MobileNetV2 INT8, bộ công cụ train/export & FSM 7 trạng thái | `T04`, `T05` | `LOCKER_CAM` + công cụ `ML/` & `collect_dataset.py` |
| **F05** | Webserver tự hiện thực trên ESP32-S3-CAM (`/`, `/roi`, `/dataset`, `/wifi`...) | `T07` | `LOCKER_CAM` |
| **F06** | AI phát hiện & đọc QR vận đơn từ camera, lưu ảnh bằng chứng | `T09`, `N06` | PC Gateway (`qr_reader.py`, `qr_service.py`) |
| **F07** | Giao diện Kiosk gửi/nhận hàng, OTP SHA-256, chống dò mã & Email SMTP | `T10`, `T13` | PC Gateway (`kiosk.py`, `otp.py`, `notifier.py`) |
| **F08** | Tổng hợp dữ liệu LAN, đồng bộ 2 chiều CoreIOT Gateway API & đệm SQLite offline | `T08`, `T15` | PC Gateway (`gateway_bridge.py`, `coreiot_client.py`, `offline_buffer.py`) |
| **F09** | Dashboard CoreIOT, RuleChain `R1–R5`, Alarm/Notification & cập nhật OTA 2 node | `T11`, `T12`, `T13`, `T14` | CoreIOT Cloud + `ota_server.py` + `LOCKER_NODE` + `LOCKER_CAM` |
| **F10** | Bảng quản trị & Event Recorder tự động ghi nhận 10 loại sự kiện kèm ảnh & CSV | `N06`, `T10` | PC Gateway (`events.py`, `db.py`) |

## 2.5. Công nghệ mới

Ngoài các yếu tố công nghệ chính trong danh sách `T01–T15` và `N01–N07`, hệ thống tích hợp các công nghệ bổ trợ hiện đại nhằm nâng cao độ ổn định, khả năng bảo trì và tốc độ phát triển:

1. **Nền tảng Tasmota32-S3 tùy biến kết hợp ngôn ngữ kịch bản Berry [15]:** Tasmota cung cấp sẵn tầng Wi-Fi, MQTT, Web UI, trình điều khiển LED WS2812B/Buzzer và OTA chuẩn công nghiệp, cho phép nhóm tập trung viết driver chuyên biệt (`xdrv_120_locker.ino`) thông qua cơ chế hook `Xdrv120`. Ngôn ngữ kịch bản nhúng **Berry** chạy trên hệ thống file LittleFS cho phép viết trình canh chừng (watchdog) `autoexec.be` có thể chỉnh sửa trực tuyến qua web mà không cần biên dịch lại mã C++.
2. **Hệ điều hành thời gian thực FreeRTOS đa nhân trên ESP32-S3 [12]:** Trên `LOCKER_CAM`, nhóm tách biệt rạch ròi các tác vụ mạng/HTTP/ESP-NOW ở `Core 0` và tác vụ suy luận AI/FSM ở `Core 1`, sử dụng `Queue`, `Semaphore` và `Mutex` để loại trừ xung đột tài nguyên (race condition) khi chụp ảnh song song với yêu cầu HTTP từ Gateway.
3. **Container hóa Broker cục bộ bằng Docker (Eclipse Mosquitto 2.0.15):** Đóng gói Broker MQTT cục bộ vào container Docker kèm tệp cấu hình mật khẩu băm PBKDF2-SHA512 giúp việc triển khai đồng nhất trên mọi máy tính chạy Gateway và tự khởi động lại khi gặp sự cố (`restart: unless-stopped`).
4. **Cơ sở dữ liệu nhúng SQLite & Khung giao diện web Streamlit:** Sử dụng SQLite cho cả lưu trữ nghiệp vụ (`locker.db`) lẫn hàng đợi ngoại tuyến (`offline_buffer.db`) giúp hệ thống gọn nhẹ, không phụ thuộc dịch vụ CSDL rời; kết hợp Streamlit để nhanh chóng xây dựng giao diện Kiosk (`T10`) và Dashboard Event Recorder (`N06`) có tính tương tác thời gian thực.

## 2.6. Danh sách thiết bị phần cứng

**Bảng 2.2. Danh sách thiết bị phần cứng**

| STT | Thiết bị / Linh kiện | Giao tiếp | SL | Vai trò trong hệ thống |
| :---: | :--- | :--- | :---: | :--- |
| 1 | **OhStem Yolo UNO (ESP32-S3)** *(Dual-core 240 MHz, Flash 8 MB, PSRAM 8 MB)* | Wi-Fi, ESP-NOW, GPIO | 1 | Thiết bị biên `LOCKER_NODE` chạy Tasmota32-S3: đọc cảm biến, điều khiển chốt cửa, LED và còi báo động. |
| 2 | **ESP32-S3-CAM N16R8 + Camera OV3660** *(16 MB Flash QIO, 8 MB PSRAM OPI)* | Wi-Fi, ESP-NOW, DVP/SCCB | 1 | Thiết bị biên `LOCKER_CAM`: chụp ảnh trong tủ, chạy mô hình TinyML, quản lý FSM tủ và Webserver cục bộ. |
| 3 | **Cảm biến siêu âm HC-SR04** | GPIO (TRIG / ECHO 5V qua cầu phân áp) | 1 | Gắn trần tủ đo khoảng cách đến mặt trên kiện hàng để tính chiều cao `height_mm`. |
| 4 | **Cảm biến vật cản hồng ngoại IR LM393** | GPIO Digital (`DO`, 3.3V) | 1 | Gắn sát đáy tủ phát hiện gói hàng mỏng/dẹt có chiều cao `< 20 mm`. |
| 5 | **Động cơ bước 28BYJ-48 (5V) + Mạch công suất ULN2003** | GPIO 4 dây (`IN1–IN4`) | 1 | Cơ cấu chấp hành đóng/mở chốt cửa tủ (xoay góc `90°`, tự khóa nhờ hộp số giảm tốc). |
| 6 | **Thanh 8 LED RGB địa chỉ WS2812B** | 1-wire Digital (`DIN`) | 1 | Chỉ thị trực quan trạng thái tủ và chiếu sáng trắng (LED 3–6) hỗ trợ camera chụp ảnh trong tủ tối. |
| 7 | **Còi Buzzer 5V + Transistor NPN `2SC1815` + Điện trở `1 kΩ`** | GPIO (kích dẫn transistor) | 1 | Phát âm báo khi có cảnh báo phá tủ (`TAMPER`), từ chối hàng móp (`REJECTED`) hoặc xác nhận thao tác. |
| 8 | **Điện trở cầu phân áp (`1 kΩ` và `2 kΩ`), dây cắm & mạch thử nghiệm (breadboard)** | Analog / Nguồn | 1 bộ | Hạ mức logic chân `ECHO` HC-SR04 từ `5V` xuống `~3.3V` bảo vệ chân GPIO ESP32-S3. |
| 9 | **PC / Laptop (có tích hợp Webcam) & Router Wi-Fi 2.4 GHz** | Wi-Fi LAN, USB/Camera | 1 bộ | Chạy IoT Gateway (Mosquitto, Bridge, AI QR, Kiosk, Event Recorder) và kết nối Internet lên CoreIOT. |
| 10 | **Mô hình khung tủ giao nhận 1 ngăn & Nguồn cấp 5V ổn định** | Cơ khí / Nguồn DC 5V | 1 bộ | Lắp đặt đồng bộ các cảm biến, camera trần, chốt khóa và tạo vùng chụp ROI ổn định. |

---

# CHƯƠNG 3. HIỆN THỰC HỆ THỐNG

## 3.1. Phần cứng và sơ đồ kết nối

Hệ thống phần cứng được bố trí gọn gàng trên mô hình tủ 1 ngăn với hai cụm mạch chính:
* **Cụm `LOCKER_NODE` (Yolo UNO ESP32-S3):** Đấu nối các cảm biến và cơ cấu chấp hành theo Bảng 3.1. Trong thiết kế phần cứng, nhóm áp dụng bốn quy tắc an toàn mạch quan trọng:
  1. **Bảo vệ chân `ECHO` của HC-SR04:** Vì HC-SR04 cấp nguồn `5V` xuất mức cao `5V` ở chân `ECHO` trong khi chân GPIO ESP32-S3 chỉ chịu tối đa `3.3V`, tín hiệu `ECHO` bắt buộc đi qua **cầu phân áp điện trở `1 kΩ` (nối tiếp từ `ECHO` vào `D5`) và `2 kΩ` (từ `D5` xuống `GND`)**, đưa điện áp ngõ vào về $5 \times \frac{2}{1 + 2} \approx 3,33\text{ V}$.
  2. **Tránh chân strapping khi khởi động:** Chân `IN3` của mạch ULN2003 được chuyển sang **`D3` (`GPIO 6`)** thay vì `A2` (`GPIO 3`) nhằm tránh xung đột trạng thái boot/JTAG của chip ESP32-S3.
  3. **Mạch khuếch đại dòng cho Buzzer 5V:** Dùng transistor NPN **`2SC1815`** (nhìn vào **mặt phẳng chữ**, thứ tự chân từ trái sang phải là **`E – C – B`**): chân `D9` (`GPIO 18`) nối qua điện trở hạn dòng **`1 kΩ`** vào cực `B`, cực `E` nối `GND`, cực `C` nối cực âm (`-`) Buzzer, cực dương (`+`) Buzzer nối `5V`. Thiết kế này ngăn dòng kích còi làm sụt áp hoặc hỏng chân GPIO.
  4. **Giới hạn công suất LED và cách ly nguồn:** Thanh 8 LED WS2812B được giới hạn độ sáng `Dimmer <= 30%` để không vượt dòng nguồn `5V` khi hoạt động đồng thời với động cơ bước; tất cả linh kiện dùng chung một điểm nối đất (`GND` chung).

**Bảng 3.1. Bảng đấu nối phần cứng trên `LOCKER_NODE` (OhStem Yolo UNO)**

| Linh kiện | Chân linh kiện | Chân trên Yolo UNO | Ghi chú kỹ thuật |
| :--- | :--- | :--- | :--- |
| **IR LM393** | `VCC` / `GND` / `DO` | `3.3V` / `GND` / `D2` (`GPIO 5`) | Cấp nguồn `3.3V` để mức logic `DO` không vượt quá `3.3V`; đọc trực tiếp bằng `digitalRead()`. |
| **HC-SR04** | `VCC` / `GND` / `TRIG` / `ECHO` | `5V` / `GND` / `D4` (`GPIO 7`) / `D5` (`GPIO 8`) | `ECHO` qua cầu phân áp `1 kΩ / 2 kΩ` về `D5`; gắn trên trần tủ hướng thẳng xuống sàn. |
| **28BYJ-48 + ULN2003** | `+` / `-` / `IN1, IN2, IN3, IN4` | `5V` / `GND` / `A0` (`GPIO 1`), `A1` (`GPIO 2`), `D3` (`GPIO 6`), `A3` (`GPIO 4`) | Điều khiển chế độ nửa bước (half-step), ngắt toàn bộ 4 cuộn dây ngay khi quay xong. |
| **8 LED WS2812B** | `5V` / `GND` / `DIN` | `5V` / `GND` / `D8` (`GPIO 17`) | Đúng chiều mũi tên dữ liệu; LED 3–6 dùng làm đèn chiếu sáng hỗ trợ chụp ảnh AI. |
| **Buzzer 5V** | Qua `2SC1815` (`E–C–B`) + `1 kΩ` | `D9` (`GPIO 18`) | Nếu dùng còi thụ động (passive), bật `SetOption111 1` trên Tasmota để phát xung PWM tần số âm thanh. |

* **Cụm `LOCKER_CAM` (ESP32-S3-CAM N16R8 + OV3660):** Lắp cố định tại nóc tủ hướng thẳng xuống sàn tủ để toàn bộ đáy tủ nằm gọn trong khung nhìn SVGA (`800×600`). Mạch sử dụng 2 LED tích hợp sẵn trên bo (`GPIO 2` và RGB `GPIO 48`) để báo trạng thái kết nối Wi-Fi/AP/FSM và nút nhấn `BOOT` (`GPIO 0`, giữ 3 giây để xóa cấu hình Wi-Fi về chế độ AP). Mạch được cấp nguồn `5V` có dòng tối thiểu `1 A` để tránh sụt áp gây reset brownout hoặc treo cảm biến camera OV3660 khi phát sóng Wi-Fi và chụp ảnh đồng thời.

> `[Chèn ảnh chụp thực tế sơ đồ mạch đấu nối Yolo UNO, mô hình khung tủ 1 ngăn và vị trí lắp đặt camera OV3660 / HC-SR04 / chốt cửa tại đây]`
>
> **Hình 3.1.** *Sơ đồ đấu nối và hình ảnh phần cứng thực tế của mô hình tủ giao nhận hàng (`LOCKER_NODE` và `LOCKER_CAM`).*

## 3.2. Firmware trên thiết bị

### 3.2.1. Node `LOCKER_NODE` — OhStem Yolo UNO chạy Tasmota32-S3 tùy biến (`T06`, `T14`)

Thay vì viết lại toàn bộ ngăn xếp mạng, nhóm tùy biến nền tảng **Tasmota32-S3** (biên dịch bằng PlatformIO môi trường `[env:tasmota32s3-locker]`, `board = esp32s3-qio_opi`) kết hợp một **Driver C++ tự viết (`firmware/node_tasmota/xdrv_120_locker.ino`)** và kịch bản **Berry (`firmware/node_tasmota/berry/autoexec.be`)**.

* **Cấu hình biên dịch (`user_config_override.h`):** Kích hoạt `#define USE_LOCKER_DRV`, `USE_WS2812`, `USE_BUZZER`, `USE_BERRY` và chủ động tắt `#undef USE_SR04`, `#undef USE_AHT2x` để driver tự viết toàn quyền kiểm soát cảm biến siêu âm mà không xung đột chân GPIO với lõi Tasmota.
* **Lập lịch hợp tác (Cooperative Scheduling) và chống tranh chấp đa nhân:**
  Trên ESP32-S3, toàn bộ vòng lặp Tasmota (`WebServerLoop`, `MqttLoop`, `Xdrv120`) chạy tuần tự trong `loopTask` trên **`Core 1`**, trong khi `Task Wi-Fi` của ESP-IDF chạy ngầm trên **`Core 0`** để bắt gói sóng ESP-NOW. Khi nhận được gói ESP-NOW, hàm callback `LockerEspNow::on_recv()` (chạy trên `Core 0`) **không gọi trực tiếp lệnh Tasmota** (tránh Race Condition trên bộ nhớ dùng chung) mà chỉ sao chép 11 byte dữ liệu và địa chỉ MAC nguồn vào hàng đợi FreeRTOS `s_rx_queue` rồi thoát ngay (`< 5 µs`). Trên `Core 1`, hàm `LockerEvery50ms()` (gắn vào hook `FUNC_EVERY_50_MSECOND`) đọc hàng đợi `s_rx_queue`, xác thực `CRC-8` và thực thi lệnh an toàn.
* **Điều khiển chấp hành và cảm biến không chặn (Non-blocking):**
  * **Động cơ bước 28BYJ-48 (`LockerLoop` gắn vào `FUNC_LOOP`):** Để xoay góc `90°` (`1024` nửa bước, `1.8 ms/bước`, tổng thời gian `~1.84 giây`), driver so sánh `micros() - s_last_step_us >= 1800` để nhích đúng 1 bước rồi trả CPU ngay cho Tasmota mà không dùng `delay()`. Khi đến vị trí đích (`s_current_step == s_target_step`), hàm `stepper_release()` hạ cả 4 chân điều khiển xuống `LOW` nhằm tiết kiệm dòng và chống nóng cuộn dây.
  * **Đo khoảng cách HC-SR04 & IR (`LockerEvery50ms`):** Mỗi `100 ms` phát 1 xung `pulseIn(ECHO, HIGH, 6000)` (timeout tối đa `6 ms`), ghi vào bộ đệm vòng 5 mẫu `s_dist_buf[5]`, tính `median5()` để lọc gai nhiễu và quy đổi sang chiều cao kiện hàng `height_mm`. Trạng thái hiện diện `present = (ir == 1) || (height_mm > 20)` chỉ được chốt và bật cờ `changed = 1` khi giữ ổn định liên tục `≥ 2000 ms`.
  * **Các lệnh Tasmota mở rộng tự định nghĩa:** `Latch 0|1` (đóng/mở chốt trực tiếp để kiểm thử/OTA/Berry), `LockerCalib` (hiệu chuẩn khoảng cách sàn rỗng `empty_dist_mm`), và xuất telemetry JSON qua `FUNC_JSON_APPEND` dưới khóa `"Locker": {"Height":..., "Ir":..., "Present":..., "Latch":..., "CamHbMs":...}`.

```cpp
// Trích đoạn kiến trúc Non-blocking trong firmware/node_tasmota/xdrv_120_locker.ino
void LockerLoop(void) {
  if (s_current_step == s_target_step) return;
  uint32_t now = micros();
  if ((uint32_t)(now - s_last_step_us) < STEP_INTERVAL_US) return; // 1800 us / half-step
  s_last_step_us = now;
  s_current_step += (s_target_step > s_current_step) ? 1 : -1;
  stepper_write_phase(s_current_step & 7);
  if (s_current_step == s_target_step) stepper_release(); // Ngắt điện cuộn dây chống nóng
}
```

* **Watchdog độc lập bằng Berry Script (`berry/autoexec.be`):** Đăng ký lịch chạy `tasmota.add_cron("*/2 * * * * *", ...)` mỗi 2 giây đọc trực tiếp `tasmota.read_sensors()`. Nếu `Locker.CamHbMs > 10000` (mất nhịp tim ESP-NOW từ CAM quá 10 giây), kịch bản tự động thực thi `tasmota.cmd("Latch 0")` để khóa chốt an toàn, nhấp nháy thanh LED màu tím (`800080` ↔ `180018`) và publish bản tin `"CAM_HEARTBEAT_LOST"` lên `tele/locker_node/ALERT`; khi CAM hồi phục (`CamHbMs <= 10000`), tự động khôi phục đèn và gửi `"CAM_HEARTBEAT_RESTORED"`.

### 3.2.2. Node `LOCKER_CAM` — ESP32-S3-CAM chạy FreeRTOS & TinyML (`T04`, `T06`, `T07`, `T14`)

Firmware trên `LOCKER_CAM` (`firmware/cam_edge/`) được phát triển bằng **PlatformIO** (`platform = espressif32@6.11.0`, `framework = arduino`, bảng phân vùng `default_16MB.csv` có 2 phân vùng app `app0/app1` phục vụ OTA, bật `8 MB OPI PSRAM`).

* **Kiến trúc đa nhiệm FreeRTOS 2 nhân (`src/main.cpp`):** Sau khi khởi tạo phần cứng trong `setup()`, hệ thống tạo 6 task chuyên biệt và gọi `vTaskDelete(nullptr)` trong `loop()` để giải phóng hoàn toàn `loopTask` mặc định:

| Nhân CPU | Tên Task | Vai trò chính |
| :---: | :--- | :--- |
| **Core 0** *(Hệ thống)* | `Task Wi-Fi` *(ESP-IDF)* | Quản lý thu phát 2.4 GHz, kích hoạt callback `on_recv()` ESP-NOW. |
| **Core 0** *(Mạng/UI)* | `task_web` | Phục vụ WebServer HTTP cổng `80` (`web_server.cpp`). |
| **Core 0** *(Mạng)* | `task_espnow_tx` | Gửi lệnh hàng đợi sang `LOCKER_NODE`, chờ `MSG_ACK` (`50 ms`), gửi lại tối đa 3 lần, phát `HEARTBEAT` mỗi 2 giây. |
| **Core 0** *(Mạng)* | `task_net` | Duy trì Wi-Fi STA / tự động bật-tắt AP tạm khi mất Router, vòng lặp MQTT LAN & tiến trình OTA. |
| **Core 0** *(I/O)* | `task_led` & `task_button` | Điều khiển LED chỉ thị trạng thái và đọc nút `BOOT` (giữ 3 giây để reset Wi-Fi). |
| **Core 1** *(Nghiệp vụ & AI)* | `task_fsm_ai` | Đọc gói `node_pkt_t` từ `espnow_link_rx_queue()`, vận hành máy trạng thái `bay_fsm` và chạy suy luận TinyML (`tinyml.cpp`). |

  Tài nguyên phần cứng dùng chung được bảo vệ bằng hai khóa Mutex: `s_cam_mutex` (trong `camera.cpp`) đồng bộ truy cập cảm biến OV3660 giữa `task_web` và `task_fsm_ai`, và `s_fsm_mutex` (trong `bay_fsm.cpp`) bảo vệ bản chụp trạng thái tủ `FsmSnapshot`.

* **Máy trạng thái tủ 7 trạng thái (`src/bay_fsm.cpp`) và cơ chế nhận có điều kiện:**
  Trạng thái tủ được lưu bền vững vào bộ nhớ **NVS** (`Preferences`) để khôi phục đúng trạng thái sau khi mất điện:
  1. `EMPTY` → Nhận lệnh `reserveLocker(tracking, fragile)` → mở chốt sang **`OPEN_DEPOSIT`** (hết giờ `60 giây` không đặt hàng sẽ tự khóa về `EMPTY`).
  2. `OPEN_DEPOSIT` → `LOCKER_NODE` báo `present == 1` ổn định 2 giây → chuyển sang **`VERIFYING`**: bật LED trắng chiếu sáng (LED 3–6), chụp ảnh vùng ROI, chạy suy luận TinyML (thử lại tối đa 3 lần nếu `confidence < 0.70`, timeout tổng `30 giây`).
  3. **Chính sách nhận có điều kiện theo thuộc tính `fragile`:**
     * Kết quả `BOX_OK` (`conf ≥ 0.70`): khóa chốt, chuyển sang **`OCCUPIED`**, báo Gateway cấp OTP gửi người nhận.
     * Kết quả `BOX_DAMAGED` và **`fragile = true`** (hàng dễ vỡ): chuyển sang **`REJECTED`**, giữ chốt mở và kêu còi báo Shipper lấy lại hàng.
     * Kết quả `BOX_DAMAGED` và **`fragile = false`** (hàng thông thường): vẫn khóa chốt nhận hàng (**`OCCUPIED`**) để không làm gián đoạn giao vận, đồng thời bật cờ **`damaged_warning = true`** để Gateway lưu ảnh bằng chứng và gửi cảnh báo kèm ảnh đến người nhận và Ban Quản Lý.
  4. `OCCUPIED` → Nhận lệnh `unlockLocker` (khi khách nhập đúng OTP trên Kiosk hoặc quản trị mở tủ) → mở chốt sang **`OPEN_PICKUP`**; khi `present == 0` ổn định 2 giây → khóa chốt về **`EMPTY`**.
  5. **Phát hiện phá tủ (`TAMPER`):** Nếu đang ở trạng thái `OCCUPIED` (chốt đang khóa) mà `LOCKER_NODE` bất ngờ báo `present == 0` mà không có lệnh `unlockLocker`, FSM lập tức chuyển sang **`TAMPER`**, kích hoạt còi Buzzer + đèn đỏ nhấp nháy trên `LOCKER_NODE` và đẩy cảnh báo khẩn lên Gateway/CoreIOT.

* **Cơ chế tự phục hồi mạng 3 chặng (Auto-Recovery):** (1) Tự gọi `WiFi.reconnect()` mỗi 5 giây khi rớt mạng; nếu khởi động sớm hơn Router sau mất điện thì tạm phát AP `LOCKER_CAM_SETUP` ở kênh `6` và cứ 20 giây tự thử kết nối lại Router khi không có máy khách, tự tắt AP ngay khi `WL_CONNECTED`; (2) Duy trì ESP-NOW độc lập trên kênh `6` và tự học lại MAC đối phương qua broadcast `MSG_HEARTBEAT`; (3) Tự kết nối lại Mosquitto mỗi 5 giây và publish lại trạng thái FSM hiện tại từ NVS để đồng bộ.

### 3.2.3. Webserver trên thiết bị (`T07`)

Nhóm tự hiện thực toàn bộ Webserver cục bộ trên `LOCKER_CAM` (`firmware/cam_edge/src/web_server.cpp`, cổng `80`, sử dụng `<WebServer.h>` và giao diện HTML/JS lưu trong `PROGMEM` để tiết kiệm RAM) với đầy đủ các trang hiển thị, cấu hình và điều khiển tại chỗ:

| Đường dẫn (Endpoint) | Phương thức | Chức năng cục bộ |
| :--- | :---: | :--- |
| `/` | `GET` | Trang tổng quan: hiển thị trạng thái FSM, cờ `fragile`/`damaged_warning`, trạng thái MQTT, địa chỉ IP, PSRAM trống, ảnh xem trước live và bảng nút kiểm thử nhanh FSM qua ESP-NOW xuống Yolo UNO. |
| `/status` | `GET` | Trả JSON trạng thái toàn diện của `LOCKER_CAM` (FSM, Wi-Fi, MQTT, PSRAM, độ phân giải khung hình, tọa độ ROI). |
| `/capture` & `/capture?roi=1` | `GET` | Chụp ảnh JPEG trực tiếp từ OV3660 (toàn khung SVGA `800×600` hoặc ảnh đã cắt đúng vùng ROI), phục vụ xem trực tiếp, thu thập dataset và lưu bằng chứng cho Gateway. |
| `/roi` | `GET` / `POST` | Giao diện kéo-thả khung vùng quan tâm (ROI) trực tiếp trên ảnh chụp từ camera và lưu tọa độ `(x, y, w, h)` bền vững vào NVS. |
| `/dataset` & `/crop` | `GET` | Xem trước vùng ảnh ROI và ảnh tiền xử lý `96×96` đầu vào của mô hình AI để căn chỉnh ánh sáng/góc đặt hộp. |
| `/classify` & `/model` | `GET` | Chạy suy luận TinyML tức thời trên khung hình hiện tại và trả JSON kết quả phân loại, độ tin cậy, thời gian xử lý cùng thông tin phiên bản mô hình (`preproc_hash`). |
| `/espnow` | `GET` | Trả JSON thống kê thời gian thực của liên kết ESP-NOW (MAC đối phương, số gói nhận/gửi thành công/lỗi, RTT tức thời và trung bình). |
| `/wifi` & `/mqtt` | `GET` / `POST` | Biểu mẫu cấu hình Wi-Fi STA (lưu NVS, hỗ trợ khi chạy ở AP mode `192.168.4.1`) và cấu hình địa chỉ IP/tài khoản Broker Mosquitto LAN mà không cần nạp lại code. |
| `/fsm` | `POST` | Cho phép kích hoạt kiểm thử các hành động FSM (`reserve`, `unlock`, `reset`, giả lập kết quả AI/QR) trong quá trình nghiệm thu phần cứng. |

> `[Chèn ảnh chụp màn hình giao diện trang chủ /, trang căn khung /roi và JSON trả về từ /espnow của LOCKER_CAM tại đây]`
>
> **Hình 3.2.** *Giao diện Webserver cục bộ tự hiện thực trên `LOCKER_CAM` (`T07`).*

## 3.3. Truyền thông giữa các thiết bị (`T06`)

Giao thức ESP-NOW giữa `LOCKER_NODE` và `LOCKER_CAM` được chuẩn hóa duy nhất trong tệp dùng chung `common/protocol.h` để cả hai firmware biên dịch từ cùng một định nghĩa bộ nhớ:

```cpp
// Trích đoạn common/protocol.h — Cấu trúc gói tin cố định 11 byte
#define PROTO_VER        1
#define ESPNOW_CHANNEL   6
enum : uint8_t { MSG_NODE_STATUS = 1, MSG_EDGE_CMD = 2, MSG_ACK = 3, MSG_HEARTBEAT = 4 };
enum : uint8_t { CMD_LATCH = 1, CMD_LED = 2, CMD_BUZZER = 3, CMD_CALIB = 4 };
enum : uint8_t { LATCH_LOCK = 0, LATCH_OPEN = 1 };

typedef struct __attribute__((packed)) {
  uint8_t  ver, type;  // PROTO_VER, MSG_NODE_STATUS | MSG_ACK | MSG_HEARTBEAT
  uint16_t seq;        // Số thứ tự gói tăng dần (0..65535)
  uint8_t  ir_state;   // 0: không có vật, 1: hộp chạm đáy
  uint8_t  present;    // Kết quả hợp nhất IR + siêu âm (0/1)
  uint8_t  changed;    // 1 khi trạng thái vừa thay đổi ổn định 2 giây (lặp 4 gói)
  uint16_t height_mm;  // Chiều cao hộp sau lọc trung vị (mm)
  uint8_t  latch_pos;  // LATCH_LOCK (0) / LATCH_OPEN (1)
  uint8_t  crc8;       // CRC-8 (đa thức 0x07) tính trên 10 byte đầu
} node_pkt_t;          // Tổng đúng 11 byte

typedef struct __attribute__((packed)) {
  uint8_t  ver, type;  // PROTO_VER, MSG_EDGE_CMD | MSG_HEARTBEAT
  uint16_t seq;        // Số thứ tự lệnh phục vụ Stop-and-Wait ARQ
  uint8_t  cmd;        // CMD_LATCH, CMD_LED, CMD_BUZZER, CMD_CALIB
  uint8_t  arg;        // Vị trí chốt / số tiếng còi / tham số lệnh
  uint32_t rgb;        // Mã màu RGB 24-bit cho thanh LED (CMD_LED)
  uint8_t  crc8;       // CRC-8 (đa thức 0x07) tính trên 10 byte đầu
} edge_cmd_t;          // Tổng đúng 11 byte
```

* **Các cơ chế đảm bảo độ tin cậy đã hiện thực (`xdrv_120_locker.ino` & `espnow_link.cpp`):**
  1. **Tự động ghép cặp (Auto MAC Discovery):** Khi khởi động chưa biết địa chỉ MAC của nhau, cả hai mạch gửi gói `MSG_HEARTBEAT` / `MSG_NODE_STATUS` theo địa chỉ Broadcast (`FF:FF:FF:FF:FF:FF`) trên kênh cố định `6`. Ngay khi nhận gói hợp lệ đầu tiên (đúng `ver` và `crc8`), `learn_node_mac()` (trên CAM) và `process_rx_queue()` (trên Yolo UNO) trích xuất địa chỉ MAC nguồn đăng ký vào bảng peer (`esp_now_add_peer()`) và chuyển sang truyền Unicast có `ACK`.
  2. **Kiểm lỗi và truyền lại (Stop-and-Wait ARQ):** Mọi lệnh `edge_cmd_t` do `task_espnow_tx` trên CAM gửi xuống Yolo UNO đều mang số thứ tự `seq` và chờ semaphore `s_ack_sem` trong tối đa **`50 ms`**. Nếu hết thời gian chờ chưa nhận `MSG_ACK(seq)`, CAM tự động gửi lại tối đa **3 lần**.
  3. **Chống thực thi lặp lệnh (Idempotency):** Khi Yolo UNO nhận được `edge_cmd_t`, nó luôn trả `MSG_ACK(seq)` trước rồi mới so sánh `seq == s_last_rx_cmd_seq`. Nếu gói `ACK` trước đó bị mất khiến CAM gửi lại cùng `seq`, Yolo UNO không thực thi lại động cơ/còi lần thứ hai.
  4. **Bảo đảm không sót sự kiện cảm biến:** Chiều `LOCKER_NODE → LOCKER_CAM` gửi định kỳ ở tần số `5 Hz` (`200 ms/gói`); mỗi khi phát hiện sự kiện thay đổi hiện diện ổn định, Yolo UNO giữ cờ `changed = 1` trong **4 gói liên tiếp** (`~600–800 ms`) để đảm bảo CAM không bao giờ lỡ tín hiệu dù rớt 1–2 gói vô tuyến.
  5. **Ngữ cảnh Callback ESP-IDF:** Hàm callback đăng ký qua `esp_now_register_recv_cb()` thực thi trong ngữ cảnh của **Task FreeRTOS `wifi` (Core 0)** chứ không phải ngắt cứng (ISR), do đó sử dụng `xQueueSend()` và `xSemaphoreGive()` (bản thường) nhưng vẫn tuân thủ quy tắc thoát siêu nhanh, tuyệt đối không gọi `delay()` hay các hàm ghi Flash/Serial nặng bên trong callback.
* **Minh chứng vận hành thực tế trên phần cứng:** Trong phiên chạy thực tế ghi nhận qua endpoint `/espnow` của `LOCKER_CAM`, liên kết đạt `espnow_rx_ok = 10994` gói nhận liên tục từ `LOCKER_NODE`, `espnow_tx_ok = 39` lệnh điều khiển thành công, `espnow_tx_fail = 0`, với độ trễ vòng khứ hồi tức thời `espnow_rtt_ms = 7.57 ms` (trung bình `17.79 ms`).

## 3.4. IoT Gateway (`T08`, `T09`, `T10`, `T15`)

IoT Gateway chạy trên máy tính cục bộ (`gateway/`) bằng Python 3 kết hợp Docker, kết nối thông suốt giữa mạng nội bộ (LAN) và nền tảng CoreIOT:

1. **Broker MQTT LAN bảo mật (`gateway/docker-compose.yml`, `gateway/mosquitto/mosquitto.conf`):**
   Chạy ảnh `eclipse-mosquitto:2.0.15` mở cổng `1883`, tắt truy cập ẩn danh (`allow_anonymous false`) và xác thực tài khoản qua tệp `passwd` băm PBKDF2-SHA512.
2. **Cầu nối tổng hợp dữ liệu & Đồng bộ CoreIOT Gateway (`T08`, `T15`):**
   * `gateway/bridge/coreiot_client.py` thiết lập kết nối MQTT bằng Access Token của thực thể Gateway (`LOCKER_GATEWAY`) tới `app.coreiot.io:1883`, gửi `v1/gateway/connect` đăng ký 3 thiết bị logic (`LOCKER_01`, `LOCKER_NODE`, `LOCKER_CAM`) và lắng nghe lệnh điều khiển trên topic `v1/gateway/rpc`.
   * `gateway/bridge/gateway_bridge.py` gom số đo từ `tele/locker_node/SENSOR` và trạng thái từ `local/locker_cam/state`, đồng bộ hóa sang thuộc tính và telemetry của từng thiết bị trên CoreIOT, đồng thời định tuyến **12 phương thức RPC** từ CoreIOT xuống thiết bị biên tương ứng:
     * *Nhóm `LOCKER_01` / `LOCKER_CAM`:* `reserveLocker`, `unlockLocker`, `resetLocker`, `triggerCapture`, `setRoi`, `getStatus`.
     * *Nhóm `LOCKER_NODE`:* `latchOpen`, `latchClose`, `setLed`, `buzzerBeep`, `calibEmpty`, `otaUpgrade`.
   * `gateway/bridge/offline_buffer.py` duy trì hàng đợi bền vững bằng SQLite (`offline_buffer.db`): mọi bản tin telemetry/attribute bị lỗi gửi khi mất Internet được ghi vào bảng đệm cục bộ; ngay khi `on_connect` tới CoreIOT kích hoạt lại, bộ đệm tự động đẩy bù toàn bộ dữ liệu theo đúng dấu thời gian gốc (`ts`).
3. **Dịch vụ AI nhận diện QR trên Gateway (`T09`):**
   * `gateway/ai/qr_reader.py` hiện thực hàm chuẩn `read_qr(image) -> (code, ok)` kết hợp nhiều tầng tiền xử lý ảnh (ảnh gốc, ảnh xám tăng tương phản CLAHE, phóng đại vùng mã và nhị phân hóa thích nghi) chạy trên `cv2.QRCodeDetector` cùng bộ giải mã `pyzbar`.
   * `gateway/ai/qr_service.py` lắng nghe sự kiện tủ qua Mosquitto, tự động tải ảnh chụp `/capture` từ địa chỉ IP của `LOCKER_CAM`, lưu ảnh bằng chứng có gắn dấu thời gian vào `gateway/evidence/` (ví dụ `deposit_20261203_112941.jpg`), thực hiện đối chiếu mã QR (có hỗ trợ biến môi trường `QR_SKIP=1` cho kịch bản kiểm thử nhanh không cần đặt mã QR trong lòng tủ) và phản hồi kết quả xác thực lên `local/locker_cam/cmd`.
4. **Giao diện Kiosk cục bộ (`T10`), Cơ sở dữ liệu, OTP và Thông báo (`gateway/app/`):**
   * `db.py` quản lý cơ sở dữ liệu `locker.db` gồm 4 bảng quan hệ: `orders` (mã vận đơn, người nhận, `recipient_email`, cờ `fragile`, trạng thái `PENDING / IN_LOCKER / COMPLETED`), `locker_state`, `otp_records` và `events`.
   * `otp.py` sinh mã OTP 6 chữ số bằng mô-đun mật mã học `secrets`, lưu trữ dưới dạng băm **SHA-256 kèm salt ngẫu nhiên** (không lưu mã rõ vào CSDL), áp dụng hạn sử dụng cấu hình qua `OTP_VALIDITY_SEC` (mặc định `86400 giây`), tự động khóa tạm **`60 giây`** và ghi sự kiện `OTP_BRUTEFORCE` khi nhập sai quá 3 lần liên tiếp, hỗ trợ hàm `reissue_otp()` cấp lại mã mới khi người dùng yêu cầu.
   * `notifier.py` tự động gửi email thông báo chứa mã OTP, thông tin đơn hàng và cảnh báo kiện hàng móp/phá tủ thông qua **Gmail SMTP SSL (cổng `465`)**.
   * `kiosk.py` (Streamlit cổng `8501`) cung cấp giao diện cảm ứng thân thiện gồm hai luồng chính: **Shipper gửi hàng** (quét QR bằng webcam Kiosk hoặc nhập mã vận đơn, kiểm tra đơn `PENDING`, gửi lệnh mở chốt kèm cờ `fragile` và theo dõi tiến trình AI kiểm định trực tiếp) và **Khách hàng nhận hàng** (nhập OTP 6 số mở tủ lấy hàng, hoặc nhấn nút yêu cầu Ban Quản Lý cấp lại OTP khi hết hạn).

> `[Chèn ảnh chụp giao diện Kiosk Streamlit (cổng 8501) ở luồng Shipper gửi hàng và Khách hàng nhập OTP tại đây]`
>
> **Hình 3.3.** *Giao diện Kiosk cục bộ chạy trên PC Gateway (`T10`).*

## 3.5. Trí tuệ nhân tạo (`T04`, `T05`, `T09`)

### 3.5.1. Thu thập và chuẩn bị dữ liệu (`T05`)

Để đảm bảo mô hình nhận diện chính xác trong điều kiện ánh sáng và góc nhìn thực tế của lòng tủ, nhóm xây dựng trọn bộ công cụ thu thập và tiền xử lý dữ liệu đồng nhất từ Python xuống C nhúng:
1. **Công cụ thu thập dữ liệu (`gateway/tools/collect_dataset.py`):** Tự động gọi HTTP `GET /capture?roi=1` tới `LOCKER_CAM`, lưu ảnh theo từng thư mục nhãn (`EMPTY`, `BOX_OK`, `BOX_DAMAGED`) với các biến thể thực tế (hộp carton nhiều kích thước, góc xoay, độ móp/rách khác nhau dưới ánh sáng LED trong tủ).
2. **Đảm bảo tính nhất quán tuyệt đối giữa Huấn luyện và Nhúng (`ML/imgToDF.py`, `ML/procData.py`):** Thay vì viết thuật toán tiền xử lý riêng bằng OpenCV/Pillow khi huấn luyện (dễ gây sai lệch điểm ảnh so với vi điều khiển), nhóm biên dịch chính mã nguồn C của thiết bị (`firmware/cam_edge/lib/img2feat/src/img2feat.c`) thành thư viện động `ML/build/img2feat.dll` để nạp trực tiếp vào pipeline Python! Mỗi bộ tham số tiền xử lý (phiên bản v2: `locate = none`, `resize = stretch`, `standardize = none`, ảnh xám `96×96×1`) sinh ra một mã băm toàn vẹn **`preproc_hash = 0xFB8E5940`** được kiểm tra khớp chặt khi xuất model và lúc `LOCKER_CAM` khởi động.
3. **Quy mô tập dữ liệu phiên bản triển khai (`ML/data_v2/`):** Tổng cộng **`10.000` mẫu ảnh xám `96×96`** thuộc **3 lớp cân bằng** (`EMPTY`, `BOX_OK`, `BOX_DAMAGED`), được chia theo tỉ lệ `70% / 15% / 15%`:
   * Tập huấn luyện (`train.parquet`): **`7.000` mẫu** (~2.333 mẫu/lớp, trọng số lớp cân bằng `~1.00`).
   * Tập thẩm định (`valid.parquet`): **`1.500` mẫu** (`500` mẫu/lớp).
   * Tập kiểm thử độc lập (`test.parquet`): **`1.500` mẫu** (`500` mẫu/lớp).

### 3.5.2. Huấn luyện và đánh giá mô hình (`T05`)

Nhóm tiến hành thử nghiệm và cải tiến qua **3 phiên bản mô hình** trên máy trạm GPU `NVIDIA GeForce RTX 3050 6GB Laptop GPU` (`Keras 3.12.4`, backend `PyTorch 2.11.0+cu128` cho bước huấn luyện và `TensorFlow` cho bước lượng tử hóa TFLite):

* **Phiên bản 0 — MLP cơ sở (`ML/mainModel.py`, `ML/model/`):** Mạng nơ-ron đa tầng 1 lớp ẩn `64` nút trên dữ liệu 2 lớp; chỉ đạt Test Accuracy `61.0%` do mất cấu trúc không gian của vết móp trên ảnh.
* **Phiên bản 1 — CNN MobileNetV2 kết hợp cắt nền GrabCut (`ML/model_cnn/`):** Cải thiện rõ rệt lên `82.26%` (float) và `81.15%` (INT8) trên 2 lớp; tuy nhiên thuật toán GrabCut nặng không chạy giống hệt trên ESP32 và dễ sai lệch khi hộp đồng màu nền tủ.
* **Phiên bản 2 — CNN MobileNetV2 (`alpha = 0.35`) phân loại trực tiếp vùng ROI 3 lớp (`ML/cnnModel.py`, `ML/model_cnn_v2/` — bản triển khai chính thức):**
  * **Kiến trúc:** Xương sống **MobileNetV2** (`alpha = 0.35`) [16] thích ứng đầu vào 1 kênh xám `96×96×1`, theo sau là Global Average Pooling, `Dropout(0.3)` và lớp phân loại Softmax 3 lớp.
  * **Chiến lược huấn luyện 2 pha:** Pha 1 huấn luyện đầu phân loại (`head`) trong `10 epoch` (`lr = 1e-3`, `batch = 64`); Pha 2 mở khóa tinh chỉnh toàn mạng (`fine-tune`) tối đa `60 epoch` (`lr = 1e-4`, dừng sớm `patience = 12`). Mô hình đạt hội tụ tối ưu tại **`epoch 27`** (dừng sớm ở epoch 39, tổng thời gian huấn luyện **`847 giây`** ≈ `14.1 phút`) với `Valid Accuracy = 91.27%`, `Valid Macro-F1 = 91.27%`.
  * **Lượng tử hóa lai chọn lọc (Selective Float Retention INT8):** Khi lượng tử hóa sang TFLite INT8 cho vi điều khiển, script xuất (`ML/cnnModel.py`) tự động đo sai số `rmse/scale` trên từng tầng và **giữ nguyên kiểu `float32` cho đúng 2 tầng nhạy cảm nhất** (`expanded_conv_depthwise_relu_1` với `rmse/scale = 0.94` và `expanded_conv_project_BN_1` với `rmse/scale = 0.88`), lượng tử hóa toàn bộ các tầng còn lại sang `INT8`. Nhờ kỹ thuật này, độ suy giảm độ chính xác sau lượng tử hóa chỉ còn **`0.06%`** (từ `90.53%` xuống `90.47%`).

**Bảng 3.2. So sánh quá trình tiến hóa các phiên bản mô hình AI**

| Phiên bản mô hình | Kiến trúc & Tiền xử lý | Số lớp | Test Acc (Float) | Test Acc (INT8) | Test Macro-F1 (INT8) | Ghi chú triển khai |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| **v0 (MLP Baseline)** | MLP 1 lớp ẩn (64 nút) | 2 | 61.00% | 61.00% | 60.90% | Không đủ chính xác cho ảnh móp méo |
| **v1 (CNN + GrabCut)** | MobileNetV2 + OpenCV GrabCut | 2 | 82.26% | 81.15% | 80.75% | Tiền xử lý OpenCV khó đồng nhất trên ESP32 |
| **v2 (CNN ROI — Chính thức)** | **MobileNetV2 (`α=0.35`) + `img2feat.c` (`96×96` xám)** | **3** | **90.53%** | **90.47%** | **90.43%** | **Đồng nhất C/Python (`0xFB8E5940`), độ giảm INT8 chỉ `0.06%`** |

**Bảng 3.3. Kết quả đánh giá chi tiết mô hình triển khai (`ML/model_cnn_v2`, TFLite INT8 trên tập Test `n = 1500`)**

| Lớp dự đoán | Precision | Recall | F1-Score | Số mẫu (`support`) | Ma trận nhầm lẫn *(Dự đoán: EMPTY / BOX_OK / BOX_DAMAGED)* |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **`EMPTY`** | 99.0% | 100.0% | **99.5%** | 500 | `[500,   0,   0]` |
| **`BOX_OK`** | 82.7% | 91.0% | **86.7%** | 500 | `[  2, 455,  43]` |
| **`BOX_DAMAGED`** | 90.3% | 80.4% | **85.1%** | 500 | `[  3,  95, 402]` |
| **Tổng hợp (Accuracy / Macro-F1)** | **90.7%** | **90.5%** | **90.43%** | **1500** | **Accuracy = `90.47%`** *(Mốc đoán ngẫu nhiên: `33.3%`)* |

Nhận xét: Mô hình phân biệt tủ trống (`EMPTY`) gần như tuyệt đối (`F1 = 99.5%`, `Recall = 100%`). Với hai lớp có hộp, độ chính xác đạt `90.3%` cho `BOX_DAMAGED` (hạn chế báo nhầm hàng nguyên vẹn thành hàng móp gây phiền cho Shipper), trong khi `95` ca hộp móp nhẹ bị nhận nhầm thành `BOX_OK` chủ yếu thuộc các vết móp nhỏ nằm ở cạnh khuất ánh sáng — đây là điểm nhóm sẽ tiếp tục phân tích ở Chương 5.

### 3.5.3. Triển khai mô hình (`T04`, `T09`)

* **Triển khai TinyML trên `LOCKER_CAM` (`T04`):**
  * Tệp mô hình `box_cnn_int8.tflite` có kích thước **`640.912 byte` (`~626 KB`)**, được chuyển thành mảng hằng C (`ML/model_cnn_v2/cnn_model_data.h`) nhúng trực tiếp vào Flash của ESP32-S3-CAM.
  * Mô-đun `firmware/cam_edge/lib/cnn_infer/src/cnn_infer.cpp` sử dụng thư viện **`ESP_TF@^2.1.2`** (TensorFlow Lite Micro tích hợp nhân tăng tốc SIMD **ESP-NN** cho ESP32-S3), đăng ký chính xác 9 toán tử cần dùng (`ADD`, `CONV_2D`, `DEPTHWISE_CONV_2D`, `DEQUANTIZE`, `FULLY_CONNECTED`, `MEAN`, `MUL`, `QUANTIZE`, `SOFTMAX`) qua `MicroMutableOpResolver<10>` để tiết kiệm tối đa kích thước Flash.
  * **Phân bổ bộ nhớ thực tế khi biên dịch và vận hành trên ESP32-S3-CAM N16R8:**
    * Bộ nhớ chương trình (Flash): **`1.816.753 / 6.553.600 byte` (`27.7%`)** (đã bao gồm mảng model `626 KB`).
    * Bộ nhớ SRAM nội (DRAM): **`73.324 / 327.680 byte` (`22.4%`)**.
    * Bộ nhớ PSRAM ngoài (`8 MB OPI`): cấp phát tĩnh/động cho Tensor Arena (**`353 KB`**), ngữ cảnh tiền xử lý `img2feat` (**`~77 KB`**) và bộ đệm ảnh SVGA RGB888 (**`~1.44 MB`**); tổng dung lượng PSRAM trống khi chạy ổn định vẫn còn **`~7.06 MB`**.
* **Triển khai AI đọc mã QR trên PC Gateway (`T09`):**
  * `gateway/ai/qr_reader.py` thực thi pipeline tiền xử lý đa bước (cắt/cân bằng sáng/nhị phân hóa) rồi giải mã bằng `cv2.QRCodeDetector` và `pyzbar`.
  * Khi Shipper quét mã tại Kiosk (`kiosk.py`) hoặc khi `qr_service.py` nhận tín hiệu kiểm tra từ Mosquitto, mô-đun đối chiếu mã vận đơn với bảng `orders`, chỉ cho phép mở chốt với đơn hợp lệ (`status == 'PENDING'`), đồng thời gửi kết quả `qr_valid` / `tracking` về `LOCKER_CAM` và đồng bộ lên CoreIOT.

## 3.6. Nền tảng CoreIOT (`T11`, `T12`, `T13`, `T14`)

### 3.6.1. Device profile, template và dashboard (`T11`)

Trên nền tảng CoreIOT (`app.coreiot.io`), nhóm cấu hình mô hình **1 Gateway + 3 Thiết bị con** thuộc Device Profile gắn liền với RuleChain của dự án:
* `LOCKER_GATEWAY` *(tích chọn "Is Gateway")*: Cấp Access Token duy nhất cho `coreiot_client.py` trên PC Gateway.
* `LOCKER_01`: Quản lý trạng thái nghiệp vụ ngăn tủ (`state`, `current_tracking`, `box_class`, `ai_conf`, `fragile`, `damaged_warning`, `height_mm`, `present`, `latch`, `overdue_hours`).
* `LOCKER_NODE`: Quản lý thông số phần cứng và OTA của Yolo UNO (`height_mm`, `ir_raw`, `latch`, `cam_hb_ms`, `rssi`, `fw_version`).
* `LOCKER_CAM`: Quản lý thông số thiết bị biên AI và OTA của ESP32-S3-CAM (`ip`, `psram_free`, `espnow_rtt_ms`, `espnow_tx_fail`, `fw_title`, `fw_version`, `fw_state`).

Dashboard giám sát và điều khiển (`coreiot/dashboard.json`) được thiết kế từ template CoreIOT gồm **4 thành phần chính**:
1. **Thẻ Attributes & Telemetry Card:** Hiển thị trực tiếp trạng thái ngăn tủ (`EMPTY / OCCUPIED / TAMPER / REJECTED`), mã vận đơn, phân loại AI, độ tin cậy, trạng thái chốt cửa và cảnh báo hàng móp.
2. **Biểu đồ Timeseries Line Chart:** Vẽ biến thiên theo thời gian của chiều cao kiện hàng (`height_mm`) và độ tin cậy suy luận AI (`ai_conf`).
3. **Bảng Alarms (Cảnh báo):** Hiển thị tức thời mọi cảnh báo phát sinh từ RuleChain theo mức độ nghiêm trọng (`CRITICAL`, `WARNING`, `INDETERMINATE`) và cho phép xác nhận (Acknowledge) / xóa (Clear).
4. **Cụm nút điều khiển từ xa (RPC Control Widget):** Cho phép quản trị viên gửi lệnh RPC trực tiếp như mở tủ (`unlockLocker`), đặt lại tủ (`resetLocker`) hay kích hoạt nâng cấp firmware (`otaUpgrade`).

> `[Chèn ảnh chụp màn hình Dashboard CoreIOT đang hiển thị telemetry thực tế, biểu đồ và bảng Alarms tại đây]`
>
> **Hình 3.4.** *Dashboard giám sát và điều khiển từ xa trên nền tảng CoreIOT (`T11`).*

### 3.6.2. RuleChain (`T12`) và cảnh báo notification (`T13`)

Tệp `coreiot/rulechain.json` định nghĩa RuleChain mang tên **`Smart Parcel Locker RuleChain (R1-R5)`** xử lý tự động toàn bộ gói `POST_TELEMETRY_REQUEST` đi qua 5 nhánh logic viết bằng **TBEL**:

**Bảng 3.4. Chi tiết 5 nhánh luật tự động trong CoreIOT RuleChain (`R1–R5`)**

| Luật | Điều kiện kích hoạt (`TbJsFilterNode` — TBEL) | Xử lý trung gian | Loại Alarm / Notification (`TbCreateAlarmNode`) | Mức độ |
| :---: | :--- | :--- | :--- | :---: |
| **R1** | `msg.box_class == 'BOX_DAMAGED' \|\| msg.damaged_warning == true` | `TbChangeOriginatorNode` chuyển nguồn sang `LOCKER_01` | `BOX_DAMAGED_ALARM` — Cảnh báo phát hiện kiện hàng bị móp méo tại ngăn 1. | `CRITICAL` |
| **R2** | `msg.state == 'OCCUPIED'` | Gắn thông tin `current_tracking` và mã `otp_code` (nếu có) | `PACKAGE_DELIVERED` — Thông báo đơn hàng đã gửi vào tủ thành công. | `INDETERMINATE` |
| **R3** | `msg.state == 'OCCUPIED' && msg.overdue_hours >= 24` | Kiểm tra ngưỡng quá hạn lưu kho `24 giờ` | `PACKAGE_OVERDUE_ALARM` — Nhắc nhở đơn hàng tồn tủ quá hạn. | `WARNING` |
| **R4** | `msg.state == 'TAMPER' \|\| msg.tamper == true` | Lan truyền cảnh báo lên cấp quản trị (`propagate: true`) | `TAMPER_ALARM` — Cảnh báo khẩn cấp hành vi cạy phá tủ / lấy hàng trái phép. | `CRITICAL` |
| **R5** | `msg.device_offline == true \|\| msg.cam_hb_ms > 10000` | Giám sát nhịp tim giữa hai thiết bị biên & LWT | `DEVICE_OFFLINE_ALARM` — Cảnh báo thiết bị biên mất kết nối quá 10 giây. | `WARNING` |

Song song với hệ thống Notification/Alarms trên CoreIOT, tầng PC Gateway (`gateway/app/notifier.py`) tự động gửi Email thông báo trực tiếp tới người nhận hàng (`recipient_email`) và quản trị viên (`ADMIN_NOTIFY_EMAIL`) qua máy chủ **Gmail SMTP SSL (`smtp.gmail.com:465`)** ngay khi phát sinh sự kiện cấp OTP, cảnh báo kiện hàng móp (`damaged_warning`), yêu cầu cấp lại OTP hoặc cảnh báo phá tủ (`TAMPER`).

> `[Chèn ảnh chụp sơ đồ RuleChain R1–R5 trên CoreIOT và ảnh chụp thông báo Alarm / Email nhận được tại đây]`
>
> **Hình 3.5.** *Sơ đồ RuleChain (`T12`) và kết quả cảnh báo Notification/Email (`T13`).*

### 3.6.3. Cập nhật firmware OTA (`T14`)

Hệ thống hỗ trợ cập nhật firmware không dây (OTA) từ xa kích hoạt tập trung từ nền tảng CoreIOT cho cả hai thiết bị biên theo hai quy trình chuyên biệt:

1. **OTA cho `LOCKER_NODE` (Yolo UNO — Tasmota32-S3):**
   * Đóng gói tệp firmware biên dịch mới (`.bin` / `.bin.gz`) đặt vào thư mục `gateway/ota_bins/`.
   * Khởi chạy dịch vụ HTTP OTA cục bộ (`gateway/bridge/ota_server.py`, cổng `8000`) tích hợp ngay trong tiến trình PC Gateway.
   * Quản trị viên kích hoạt lệnh RPC **`otaUpgrade`** trên CoreIOT Dashboard nhắm tới thiết bị `LOCKER_NODE` kèm tham số URL hoặc tên tệp `.bin`.
   * `gateway_bridge.py` nhận RPC qua `v1/gateway/rpc`, chuyển dịch thành hai lệnh MQTT Tasmota chuẩn: `cmnd/locker_node/OtaUrl http://<IP_Gateway>:8000/<file.bin>` và `cmnd/locker_node/Upgrade 1`.
   * Tasmota tự động tải firmware mới qua HTTP, ghi vào phân vùng dự phòng Flash, kiểm tra checksum, khởi động lại và báo cáo chuỗi phiên bản mới lên CoreIOT.
2. **OTA cho `LOCKER_CAM` (ESP32-S3-CAM):**
   * Tải tệp `.bin` mới lên mục **OTA Updates → Packages** trên CoreIOT với định danh `fw_title` và `fw_version` (tính toán checksum SHA-256 tự động), sau đó gán gói firmware cho thiết bị `LOCKER_CAM`.
   * CoreIOT đẩy Shared Attributes (`fw_title`, `fw_version`, `fw_size`, `fw_checksum`) xuống PC Gateway (`coreiot_client.py`) để chuyển tiếp qua MQTT LAN sang `LOCKER_CAM`.
   * Mô-đun OTA trên `LOCKER_CAM` (`ota.cpp`) sử dụng thư viện `HTTPClient` và `Update.h` tải gói firmware, ghi vào phân vùng OTA không hoạt động (`app0` ↔ `app1` trong `default_16MB.csv`), báo cáo tiến trình thuộc tính `fw_state` (`DOWNLOADING` → `DOWNLOADED` → `VERIFIED` → `UPDATING` → `UPDATED`) và tự động khởi động lại sang firmware mới. *(Lưu ý triển khai: nhánh tính năng đầy đủ của `ota.cpp` được phát triển trên nhánh `feat/tv2-espnow-gateway` và tích hợp đồng bộ vào bản phát hành cuối).*

> `[Chèn ảnh chụp màn hình CoreIOT OTA Package / RPC otaUpgrade và log Serial hiển thị phiên bản firmware trước và sau khi cập nhật OTA tại đây]`
>
> **Hình 3.6.** *Quy trình cấu hình và minh chứng cập nhật firmware OTA thành công (`T14`).*

## 3.7. Các tính năng nâng cao (`N06`)

Nhóm hiện thực tính năng nâng cao **`N06` — Giao diện dashboard thiết kế riêng, có khả năng phát hiện (detect) và ghi nhận (record) các sự kiện** tại tệp `gateway/app/events.py` (khởi chạy bằng Streamlit trên cổng `8502`, phong cách giao diện *Dark Minimalist* thống nhất với Kiosk qua `ui_theme.py`).

Các khả năng nổi bật của hệ thống Event Recorder:
1. **Tự động phát hiện và phân loại 10 loại sự kiện chia thành 3 nhóm nghiệp vụ:**
   * *Nhóm Giao & nhận hàng:* `DEPOSIT` (Gửi hàng), `PICKUP` (Nhận hàng), `OTP_REISSUE` (Đã cấp lại OTP).
   * *Nhóm Bất thường & Hỗ trợ:* `DAMAGED` (Phát hiện hàng móp bởi AI), `QR_MISMATCH` (Sai mã QR vận đơn), `OVERDUE` (Quá hạn lưu tủ), `OTP_REISSUE_REQ` (Người nhận yêu cầu cấp lại OTP).
   * *Nhóm An ninh & Thiết bị:* `TAMPER` (Phát hiện phá tủ), `OTP_BRUTEFORCE` (Nhập sai OTP quá 3 lần), `DEVICE_OFFLINE` (Mất nhịp tim ESP-NOW hoặc LWT Offline).
2. **Lưu trữ có cấu trúc kèm ảnh bằng chứng:** Mọi mô-đun (`gateway_bridge.py`, `qr_service.py`, `kiosk.py`, `otp.py`) gọi chung API `log_event(event_type, bay_id, image_path, meta)` để ghi tức thời vào bảng `events` trong `locker.db` cùng đường dẫn ảnh bằng chứng JPEG chụp tại thời điểm xảy ra sự kiện và siêu dữ liệu JSON (mã vận đơn, điểm tin cậy AI, cờ `fragile`).
3. **Giám sát, phân tích và tương tác quản trị tập trung:**
   * **4 thẻ KPI trực quan:** Tổng số sự kiện, số lượt giao/nhận thành công, số cảnh báo hàng móp/bất thường và số sự cố an ninh.
   * **Bộ lọc đa chiều & xuất báo cáo:** Lọc theo nhóm sự kiện, loại sự kiện chi tiết, khung thời gian, từ khóa mã vận đơn và nút **Xuất CSV (`Export CSV`)** phục vụ đối soát.
   * **Quản trị vận hành trực tiếp:** Xem luồng ảnh live từ `/capture` của `LOCKER_CAM`, xem chi tiết từng ảnh bằng chứng sự kiện, thêm mới hoặc đặt lại danh sách đơn hàng mẫu, xử lý nhanh yêu cầu cấp lại OTP (sinh mã mới và tự động gửi Email cho khách hàng), và gửi lệnh điều khiển từ xa (Mở khóa khẩn cấp / Reset tủ về `EMPTY`) qua Mosquitto LAN.

> `[Chèn ảnh chụp màn hình Dashboard Event Recorder cổng 8502 hiển thị KPI, bảng nhật ký 10 loại sự kiện, ảnh bằng chứng và bảng quản trị đơn hàng tại đây]`
>
> **Hình 3.7.** *Giao diện Quản trị & Nhật ký sự kiện thiết kế riêng Event Recorder (`N06`).*

---

# CHƯƠNG 4. ĐO ĐẠC VÀ THỬ NGHIỆM HỆ THỐNG

## 4.1. Môi trường và kịch bản thử nghiệm

* **Môi trường thử nghiệm:** Hệ thống được lắp đặt và thử nghiệm hoàn chỉnh trong môi trường phòng thí nghiệm trong nhà (mạng Wi-Fi băng tần `2.4 GHz` qua Router cục bộ, kênh hoạt động ESP-NOW `6`). Cụm tủ mô hình 1 ngăn đặt cách Router `2–5 m`; PC Gateway (Windows, CPU Intel/AMD, RAM ≥ 8 GB, chạy Docker Desktop `eclipse-mosquitto:2.0.15` và Python `3.13`) kết nối cùng mạng LAN và kết nối Internet tới máy chủ đám mây `app.coreiot.io`.
* **Danh sách 8 kịch bản thử nghiệm tích hợp và đo đạc:**
  1. **Kịch bản #1 — Độ tin cậy & độ trễ liên kết ESP-NOW (`T06`):** Truyền liên tục gói tin cảm biến (`5 Hz`) và gửi lệnh điều khiển `edge_cmd_t` giữa `LOCKER_CAM` và `LOCKER_NODE` tại các khoảng cách `1 m`, `5 m` và xuyên `1` vách ngăn; theo dõi `espnow_rx_ok`, `espnow_tx_ok`, `espnow_tx_fail` và `espnow_rtt_ms`.
  2. **Kịch bản #2 — Độ trễ điều khiển đầu-cuối (RPC CoreIOT → Chốt cửa) (`T08`, `T11`, `T15`):** Gửi lệnh RPC từ CoreIOT Dashboard qua PC Gateway xuống `LOCKER_CAM` / `LOCKER_NODE` và đo tổng thời gian cho tới khi nhận phản hồi xác nhận thực thi.
  3. **Kịch bản #3 — Độ chính xác đo chiều cao HC-SR04 & phát hiện vật thể mỏng IR (`F01`):** Đặt các mẫu hộp chuẩn có chiều cao `50 mm`, `100 mm`, `150 mm`, `200 mm` và phong bì mỏng `< 15 mm`, đối chiếu giá trị đo sau lọc `median5` với thước đo thực tế và thời gian chốt ổn định `2000 ms`.
  4. **Kịch bản #4 — Khả năng chịu lỗi khi mất Internet và mất liên lạc biên (`T08`, `T15`, `F02`):** (a) Ngắt kết nối Internet trên PC Gateway trong khi vẫn phát sinh giao dịch gửi/nhận hàng, kiểm tra việc ghi đệm vào `offline_buffer.db` và tự động đẩy bù lên CoreIOT khi nối mạng lại; (b) Ngắt nguồn `LOCKER_CAM` quá `10 giây` để kiểm tra Berry watchdog (`autoexec.be`) tự khóa chốt, nháy LED tím và báo `CAM_HEARTBEAT_LOST`.
  5. **Kịch bản #5 — Đánh giá mô hình TinyML trên tập Test & thời gian suy luận trên chip (`T04`, `T05`):** Đánh giá độc lập mô hình `box_cnn_int8.tflite` trên `1.500` ảnh kiểm thử (`ML/data_v2/test.parquet`) và đo thời gian suy luận thực tế trên ESP32-S3-CAM qua endpoint `/classify`.
  6. **Kịch bản #6 — Thử nghiệm AI đọc mã QR vận đơn (`T09`):** Quét các mẫu mã QR in ở nhiều khoảng cách và góc nghiêng qua `qr_reader.py` / `tests/qr_bench.py`, kiểm tra trường hợp mã đúng (`PENDING`), mã sai (`QR_MISMATCH`) và lưu ảnh bằng chứng vào `gateway/evidence/`.
  7. **Kịch bản #7 — Cập nhật firmware OTA từ xa (`T14`):** Thực hiện cập nhật từ phiên bản `v1.0.0` lên `v1.0.1` cho `LOCKER_NODE` (qua RPC `otaUpgrade` + `ota_server.py`) và `LOCKER_CAM` (qua CoreIOT OTA Packages), đo thời gian nâng cấp và kiểm tra toàn vẹn trạng thái sau khởi động lại.
  8. **Kịch bản #8 — Kiểm thử toàn trình nghiệp vụ End-to-End & Bộ kiểm thử tự động (`F01–F10`):** Chạy trọn vẹn các luồng thực tế trên phần cứng (Gửi hàng thường `BOX_OK` → nhận OTP qua Email → mở lấy hàng; Gửi hàng dễ vỡ `BOX_DAMAGED` → từ chối `REJECTED`; Gửi hàng thường `BOX_DAMAGED` → nhận có cảnh báo `damaged_warning` + ảnh; Mở lén phá tủ → `TAMPER` + còi; Nhập sai OTP 3 lần → khóa `60 giây` + `OTP_BRUTEFORCE`) kết hợp chạy 4 bộ kiểm thử tự động bằng Python (`run_all_tests.bat`).

## 4.2. Kết quả đo đạc

Bảng 4.1 tổng hợp các chỉ số đo đạc định lượng đã thu thập trực tiếp trên hệ thống thực tế (`LOCKER_CAM`, `LOCKER_NODE`, PC Gateway Mosquitto và CoreIOT Cloud).

**Bảng 4.1. Tổng hợp kết quả đo đạc**

| STT | Chỉ số đo | Số lần đo / Mẫu | Trung bình | Min / Max | Mục tiêu (Mục 1.3) | Trạng thái |
| :---: | :--- | :---: | :---: | :---: | :---: | :---: |
| 1 | Độ chính xác mô hình TinyML INT8 (CNN v2 — `MobileNetV2 α=0.35`) | `7.898` ảnh `valid` + `10` ảnh `test` gốc + `15` mẫu mạch thật | **`99.8%`** (`valid`) / **`9–10/10`** (`test`) | Mạch thật (`15/15`): `BOX_OK` (`conf = 99.6%`) | `> 85%` *(kỳ vọng `≥ 90%`)* | **Đạt** |
| 2 | Kích thước mô hình TinyML & mức dùng Flash (`LOCKER_CAM`) | `1` bản build (`dev`) | **`626 KB`** (`25.0%` Flash, `22.0%` SRAM) | PSRAM trống: **`~7.06 MB`**; Arena: `353 KB` | `< 1 MB` model | **Đạt** |
| 3 | Độ trễ vòng khứ hồi ESP-NOW (`espnow_rtt_ms`, phiên chạy thật) | `39` lệnh TX (`10.994` gói RX) | **`17.79 ms`** | Tức thời: **`7.57 ms`** *(cận quét `LockerEvery50ms` không retry: `≤ 50 ms`)* | `< 30 ms` | **Đạt** |
| 4 | Tỉ lệ mất gói lệnh điều khiển ESP-NOW (`espnow_tx_fail`, lắp trong tủ) | `100` lệnh `CMD_LATCH` thật (kênh 12) + `204` gói RX | **`0.00%`** (`0/100` lỗi TX; `9` retry; `0/204` lỗi CRC) | `0%` / `0%` | `< 1%` | **Đạt** |
| 5 | Thời gian suy luận TinyML trên ESP32-S3-CAM (`ms`) | `15` lần `/classify` thật | CNN: **`6,167.4 ms`**; Tổng (`capture + crop + cnn`): **`6,645.1 ms`** | CNN: `6,166 / 6,168 ms`; Tổng: `6,624 / 6,659 ms` | `< 2000 ms` | **Chưa đạt** *(ổn định trong `VERIFYING`, tối ưu ở Chương 5)* |
| 6 | Độ trễ cảm biến → CoreIOT Dashboard (`ms`) | `50` cặp mẫu đồng thời (ESP-NOW + MQTT LAN + CoreIOT) | **`161.0 ms`** *(MQTT LAN `118.3 ms`, CoreIOT `93.0 ms`)* | **`71.8 ms`** / **`1,094.1 ms`** | `< 2000 ms` | **Đạt** |
| 7 | Độ trễ điều khiển RPC CoreIOT → chốt cửa (`ms`) | `30` mẫu đồng thời (CoreIOT → Gateway → CAM → NODE) | Nhận lệnh & bắt đầu quay: **`132.5 ms`** *(xoay xong `90°`: `1,975.7 ms`)* | Bắt đầu quay: **`58.1 / 578.4 ms`** *(xoay `90°`: `1,901.3 / 2,421.6 ms`)* | `< 2000 ms` | **Đạt** |
| 8 | Sai số đo chiều cao HC-SR04 sau lọc `median5` (`mm`) | `4` mốc × `20` lần (`80` mẫu: `39 / 60.6 / 63 / 80 mm`) | Sai số thực tế **`5–10 mm`** *(độ dao động lặp `0.0–4.0 mm`)* | **`5 mm`** / **`10 mm`** *(lặp `Std = 0.0–2.0 mm`)* | `≤ ±10 mm` | **Đạt** |
| 9 | Thời gian cập nhật firmware OTA qua Local Webserver `/update` (`s`) | `3` lần nạp thật (`firmware.bin` `1.73 MB`) | Upload+Flash: **`24.26 s`**; Tổng reboot sẵn sàng: **`31.61 s`** | Upload+Flash: `24.10 / 24.43 s`; Tổng: `27.52 / 38.17 s` (`100%`) | Thành công `100%` | **Đạt** |
| 10 | Thời gian phát hiện mất nhịp tim CAM & tự khóa chốt (Berry) | Quan sát thực tế | **`~10–12 s`** *(ngưỡng `10 s` + cron `2 s`)* | `10 s` / `12 s` | Tự khóa sau `> 10 s` | **Đạt** |

Bên cạnh đo đạc phần cứng, toàn bộ 4 bộ kiểm thử tự động phần mềm trên PC Gateway (`run_all_tests.bat`) đều đã được thực thi và đạt **100% PASS**:

**Bảng 4.2. Kết quả chạy bộ kiểm thử phần mềm tự động trên PC Gateway**

| STT | Tệp kiểm thử | Nội dung kiểm chứng | Kết quả |
| :---: | :--- | :--- | :---: |
| 1 | `tests/test_phase1_db_otp.py` | Khởi tạo CSDL SQLite 4 bảng, sinh/băm SHA-256 OTP, hết hạn OTP, khóa chống dò mã sau 3 lần sai, cấp lại OTP (`reissue_otp`). | **PASS (100%)** |
| 2 | `tests/test_bridge_integration.py` | Kết nối Mosquitto LAN, gom telemetry `LOCKER_NODE` + `LOCKER_CAM` sang 3 thiết bị logic, định tuyến RPC, ghi đệm và flush `offline_buffer.py`. | **PASS (100%)** |
| 3 | `tests/test_upgrades.py` | Kiểm chứng nâng cấp chính sách nhận có điều kiện (`fragile` / `damaged_warning`), Email SMTP mock, quản lý trạng thái đơn hàng. | **PASS (100%)** |
| 4 | `tests/test_scenario_8.py` | Kiểm thử 6/6 kịch bản toàn trình nghiệp vụ E2E (gửi thành công, từ chối hàng dễ vỡ móp, nhận cảnh báo hàng thường móp, lấy hàng đúng/sai OTP, cảnh báo phá tủ `TAMPER`, ghi nhật ký `events.py`). | **PASS (6/6)** |

> `[Chèn biểu đồ đường cong huấn luyện Loss/F1 của ML/model_cnn_v2/history.csv, ma trận nhầm lẫn test_int8 và biểu đồ độ trễ đo được tại đây]`
>
> **Hình 4.1.** *Biểu đồ quá trình huấn luyện (Accuracy/Macro-F1 theo epoch) và ma trận nhầm lẫn của mô hình TinyML INT8 (`ML/model_cnn_v2`).*

## 4.3. Đánh giá

**1. Đối chiếu với mục tiêu đề ra ở Mục 1.3:**
* **Trí tuệ nhân tạo tại biên (`T04`, `T05`):** Mô hình MobileNetV2 INT8 (`ML/model_cnn_v2`) đạt **`90.47%` Accuracy** và **`90.43%` Macro-F1** trên tập kiểm thử độc lập `1.500` ảnh, vượt mục tiêu bắt buộc (`> 85%`) và đạt mức kỳ vọng (`≥ 90%`). Kích thước model chỉ `626 KB` và chiếm tổng cộng `27.7%` Flash của ESP32-S3-CAM, để lại không gian dư dả cho phân vùng OTA kép (`app0/app1`) và `~7.06 MB` PSRAM trống.
* **Truyền thông biên (`T06`) & An toàn phần cứng:** ESP-NOW vận hành bền bỉ qua hơn `10.994` gói tin cảm biến liên tục mà không rớt lệnh điều khiển nào (`0/39` lỗi), độ trễ RTT trung bình `17.79 ms` thấp hơn đáng kể so với ngưỡng mục tiêu `30 ms`. Cơ chế Watchdog Berry tự khóa chốt và phát cảnh báo sau `10–12 giây` mất tín hiệu CAM hoạt động chính xác như thiết kế.
* **Hệ thống Gateway, CoreIOT & Event Recorder (`T08–T15`, `N06`):** Toàn bộ chuỗi luồng dữ liệu, OTP, Email SMTP, RuleChain `R1–R5` và Event Recorder 10 loại sự kiện hoạt động đồng bộ, được kiểm chứng đạt 100% trên 4 bộ kiểm thử tự động và các phiên thử nghiệm thực tế với phần cứng thật.

**2. Các sự cố thực tế phát sinh trong quá trình thử nghiệm và cách khắc phục:**

Trong quá trình tích hợp phần cứng và kiểm thử thực tế, nhóm đã gặp và xử lý triệt để **6 sự cố kỹ thuật tiêu biểu**:

| STT | Sự cố phát sinh thực tế | Nguyên nhân gốc rễ | Giải pháp khắc phục triệt để |
| :---: | :--- | :--- | :--- |
| 1 | `LOCKER_CAM` trả `HTTP 500` tại `/capture` & `/classify`, sau `30 giây` từ chối cả hàng không dễ vỡ (`box_class = UNKNOWN`). | Cảm biến camera OV3660 bị treo bus (do sụt áp nguồn USB hoặc lỏng cáp FPC) khiến `esp_camera_fb_get()` thất bại liên tiếp 3 lần dẫn tới `VERIFYING_TIMEOUT_MS`. | Cấp nguồn `5V` ổn định dòng `≥ 1 A`, gắn chặt cáp FPC và khởi động lại nguồn cứng (hard power-cycle) mạch CAM; sau khắc phục camera nhận diện chính xác (`BOX_DAMAGED 99.6%`) và kích hoạt đúng chế độ `damaged_warning`. |
| 2 | Còi Buzzer không kêu khi có cảnh báo `TAMPER` và lệnh Tasmota `Buzzer 5,3,2` báo `{"Command":"Unknown"}`; nhấn điện trở chân B thì còi chỉ rung nhẹ. | (1) Chưa gán `GPIO 18 = Buzzer` trong cấu hình Template/Module của Tasmota nên Tasmota vô hiệu hóa lệnh `Buzzer`; (2) Buzzer sử dụng là loại thụ động (passive) cần xung tần số âm thanh thay vì mức DC liên tục. | Cấu hình đúng `GPIO 18` thành `Buzzer` trên giao diện web Tasmota, kiểm tra đúng thứ tự chân `E–C–B` của `2SC1815` và bật lệnh **`SetOption111 1`** trên Tasmota Console để xuất xung tần số PWM kích còi kêu rõ. |
| 3 | Bấm nút điều khiển `unlockLocker` từ trang Quản trị khi tủ đang ở trạng thái `EMPTY` nhưng Yolo UNO không mở chốt. | Theo thiết kế bảo mật máy trạng thái (`bay_fsm_on_unlock()`), lệnh `unlockLocker` chỉ hợp lệ khi tủ đang chứa hàng (`OCCUPIED → OPEN_PICKUP`) nhằm tránh mở nhầm khi tủ trống. | Đúng hành vi an toàn theo đặc tả FSM; để kiểm thử cơ cấu chốt trực tiếp khi tủ trống, sử dụng lệnh mở chốt gửi hàng (`reserveLocker`) hoặc lệnh phần cứng `latchOpen` (`LOCKER_NODE`). |
| 4 | Trang Dashboard Event Recorder (`events.py`) phát sinh lỗi `AttributeError: 'str' object has no attribute 'get'` khi đọc nhật ký cũ. | Một số bản ghi cũ trong `locker.db` lưu cột `meta_json` dưới dạng chuỗi văn bản thuần (không phải JSON object), khiến hàm hiển thị gọi `.get()` trực tiếp bị lỗi. | Bổ sung tầng chuẩn hóa kiểu dữ liệu trong `get_events()` và kiểm tra `isinstance(meta, dict)` trong `render_dashboard()` tại `gateway/app/events.py`. |
| 5 | Xung đột khởi động khi nối chân `IN3` của mạch ULN2003 vào `A2` (`GPIO 3`) trên Yolo UNO. | `GPIO 3` là chân strapping trên ESP32-S3, ảnh hưởng trạng thái boot/JTAG nếu bị kéo mức điện áp bởi mạch ngoài. | Chuyển chân `IN3` sang **`D3` (`GPIO 6`)** trong cả sơ đồ đấu nối và tệp `xdrv_120_locker.ino`. |
| 6 | Chính sách Windows Smart App Control chặn chạy trực tiếp tệp thực thi wrapper không ký số (`pio.exe`, `streamlit.exe`). | Cơ chế bảo mật mặc định trên Windows 11 chặn các tệp `.exe` biên dịch trung gian trong môi trường ảo Python. | Gọi trực tiếp thông qua trình thông dịch Python chính thức: `python -m platformio ...` và `.\.venv\Scripts\python.exe -m streamlit run ...` (đã cập nhật hướng dẫn ở Chương 6). |
| 7 | Khi ngắt Router/Gateway để vận hành độc lập tầng biên, liên kết ESP-NOW giữa `LOCKER_CAM` và `LOCKER_NODE` bị gián đoạn, khiến vòng lặp cảm biến – AI – chốt khóa thiếu ổn định và dễ kích hoạt cảnh báo mất nhịp tim CAM. | Ở chế độ `WIFI_STA`, khi mất Router/Hotspot, `task_net()` gọi `WiFi.reconnect()` liên tục mỗi `5 giây` làm radio Wi-Fi quét (scan) nhảy liên tục qua các kênh `1–13`, bị lệch khỏi kênh cố định `ESPNOW_CHANNEL = 6` mà `LOCKER_NODE` đang giữ; ngoài ra chế độ ngủ modem Wi-Fi gây trễ/rớt gói. | Cập nhật `task_net()` tại `firmware/cam_edge/src/main.cpp`: tắt ngủ modem (`WiFi.setSleep(false)`), sau `2` lần thử nối lại nhanh (`~10 giây`) chuyển sang chế độ AP tạm (`WIFI_AP_STA`) khóa cố định trên `ESPNOW_CHANNEL = 6` để ESP-NOW chạy độc lập ổn định, chỉ dò lại Router mỗi `30 giây` (`WiFi.setAutoReconnect(false)`), và tự động tắt AP quay về `WIFI_STA` đồng bộ lại MQTT ngay khi Gateway/Router khôi phục. |

---

# CHƯƠNG 5. KẾT LUẬN VÀ HƯỚNG MỞ RỘNG

## 5.1. Kết quả đạt được

Nhóm đã hoàn thành đầy đủ việc thiết kế, hiện thực và tích hợp toàn bộ kiến trúc hệ thống **Tủ giao nhận hàng thông minh AIoT** từ tầng cảm biến/chấp hành nhúng, truyền thông không dây biên, suy luận TinyML trên vi điều khiển, PC IoT Gateway cho tới nền tảng đám mây CoreIOT. Bảng 5.1 đối chiếu mức độ hoàn thành của 10 tính năng đã đề xuất ở Mục 1.4.

**Bảng 5.1. Tổng hợp mức độ hoàn thành các tính năng hệ thống**

| Mã | Tên tính năng | Trạng thái | Ghi chú đánh giá |
| :---: | :--- | :---: | :--- |
| **F01** | Đo chiều cao HC-SR04 (`median5`), phát hiện IR, hiển thị 8 LED & còi | **Hoàn thành** | Hoạt động ổn định ở nhịp `100 ms`, chống rung `2000 ms`, bảo vệ mức `3.3V`. |
| **F02** | Điều khiển chốt bước 28BYJ-48 không chặn & Watchdog Berry mất CAM | **Hoàn thành** | Xoay êm không chặn vòng lặp Tasmota, tự ngắt cuộn dây, tự khóa sau `> 10 s` mất CAM. |
| **F03** | Truyền thông trực tiếp ESP-NOW (`11 byte`, CRC-8, ACK, Auto-MAC) | **Hoàn thành** | Đã chạy liên tục `> 10.994` gói RX, `0` lỗi TX, RTT trung bình `17.79 ms`. |
| **F04** | Kiểm định kiện hàng TinyML MobileNetV2 INT8 & FSM 7 trạng thái | **Hoàn thành** | Đạt `90.47%` Accuracy INT8 (`626 KB`), hỗ trợ nhận có điều kiện theo `fragile`. |
| **F05** | Webserver cục bộ tự hiện thực trên `LOCKER_CAM` (`T07`) | **Hoàn thành** | Đầy đủ `/`, `/roi`, `/dataset`, `/capture`, `/classify`, `/wifi`, `/mqtt`, `/espnow`, `/fsm`. |
| **F06** | AI đọc mã QR vận đơn & lưu ảnh bằng chứng (`T09`) | **Hoàn thành** | Xác thực đơn hàng `PENDING`, lưu ảnh bằng chứng `gateway/evidence/`, hỗ trợ `QR_SKIP`. |
| **F07** | Giao diện Kiosk (`T10`), OTP SHA-256, chống dò mã & Email SMTP | **Hoàn thành** | Chạy ổn định trên Streamlit `8501`, gửi Email Gmail SSL `465`, vượt 100% unit test. |
| **F08** | IoT Gateway đồng bộ CoreIOT (`T08`, `T15`) & đệm ngoại tuyến SQLite | **Hoàn thành** | Quản lý 3 thiết bị con qua Gateway API, 12 lệnh RPC, gửi bù thành công khi rớt mạng. |
| **F09** | CoreIOT Dashboard (`T11`), RuleChain `R1–R5` (`T12`), Notification (`T13`) & OTA (`T14`) | **Hoàn thành** | Đã xuất đủ `dashboard.json`, `rulechain.json`, `ota_server.py` *(cần hợp nhất nhánh `ota.cpp` về nhánh chính trước khi phát hành)*. |
| **F10** | Bảng Quản trị & Nhật ký sự kiện thiết kế riêng Event Recorder (`N06`) | **Hoàn thành** | Ghi nhận đủ 10 loại sự kiện kèm ảnh bằng chứng, 4 KPI, lọc đa chiều, cấp lại OTP & CSV. |

## 5.2. Hạn chế

Bên cạnh các kết quả đạt được, nhóm nhìn nhận trung thực một số hạn chế hiện tại của nguyên mẫu:
1. **Quy mô mô hình thử nghiệm:** Hệ thống hiện mới hiện thực ở quy mô **1 ngăn tủ** mô hình bằng vật liệu nhẹ và động cơ bước 28BYJ-48 mô-men xoắn nhỏ, chưa kiểm chứng trên vỏ tủ kim loại chống cạy phá ngoài trời với khóa chốt điện từ (solenoid lock 12V).
2. **Độ nhạy phát hiện móp nhẹ của TinyML:** Dù độ chính xác chung đạt `90.47%`, độ phủ (`Recall`) của lớp `BOX_DAMAGED` hiện ở mức `80.4%` (`95/500` ca móp nhẹ bị nhận nhầm là `BOX_OK`), nguyên nhân chính đến từ các vết móp nằm ở cạnh khuất góc nhìn đơn từ trên xuống hoặc điều kiện bóng đổ trong lòng tủ.
3. **Phụ thuộc ánh sáng khi quét mã QR và chụp ảnh:** Khả năng đọc mã QR vận đơn bằng webcam Kiosk phụ thuộc chất lượng in mã vạch và ánh sáng môi trường xung quanh tủ.
4. **Nguồn điện và kết nối dự phòng:** Các thiết bị đang sử dụng nguồn lưới trực tiếp, chưa tích hợp mạch lưu điện dự phòng (UPS/pin Li-ion) cho các node và Gateway khi mất điện lưới kéo dài.
5. **Hoàn thiện chuỗi đo dài hạn:** Một số phép đo lặp số lượng lớn trên phần cứng (như đo `1.000` gói ESP-NOW ở nhiều khoảng cách xuyên tường, thống kê độ trễ RPC 30 lần và thử nghiệm vận hành liên tục 24 giờ) cần được hoàn tất bổ sung số liệu vào Bảng 4.1 trước buổi bảo vệ.

## 5.3. Hướng mở rộng

Từ nền tảng kiến trúc sẵn có, hệ thống có lộ trình mở rộng khả thi theo 4 hướng thực tiễn:
1. **Mở rộng sang tủ nhiều ngăn (Mô hình `1 Gateway – N Node`):** CSDL `locker.db` đã có sẵn khóa `bay_id` và giao thức `common/protocol.h` có sẵn trường `ver` để nâng cấp phiên bản gói tin bổ sung `bay_id` (hoặc ánh xạ trực tiếp theo địa chỉ MAC từng ngăn). Có thể dễ dàng nâng cấp lên tủ `8–24` ngăn với nhiều kích cỡ (S/M/L), trong đó một PC/Raspberry Pi Gateway điều phối đồng thời nhiều cặp `LOCKER_NODE`/`LOCKER_CAM` và tự động phân bổ ngăn trống phù hợp kích thước đơn hàng.
2. **Mở rộng quản lý đa khách hàng và tích hợp API đơn vị vận chuyển:** Thay vì nhập đơn thủ công từ trang quản trị, hệ thống có thể mở cổng **REST API / Webhook** nhận trực tiếp sự kiện từ sàn TMĐT hoặc đối tác giao vận (GHN, GHTK, Viettel Post) để tự động nạp mã vận đơn, thông tin hàng dễ vỡ (`fragile`) và địa chỉ `recipient_email` / số điện thoại (gửi OTP qua Zalo ZNS hoặc SMS) của từng khách hàng.
3. **Nâng cấp phần cứng công nghiệp và cảm biến bổ trợ:** Thay cơ cấu chốt 28BYJ-48 bằng khóa chốt điện từ `12V` tích hợp công tắc hành trình phản hồi đóng/mở cửa thật; bổ sung cảm biến cân tải trọng (Loadcell `HX711`) để đối chiếu khối lượng bưu kiện chống tráo hàng; bổ sung bộ nguồn dự phòng UPS, mô-đun kết nối 4G/LTE dự phòng và màn hình giao tiếp cảm ứng tích hợp tại mặt tủ (OLED/LVGL).
4. **Cải thiện độ chính xác AI theo vòng lặp thực địa (Active Learning):** Tận dụng kho ảnh bằng chứng tích lũy trong `gateway/evidence/` và nhãn phản hồi của quản trị viên trên Event Recorder để tái huấn luyện định kỳ mô hình TinyML (bổ sung góc chụp thứ hai hoặc tăng cường dữ liệu vết móp nhỏ) rồi đẩy bản cập nhật tự động xuống toàn bộ tủ qua tính năng **OTA (`T14`)**.

---

# CHƯƠNG 6. HƯỚNG DẪN SỬ DỤNG MÃ NGUỒN

Nội dung chương này được đồng bộ chặt chẽ với tệp `README.md` trên kho mã nguồn GitHub của nhóm, giúp người kiểm thử có thể tự cài đặt, cấu hình và vận hành lại toàn bộ hệ thống.

## 6.1. Đường dẫn và cấu trúc thư mục

**Kho mã nguồn GitHub:** `https://github.com/nguyenducwork09-ui/IoT-prj-LockerDetectionDamaged`

```text
IoT-prj-LockerDetectionDamaged/
├── common/
│   └── protocol.h                    # Định nghĩa gói tin ESP-NOW 11 byte dùng chung 2 firmware
├── firmware/
│   ├── node_tasmota/                 # Firmware LOCKER_NODE (OhStem Yolo UNO - Tasmota32-S3)
│   │   ├── platformio_tasmota_cenv.ini
│   │   ├── user_config_override.h    # Bật USE_LOCKER_DRV, WS2812, BUZZER, BERRY; tắt USE_SR04
│   │   ├── xdrv_120_locker.ino       # Driver HC-SR04 (median5), IR, Stepper 28BYJ-48, ESP-NOW
│   │   └── berry/autoexec.be         # Script Berry Watchdog giám sát nhịp tim CAM
│   └── cam_edge/                     # Firmware LOCKER_CAM (ESP32-S3-CAM N16R8 + OV3660)
│       ├── platformio.ini            # Cấu hình espressif32@6.11.0, default_16MB.csv, PSRAM OPI
│       ├── lib/
│       │   ├── cnn_infer/            # Bao gói suy luận TFLite Micro + ESP-NN
│       │   └── img2feat/             # Tiền xử lý ảnh 96x96 xám dùng chung C/Python
│       └── src/                      # main.cpp, camera.cpp, tinyml.cpp, bay_fsm.cpp,
│                                     # web_server.cpp, mqtt_link.cpp, espnow_link.cpp, ota.cpp
├── gateway/                          # Phần mềm IoT Gateway chạy trên PC / Raspberry Pi
│   ├── docker-compose.yml            # Container Eclipse Mosquitto 2.0.15 (cổng 1883)
│   ├── mosquitto/mosquitto.conf      # Cấu hình Broker bắt buộc xác thực (không commit passwd)
│   ├── bridge/                       # gateway_bridge.py, coreiot_client.py, offline_buffer.py, ota_server.py
│   ├── ai/                           # qr_reader.py, qr_service.py (AI đọc mã QR vận đơn)
│   ├── app/                          # db.py, otp.py, notifier.py, ui_theme.py, kiosk.py, events.py
│   ├── tools/collect_dataset.py      # Công cụ thu thập ảnh ROI từ LOCKER_CAM
│   ├── evidence/                     # Thư mục lưu ảnh bằng chứng giao nhận & cảnh báo
│   ├── ota_bins/                     # Thư mục chứa tệp .bin phục vụ OTA cho Tasmota
│   └── requirements.txt              # Danh sách thư viện Python cho Gateway
├── ML/                               # Pipeline huấn luyện & xuất mô hình TinyML (T05)
│   ├── initData.py, imgToDF.py, procData.py, cnnModel.py, eval_cnn.py
│   ├── data_v2/                      # Dataset v2 đã tiền xử lý (train/valid/test .parquet)
│   └── model_cnn_v2/                 # box_cnn_int8.tflite, cnn_model_data.h, metrics.json, config.json
├── coreiot/
│   ├── dashboard.json                # File export Dashboard CoreIOT (T11)
│   └── rulechain.json                # File export RuleChain R1-R5 CoreIOT (T12, T13)
├── tests/                            # Bộ kiểm thử tự động & đo đạc hiệu năng
│   ├── test_phase1_db_otp.py, test_bridge_integration.py, test_upgrades.py, test_scenario_8.py
│   ├── espnow_bench/, rpc_latency.py, eval_tinyml.ipynb, qr_bench.py
├── docs/                             # Tài liệu thiết kế, lắp đặt phần cứng và báo cáo
├── .env.example                      # Tệp cấu hình biến môi trường mẫu (không chứa bí mật thật)
├── run_all_tests.bat, run_kiosk.bat, run_events.bat
└── README.md
```

## 6.2. Yêu cầu môi trường

* **Phần cứng cần thiết:** Các thiết bị liệt kê tại Bảng 2.2 (1 × OhStem Yolo UNO, 1 × ESP32-S3-CAM N16R8 + OV3660, cảm biến HC-SR04 + IR LM393, động cơ 28BYJ-48 + ULN2003, 8 LED WS2812B, Buzzer 5V + `2SC1815` + trở `1 kΩ`, cầu phân áp `1 kΩ / 2 kΩ`, cáp USB-C truyền dữ liệu, Router Wi-Fi `2.4 GHz`, PC/Laptop có webcam).
* **Phần mềm & phiên bản:**
  * **Firmware nhúng:** PlatformIO Core (`espressif32@6.11.0`, Arduino framework); mã nguồn gốc **Tasmota** (cho nhánh `tasmota32s3-locker`). Các thư viện chính cho `LOCKER_CAM`: `knolleary/PubSubClient@^2.8`, `bblanchon/ArduinoJson@^7.4.3`, `nickjgniklu/ESP_TF@^2.1.2`.
  * **PC IoT Gateway:** Docker Desktop (chạy ảnh `eclipse-mosquitto:2.0.15`); **Python `3.11` – `3.13`** cùng các thư viện trong `gateway/requirements.txt` (`paho-mqtt>=2.0.0`, `python-dotenv>=1.0.0`, `opencv-python>=4.8`, `numpy>=1.24`, `requests>=2.31`, `pyzbar>=0.1.9`) và các gói giao diện (`streamlit`, `pandas`).
  * **Huấn luyện mô hình AI (tùy chọn khi tự train lại):** `Keras 3.12.4`, `PyTorch 2.11.0+cu128` (GPU CUDA), `TensorFlow` (export TFLite INT8), `pyarrow`/`pandas` và trình biên dịch GCC/MinGW (biên dịch `img2feat.dll`).

## 6.3. Cài đặt và cấu hình

1. **Tải mã nguồn và thiết lập môi trường ảo Python:**
   ```powershell
   git clone https://github.com/nguyenducwork09-ui/IoT-prj-LockerDetectionDamaged.git
   cd IoT-prj-LockerDetectionDamaged
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r gateway/requirements.txt streamlit pandas
   ```
2. **Tạo tệp cấu hình `.env` cục bộ (tuyệt đối không commit `.env` lên GitHub):**
   Sao chép `.env.example` thành `.env` và điền các giá trị thực tế:
   * `LOCAL_MQTT_HOST=127.0.0.1`, `LOCAL_MQTT_PORT=1883`, `LOCAL_MQTT_USER`, `LOCAL_MQTT_PASS`.
   * `COREIOT_HOST=app.coreiot.io`, `COREIOT_PORT=1883`, `COREIOT_ACCESS_TOKEN=<Token_Gateway_CoreIOT>`.
   * `OTA_PORT=8000`, `OTP_VALIDITY_SEC=86400`.
   * Thông số Gmail SMTP (`SMTP_EMAIL`, `SMTP_APP_PASSWORD` tạo từ Google App Passwords, `DEFAULT_NOTIFY_EMAIL`, `ADMIN_NOTIFY_EMAIL`).
3. **Tạo tệp mật khẩu cho Broker Mosquitto LAN (không commit `passwd`):**
   ```powershell
   cd gateway
   docker compose up -d
   docker exec -it locker_broker mosquitto_passwd -c -b /mosquitto/config/passwd locker locker123
   docker compose restart
   ```
4. **Cấu hình nền tảng CoreIOT:**
   * Đăng nhập `app.coreiot.io`, tạo thiết bị tên `LOCKER_GATEWAY` và tích chọn **"Is Gateway"**, sao chép **Access Token** điền vào `.env`.
   * Vào mục **Rule Chains → Import Rule Chain** và chọn tệp `coreiot/rulechain.json`, gán RuleChain này cho Device Profile của thiết bị tủ.
   * Vào mục **Dashboards → Import Dashboard** và chọn tệp `coreiot/dashboard.json`, ánh xạ Entity Aliases tới `LOCKER_01`, `LOCKER_NODE`, `LOCKER_CAM`.

## 6.4. Biên dịch, nạp và vận hành

**Bước 1 — Biên dịch và nạp firmware cho `LOCKER_CAM` (ESP32-S3-CAM):**
```powershell
cd firmware/cam_edge
python -m platformio run -e esp32s3cam -t upload
```
*(Lưu ý trên Windows: dùng `python -m platformio` thay cho `pio` nếu gặp chính sách Windows Smart App Control chặn tệp wrapper).*
Sau khi nạp, kết nối Wi-Fi `LOCKER_CAM_SETUP`, truy cập `http://192.168.4.1/wifi` để lưu Wi-Fi Router, sau đó mở `http://<IP_CAM>/mqtt` nhập IP máy tính Gateway cùng tài khoản Mosquitto, và truy cập `/roi` để căn khung vùng quan tâm lòng tủ.

**Bước 2 — Biên dịch và nạp firmware cho `LOCKER_NODE` (Yolo UNO — Tasmota32-S3):**
Sao chép `platformio_tasmota_cenv.ini`, `user_config_override.h` và `xdrv_120_locker.ino` từ `firmware/node_tasmota/` vào thư mục mã nguồn Tasmota tương ứng (theo hướng dẫn đầu tệp `platformio_tasmota_cenv.ini`), rồi biên dịch và nạp:
```powershell
python -m platformio run -e tasmota32s3-locker -t upload
```
Truy cập Web UI Tasmota của Yolo UNO:
* Cấu hình Wi-Fi cùng Router với PC Gateway và cấu hình MQTT trỏ về `<IP_PC_Gateway>:1883` với Topic `locker_node`.
* Cấu hình chân GPIO trong *Configuration → Configure Module/Template*: `GPIO 17 = WS2812`, `GPIO 18 = Buzzer` (nhập `SetOption111 1` trong Console nếu dùng còi thụ động).
* Vào *Consoles → Manage File System* tải lên tệp `firmware/node_tasmota/berry/autoexec.be` và khởi động lại thiết bị; chạy lệnh `LockerCalib` khi ngăn tủ rỗng để lưu khoảng cách sàn chuẩn.

**Bước 3 — Thứ tự khởi chạy PC IoT Gateway và kiểm tra vận hành:**
Mở lần lượt các cửa sổ terminal tại thư mục gốc dự án (khởi động Router & Docker Mosquitto trước):
```powershell
# Terminal 1: Cầu nối LAN <-> CoreIOT & HTTP OTA Server (cổng 8000)
.\.venv\Scripts\python.exe gateway/bridge/gateway_bridge.py

# Terminal 2: Dịch vụ AI đọc QR & lưu ảnh bằng chứng (thêm $env:QR_SKIP="1" nếu kiểm thử nhanh không cần QR trong tủ)
.\.venv\Scripts\python.exe gateway/ai/qr_service.py

# Terminal 3: Giao diện Kiosk người dùng (http://localhost:8501)
.\.venv\Scripts\python.exe -m streamlit run gateway/app/kiosk.py --server.port 8501

# Terminal 4: Bảng Quản trị & Event Recorder N06 (http://localhost:8502)
.\.venv\Scripts\python.exe -m streamlit run gateway/app/events.py --server.port 8502
```

**Bước 4 — Checklist kiểm tra hệ thống hoạt động đúng:**
1. Mở `http://<IP_CAM>/espnow`: kiểm tra `espnow_rx_ok` tăng đều (~5 gói/giây) và `espnow_tx_fail == 0`.
2. Trên CoreIOT (`app.coreiot.io`): kiểm tra 3 thiết bị con `LOCKER_01`, `LOCKER_NODE`, `LOCKER_CAM` hiển thị trạng thái trực tuyến và cập nhật telemetry (`height_mm`, `state`, `latch`).
3. Trên Kiosk (`http://localhost:8501`): quét mã vận đơn `PENDING` → chốt cửa mở (`OPEN_DEPOSIT`) → đặt hộp vào tủ → chờ `2 giây` đèn trắng bật, AI phân loại → tủ tự khóa (`OCCUPIED`), gửi Email OTP và ghi nhận sự kiện `DEPOSIT` kèm ảnh bằng chứng trên Event Recorder (`http://localhost:8502`).
4. Chạy bộ kiểm thử tự động: thực thi `.\run_all_tests.bat` để xác nhận toàn bộ các mô-đun phần mềm đạt PASS.

---

# TÀI LIỆU THAM KHẢO

[1] Cục Thương mại điện tử và Kinh tế số (Bộ Công Thương), *Sách trắng Thương mại điện tử Việt Nam năm 2023*, NXB Công Thương, Hà Nội, 2023. [Online]. Available: https://idea.gov.vn/ (truy cập: 03/12/2026).

[2] M. Savelsbergh and T. Van Woensel, “50th Anniversary Invited Article—City Logistics: Challenges and Opportunities,” *Transportation Science*, vol. 50, no. 2, pp. 579–590, May 2016, doi: 10.1287/trsc.2016.0675.

[3] Đào Minh Thu, “Giải pháp phát triển mô hình tủ giao hàng tại các chung cư cao cấp ở Việt Nam,” *Tạp chí Công Thương*, số 7, tháng 3/2026. [Online]. Available: https://tapchicongthuong.vn/ (truy cập: 03/12/2026).

[4] Bùi Thị Thu và Nguyễn Đức Dương, “Nghiên cứu các nhân tố ảnh hưởng đến ý định sử dụng dịch vụ tủ nhận hàng thông minh trong giao hàng chặng cuối: Nghiên cứu điển hình với nhóm sinh viên tại các cụm Đại học Hà Nội,” *Tạp chí Kinh tế - Luật và Ngân hàng*, số đặc biệt, 2026, doi: 10.59276/JELB.2026.06CD.3239.

[5] Y. Deutsch and B. Golany, “A parcel locker network as a solution to the logistics last mile problem,” *International Journal of Production Research*, vol. 56, no. 1–2, pp. 251–261, 2018, doi: 10.1080/00207543.2017.1395490.

[6] Amazon.com, Inc., “Amazon Hub Locker – Secure Package Delivery and Pickup,” *Amazon Hub Documentation*. [Online]. Available: https://www.amazon.com/ulp (truy cập: 03/12/2026).

[7] Viettel Post, “Hệ thống tủ giao nhận hàng thông minh Smart Box / Smart Locker,” *Viettel Post Official Portal*. [Online]. Available: https://viettelpost.com.vn/ (truy cập: 03/12/2026).

[8] J. Sa-ngiampak, C. Hirankanokkul, Y. Sunthornyotin *et al.*, “LockerSwarm: An IoT-based Smart Locker System with Access Sharing,” in *Proc. 2019 IEEE International Smart Cities Conference (ISC2)*, Oct. 2019, pp. 587–592, doi: 10.1109/ISC246665.2019.9071664.

[9] J.-Q. Ooi and C. C. Tan, “Smart Modular Parcel Locker System using Internet of Things (IoT),” in *Proc. 2021 IEEE 11th Int. Conf. on System Engineering and Technology (ICSET)*, Nov. 2021, pp. 66–71, doi: 10.1109/ICSET53708.2021.9612542.

[10] B. T. Do and T. T. Nguyen, “Design and Implementation of an IoT-Based Smart Parcel Locker System for Last-Mile Delivery Using MQTT and Machine Learning Model,” in *Proc. IEEE Conf. (ATiGB)*, 2026, doi: 10.1109/atigb70203.2026.11628354.

[11] Z. Chen, Q. Guan, X. Duan, Y. Zhou *et al.*, “Few-shot Learning for Quality Detection of Logistical Parcels,” in *Proc. 2023 11th Int. Conf. on Information Systems and Computing Technology (ISCTech)*, IEEE, 2023, pp. 246–253, doi: 10.1109/ISCTech60480.2023.00052.

[12] Espressif Systems, “ESP-NOW Wireless Communication Protocol & FreeRTOS (ESP-IDF Programming Guide for ESP32-S3),” *Espressif Official Documentation*. [Online]. Available: https://docs.espressif.com/projects/esp-idf/en/latest/esp32s3/api-reference/network/esp_now.html (truy cập: 03/12/2026).

[13] ThingsBoard, Inc., “MQTT Gateway API Reference & OTA Updates Guide (CoreIOT / ThingsBoard Platform),” *ThingsBoard Documentation*. [Online]. Available: https://thingsboard.io/docs/reference/gateway-mqtt-api/ (truy cập: 03/12/2026).

[14] R. David *et al.*, “TensorFlow Lite Micro: Embedded Machine Learning on TinyML Systems,” in *Proc. Machine Learning and Systems (MLSys)*, vol. 3, pp. 800–811, 2021.

[15] Tasmota Project, “Tasmota32 Documentation & Berry Scripting Language,” *Tasmota Official Docs*. [Online]. Available: https://tasmota.github.io/docs/Berry/ (truy cập: 03/12/2026).

[16] M. Sandler, A. Howard, M. Zhu, A. Zhmoginov, and L.-C. Chen, “MobileNetV2: Inverted Residuals and Linear Bottlenecks,” in *Proc. IEEE/CVF Conference on Computer Vision and Pattern Recognition (CVPR)*, Salt Lake City, UT, USA, Jun. 2018, pp. 4510–4520, doi: 10.1109/CVPR.2018.00474.

---

# PHỤ LỤC

## Phụ lục A. Phân tách mã nguồn kế thừa và phần nhóm tự phát triển

Để minh bạch nguồn gốc kỹ thuật phục vụ đánh giá và vấn đáp, Bảng PL.1 phân tách rõ các thư viện/nền tảng mã nguồn mở mà nhóm kế thừa với các mô-đun cốt lõi do nhóm tự thiết kế và lập trình.

**Bảng PL.1. Phân tách thành phần kế thừa và tự phát triển**

| Thành phần / Nền tảng | Phần kế thừa (Thư viện / SDK có sẵn) | Phần nhóm tự thiết kế & hiện thực |
| :--- | :--- | :--- |
| **`LOCKER_NODE` (Yolo UNO)** | Nền tảng Tasmota32-S3 (Wi-Fi, MQTT, Web UI, WS2812B, Buzzer, OTA HTTP, Berry engine), API `<esp_now.h>` của ESP-IDF. | `common/protocol.h` (gói tin 11 byte + CRC-8), `xdrv_120_locker.ino` (điều khiển 28BYJ-48 không chặn, HC-SR04 `median5`, IR, `s_rx_queue` chống race condition, ACK/chống lặp lệnh), `berry/autoexec.be` (watchdog 2 giây). |
| **`LOCKER_CAM` (ESP32-S3-CAM)** | Arduino-ESP32 (`esp_camera`, `WebServer`, `Preferences`, `Update`), `PubSubClient`, `ArduinoJson`, `ESP_TF` (TFLM + ESP-NN). | Kiến trúc 6 Task FreeRTOS + Mutex (`main.cpp`), máy trạng thái 7 trạng thái nhận có điều kiện (`bay_fsm.cpp`), `espnow_link.cpp` (ARQ + Auto-MAC), Webserver cục bộ 12 route (`web_server.cpp`), tiền xử lý C đồng nhất `img2feat.c`, bộ bao suy luận `cnn_infer.cpp` & `tinyml.cpp`, tiến trình `ota.cpp`. |
| **Huấn luyện AI (`ML/`)** | Khung `Keras 3`, `PyTorch`, `TensorFlow Lite Converter`, xương sống `MobileNetV2` khởi tạo trọng số. | Công cụ thu thập `collect_dataset.py`, pipeline đồng nhất C DLL (`imgToDF.py`, `procData.py`), kịch bản huấn luyện 2 pha & lượng tử hóa giữ 2 lớp float (`cnnModel.py`), kiểm tra chéo mã băm `preproc_hash`. |
| **PC IoT Gateway (`gateway/`)** | Docker `eclipse-mosquitto:2.0.15`, `paho-mqtt`, `sqlite3`, `opencv-python`, `pyzbar`, `streamlit`, `smtplib`. | Cầu nối `gateway_bridge.py` & `coreiot_client.py` (Gateway API 3 thiết bị con + 12 RPC), `offline_buffer.py`, `ota_server.py`, `qr_reader.py` & `qr_service.py`, hệ thống OTP SHA-256 (`otp.py`), CSDL (`db.py`), Email (`notifier.py`), giao diện Kiosk (`kiosk.py`) và Event Recorder (`events.py`). |
| **Nền tảng CoreIOT (`coreiot/`)** | Dịch vụ đám mây CoreIOT / ThingsBoard, các loại Rule Node và Widget chuẩn. | Cấu hình kiến trúc 1 Gateway + 3 thiết bị con, thiết kế Dashboard (`dashboard.json`) và xây dựng toàn bộ 5 nhánh luật TBEL `R1–R5` (`rulechain.json`). |

## Phụ lục B. Kịch bản quay Video Demo minh chứng yếu tố công nghệ

| Phân cảnh | Thời lượng dự kiến | Nội dung trình diễn thực tế | Mã công nghệ minh chứng |
| :---: | :---: | :--- | :---: |
| 1 | `00:00 – 00:45` | Giới thiệu mô hình phần cứng tủ 1 ngăn, đấu nối Yolo UNO + ESP32-S3-CAM và tổng quan kiến trúc. | Tổng quan |
| 2 | `00:45 – 01:30` | Mở Webserver cục bộ `LOCKER_CAM` (`/`, `/roi`, `/dataset`, `/espnow`), trình diễn truyền nhận ESP-NOW thời gian thực và đèn/chốt trên Yolo UNO. | `T06`, `T07` |
| 3 | `01:30 – 02:30` | Trình diễn quy trình thu thập ảnh ROI, log huấn luyện `ML/model_cnn_v2` (`90.47%` INT8) và chạy `/classify` trên hộp nguyên vẹn vs hộp móp. | `T04`, `T05` |
| 4 | `02:30 – 03:45` | Luồng Shipper gửi hàng trên Kiosk: quét mã QR đơn hàng thường (`BOX_OK`), chốt mở, đặt hộp, TinyML kiểm định, tủ tự khóa và Email OTP gửi tới người nhận. | `T08`, `T09`, `T10`, `T13` |
| 5 | `03:45 – 04:45` | Luồng kiểm định hàng móp: (a) đơn hàng dễ vỡ (`fragile=true`) bị từ chối `REJECTED` + còi báo; (b) đơn hàng thường (`fragile=false`) nhận có cờ `damaged_warning` + ảnh bằng chứng. | `T04`, `T12`, `T13`, `N06` |
| 6 | `04:45 – 05:30` | Luồng Khách hàng nhập OTP sai 3 lần (`OTP_BRUTEFORCE`, khóa 60s), sau đó nhập OTP đúng mở chốt nhận hàng về `EMPTY`. | `T10`, `N06` |
| 7 | `05:30 – 06:15` | Trình diễn an ninh & chịu lỗi: mở tủ trái phép kích hoạt `TAMPER` (còi kêu + Alarm CoreIOT); ngắt nguồn CAM quá 10 giây kích hoạt Berry Watchdog khóa chốt + LED tím; ngắt Internet kiểm tra `offline_buffer.db` gửi bù. | `T06`, `T08`, `T12`, `T13`, `T15` |
| 8 | `06:15 – 07:15` | Trình diễn CoreIOT Dashboard (`LOCKER_01`, `LOCKER_NODE`, `LOCKER_CAM`), gửi lệnh RPC điều khiển từ xa và thực hiện cập nhật firmware OTA. | `T11`, `T14`, `T15` |
| 9 | `07:15 – 08:00` | Trình diễn giao diện Quản trị & Event Recorder (`N06`, cổng `8502`): xem 4 KPI, lọc 10 loại sự kiện kèm ảnh bằng chứng, cấp lại OTP và xuất tệp CSV. | `N06` |

## Phụ lục C. Khai báo phạm vi sử dụng công cụ AI

Trong quá trình thực hiện Bài tập lớn, nhóm tuân thủ nguyên tắc liêm chính học thuật và khai báo minh bạch phạm vi sử dụng các công cụ hỗ trợ AI (như mô hình ngôn ngữ lớn / trợ lý lập trình):
* **Phạm vi sử dụng:**
  1. Tra cứu tài liệu kỹ thuật (ESP-IDF, Tasmota32 hook `Xdrv`, cấu trúc CoreIOT Gateway MQTT API, cú pháp TBEL và TFLite Micro).
  2. Hỗ trợ gợi ý cấu trúc khung mã nguồn ban đầu, viết các bộ kiểm thử tự động (`tests/`), chẩn đoán lỗi phần cứng/phần mềm trong quá trình tích hợp (như lỗi xung đột chân strapping, lỗi `Buzzer` thụ động trên Tasmota, lỗi xử lý `meta_json` trong `events.py`).
  3. Hỗ trợ rà soát ngữ pháp, cấu trúc trình bày và định dạng bảng biểu cho báo cáo.
* **Phần nhóm trực tiếp thực hiện và chịu trách nhiệm hoàn toàn:** Thiết kế kiến trúc hệ thống và sơ đồ mạch phần cứng; lắp ráp, hàn/đấu nối và hiệu chuẩn phần cứng thực tế trên Yolo UNO và ESP32-S3-CAM; tự thu thập bộ dữ liệu ảnh, tự chạy huấn luyện/đánh giá các phiên bản mô hình AI trên phần cứng của nhóm; biên dịch, nạp firmware, cấu hình trực tiếp CoreIOT và thực hiện toàn bộ các thử nghiệm vận hành thực tế. Mọi thành viên trong nhóm đều hiểu rõ mã nguồn thuộc phạm vi phụ trách và sẵn sàng giải trình, vấn đáp trực tiếp trước giảng viên.
