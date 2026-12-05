# TÀI LIỆU TỔNG HỢP CUỐI CÙNG PHỤC VỤ BÁO CÁO & PHẢN BIỆN — THÀNH VIÊN 2 (`IoT Infrastructure & Network`)

> **Dự án:** Tủ Giao Nhận Hàng Thông Minh AIoT (*Smart Parcel Locker with Damaged Box Detection*)  
> **Phạm vi phụ trách của Thành viên 2:** `T06` (ESP-NOW, `1.5đ`), `T08` (IoT Gateway trên PC, `1.0đ`), `T14` (OTA 2 thiết bị, `2.0đ`), `T15` (Gateway CoreIOT đồng bộ 3 thiết bị logic & RPC 2 chiều, `2.0đ`) — tổng **`6.5 điểm`** trong lõi an toàn **`9.0 điểm`**.  
> **Nhánh hiện tại:** `feat/tv2-espnow-gateway` (đã đồng bộ với `origin/dev` tại commit `29762bc`).

---

## Mục lục
1. [Phần 1: Tổng quan Dự án & Phạm vi Phụ trách của Thành viên 2](#phần-1-tổng-quan-dự-án--phạm-vi-phụ-trách-của-thành-viên-2)
2. [Phần 2: Phần cứng & Firmware `Yolo UNO` (`LOCKER_NODE`)](#phần-2-phần-cứng--firmware-yolo-uno-locker_node)
3. [Phần 3: Giao thức Truyền thông Biên ESP-NOW (`T06`)](#phần-3-giao-thức-truyền-thông-biên-esp-now-t06)
4. [Phần 4: Kiến trúc FreeRTOS, Bộ nhớ & Module Camera/TinyML trên `ESP32-S3-CAM` (`LOCKER_CAM`)](#phần-4-kiến-trúc-freertos-bộ-nhớ--module-cameratinyml-trên-esp32-s3-cam-locker_cam)
5. [Phần 5: Kiến trúc MQTT 2 Tầng (2 Broker), PC Gateway (`T08`) & Đồng bộ CoreIOT (`T15`)](#phần-5-kiến-trúc-mqtt-2-tầng-2-broker-pc-gateway-t08--đồng-bộ-coreiot-t15)
6. [Phần 6: Cơ chế Cập nhật Firmware Từ xa OTA (`T14`) & Anti-Rollback](#phần-6-cơ-chế-cập-nhật-firmware-từ-xa-ota-t14--anti-rollback)
7. [Phần 7: Các Sự cố Kỹ thuật Thực tế Đã Phát hiện & Khắc phục](#phần-7-các-sự-cố-kỹ-thuật-thực-tế-đã-phát-hiện--khắc-phục)
8. [Phần 8: Sổ tay Vận hành, Lệnh Test & Khung Bảng Số liệu Đo đạc TV2](#phần-8-sổ-tay-vận-hành-lệnh-test--khung-bảng-số-liệu-đo-đạc-tv2)
9. [Phần 9: Ngân hàng Câu hỏi Phản biện & Gợi ý Trả lời Chuẩn (25 Câu)](#phần-9-ngân-hàng-câu-hỏi-phản-biện--gợi-ý-trả-lời-chuẩn-25-câu)
10. [Phần 10: Giải thích Chuyên sâu Các Cơ chế Kỹ thuật Ngầm & Khuôn mẫu Code MQTT](#phần-10-giải-thích-chuyên-sâu-các-cơ-chế-kỹ-thuật-ngầm--khuôn-mẫu-code-mqtt)

---

## Phần 1: Tổng quan Dự án & Phạm vi Phụ trách của Thành viên 2

### 1.1. Bài toán thực tế & Mô hình nghiệp vụ tủ
Dự án giải quyết 2 vấn đề của việc giao nhận thương mại điện tử: (1) người nhận không có mặt đúng lúc để gặp shipper, và (2) tranh chấp trách nhiệm khi vỏ hộp bị móp méo hoặc giao nhầm đơn hàng.

- **Mô hình tủ:** **Tủ dùng chung có đăng ký trước đơn hàng (*Pre-registered Shared Locker*)** — không phải tủ cá nhân gắn chết cho 1 người, cũng không phải tủ công cộng mở tự do ai đặt gì cũng được:
  1. Đơn hàng được đăng ký trước vào bảng `orders` (`tracking_code`, `recipient_name`, `recipient_phone`, `status = 'PENDING'`) trong SQLite (`gateway/app/locker.db`).
  2. Khi shipper đến gửi, shipper nhập/chọn mã vận đơn hợp lệ tại Kiosk → ngăn tủ trống (`bay_id = 1`, có thể mở rộng thành $N$ ngăn) được gán **tạm thời** cho `current_tracking` đó và mở chốt.
  3. Shipper đặt hộp vào → cảm biến báo có hàng ổn định 2 giây → `LOCKER_CAM` chạy **TinyML** kiểm tra móp méo (kết hợp cờ hàng dễ vỡ `fragile`) song song với **Gateway QR Service** đọc mã QR đối chiếu đơn hàng → chốt khóa (`OCCUPIED`), sinh mã **OTP 6 số dùng 1 lần**.
  4. Người nhận nhập đúng OTP tại Kiosk → tủ mở (`OPEN_PICKUP`) → lấy hàng ra → đơn thành `DELIVERED`, ngăn tủ tự giải phóng về `EMPTY` (`current_tracking = NULL`) để phục vụ đơn hàng kế tiếp.

### 1.2. Kiến trúc hệ thống 3 tầng

```text
┌───────────────────────────────────────────────────────────────────────────┐
│ TẦNG 1: THIẾT BỊ BIÊN (EDGE) — hoạt động độc lập khi mất Router/Internet  │
│                                                                           │
│  [Yolo UNO — LOCKER_NODE] ◄══ ESP-NOW (11B, CRC8, ACK) ══► [ESP32-S3-CAM — LOCKER_CAM]
│  • Tasmota32-S3 + xdrv_120_locker.ino  • FreeRTOS 5 Task + TinyML MobileNetV2
│  • HC-SR04 (phân áp ECHO) + IR LM393   • OV3660 SVGA + LED trắng (255,255,255)
│  • Stepper 28BYJ-48 + WS2812B + Buzzer • bay_fsm (Single Source of Truth) + OTA
│  • Berry Watchdog (berry/autoexec.be)  • WebServer LAN (:80) + MQTT Client
└───────────────┬───────────────────────────────────────────┬───────────────┘
                │ MQTT LAN (:1883)                          │ MQTT LAN (:1883) + HTTP (:80)
                ▼                                           ▼
┌───────────────────────────────────────────────────────────────────────────┐
│ TẦNG 2: PC GATEWAY (Mạng LAN nội bộ)                                      │
│  • Broker 1: Eclipse Mosquitto 2.0.15 (Docker, cổng 1883, user/password) │
│  • gateway_bridge.py: Cầu nối 2 Broker + Ánh xạ 3 thiết bị logic         │
│  • offline_buffer.py: Đệm SQLite (gateway/offline_buffer.db) khi mất mạng │
│  • ota_server.py: HTTP Server nội bộ cổng 8000 (gateway/ota_bins/)        │
│  • qr_service.py / qr_reader.py: Lấy GET /capture?roi=1 đọc QR đối chiếu │
│  • Kiosk (kiosk.py), Event Recorder (events.py), OTP/SQLite (otp.py/db.py)│
└──────────────────────────────────┬────────────────────────────────────────┘
                                   │ MQTT Gateway API (app.coreiot.io:1883)
                                   ▼
┌───────────────────────────────────────────────────────────────────────────┐
│ TẦNG 3: CLOUD (CoreIOT / ThingsBoard)                                     │
│  • Broker 2: app.coreiot.io:1883 (1 Access Token Gateway duy nhất)        │
│  • 3 thiết bị con tự tạo: LOCKER_01 | LOCKER_NODE | LOCKER_CAM            │
│  • Dashboard quản trị (RPC unlockLocker/resetLocker/otaUpgrade), Rule R1–R5│
└───────────────────────────────────────────────────────────────────────────┘
```

### 1.3. Tổng hợp công việc & mã nguồn bàn giao của Thành viên 2

| Mã mục tiêu | Tên hạng mục | Mã nguồn / Sản phẩm bàn giao | Trạng thái |
| :--- | :--- | :--- | :--- |
| **Đấu nối & Driver Node** (`2.1–2.3, 2.5`) | Phần cứng `Yolo UNO`, Tasmota custom driver & Berry Watchdog | `firmware/node_tasmota/xdrv_120_locker.ino`, `firmware/node_tasmota/berry/autoexec.be` | Đã chạy thực tế ổn định (`HC-SR04 = 191–192 mm`) |
| **T06** (`1.5đ`, mục `2.4`) | Giao thức ESP-NOW hai chiều có ACK, retry, CRC-8, RTT & heartbeat | `common/protocol.h`, `firmware/cam_edge/include/espnow_link.h`, `firmware/cam_edge/src/espnow_link.cpp` | Đã chạy thực tế (`CamHbMs ~409–1606 ms`, exposed `espnow_rtt_ms`) |
| **T08** (`1.0đ`, mục `2.6`) | Mosquitto Docker có xác thực & tầng Gateway LAN | `gateway/docker-compose.yml`, `gateway/mosquitto/mosquitto.conf`, `gateway/bridge/offline_buffer.py`, `.env.example` | Đã cấu hình & kiểm thử từng phần |
| **T14** (`2.0đ`, mục `2.7`) | OTA cho cả `LOCKER_CAM` (CoreIOT + Web) và `LOCKER_NODE` (Tasmota) | `firmware/cam_edge/include/ota.h`, `firmware/cam_edge/src/ota.cpp`, `gateway/bridge/ota_server.py` | Đã biên dịch, tích hợp Gateway & Web `/update` |
| **T15** (`2.0đ`, mục `2.6`) | Cầu nối CoreIOT Gateway API tách 3 thiết bị logic & RPC 2 chiều | `gateway/bridge/gateway_bridge.py`, `gateway/bridge/coreiot_client.py`, `firmware/cam_edge/src/mqtt_link.cpp` | Đã test Token `CoreIOTClient` thật (`CONNECTED: True`) |
| **Đo đạc & Tài liệu** (`2.8`) | Bộ benchmark độ trễ/mất gói & tài liệu vận hành/báo cáo | `tests/rpc_latency.py`, `tests/espnow_bench/*`, `docs/co_che_hoat_dong_firmware_bao_cao.md`, `docs/huong_dan_van_hanh_va_mqtt.md`, file báo cáo tổng hợp này | Sẵn sàng chạy lấy số liệu CSV & viết báo cáo |

---

## Phần 2: Phần cứng & Firmware `Yolo UNO` (`LOCKER_NODE`)

### 2.1. Sơ đồ đấu nối phần cứng trên `OhStem Yolo UNO` (ESP32-S3)

| Linh kiện | Chân linh kiện | Chân trên **Yolo UNO** | Ghi chú kỹ thuật quan trọng |
| :--- | :--- | :--- | :--- |
| **Cảm biến hồng ngoại IR LM393** | `VCC` / `GND` / `DO` | **`3.3V`** / **`GND`** / **`D2` (`GPIO 5`)** | Cấp nguồn `3.3V` để mức logic `DO` không vượt quá `3.3V`; đọc trực tiếp bằng `digitalRead()` (không gán `Switch1` của Tasmota). |
| **Cảm biến siêu âm HC-SR04** | `VCC` / `GND` / `TRIG` / `ECHO` | **`5V`** / **`GND`** / **`D4` (`GPIO 7`)** / **`D5` (`GPIO 8`)** | Tắt `#undef USE_SR04` mặc định của Tasmota. Chân `ECHO` mức `5V` **bắt buộc qua cầu phân áp `1 kΩ / 2 kΩ`** hạ xuống `~3.33V` trước khi vào `D5` để bảo vệ GPIO. |
| **Động cơ bước 28BYJ-48 + ULN2003** | `+` / `-` / `IN1..IN4` | **`5V`** / **`GND`** / **`A0, A1, D3, A3`** (`GPIO 1, 2, 6, 4`) | Dùng `D3` (`GPIO 6`) cho `IN3` thay cho `A2` (`GPIO 3`) nhằm tránh xung đột chân strapping khi boot. |
| **Thanh 8 LED WS2812B** | `5V` / `GND` / `DIN` | **`5V`** / **`GND`** / **`D8` (`GPIO 17`)** | Nối đúng chiều mũi tên vào `DIN`, giữ độ sáng `Dimmer <= 30%` tránh sụt áp mạch. |
| **Còi Buzzer 5V** | Qua NPN `2SC1815` + trở `1 kΩ` | **`D9` (`GPIO 18`)** | `D9` → `1 kΩ` → cực `B`; cực `E` → `GND`; cực `C` → âm Buzzer; dương Buzzer → `5V`. |

*(Chi tiết cầu phân áp HC-SR04: chân `ECHO` nối đầu 1 của trở `1 kΩ` → đầu kia nối chung với chân `D5` (`GPIO 8`) và đầu 1 của trở `2 kΩ` → đầu còn lại của trở `2 kΩ` nối `GND`.)*

### 2.2. Mô hình lập lịch Tasmota + Driver `xdrv_120_locker.ino`
Tasmota32-S3 chạy toàn bộ vòng lặp chính trong `loopTask` ở **Core 1** theo mô hình **Cooperative Scheduler (lập lịch tuần tự không cắt ngang)**:

```text
[Core 0] Task Wi-Fi (ESP-IDF ngầm) ──► Bắt gói ESP-NOW -> on_espnow_recv() -> đẩy vào s_rx_queue (< 5 µs)
                                                                                     │
[Core 1] loopTask (Tasmota main)   ──► LockerLoop() -> WebServerLoop() -> MqttLoop() -> LockerEvery50ms()
                                        (nhích bước 28BYJ-48)                           (đọc s_rx_queue + đo HC-SR04)
```

- **Lý do bắt buộc dùng `s_rx_queue`:** `on_espnow_recv()` chạy trong `Task Wi-Fi` ở **Core 0**, còn Tasmota xử lý Web/MQTT/JSON trên **Core 1**. Nếu Core 0 gọi thẳng `ExecuteCommand()` của Tasmota sẽ gây **Race Condition** làm treo mạch. Vì vậy callback ở Core 0 chỉ đẩy gói 11 byte thô vào `s_rx_queue`, còn `process_rx_queue()` ở Core 1 (`LockerEvery50ms()`) mới lấy ra giải mã và thực thi.

### 2.3. Lập trình Non-blocking cho động cơ, lọc nhiễu cảm biến & Watchdog Berry
1. **Động cơ bước 28BYJ-48 (`LockerLoop`):**
   - Để xoay góc $90^\circ$ cần **`1024 bước`** (half-step), chu kỳ mỗi bước **`1800 µs` (`1.8 ms`)** → tổng thời gian đóng/mở ~`1.84 giây`.
   - Không dùng `delay()` chặn CPU; mỗi vòng `FUNC_LOOP` kiểm tra `micros() - s_last_step_us >= 1800`, nếu chưa tới lượt hoặc đã chạm `s_target_step` thì thoát ngay (`< 1 µs`).
   - Ngay khi tới đích, `stepper_release()` đưa cả 4 cuộn dây về `LOW` để chống nóng cuộn dây và tiết kiệm dòng (hộp số giảm tốc 1:64 tự giữ lực khóa).
2. **HC-SR04 + Lọc trung vị trượt & IR (`LockerEvery50ms`):**
   - Cứ mỗi **`100 ms`** (`2 × 50 ms`), phát đúng 1 xung đo (`pulseIn(ECHO, HIGH, 6000)` — timeout `6 ms` tương ứng tầm ~1 m), lưu vào mảng vòng 5 mẫu `s_dist_buf[5]` rồi lấy **`median5()`** (trung vị 0,5 giây gần nhất).
   - Chu kỳ `100 ms` đảm bảo **≥ 60 ms** theo khuyến nghị chống dội âm trong datasheet HC-SR04 và chỉ tiêu tốn `1–6%` thời gian CPU.
   - Logic hợp nhất phát hiện hàng: `present = (IR == 1) || (height_mm > 20)`. Phải giữ ổn định liên tục **≥ 2000 ms** mới chốt `s_stable_present` và bật cờ `changed = 1`.
   - **Lệnh Tasmota:** `Latch 1`/`Latch 0` (điều khiển chốt), `LockerCalib` (đặt mức đáy tủ trống; kết quả đo thật sau calib ổn định ở **`191–192 mm`, sai số `±1 mm`**).
3. **Berry Script Watchdog (`firmware/node_tasmota/berry/autoexec.be`):**
   - Dùng `tasmota.add_cron("*/2 * * * * *", ...)` chạy mỗi **2 giây** (độc lập với chu kỳ `TelePeriod` mặc định 300s), đọc trường `Locker.CamHbMs` từ `tasmota.read_sensors()`.
   - Khi **`CamHbMs > 10000 ms`** (mất nhịp tim CAM quá 10 giây): tự gọi `Latch 0` khóa chốt an toàn, nhấp nháy 8 LED màu tím (`800080` ↔ `180018`), và publish `{"alert":"CAM_HEARTBEAT_LOST","age_ms":...}` lên `tele/locker_node/ALERT`.
   - Khi CAM hồi phục (`CamHbMs <= 10000 ms`): khôi phục LED xanh lá `00FF00` và publish `{"alert":"CAM_HEARTBEAT_RESTORED"}`.

---

## Phần 3: Giao thức Truyền thông Biên ESP-NOW (`T06`)

### 3.1. Định dạng gói tin 11 byte dùng chung (`common/protocol.h`)
Cả hai chiều truyền dùng struct `__attribute__((packed))` cố định đúng **11 byte** (được kiểm tra tại thời điểm biên dịch bằng `static_assert`), phiên bản `PROTO_VER = 1`, kênh sóng `ESPNOW_CHANNEL = 6`:

1. **Chiều `LOCKER_NODE → LOCKER_CAM` (`node_pkt_t`, `11 B`, gửi `5 Hz`):**
   - `ver (1 B)` | `type (1 B: MSG_NODE_STATUS / MSG_HEARTBEAT)` | `seq (2 B)` | `ir_state (1 B)` | `present (1 B)` | `changed (1 B)` | `height_mm (2 B)` | `latch_pos (1 B)` | `crc8 (1 B)`.
2. **Chiều `LOCKER_CAM → LOCKER_NODE` (`edge_cmd_t`, `11 B`):**
   - `ver (1 B)` | `type (1 B: MSG_EDGE_CMD / MSG_ACK / MSG_HEARTBEAT)` | `seq (2 B)` | `cmd (1 B: CMD_LATCH / CMD_LED / CMD_BUZZER / CMD_CALIB)` | `arg (1 B)` | `rgb (4 B)` | `crc8 (1 B)`.

### 3.2. Các cơ chế đảm bảo độ tin cậy (`espnow_link.cpp` & `xdrv_120_locker.ino`)
- **Kiểm lỗi `CRC-8` (đa thức `0x07`):** tính trên 10 byte đầu; gói tin sai `crc8` hoặc sai `PROTO_VER` bị loại bỏ ngay khi vừa nhận.
- **Stop-and-Wait ARQ & chống lặp lệnh (`CAM → Node`):**
  - Mỗi lệnh `edge_cmd_t` từ `s_tx_queue` được `task_espnow_tx` gắn `seq` tăng dần (khởi tạo ngẫu nhiên `esp_random() % 60000 + 1` khi boot để tránh trùng `seq` cũ trước khi CAM reset).
  - Bấm giờ `micros()` trước lúc gửi, chờ `s_ack_sem` mang đúng `seq` tối đa **`50 ms`**; nếu timeout sẽ **gửi lại tối đa 3 lần** (`retries`). Khi nhận được `MSG_ACK`, tính RTT (`last_rtt_us`, trung bình trượt EMA `avg_rtt_us`) và công bố qua `GET /espnow` cũng như `espnow_rtt_ms` trên MQTT.
  - Phía Yolo UNO luôn trả `MSG_ACK(seq)` trước, sau đó đối chiếu `seq == s_last_rx_cmd_seq`: nếu trùng (do gói ACK trước bị rớt khiến CAM gửi lại) thì bỏ qua không xoay chốt/kêu còi lặp lại.
- **Lặp cờ `changed = 1` (`Node → CAM`):** vì chiều trạng thái `5 Hz` không dùng ACK từng gói, mỗi khi trạng thái hàng thay đổi ổn định 2 giây, Yolo UNO giữ cờ `changed = 1` trong **4 gói liên tiếp (~`600 ms`)** để đảm bảo CAM nhận đủ dù rớt 1–2 gói vô tuyến.
- **Đồng bộ kênh & Auto-Discovery MAC:**
  - Khi chưa vào được Router: CAM bật AP `LOCKER_CAM_SETUP` trên kênh `6` (và tắt scan Wi-Fi); Yolo UNO chạy `espnow_enforce_channel()` mỗi `3s` ép radio về kênh `6`.
  - Ban đầu cả hai gửi Broadcast (`FF:FF:FF:FF:FF:FF`), ngay khi nhận được gói hợp lệ đầu tiên thì tự trích xuất MAC nguồn (`learn_node_mac()` / `process_rx_queue()`), gọi `esp_now_add_peer()` và chuyển sang truyền Unicast có ACK.
  - **Lưu ý vận hành:** Nếu *chỉ một mạch* đã nối được vào Router ở kênh khác `6` (vd. kênh `11`) trong khi mạch còn lại chưa nối Router (đang ở kênh `6`) thì hai mạch sẽ lệch kênh cho tới khi cả hai cùng vào chung Router.

### 3.3. Luồng nhận gói ESP-NOW: Callback Core 0 ⇄ Core 1 & Phân loại Frame Wi-Fi
- **Không cần tự tạo `task_espnow` ở Core 0:** Khi ESP32 bật Wi-Fi, driver hệ thống (`wifi` task) của Espressif tự chạy ngầm trên **Core 0** để liên tục nghe sóng 2.4 GHz.
- **Cách chip phân biệt gói ESP-NOW với gói Wi-Fi/MQTT thường:**
  - Hai loại gói dùng chung sóng 2.4 GHz, nhưng gói **ESP-NOW** mang nhãn riêng ở header IEEE 802.11 (*Vendor-Specific Action Frame* của Espressif).
  - Phần code xử lý ở tầng này nằm trong thư viện nhị phân đóng của SDK Espressif (`libnet80211.a` và `libespnow.a` trong gói PlatformIO `framework-arduinoespressif32/tools/sdk/esp32s3/lib/`, khai báo giao diện qua `esp_now.h`).
  - Driver tự phân loại: gói Wi-Fi thường (HTTP/MQTT) được đẩy lên ngăn xếp **TCP/IP**, còn gói ESP-NOW được tách dữ liệu bên trong và gọi thẳng vào hàm callback đã đăng ký.
- **Cơ chế `esp_now_register_recv_cb(LockerEspNow::on_recv)`:**
  - Lệnh này chạy **1 lần lúc khởi tạo** trong `espnow_init_locker()` (`xdrv_120_locker.ino`) để đăng ký `LockerEspNow::on_recv` với thư viện ESP-NOW. Từ đó về sau, mỗi khi nhận được 1 gói ESP-NOW, Core 0 tự động gọi `on_recv` và truyền kèm MAC nguồn, con trỏ dữ liệu (`data`) và độ dài (`len`).
- **Truyền tay Core 0 → Core 1 qua `s_rx_queue`:**
  - **Core 0 (`LockerEspNow::on_recv`):** chỉ đóng gói `RxMsg` và đẩy ngay vào hàng đợi FreeRTOS `s_rx_queue` bằng `xQueueSend(..., 0)` (không chờ, không xử lý nặng để tránh treo task Wi-Fi).
  - **Core 1 (`process_rx_queue()` trong `LockerEvery50ms()`):** cứ mỗi `50 ms`, Tasmota rút gói từ `s_rx_queue`, lọc lại `ver == PROTO_VER`, `type`, kích thước `11 byte` và `proto_crc8()` (loại bỏ gói của thiết bị lạ xung quanh) rồi mới trả `MSG_ACK` và điều khiển chốt/LED/còi. *(Bên `LOCKER_CAM` cũng dùng đúng cơ chế callback Core 0 → `s_rx_queue` → `task_fsm_ai` Core 1 tương tự.)*

---

## Phần 4: Kiến trúc FreeRTOS, Bộ nhớ & Module Camera/TinyML trên `ESP32-S3-CAM` (`LOCKER_CAM`)

### 4.1. Phân bổ Task FreeRTOS 2 nhân (`firmware/cam_edge/src/main.cpp`)
`setup()` khởi tạo tuần tự Wi-Fi, ESP-NOW, Camera, TinyML, FSM, OTA, MQTT, WebServer rồi khởi chạy **5 Task riêng biệt** và gọi `vTaskDelete(nullptr)` trong `loop()` để giải phóng hoàn toàn `loopTask` mặc định:

| Nhân CPU | Tên Task | Stack | Ưu tiên | Nhiệm vụ chính |
| :---: | :--- | :---: | :---: | :--- |
| **Core 0** *(Hệ thống)* | `Task Wi-Fi` *(ngầm ESP-IDF)* | Hệ thống | 23 | Quản lý radio 2.4 GHz, gọi callback `on_recv()` đẩy gói vào `s_rx_queue` hoặc nhả `s_ack_sem`. |
| **Core 0** | `task_espnow_tx` | `4096 B` | 3 | Gửi lệnh `edge_cmd_t`, chờ `MSG_ACK` 50 ms (retry 3 lần), phát `MSG_HEARTBEAT` mỗi 2 giây. |
| **Core 0** | `task_net` | `8192 B` | 1 | Giữ `WiFi.setSleep(false)`, tự reconnect Wi-Fi / thoát AP tạm sau mất điện, `mqtt_link_loop()`, `ota_loop()`. |
| **Core 0** | `task_button` | `2048 B` | 1 | Đọc nút `BOOT` (`GPIO 0`), giữ $\ge 3$ giây để xóa Wi-Fi NVS và khởi động lại vào AP mode. |
| **Core 1** *(Ứng dụng & AI)* | `task_web` | `16384 B` | 2 | WebServer HTTP cổng 80 (`/`, `/capture`, `/roi`, `/classify`, `/crop`, `/calib`, `/model`, `/wifi`, `/mqtt`, `/espnow`, `/update`). |
| **Core 1** | `task_fsm_ai` | `16384 B` | 2 | Nhận gói từ `espnow_link_rx_queue()`, chạy `bay_fsm_tick()`, điều phối TinyML (`run_ai_if_verifying()`). |

> **Hai điểm tối ưu cốt lõi trên `LOCKER_CAM`:**
> 1. **Đưa `task_web` sang Core 1 + Stack `16384 B`:** Suy luận CNN trên ảnh `96×96` mất `~6,2 giây`. Nếu chạy `GET /classify` trên Core 0, CPU bị chiếm quá `5 giây` sẽ kích hoạt **Task Watchdog Reset** của `IDLE0`; đồng thời stack `8 KB` không đủ cho TFLite Micro. Bỏ `task_led` (điều khiển LED onboard trực tiếp theo sự kiện FSM & `CaptureLedGuard`) và chuyển `task_web` sang Core 1 với stack `16 KB` giúp suy luận ổn định 100%.
> 2. **Tắt Wi-Fi Modem Sleep (`WiFi.setSleep(false)`):** loại bỏ độ trễ đánh thức radio DTIM, rút thời gian `GET /capture` từ `> 4 giây` xuống còn **`~0,25 giây`**.
> 3. **Đồng bộ bằng 3 Mutex:** `s_cam_mutex` (`camera.cpp`), `s_lock` (`tinyml.cpp`), `s_fsm_mutex` (`bay_fsm.cpp`).

### 4.2. Tổ chức Bộ nhớ Flash 16 MB, SRAM & PSRAM (`default_16MB.csv`)
Bảng phân vùng không cố định trong chip mà được chọn bằng `board_build.partitions = default_16MB.csv` trong `firmware/cam_edge/platformio.ini` (QIO 16 MB Flash + OPI 8 MB PSRAM):

| Phân vùng | Địa chỉ đầu | Dung lượng | Dữ liệu lưu trữ & Vai trò |
| :--- | :--- | :---: | :--- |
| *(Hệ thống)* | `0x0000` | `36 KB` | Bootloader (`0x0000`) & Bảng phân vùng Partition Table (`0x8000`). |
| **`nvs`** | `0x9000` | `20 KB` | Lưu key-value cấu hình nhỏ (`Preferences`): `locker_cam` (Wi-Fi, ROI), `locker_mqtt` (Broker LAN), `locker_fsm` (trạng thái tủ, `fragile`, `dmg_warn`), `locker_ota` (`pending_ver`). Khả dụng thực tế ~15–16 KB (giữ 1 trang 4 KB chống mòn). |
| **`otadata`** | `0xE000` | `8 KB` | Con trỏ khe khởi động hiện tại (`app0` / `app1`) và cờ xác thực Anti-Rollback OTA. |
| **`app0`** (`ota_0`) | `0x10000` | `6,25 MB` | Khe chạy firmware hiện tại: chiếm **`~1,85 MB` (`28,2%`)**, chứa mã chương trình + mảng model CNN `cnn_model_data.h` (`641 KB`). |
| **`app1`** (`ota_1`) | `0x650000` | `6,25 MB` | Khe dự phòng cho cơ chế OTA kép A/B. |
| **`spiffs`** | `0xC90000` | `3,375 MB` | Mount bằng **LittleFS**, lưu tệp ảnh nền `/tinyml_bg.bin` (`~18 KB`, còn trống hơn `3,3 MB`). *(Phải tách khỏi NVS vì blob ảnh nền vượt giới hạn phân vùng NVS `20 KB` và được ghi theo khối `512 B` qua buffer DRAM để an toàn khi đọc từ PSRAM.)* |
| **`coredump`** | `0xFF0000` | `64 KB` | Lưu dump hệ thống khi gặp lỗi nghiêm trọng. |

- **SRAM nội (`320 KB`):** tĩnh chiếm **`~73,3 KB` (`22,4%`)**, chứa stack các task FreeRTOS (`40 KB`), queue/mutex và bộ đệm mạng.
- **PSRAM OPI (`8 MB`):** chứa 2 frame buffer camera SVGA `800×600`, bộ đệm giải mã/cắt ROI, ngữ cảnh `i2f_ctx_t` (`~77 KB`), và Tensor Arena của TFLM (`353 KB`); sau khởi tạo còn trống **`~7,06 MB`**.

### 4.3. Tổng quan Module Camera nhận diện & Đối chiếu TinyML với Slide bài giảng

**Pipeline 5 bước khi kiểm định bưu kiện (`bay_fsm.cpp` + `tinyml.cpp` + `qr_service.py`):**
1. **Chiếu sáng & Chụp (`camera.cpp` + `CaptureLedGuard`):** Bật LED trắng onboard `(255, 255, 255)` + `GPIO 2`, chờ `500 ms` cho cảm biến **OV3660** (`800×600`) cân bằng phơi sáng, bỏ 1 frame cũ rồi giải mã JPEG → `BGR888`.
2. **Tiền xử lý & Trừ nền (`lib/img2feat/src/img2feat.c`):** Cắt theo vùng **ROI** (`roi_rect`), so sánh với ảnh nền trống trong LittleFS (`/tinyml_bg.bin`) có **bù lệch sáng toàn cục bằng trung vị** (`bg_mask`, `bg_threshold = 40`), tìm vùng liên thông lớn nhất (`min_box_area = 2%`) định vị khung bao hộp + lề `5%`, chuyển ảnh xám BT.601 và co về **`96×96`**. Nếu `!box.found` → kết luận thẳng **`EMPTY`** (`ms.cnn = 0`).
3. **Suy luận TinyML (`lib/cnn_infer/src/cnn_infer.cpp`):** Nạp model **MobileNetV2 (`alpha=0.35`, `641.120 B`, test accuracy `82,26%`)** từ Flash qua thư viện `ESP_TF` (`esp-tflite-micro` + **ESP-NN SIMD**), chuẩn hóa 2 lớp `BOX_OK` vs `BOX_DAMAGED` (tốn `~6,2 giây`). Nếu `conf < 0.70`, `task_fsm_ai` chụp lại tối đa **3 lần**.
4. **Đọc QR song song (`qr_service.py`):** Khi vào `VERIFYING`, CAM phát sự kiện `NEED_QR` → Gateway tải `GET /capture?roi=1` (gửi qua `send_all()` chia gói `1360 B` + nghỉ `5 ms` để không tràn bộ đệm TCP lwIP), đọc QR bằng OpenCV/`pyzbar`, đối chiếu `current_tracking` trong `locker.db`, lưu ảnh bằng chứng rồi trả `qrResult` (`VALID`/`INVALID`/`UNVERIFIED`).
5. **Quyết định FSM (`bay_fsm.cpp`):** Hàng dễ vỡ (`fragile=true`) + móp → `REJECTED`; hàng thường + móp → `OCCUPIED` kèm cờ cảnh báo `damaged_warning = true` + ảnh bằng chứng; QR sai quá 2 lần → `REJECTED`; mất Gateway sau `6 giây` → fallback `UNVERIFIED` khóa theo TinyML.

**Đối chiếu mô hình TinyML của dự án với Slide bài giảng (Lab 4 — TinyML trên ESP32-S3):**

| Tiêu chí trong Slide | Thiết kế thực tế trên `LOCKER_CAM` | Đánh giá |
| :--- | :--- | :--- |
| Quy trình 5 bước (Train Keras → `.tflite` `"TFL3"` → mảng C `.h` `const` trong Flash → `MicroInterpreter::Invoke()`) | `ML/cnnModel.py` → `ML/model_cnn/cnn_model_data.h` (`641 KB` trong Flash) → kiểm tra `"TFL3"` & `TFLITE_SCHEMA_VERSION` trong `cnn_infer.cpp` | Khớp **100%** nguyên lý |
| Thư viện & tăng tốc phần cứng (`esp-tflite-micro` + **ESP-NN SIMD**) | Dùng `nickjgniklu/ESP_TF@^2.1.2` có **ESP-NN SIMD** cho ESP32-S3 | Áp dụng đúng phần nâng cao của slide |
| Chỉ đăng ký Op cần thiết (`MicroMutableOpResolver`) thay vì `AllOpsResolver` | Dùng `MicroMutableOpResolver<14>` cho đúng 14 toán tử CNN (`Conv2D`, `DepthwiseConv2D`, `FullyConnected`, `Softmax`, ...) | Khớp best-practice tiết kiệm Flash |
| Tensor Arena căn chỉnh `alignas(16)`, tuyệt đối **không** đặt trên Stack | Arena `353 KB` cấp phát `heap_caps_aligned_alloc(16, ...)` trong **PSRAM**; ngoài ra có **2 slot** hỗ trợ đổi model nóng | Khớp nguyên tắc & nâng cấp |
| Hỗ trợ `float32` / `int8` & chuẩn hóa đầu vào đồng nhất với lúc train | `cnn_infer.cpp` hỗ trợ cả `float32` và `int8`; bản chạy thật dùng `float32` (`82,24%` > `valid_int8` `79,75%`); tiền xử lý C `img2feat.c` đồng bộ với Python | Chính xác và linh hoạt |
| Ghim **Core 1**, tách khỏi Wi-Fi (Core 0), Queue/Mutex, đo thời gian suy luận | `task_fsm_ai` & `task_web` ghim Core 1 (stack `16384 B`), đồng bộ bằng Queue + 3 Mutex, log chi tiết `ms_capture / ms_crop / ms_cnn` | Đạt trọn vẹn & vượt yêu cầu bài giảng |

---

## Phần 5: Kiến trúc MQTT 2 Tầng (2 Broker), PC Gateway (`T08`) & Đồng bộ CoreIOT (`T15`)

### 5.1. Mô hình 2 MQTT Broker & Lý do không nối ESP32 thẳng lên Cloud
Hệ thống vận hành **2 MQTT Broker độc lập** được nối với nhau bởi `gateway_bridge.py`:
- **Broker 1 (LAN):** **Eclipse Mosquitto `2.0.15`** chạy Docker trên Laptop (`<IP_Laptop>:1883`, xác thực `user/password` tại `gateway/mosquitto/passwd`). Phục vụ `LOCKER_CAM`, `LOCKER_NODE`, `Kiosk` và `Bridge`.
- **Broker 2 (Cloud):** **CoreIOT (`app.coreiot.io:1883`)** do `CoreIOTClient` kết nối bằng 1 Gateway Access Token duy nhất trong `.env`.

**5 lý do kiến trúc bắt buộc qua PC Gateway (không cho ESP32 nối thẳng CoreIOT):**
1. **Chạy được khi mất Internet (*Offline-first*):** Kiosk, OTP, mở/đóng tủ và AI vẫn chạy qua Mosquitto LAN; dữ liệu lên Cloud được đệm trong **SQLite `gateway/offline_buffer.db`** và tự đẩy bù (`_flush_buffer()`) khi có mạng lại.
2. **Gánh tác vụ nặng:** chạy Kiosk/Admin UI, Event Recorder, giải mã QR độ phân giải cao, lưu kho ảnh bằng chứng và làm máy chủ HTTP OTA nội bộ.
3. **Dịch giao thức & gộp thiết bị:** chuyển đổi JSON chuẩn Tasmota (`Yolo UNO`) và JSON tự định nghĩa (`CAM`) sang chuẩn ThingsBoard/CoreIOT Gateway API, hợp nhất thành tủ logic **`LOCKER_01`** chỉ bằng **1 Access Token** (dễ mở rộng thành hàng chục ngăn tủ).
4. **An toàn mạng biên:** mạch nhúng chỉ giao tiếp trong mạng LAN, không phơi trực tiếp ra Internet.
5. **Khớp phân công đề tài (`T08`, `T09`, `T10`, `T15`)**.

### 5.2. Danh sách đầy đủ Topic MQTT ở cả 2 tầng
- **Cấu hình:** thông số nằm trong `.env` (`.env.example`), Mosquitto config nằm ở `gateway/mosquitto/mosquitto.conf`, code xử lý tại `gateway/bridge/gateway_bridge.py` & `gateway/bridge/coreiot_client.py`.

**A. Topic tầng Cloud CoreIOT (chuẩn cố định của ThingsBoard/CoreIOT Gateway API):**

| Topic chuẩn CoreIOT | Chiều | Công dụng |
| :--- | :--- | :--- |
| `v1/gateway/connect` / `disconnect` | Gateway → CoreIOT | Khai báo bật/tắt kết nối của 3 thiết bị con: `LOCKER_01`, `LOCKER_NODE`, `LOCKER_CAM` |
| `v1/gateway/telemetry` | Gateway → CoreIOT | Đẩy chuỗi thời gian (`state`, `occupied`, `locked`, `height_cm`, `box_class`, `box_conf`, `espnow_rtt_ms`, `fw_state`, ...) |
| `v1/gateway/attributes` | **2 chiều** | Đẩy thuộc tính thiết bị lên **và** nhận Shared Attributes (`fw_title`, `fw_version`, `fw_checksum`, `fw_checksum_algorithm`) cho OTA |
| `v1/gateway/rpc` | **2 chiều** | Nhận lệnh RPC từ Dashboard (`unlockLocker`, `resetLocker`, `reserveLocker`, `otaUpgrade`) và gửi kết quả phản hồi |

**B. Topic tầng LAN nội bộ (trên Mosquitto Broker):**

| Nguồn | Topic LAN | Hướng | Nội dung chính |
| :--- | :--- | :--- | :--- |
| **Yolo UNO** *(Tasmota)* | `tele/locker_node/SENSOR` | Node → Broker | JSON `Locker`: `Height`, `Ir`, `Present`, `Latch`, `CamHbMs` |
| | `tele/locker_node/STATE` | Node → Broker | `Wifi.RSSI`, `UptimeSec`, `Heap` |
| | `tele/locker_node/LWT` | Broker → Bridge | `"Online"` / `"Offline"` (tự phát nếu sập nguồn) |
| | `tele/locker_node/ALERT` | Node (Berry) → Broker | `CAM_HEARTBEAT_LOST` / `CAM_HEARTBEAT_RESTORED` |
| | `cmnd/locker_node/<Lệnh>` | Gateway → Node | `Latch`, `LockerCalib`, `Color`, `Buzzer`, `OtaUrl`, `Upgrade` |
| **ESP32-S3-CAM** | `local/locker_cam/state` | CAM → Broker | Trạng thái FSM, `box_class`, `box_conf`, `fragile`, `damaged_warning`, `ip`, `espnow_rtt_ms`, `fw_version`, `fw_state` |
| | `local/locker_cam/event` | CAM → Broker | Sự kiện `NEED_QR` (kèm `seq`, URL `/capture`) |
| | `local/locker_cam/ota` | CAM → Broker | Tiến trình OTA (`fw_state`, `fw_version`, `fw_error`) |
| | `local/locker_cam/lwt` | Broker → Bridge | `"online"` / `"offline"` |
| | `local/locker_cam/rpc_resp` | CAM → Broker | Kết quả thực thi RPC (`id`, `ok`, `state`) |
| | `local/locker_cam/cmd` | Gateway/Kiosk → CAM | `reserveLocker`, `unlockLocker`, `resetLocker`, `aiResult`, `qrResult`, `otaUpgrade` |
| **Gateway** | `local/gateway/status` | Bridge (LWT) → Broker | `"online"` / `"offline"` (retain) |

### 5.3. Cơ chế LWT ("Di chúc cuối cùng"), `retain`, `QoS` & `setBufferSize` trong mã nguồn
Khi một mạch nhúng bị sập nguồn đột ngột hoặc đứt Wi-Fi, nó không thể tự gửi tin báo ngắt kết nối. Giao thức MQTT giải quyết bằng **LWT (*Last Will and Testament*)**: ngay lúc bắt tay `CONNECT`, thiết bị gửi trước cho Broker một gói tin "di chúc". Khi Broker chờ quá `keepalive` (`30s` ở LAN, `60s` ở Cloud) không thấy gói `PINGREQ`, Broker tự phát thay gói "di chúc" này.

Vị trí cài đặt LWT cụ thể ở cả 3 thành phần:

1. **`ESP32-S3-CAM` (`firmware/cam_edge/src/mqtt_link.cpp`):**
   - **Khai báo topic (dòng `16`):** `TOPIC_LWT = "local/locker_cam/lwt"`.
   - **Đăng ký LWT khi kết nối (dòng `267`):**
     ```cpp
     s_mqtt.connect("LOCKER_CAM", u, p, TOPIC_LWT, 0, true, "offline")
     ```
     *(Đăng ký `willQos = 0`, `willRetain = true`, nội dung `"offline"`.)*
   - **Báo sống & ngắt chủ động (dòng `269`, `245`):** Ngay khi kết nối thành công gọi `s_mqtt.publish(TOPIC_LWT, "online", true)`; khi đổi cấu hình broker gọi `publish(TOPIC_LWT, "offline", true)` trước khi ngắt.
   - **Mở rộng bộ đệm gói MQTT (dòng `226`):** `s_mqtt.setBufferSize(1024);` — bắt buộc vì mặc định thư viện `PubSubClient` chỉ cấp `256 B`, không đủ chứa chuỗi JSON telemetry dài của `local/locker_cam/state`.
2. **`PC Gateway Bridge` (`gateway/bridge/gateway_bridge.py`):**
   - **Đăng ký LWT cho chính Gateway (dòng `94`):** `self.local.will_set("local/gateway/status", "offline", qos=1, retain=True)`.
   - **Báo sống / tắt chủ động (dòng `142`, `118`):** `publish("local/gateway/status", "online", qos=1, retain=True)` khi nối Broker, và `"offline"` khi `stop()`.
   - **Nghe LWT của 2 mạch để đồng bộ lên Cloud (dòng `177–188`):** lắng nghe `tele/locker_node/LWT` và `local/locker_cam/lwt` → cập nhật thuộc tính & telemetry `{"online": True/False}` lên `LOCKER_NODE` / `LOCKER_CAM` trên CoreIOT.
3. **`Yolo UNO` (`LOCKER_NODE` — Tasmota):** tích hợp sẵn cơ chế LWT của Tasmota tại `tele/locker_node/LWT` (`"Online"` / `"Offline"`, `retain = true`).

> **Vì sao LWT luôn đặt `retain = true`?** Cờ `retain = true` yêu cầu Broker giữ lại bản tin trạng thái cuối cùng; nhờ vậy nếu `gateway_bridge.py` khởi động *sau* khi CAM/Yolo UNO đã kết nối (hoặc sau khi mạch mất điện), Bridge vừa subscribe là nhận được ngay trạng thái `"online"`/`"offline"` hiện tại mà không cần chờ thiết bị gửi lại.

### 5.4. Bộ đệm Offline SQLite (`offline_buffer.py`), Auto-Recovery 3 chặng, Timeout & Bảo mật
1. **Bộ đệm Offline SQLite (`gateway/bridge/offline_buffer.py` & `coreiot_client.py`):**
   - Bảng `buffered_messages(id INTEGER PRIMARY KEY AUTOINCREMENT, topic TEXT, payload TEXT, created_at REAL)` lưu tại `gateway/offline_buffer.db`, bảo vệ truy cập đa luồng bằng `threading.Lock()`.
   - Mọi telemetry/attribute gửi qua `CoreIOTClient._publish_or_buffer()` sẽ được thử publish ngay nếu đang kết nối CoreIOT; nếu mất Internet hoặc `rc != MQTT_ERR_SUCCESS`, bản tin lập tức được ghi (`enqueue`) vào SQLite.
   - Ngay khi nối lại được CoreIOT (`_handle_connect()`), Gateway khởi chạy luồng nền `coreiot_flush` gọi `peek_batch(limit=50)` gửi bù lần lượt theo đúng thứ tự `id` tăng dần rồi mới `delete_ids()`, đảm bảo không mất dữ liệu và không sai trình tự thời gian.
2. **Cơ chế tự phục hồi sau sự cố 3 chặng (*Auto-Recovery*):**
   - **Chặng 1 — Mất điện / Rớt Router Wi-Fi:** Khi có điện lại trước Router, CAM bật AP tạm ở kênh `6` nhưng cứ mỗi `20 giây` (nếu chưa có ai kết nối vào AP) thử `WiFi.begin()` nối lại Router; vừa thấy Router là tự tắt AP về `WIFI_STA` (`WiFi.setSleep(false)`).
   - **Chặng 2 — Mất liên kết biên ESP-NOW:** Giữ cố định kênh `6`, gửi `MSG_HEARTBEAT` mỗi `2s`; quá `10s` Berry tự khóa chốt & báo `ALERT`; khi mạch khởi động lại tự học MAC từ gói đầu tiên để khôi phục liên lạc.
   - **Chặng 3 — Đứt MQTT LAN / Mất Internet:** Mỗi `5s` mạch biên tự reconnect Mosquitto và publish lại trạng thái FSM từ NVS; khi đứt Internet thì kích hoạt `OfflineBuffer` ở trên.
3. **Các tham số an toàn chống treo/kẹt tủ trong vận hành:**
   - **Tắt ngủ sâu trên Yolo UNO (`Sleep 0`):** mặc định Tasmota bật `Dynamic Sleep 50 ms` giữa mỗi vòng `loop()`, làm động cơ bước `28BYJ-48` (cần 1024 nhịp `1,8 ms`) quay chậm gấp ~28 lần; bắt buộc cấu hình `Sleep 0` để chốt khóa quay đủ tốc độ trong ~1,84s.
   - **3 bộ đếm timeout chống kẹt FSM (`firmware/cam_edge/src/bay_fsm.cpp`):**
     - `DEPOSIT_TIMEOUT_MS = 60000` (60s): mở cửa gửi hàng nhưng quá 60s không có bưu kiện → tự động khóa chốt đưa tủ về `EMPTY`.
     - `QR_WAIT_MS = 6000` (6s): Gateway mất kết nối không trả `qrResult` → tự chuyển `UNVERIFIED` để khóa tủ chỉ dựa theo TinyML (không kẹt khách/shipper).
     - `VERIFYING_TIMEOUT_MS = 30000` (30s): lưới an toàn cuối cùng; nếu AI gặp sự cố không trả kết quả thì mở cửa trả hàng (`REJECTED`).
4. **Các lớp bảo mật hệ thống:**
   - Mosquitto Broker khóa truy cập ẩn danh (`allow_anonymous false`) trong `gateway/mosquitto/mosquitto.conf`, xác thực bằng tệp mật khẩu băm `PBKDF2-SHA512` (`gateway/mosquitto/passwd`, được `.gitignore` loại trừ).
   - Token CoreIOT & mật khẩu nằm trong `.env` cục bộ (bị `.gitignore` chặn).
   - ESP-NOW hỗ trợ tùy chọn mã hóa phần cứng `PMK/LMK` (kiểm thử với cờ `BENCH_ENCRYPT=0|1` trong `tests/espnow_bench`).

### 5.5. Rule Chain tự động hóa trên CoreIOT (`coreiot/rulechain.json`)
Mọi gói `POST_TELEMETRY_REQUEST` từ Gateway lên CoreIOT đều đi qua Rule Chain để đánh giá 5 luật tự động (**R1–R5**, phục vụ `T12` và `T13`):

| Luật | Điều kiện kích hoạt | Hành động trên CoreIOT | Mức độ |
| :---: | :--- | :--- | :---: |
| **R1** | `msg.box_class == 'BOX_DAMAGED' \|\| msg.damaged_warning == true` | Đổi nguồn sự kiện về `LOCKER_01` → tạo cảnh báo **`BOX_DAMAGED_ALARM`** | `CRITICAL` |
| **R2** | `msg.state == 'OCCUPIED'` | Tạo thông báo **`PACKAGE_DELIVERED`** báo gửi hàng thành công (kèm `current_tracking` / `otp_code`) | `INDETERMINATE` |
| **R3** | `msg.overdue == true \|\| (msg.occupied == true && msg.occupied_since > 0 && (now - msg.occupied_since) > 120000)` | Tạo cảnh báo **`PACKAGE_OVERDUE_ALARM`** nhắc hàng lưu quá hạn (2 phút demo / 48h thực tế) | `WARNING` |
| **R4** | `msg.state == 'TAMPER'` | Tạo cảnh báo khẩn **`TAMPER_ALARM`** (tủ đang khóa nhưng mất hàng không có OTP) | `CRITICAL` |
| **R5** | `device_status == 'OFFLINE' \|\| active == false \|\| INACTIVITY_EVENT` *(khuyến nghị bổ sung `msg.online == false` cho khớp LWT)* | Tạo cảnh báo **`DEVICE_OFFLINE_ALARM`** báo thiết bị mất kết nối | `WARNING` |

### 5.6. Cơ chế OTP 2 khâu & Tách biệt Kênh Khách hàng vs Admin CoreIOT
- **Admin** giám sát và điều khiển từ xa trên **CoreIOT Dashboard** (`unlockLocker`, `resetLocker`, `otaUpgrade`, Rule R1–R5).
- **Khách nhận hàng** nhập mã OTP 6 số trên **Kiosk (`kiosk.py`)**, được thiết kế tách thành **2 khâu rõ ràng**:
  1. **Khâu sinh, băm & xác thực OTP (100% ở PC Gateway — `gateway/app/otp.py`):** Dùng `secrets` sinh 6 chữ số ngẫu nhiên, chỉ lưu mã băm **`SHA-256 + salt`** trong SQLite (`otp_records`), hết hạn sau `300s`, nhập sai 3 lần khóa 60s (`BLOCKED`/`LOCKED`). Làm tại Gateway giúp khách vẫn lấy được hàng ngay cả khi đứt Internet.
  2. **Khâu gửi mã OTP cho khách hàng:** Thực hiện qua **Rule R2 (`PACKAGE_DELIVERED`) trên CoreIOT** (khi Gateway đính kèm `otp_code` trong telemetry `OCCUPIED` để CoreIOT gửi Notification/Email) **hoặc** PC Gateway gửi thẳng qua Telegram Bot API / Email SMTP / SMS Gateway ngay khi nhận sự kiện `OCCUPIED` từ `LOCKER_CAM`.

### 5.7. Tổng hợp Vai trò Tầng Gateway, Chi tiết Từng File & Vai trò CoreIOT
1. **Vai trò tổng thể của Tầng Gateway (PC Gateway):**
   - Đứng giữa **Tầng thiết bị biên (`LOCKER_NODE`, `LOCKER_CAM`)** và **Tầng Cloud (`CoreIOT`)**, vừa làm **cầu nối phiên dịch giao thức** (`MQTT LAN ⇄ CoreIOT Gateway API`), vừa xử lý toàn bộ **nghiệp vụ cục bộ (*offline-first*)** mà vi điều khiển không đảm nhiệm: giải mã QR, sinh/băm/xác thực OTP, lưu đơn hàng & nhật ký vào SQLite (`locker.db`), chạy giao diện Kiosk/Admin tại chỗ, đệm dữ liệu khi mất Internet (`offline_buffer.db`) và phục vụ HTTP OTA.
2. **Vai trò từng file trong thư mục `gateway/`:**
   - **Hạ tầng Broker & Cầu nối (`gateway/mosquitto/`, `gateway/bridge/`):**
     - `gateway/docker-compose.yml`, `gateway/mosquitto/mosquitto.conf`, `passwd`: dựng Broker MQTT nội bộ Mosquitto cổng `1883` có xác thực user/pass.
     - `gateway/bridge/gateway_bridge.py`: bộ điều phối trung tâm của Gateway — gom tin LAN từ `LOCKER_CAM` + `LOCKER_NODE` thành 3 thiết bị logic (`LOCKER_01`, `LOCKER_NODE`, `LOCKER_CAM`), đồng bộ trạng thái/OTP/email/sự kiện xuống `locker.db`, kích hoạt đọc QR khi có `NEED_QR`, phân phối RPC từ CoreIOT (`unlockLocker`, `registerOrder`, `otaUpgrade`...) và khởi chạy HTTP OTA server.
     - `gateway/bridge/coreiot_client.py`: lớp giao tiếp MQTT thuần túy với CoreIOT (`v1/gateway/connect`, `telemetry`, `attributes`, `rpc`); khi mất mạng tự đẩy bản tin sang `OfflineBuffer` và tự gửi bù khi có mạng lại.
     - `gateway/bridge/offline_buffer.py`: hàng đợi SQLite (`offline_buffer.db`) lưu tạm telemetry/attributes lúc đứt Internet.
     - `gateway/bridge/ota_server.py`: HTTP server nội bộ (cổng `8000`) phục vụ file `.bin` trong `gateway/ota_bins/` cho `LOCKER_CAM` và `LOCKER_NODE` tải về khi OTA.
   - **AI đọc QR & Thu dữ liệu (`gateway/ai/`, `gateway/tools/`):**
     - `gateway/ai/qr_service.py`: lắng nghe `NEED_QR` từ `LOCKER_CAM`, gọi HTTP `/capture` lấy ảnh lưu vào `gateway/evidence/`, gọi `qr_reader` đối chiếu với `current_tracking` trong `locker.db`, ghi sự kiện và gửi `qrResult` lại cho CAM.
     - `gateway/ai/qr_reader.py`: bộ giải mã QR dùng OpenCV (+ `pyzbar` tùy chọn), cung cấp API `read_qr(image) -> (code, ok)`.
     - `gateway/tools/collect_dataset.py`: công cụ gọi `/capture?roi=1` thu ảnh mẫu hộp nguyên/móp theo nhãn để huấn luyện TinyML.
   - **Ứng dụng người dùng & CSDL (`gateway/app/`):**
     - `gateway/app/db.py`: định nghĩa schema và các hàm CRUD cho `locker.db` gồm 4 bảng: `orders` (có `recipient_email`), `locker_state`, `otp_records`, `events`.
     - `gateway/app/otp.py`: sinh OTP 6 chữ số, băm `SHA-256 + salt`, kiểm tra hết hạn (`300s`) và khóa `60s` khi nhập sai 3 lần (`OTP_BRUTEFORCE`).
     - `gateway/app/kiosk.py`: giao diện Kiosk cảm ứng (Streamlit cổng `8501`) cho shipper chọn đơn/mở tủ và khách nhập OTP nhận hàng; gửi lệnh mở tủ qua `publish_cam_cmd("unlockLocker")`.
     - `gateway/app/events.py` & `pages/nhat_ky.py`: trang Quản trị Admin & Nhật ký sự kiện (Streamlit cổng `8502` hoặc nhúng trong Kiosk) để thêm/quản lý đơn hàng, xem lịch sử sự kiện kèm ảnh bằng chứng, KPI và chụp ảnh `/capture`.
     - `gateway/app/ui_theme.py`: CSS giao diện tối, thành phần hiển thị chung và hàm `publish_cam_cmd()` gửi lệnh MQTT LAN tới CAM.
3. **Vai trò của CoreIOT (Cloud — `app.coreiot.io`):**
   - **Không** xử lý vòng kín mở/khóa tại tủ và **không** thay thế `locker.db`; CoreIOT là **tầng giám sát & điều khiển từ xa**:
     - Quản lý 3 thiết bị logic (`LOCKER_01`, `LOCKER_NODE`, `LOCKER_CAM`) dưới 1 Gateway Device duy nhất (`v1/gateway/*`).
     - Hiển thị Dashboard theo dõi trạng thái tủ, chiều cao, phân loại hộp, lịch sử telemetry và bảng **Alarms** (`coreiot/dashboard.json`).
     - Chạy **RuleChain R1–R5** (`coreiot/rulechain.json`) để tự động tạo cảnh báo (`BOX_DAMAGED_ALARM`, `TAMPER_ALARM`, `PACKAGE_OVERDUE_ALARM`, `DEVICE_OFFLINE_ALARM`) và gửi thông báo/email OTP (`R2` dùng `otp_code`, `recipient_email`).
     - Gửi lệnh điều khiển từ xa (**RPC**) xuống Gateway như `unlockLocker`, `resetLocker`, `registerOrder`, `otaUpgrade` và phân phối gói firmware OTA (`fw_title`/`fw_version`).

---

## Phần 6: Cơ chế Cập nhật Firmware Từ xa OTA (`T14`) & Anti-Rollback

### 6.1. Hai kênh OTA trên `LOCKER_CAM` (`ota.cpp`, phiên bản `CAM_FW_VERSION = "1.1.0"`)

| Tiêu chí | Kênh 1: OTA từ CoreIOT qua PC Gateway | Kênh 2: OTA Web cục bộ (`/update`) |
| :--- | :--- | :--- |
| **Giao thức HTTP & Hướng** | **`HTTP GET` (Pull):** `LOCKER_CAM` làm HTTP Client chủ động tải từ `ota_server.py` (cổng `8000` trên Laptop). | **`HTTP POST` (Push):** Trình duyệt của người quản trị đẩy file `.bin` lên WebServer cổng `80` của CAM. |
| **Luồng kích hoạt** | 1. Admin gán firmware trên CoreIOT → CoreIOT đẩy Shared Attributes (`fw_title`, `fw_version`, `fw_checksum`, `fw_checksum_algorithm`) qua `v1/gateway/attributes`.<br>2. `gateway_bridge.py` tải `.bin` từ `/api/v1/{token}/firmware?title=...&version=...` lưu vào `gateway/ota_bins/`, phục vụ qua `ota_server.py` (`ThreadingHTTPServer` daemon thread `ota_http`, cổng `8000`), rồi gửi lệnh MQTT `otaUpgrade` xuống `local/locker_cam/cmd`.<br>3. `task_net` chạy `ota_loop()` → `execute_http_ota()` tải stream từng khối `2 KB` (timeout 15s) ghi trực tiếp vào khe dự phòng (`app0`/`app1`). | Người quản trị mở `http://<IP_CAM>/update`, chọn file `.bin` và theo dõi thanh tiến độ upload ghi trực tiếp vào khe dự phòng qua `Update.write()`. |
| **Xác thực toàn vẹn** | Tính song song mã băm **MD5** hoặc **SHA-256** (`mbedtls`) khi tải stream, sai checksum là `Update.abort()` ngay. | Kiểm tra kích thước hợp lệ và hoàn tất qua `Update.end(true)`. |

### 6.2. Vòng đời `fw_state` & Cơ chế Anti-Rollback chống Brick
- **Chuỗi báo cáo trạng thái chuẩn CoreIOT** (publish lên `local/locker_cam/ota` → Gateway chuyển lên `LOCKER_CAM` trên CoreIOT):
  `IDLE` → `DOWNLOADING` → `DOWNLOADED` → `VERIFIED` → `UPDATING` → *(reboot)* → `UPDATED` *(hoặc `FAILED` kèm `fw_error`)*.
- **Anti-Rollback:** Trước khi reboot, CAM ghi `pending_ver` vào NVS (`locker_ota`). Khi khởi động vào khe Flash mới, `setup()` gọi `ota_init()` → thực thi **`esp_ota_mark_app_valid_cancel_rollback()`**. Nếu firmware mới bị lỗi/crash trước khi gọi hàm này, Bootloader ở lần reset sau sẽ tự động lùi (rollback) về khe firmware cũ ổn định (`app0` ↔ `app1`), bảo đảm không bao giờ chết mạch từ xa.
- **OTA trên `Yolo UNO` (`LOCKER_NODE`):** Dùng HTTP OTA (`HTTP GET`) tích hợp của Tasmota thông qua `OtaUrl http://<IP_Laptop>:8000/<file>.bin` + `Upgrade 1` (nhận từ RPC `otaUpgrade` của Gateway hoặc Web UI Tasmota).

---

## Phần 7: Các Sự cố Kỹ thuật Thực tế Đã Phát hiện & Khắc phục

| # | Triệu chứng thực tế | Nguyên nhân gốc rễ (Root Cause) | Giải pháp đã áp dụng & Kiểm chứng |
| :-: | :--- | :--- | :--- |
| **1** | HC-SR04 `Height = 0.0`, `LockerCalib = 200` trên Tasmota | Trên breadboard, 2 chân trở `1 kΩ / 2 kΩ` cắm chung cùng dải 5 lỗ ngang (không bắc qua rãnh giữa), làm đoản mạch trở và kéo `D5` xuống `GND`. | Đấu lại đúng nút cầu phân áp bắc qua rãnh giữa → đo thực tế ổn định **`191–192 mm` (`±1 mm`)**. |
| **2** | Gọi `GET /classify` làm CAM treo/tự reset; `GET /capture` chậm `> 4s` | `cnn_predict()` mất `~6,2s`, khi chạy trên Core 0 làm đói Task Watchdog `5s` của `IDLE0` và tràn stack `8 KB`; Wi-Fi bật Modem Sleep mặc định. | Đặt `task_web` sang **Core 1** với stack **`16384 B`**, bật `WiFi.setSleep(false)` → `/capture` còn **`~0,25s`**, `/classify` chạy mượt 100%. |
| **3** | Gọi `POST /calib` bị timeout HTTP và CAM crash reboot (`LoadProhibited` Core 1) | Dùng `addr2line` tra log Serial `COM16` thấy `Preferences::putBytes("bg", ~18 KB)` tràn phân vùng `nvs` (`20 KB`), hàm `nvs_error()` trả con trỏ `NULL` vào `log_e`. | Chuyển lưu ảnh nền sang **LittleFS** (`/tinyml_bg.bin` trên phân vùng `spiffs` `3,375 MB`), ghi từng khối `512 B` qua DRAM → `POST /calib` phản hồi tức thì `{"ok":true,"background":true}`. |
| **4** | Tải `/capture?roi=1` thi thoảng bị cắt cụt ảnh JPEG (`2872` / `4096` / `5621 B`) | `client.write(jpg_buf, jpg_len)` hoặc chunk `4096 B` bắn liên tiếp làm tràn hàng đợi `TCP_SND_BUF = 5744 B` của lwIP → trả lỗi `ENOMEM` và `WiFiClient` tự đóng socket. | Viết helper `send_all()` chia gói **`1360 B`** (`< 1` TCP MSS) kèm nghỉ **`5 ms`** giữa các gói → tải 5/5 lần liên tiếp đủ `12,4–12,6 KB`. |
| **5** | Ảnh chụp hộp trong tủ tối với LED `(150,150,150)` có `box_conf = 53,1%` (`< 0.70`) | Đèn onboard hơi yếu khiến ảnh thiếu tương phản và tem trắng dễ tiệp nền. | Nâng LED trắng onboard lên tối đa **`(255, 255, 255)`** + chờ phơi sáng `500 ms` → `box_conf` tăng lên **`73,4%`** (đạt ngưỡng FSM). |
| **6** | Biên dịch `ota.cpp` lỗi với biến `HEX` | Macro `#define HEX 16` trong `Print.h` của Arduino trùng tên biến `static const char HEX[]`. | Đổi tên thành `static const char kHexChars[]`, biên dịch sạch `[SUCCESS]`. |

---

## Phần 8: Sổ tay Vận hành, Lệnh Test & Khung Bảng Số liệu Đo đạc TV2

### 8.1. Bộ lệnh vận hành cốt lõi (PowerShell / Console)

1. **Dựng Mosquitto Broker Docker (LAN `:1883`):**
   ```powershell
   # Tạo file mật khẩu lần đầu (user: locker / pass: locker123)
   docker run --rm -v "${PWD}\gateway\mosquitto:/mosquitto/config" eclipse-mosquitto:2.0.15 mosquitto_passwd -c -b /mosquitto/config/passwd locker locker123
   # Bật / xem log broker
   docker compose -f gateway/docker-compose.yml up -d
   docker logs -f locker_broker
   # Nghe toàn bộ topic đi qua Broker
   docker exec -it locker_broker mosquitto_sub -h localhost -p 1883 -u locker -P locker123 -t "#" -v
   ```
2. **Hiệu chuẩn tại bàn demo:**
   - **Trên CAM (lấy hộp ra khỏi tủ trước):**
     ```powershell
     Invoke-RestMethod -Method Post http://<IP_CAM>/calib
     Invoke-RestMethod http://<IP_CAM>/model
     Invoke-RestMethod http://<IP_CAM>/classify
     ```
   - **Trên Yolo UNO (Console Tasmota):** `LockerCalib` và `Backlog Sleep 0; TelePeriod 10`.
3. **Chạy PC Gateway Bridge đồng bộ CoreIOT + HTTP OTA (`:8000`):**
   ```powershell
   .\.venv\Scripts\python.exe gateway\bridge\gateway_bridge.py
   ```
4. **Chạy kịch bản đo đạc TV2 (Thử nghiệm 1 & 2 trong Đặc tả):**
   ```powershell
   # Thử nghiệm 2: Đo độ trễ RPC LAN -> CAM (xuất tests/rpc_latency_results.csv)
   .\.venv\Scripts\python.exe tests\rpc_latency.py --count 20 --method capture
   # Thử nghiệm 1 (trên firmware thật): Thu thập RTT & tỉ lệ mất gói qua /espnow
   .\.venv\Scripts\python.exe tests\espnow_bench\collect_espnow_stats.py --cam-ip <IP_CAM> --samples 20 --trigger-latch
   # Thử nghiệm 1 (benchmark 1000 gói ping-pong):
   & "$env:USERPROFILE\.platformio\penv\Scripts\python.exe" -m platformio run -d tests\espnow_bench -e bench_responder -t upload --upload-port <COM_NODE>
   & "$env:USERPROFILE\.platformio\penv\Scripts\python.exe" -m platformio run -d tests\espnow_bench -e bench_sender -t upload --upload-port <COM_CAM>
   ```

### 8.2. Tổng hợp thông số đã đo & khung bảng số liệu báo cáo

| Hạng mục đo đạc | Kết quả đã đo kiểm chứng trong quá trình phát triển / Khung điền thực nghiệm | Chỉ tiêu đặc tả |
| :--- | :--- | :---: |
| **Tài nguyên `LOCKER_CAM`** | Flash: `1.849.537 B` (`28,2%` / `6,25 MB` app0) \| RAM tĩnh: `73.356 B` (`22,4%`) \| PSRAM trống: `~7,06 MB` \| Model CNN: `641.120 B`, Arena `353 KB` | Ổn định, không tràn stack |
| **Thời gian xử lý trên CAM** | `/capture`: `~0,25s` \| `/classify` (tủ trống `EMPTY`): `~0,9–1,1s` (`cnn = 0 ms`) \| `/classify` (có hộp): `~7,0–7,2s` (`capture ~0,8s`, `crop ~0,14s`, `cnn ~6,2s`) | – |
| **Thử nghiệm 7 — Sai số HC-SR04** | Đã đo calib tủ trống trên Yolo UNO: **`191–192 mm`** (dao động `±1 mm` = `±0,1 cm`). *(Bổ sung thêm bảng đo ở các mốc hộp cao `5 / 10 / 15 / 20 cm` so với thước)* | **≤ ±1 cm** |
| **Thử nghiệm 1 — ESP-NOW** | Chạy `espnow_bench` & `collect_espnow_stats.py` ở `1 m`, `5 m`, qua tường *(có & không mã hóa)* để điền RTT (ms) & Packet Loss (%) | **RTT ≤ 10 ms, mất gói ≤ 1%** |
| **Thử nghiệm 2 — Độ trễ RPC** | Chạy `tests/rpc_latency.py` từ Gateway & bấm nút Dashboard CoreIOT đo min / avg / p95 / max (ms) | **≤ 1,5 s** |
| **Thử nghiệm 3 — Offline** | Test rút Internet (Offline Buffer flush), tắt Gateway (ESP-NOW tự xử lý), tắt nguồn CAM (Berry khóa chốt + nháy tím sau `> 10s`) | **Đạt 100% kịch bản** |
| **Thử nghiệm 4 — OTA (10 lần)** | Chạy 10 lần nạp OTA cho `LOCKER_CAM` & `LOCKER_NODE` ghi lại thời gian nạp (s), trạng thái `fw_state` & tỉ lệ thành công | Ghi tỉ lệ & thời gian |

---

## Phần 9: Ngân hàng Câu hỏi Phản biện & Gợi ý Trả lời Chuẩn (25 Câu)

### Nhóm A — Hạ tầng mạng, ESP-NOW, MQTT 2 tầng & CoreIOT

1. **Tại sao không cho `ESP32-S3-CAM` và `Yolo UNO` nối thẳng MQTT lên CoreIOT luôn mà phải qua PC Gateway?**  
   → Có 5 lý do: (1) Hoạt động khi mất Internet nhờ Mosquitto LAN + bộ đệm SQLite `offline_buffer.db`; (2) Gánh tác vụ nặng ESP32 không làm tốt (Kiosk UI, giải mã QR độ phân giải cao, lưu ảnh bằng chứng, HTTP OTA Server LAN); (3) Dịch định dạng Tasmota & CAM thành 1 tủ logic `LOCKER_01` dưới duy nhất 1 Access Token; (4) Cô lập thiết bị biên trong mạng LAN; (5) Đáp ứng các hạng mục chấm điểm `T08, T09, T10, T15`.

2. **Trong dự án này thực chất có mấy MQTT Broker? Chúng phân vai thế nào?**  
   → Có **2 Broker**: Broker 1 là **Mosquitto (Docker)** trong mạng LAN (`<IP_Laptop>:1883`) phục vụ giao tiếp nội bộ giữa CAM, Yolo UNO, Kiosk và Bridge; Broker 2 là **CoreIOT (`app.coreiot.io:1883`)** trên Cloud. `gateway_bridge.py` mở đồng thời 2 kết nối MQTT Client đóng vai trò cầu nối ở giữa.

3. **Lúc mới setup chưa vào mạng LAN/Router, CAM và Yolo UNO có liên lạc ESP-NOW với nhau được không? Khi nào thì mất?**  
   → **Có**, vì khi chưa vào được Router, CAM phát AP ở **kênh `6` cố định**, còn `espnow_enforce_channel()` trên Yolo UNO ép radio về **kênh `6`**. Cả hai broadcast rồi tự học MAC của nhau qua gói đầu tiên. Chỉ mất liên lạc khi bị **lệch kênh** (ví dụ 1 mạch đã nối Router phát ở kênh 11 trong khi mạch kia vẫn đang tìm ở kênh 6).

4. **Vì sao lại chọn gói ESP-NOW cố định 11 byte, có cần `CRC-8` và `seq` + `MSG_ACK` không trong khi ESP-NOW tầng MAC đã có ACK?**  
   → Đóng gói 11 byte (`__attribute__((packed))`) giữ khung dữ liệu tối giản, truyền nhanh (~vài ms) và kiểm soát lỗi qua `static_assert`. Dù tầng Wi-Fi có ACK ở mức khung MAC, ứng dụng vẫn cần `seq` + `MSG_ACK` (Stop-and-Wait ARQ, timeout `50 ms`, retry 3 lần) ở tầng giao thức để: (a) biết chắc lệnh đã lên tới **hàng đợi xử lý của ứng dụng** phía Yolo UNO, (b) tính **RTT ứng dụng thực tế** bằng `micros()`, và (c) **khử thực thi lặp** (`s_last_rx_cmd_seq`) để không xoay chốt hoặc kêu còi hai lần. `CRC-8` kiểm tra toàn vẹn payload giữa hai board khác firmware.

5. **Tại sao trên Yolo UNO phải có `s_rx_queue`, và tại sao `on_recv()` dùng `xQueueSend()` mà không phải `xQueueSendFromISR()`?**  
   → Callback `esp_now_register_recv_cb` không chạy trong ngắt phần cứng (ISR) mà chạy trong ngữ cảnh một Task FreeRTOS ngầm là **`Task Wi-Fi` ở Core 0** (ưu tiên 23), nên dùng bản `xQueueSend()`. Tuy nhiên vì nó chạy song song với `loopTask` Tasmota ở **Core 1**, gọi thẳng hàm Tasmota từ Core 0 sẽ gây Race Condition; đẩy nhanh gói 11 byte vào `s_rx_queue` rồi để Core 1 xử lý tuần tự trong `LockerEvery50ms()` là an toàn tuyệt đối.

6. **CoreIOT Gateway API khác kết nối Device thông thường như thế nào? Vì sao lại tách thành 3 thiết bị logic (`LOCKER_01`, `LOCKER_NODE`, `LOCKER_CAM`)?**  
   → Kết nối Device thường chỉ quản lý 1 thiết bị qua `v1/devices/me/*` (1 device = 1 token). Gateway API dùng **1 Access Token** qua `v1/gateway/*` nhưng quản lý nhiều thiết bị con tự động. Nhóm tách 3 thiết bị để phân minh trách nhiệm: `LOCKER_01` đại diện nghiệp vụ tủ cho khách/Admin xem; `LOCKER_NODE` theo dõi sức khỏe phần cứng cảm biến/RSSI; `LOCKER_CAM` theo dõi AI, RTT ESP-NOW và OTA firmware.

7. **Điều gì xảy ra khi: (a) Mất Internet, (b) Tắt Gateway, (c) Tắt/treo `LOCKER_CAM`?**  
   → (a) Mất Internet: mọi thứ ở LAN + Kiosk chạy 100%, dữ liệu Cloud lưu vào SQLite `offline_buffer.db` và tự đẩy bù khi có mạng lại; (b) Tắt Gateway/Mosquitto: ESP-NOW giữa CAM và Yolo UNO vẫn chạy độc lập (`bay_fsm` trên CAM tự quyết định, nếu không đọc được QR sau 6s thì fallback `UNVERIFIED` khóa theo TinyML); (c) Tắt/treo CAM quá `10s` (`CamHbMs > 10000`): Berry `autoexec.be` trên Yolo UNO lập tức khóa chốt `Latch 0`, nháy tím và gửi `ALERT`.

8. **Topic MQTT trên CoreIOT có tự đặt tên tùy ý được không? Khác gì với topic ở Mosquitto LAN?**  
   → **Không**, topic CoreIOT (`v1/gateway/connect`, `telemetry`, `attributes`, `rpc`) là chuẩn cố định của nền tảng ThingsBoard/CoreIOT. Còn trên Mosquitto LAN, nhánh `tele/` & `cmnd/` theo quy ước của Tasmota (`Topic = locker_node`), còn nhánh `local/locker_cam/*` và `local/gateway/*` do nhóm tự thiết kế.

### Nhóm B — OTA, Bộ nhớ, FreeRTOS & Phần cứng

9. **OTA trong dự án dùng `HTTP GET` hay `HTTP POST`? Điểm khác biệt giữa OTA qua Web `/update` và OTA từ CoreIOT?**  
   → **Tùy kênh:** Web `/update` dùng **`HTTP POST`** (trình duyệt đẩy file `.bin` lên CAM); còn OTA tự động từ CoreIOT qua Gateway (`ota_server.py:8000`) dùng **`HTTP GET`** (cả CAM lẫn Yolo UNO chủ động tải file `.bin` từ Gateway về). Kênh CoreIOT có thêm kiểm tra **MD5/SHA-256** bằng `mbedtls` và báo cáo chu trình `fw_state` về Dashboard.

10. **Tại sao bảng phân vùng có tới 2 phân vùng `app0` và `app1`? Nếu đang OTA bị mất điện hoặc nạp nhầm firmware lỗi thì sao?**  
    → Vì ESP32 chỉ ghi firmware mới vào **khe dự phòng không chạy** (`app1` nếu đang chạy `app0` và ngược lại), nên nếu đứt mạng hoặc mất điện giữa lúc tải thì khe đang chạy cũ vẫn nguyên vẹn 100%, reboot xong vẫn chạy bình thường. Sau khi ghi đủ, `otadata` mới trỏ sang khe mới; nếu firmware mới bị crash trước khi gọi `esp_ota_mark_app_valid_cancel_rollback()` trong `ota_init()`, Bootloader sẽ **tự rollback về khe cũ**, chống brick tuyệt đối.

11. **Bảng phân vùng Flash 16 MB có cố định cứng trong ESP32 không? Tại sao ảnh nền phải lưu LittleFS mà không lưu NVS?**  
    → Không cố định trong chip; nó được định nghĩa qua `default_16MB.csv` khi build. Trong mẫu này `nvs` chỉ rộng `20 KB` (trống thực ~15 KB), không chứa nổi blob ảnh nền `~18 KB` (`75×80×3` B), dẫn tới lỗi `ESP_ERR_NVS_VALUE_TOO_LONG` và crash Core 1; trong khi phân vùng `spiffs` rộng tới `3,375 MB` đang bỏ trống nên chuyển sang **LittleFS** lưu `/tinyml_bg.bin` là tối ưu và an toàn nhất.

12. **Tại sao phải chuyển `task_web` sang Core 1 và tăng stack lên `16 KB`? Tắt `WiFi.setSleep(false)` giải quyết vấn đề gì?**  
    → Vì suy luận CNN mất `~6,2s` — chạy trên Core 0 làm đói Task Watchdog `5s` của `IDLE0` và tràn stack `8 KB` nên phải dời sang Core 1 + stack `16384 B`. Còn tắt Wi-Fi Modem Sleep (`WiFi.setSleep(false)`) giúp radio không ngủ giữa các chu kỳ DTIM, giảm độ trễ `GET /capture` từ `> 4s` xuống `~0,25s`.

13. **Tại sao chân `ECHO` của HC-SR04 phải qua cầu phân áp `1 kΩ / 2 kΩ` và chỉ đo mỗi `100 ms` rồi lấy trung vị 5 mẫu?**  
    → HC-SR04 xuất xung `ECHO` ở mức `5V`, vượt giới hạn `3.3V` của GPIO ESP32-S3, cầu phân áp `1 kΩ / 2 kΩ` chia áp còn $5 \times \frac{2}{1+2} = 3.33\text{ V}$ an toàn cho chân `D5`. Đo mỗi `100 ms` thỏa mãn thời gian nghỉ chống dội âm `>= 60 ms` của cảm biến trong lòng tủ hẹp, và lọc trung vị 5 mẫu loại bỏ gai nhiễu tức thời.

14. **Tại sao động cơ bước 28BYJ-48 không dùng `delay()` để quay cho gọn mà phải viết hàm `LockerLoop` non-blocking, và ngắt điện cuộn dây sau khi quay xong?**  
    → Quay 1024 bước mất `~1,84s`; nếu dùng `delay()` sẽ làm đóng băng toàn bộ WebServer, MQTT và xử lý gói ESP-NOW của Tasmota trong 1,84s (thậm chí Watchdog reset). Ngắt điện 4 cuộn dây (`stepper_release()`) giúp không nóng ULN2003/động cơ và tiết kiệm dòng vì hộp số giảm tốc tự giữ vị trí chốt cơ học.

15. **Sự cố thực tế khó nhất bạn đã xử lý là gì và bạn tìm ra nguyên nhân bằng cách nào?**  
    → (Có thể chọn kể 1 hoặc 2 vụ điển hình ở Phần 7): **(1)** `POST /calib` bị timeout HTTP không rõ nguyên nhân → mở Serial `COM16` bắt được `LoadProhibited` và dùng `xtensa-esp32s3-elf-addr2line` dịch địa chỉ Backtrace ra đúng dòng `Preferences::putBytes()` trong `tinyml.cpp:101` do NVS `20 KB` không chứa nổi `18 KB` blob → chuyển sang LittleFS; hoặc **(2)** lỗi ảnh `/capture?roi=1` hay bị cắt cụt ở đúng `4096 B` / `4080 B` → phân tích mã `WiFiClient.cpp` của Espressif phát hiện tràn `TCP_SND_BUF = 5744 B` gây `ENOMEM` → chia gói `1360 B` + nghỉ `5 ms`.

### Nhóm C — TinyML, Camera, QR & Nghiệp vụ Tủ

16. **Mô hình TinyML trong đồ án có giống với slide bài giảng Lab 4 không? Điểm giống và điểm nâng cấp là gì?**  
    → Giống 100% ở quy trình 5 bước (Keras → `.tflite` `"TFL3"` → mảng C `const` trong Flash → `Invoke()`), tuân thủ `MicroMutableOpResolver` (14 op thay vì `AllOpsResolver`), `alignas(16)` không đặt arena trên stack, ghim Core 1, truyền dữ liệu qua Queue/Mutex và đo thời gian suy luận. Điểm nâng cấp: dùng `ESP_TF` với SIMD **ESP-NN**, chuyển từ 2 số DHT20 lên **CNN MobileNetV2 ảnh xám `96×96`**, arena `353 KB` đặt trong PSRAM và cơ chế 2 slot hot-swap model.

17. **Trọng số mô hình (`641 KB`), `tensor_arena` (`353 KB`) và thuật toán tiền xử lý ảnh nằm ở đâu trên chip?**  
    → Trọng số `cnn_model_tflite[]` nằm trong **Flash** (`app0`/`app1`); `tensor_arena` `353 KB` cấp phát căn chỉnh 16 B trong **PSRAM 8 MB**; thuật toán tiền xử lý ảnh (cắt ROI, trừ nền, tìm bounding box, co `96×96`) nằm ở `firmware/cam_edge/lib/img2feat/src/img2feat.c`.

18. **Tại sao lớp `EMPTY` trong `metrics.json` có `0` mẫu mà hệ thống vẫn nhận diện được ngăn tủ trống trong `< 1 giây`?**  
    → Ngăn trống được phát hiện ở 2 tầng trước CNN: (1) cảm biến **IR + HC-SR04** trên Yolo UNO, và (2) thuật toán **trừ nền ảnh tủ trống (`img2feat`)** trên CAM. Khi `!box.found`, `tinyml_classify()` trả thẳng `EMPTY` mà không gọi `cnn_predict()`, vừa chính xác tuyệt đối vừa tiết kiệm được `6,2 giây` chạy CNN.

19. **Tại sao phải chụp ảnh nền tủ trống (`POST /calib`)? Khi demo không đậy kín nắp tủ thì ảnh hưởng gì không?**  
    → Tập train CNN được cắt sát hộp (GrabCut), nên khi có ảnh nền trống lưu trong LittleFS, `img2feat` mới xác định được biên hộp để crop sát đúng khung hộp gửi vào CNN (không lẫn 4 vách tủ). Khi demo **để hở nắp cho sáng rất tốt**, chỉ cần đặt cố định tủ trước khi `POST /calib`, tránh bóng người che đèn lúc chụp, và `bg_mask()` có sẵn bù lệch sáng toàn cục bằng trung vị nên rất ổn định.

20. **Nếu AI phân loại nhầm hoặc độ tin cậy thấp (`box_conf < 0.70`) thì xử lý thế nào?**  
    → Trong `VERIFYING`, `task_fsm_ai` tự động chụp lại tối đa **3 lần** (`AI_MAX_TRIES = 3`); nếu lần cuối vẫn `< 0.70` thì chuyển `REJECTED` mở cửa trả hàng. Nếu `conf >= 0.70` và báo `BOX_DAMAGED`: áp dụng **Hướng 1** — hàng dễ vỡ (`fragile=true`) sẽ từ chối `REJECTED`, còn hàng thường (`fragile=false`) vẫn nhận nhưng bật `damaged_warning=true` kèm ảnh bằng chứng để minh bạch khiếu nại.

21. **Nếu bỏ hẳn bước đọc QR trên Gateway, chỉ nhập mã vận đơn đóng tủ thì có được không? Tại sao vẫn nên giữ?**  
    → Về kỹ thuật thì chạy được, nhưng không nên bỏ vì: (1) **đọc QR là hạng mục `T09` (`1,0 điểm`)** đã làm sẵn `qr_service.py` + `qr_reader.py`; (2) nếu không đọc QR thì không đối chiếu được shipper có bỏ đúng gói hàng khớp mã vận đơn vào tủ hay không. Khi demo chỉ cần in 1 mã QR to rõ dán mặt trên hộp (hoặc bật chế độ fallback xác nhận khi không có QR).

22. **CoreIOT chỉ dành cho Admin quản trị, vậy gửi OTP tới tay khách hàng bằng cách nào và bảo mật OTP ra sao?**  
    → Gateway sinh OTP 6 số ngẫu nhiên (`secrets`), chỉ lưu bản băm **`SHA-256 + salt`** trong SQLite (`otp_records`, hết hạn 300s, sai 3 lần khóa 60s). Khi CAM chốt `OCCUPIED`, Gateway (hoặc Rule R2 trên CoreIOT) gọi kênh gửi tin ngoài (Telegram Bot API / Email SMTP / SMS Gateway) gửi trực tiếp OTP bản rõ duy nhất 1 lần tới điện thoại người nhận; khách dùng OTP đó nhập trên Kiosk để mở tủ.

23. ***(Nhóm A)*** **Cơ chế LWT trong MQTT hoạt động ra sao, nằm ở đâu trong code và vì sao phải bật `retain = true`?**  
    → Ngay khi `CONNECT`, mỗi mạch gửi kèm "di chúc": khi Broker chờ quá `keepalive` (`30s` LAN) không thấy thiết bị phản hồi sẽ tự phát `"offline"`. Trong code: CAM đăng ký ở `firmware/cam_edge/src/mqtt_link.cpp` (dòng `267`, `TOPIC_LWT = "local/locker_cam/lwt"`), Gateway đăng ký ở `gateway/bridge/gateway_bridge.py` (dòng `94`, `will_set("local/gateway/status", "offline", qos=1, retain=True)`) và xử lý LWT của 2 mạch ở dòng `177–188`; còn Yolo UNO dùng `tele/locker_node/LWT` có sẵn của Tasmota. Bật `retain = true` để Broker giữ lại trạng thái cuối cùng, giúp Bridge hoặc client vào sau đọc được ngay trạng thái online/offline thực tại.

24. ***(Nhóm B)*** **Vì sao trên Tasmota Yolo UNO phải chạy lệnh `Sleep 0`, và trên CAM phải gọi `s_mqtt.setBufferSize(1024)`?**  
    → Mặc định Tasmota bật `Dynamic Sleep 50 ms` sau mỗi vòng `loop()`, làm động cơ bước 28BYJ-48 (1024 bước mỗi bước `1,8 ms`) bị kéo chậm gần 28 lần nên bắt buộc đặt `Sleep 0`. Còn thư viện `PubSubClient` trên CAM mặc định chỉ cấp buffer `256 byte`, quá nhỏ so với payload JSON đầy đủ của `local/locker_cam/state` nên cần `s_mqtt.setBufferSize(1024)` (dòng `226` `mqtt_link.cpp`) để tránh rớt gói.

25. ***(Nhóm B)*** **Cơ chế `OfflineBuffer` SQLite chống mất dữ liệu khi rớt Internet hoạt động ra sao? Làm sao để tủ không bao giờ bị kẹt ở trạng thái `OPEN_DEPOSIT` hay `VERIFYING`?**  
    → Khi mất Internet, `CoreIOTClient._publish_or_buffer()` gọi `OfflineBuffer.enqueue()` lưu từng bản tin vào bảng SQLite `buffered_messages` (`gateway/bridge/offline_buffer.py`); ngay khi có mạng trở lại, luồng `coreiot_flush` đọc theo lô 50 dòng (`peek_batch(50)`) gửi bù đúng thứ tự thời gian rồi xóa dần. Để chống kẹt tủ, `bay_fsm.cpp` cài sẵn 3 bộ đếm timeout: `DEPOSIT_TIMEOUT_MS = 60s` (mở cửa không bỏ hàng tự khóa về `EMPTY`), `QR_WAIT_MS = 6s` (mất Gateway tự fallback `UNVERIFIED`), và `VERIFYING_TIMEOUT_MS = 30s` (lưới an toàn cuối mở trả hàng `REJECTED`).

---

## Phần 10: Giải thích Chuyên sâu Các Cơ chế Kỹ thuật Ngầm & Khuôn mẫu Code MQTT

> Phần này diễn giải chi tiết 6 cơ chế kỹ thuật "chạy ngầm" ít lộ ra bề mặt nhưng quyết định độ ổn định thật của hệ thống, kèm khuôn mẫu 5 bước lập trình MQTT Pub/Sub chuẩn để dùng trực tiếp khi giải thích code trong báo cáo.

### 10.1. Cờ `retain = true`, `keepalive` (`30s`/`60s`) & `s_mqtt.setBufferSize(1024)`

1. **Cờ `retain = true` ("ghim thông báo" trên Broker):**
   - **Bình thường (`retain = false`):** Ai đang *nghe (subscribe)* đúng khoảnh khắc *publish* mới nhận được tin nhắn; ai kết nối sau sẽ không thấy gì cả (ví dụ `local/locker_cam/state` hay `local/locker_cam/event` dùng `false`).
   - **Khi bật `retain = true`:** Broker **lưu lại đúng 1 bản tin mới nhất** cho topic đó trong bộ nhớ. Bất kỳ client nào (ví dụ `gateway_bridge.py` khởi động sau CAM) vừa `subscribe` tới topic đó sẽ nhận **ngay lập tức** giá trị cuối cùng được ghim.
   - **Lý do LWT bắt buộc dùng `retain = true`:** Nếu CAM tắt điện lúc 10:00 (Broker bắn `"offline"` lên `local/locker_cam/lwt`), đến 10:02 Gateway mới khởi động lên để nghe, nhờ `retain = true` mà Gateway vừa nối vào vẫn nhận được ngay chữ `"offline"` thay vì tưởng nhầm CAM chưa từng báo lỗi.
2. **Chu kỳ ping `keepalive` (`30s` LAN / `60s` Cloud):**
   - Trong `gateway_bridge.py` dòng `112` (`connect_async(..., keepalive=30)`) và `coreiot_client.py` dòng `60` (`keepalive=60`), thiết bị hứa với Broker: *"Nếu tôi không gửi dữ liệu gì quá khoảng thời gian này, tôi sẽ tự gửi một gói `PINGREQ` ngắn (2 byte) để báo còn sống."*
   - Nếu quá $1.5 \times \text{keepalive}$ (`~45s` ở LAN) mà Broker không nhận được bất kỳ gói nào (kể cả `PINGREQ`), Broker kết luận mạch đã chết đột ngột, đóng socket và tự phát gói LWT `"offline"`.
3. **Lệnh `s_mqtt.setBufferSize(1024)` (`firmware/cam_edge/src/mqtt_link.cpp` dòng `226`):**
   - Thư viện `PubSubClient` trên Arduino mặc định chỉ cấp phát bộ đệm **`256 byte`** cho cả gói tin đi và đến (bao gồm header MQTT + tên topic + chuỗi JSON).
   - Chuỗi JSON trạng thái `local/locker_cam/state` có hơn 15 trường (`state`, `box_class`, `box_conf`, `espnow_rtt_ms`, `espnow_avg_rtt_ms`, `fw_version`, `fw_state`, `ip`...) dài **hơn `300 byte`**, vượt quá `256 byte` nên `s_mqtt.publish()` sẽ im lặng thất bại. Tăng lên **`1024 byte`** giải quyết triệt để lỗi rớt bản tin dài.

### 10.2. Cơ chế hoạt động chi tiết của `OfflineBuffer` SQLite (`gateway/bridge/offline_buffer.py`)

- **Tại sao không dùng `list` / `queue` trong RAM?** Nếu dùng biến trong RAM, khi Laptop Gateway tắt máy, khởi động lại hoặc script bị thoát giữa lúc mất Internet thì toàn bộ dữ liệu đo đạc chưa kịp đẩy lên CoreIOT sẽ mất sạch. Lưu vào SQLite `gateway/offline_buffer.db` đảm bảo dữ liệu sống sót qua mọi lần khởi động lại.
- **Chu trình vận hành 4 bước:**
  1. **Tạo bảng bền vững:** `CREATE TABLE IF NOT EXISTS buffered_messages (id INTEGER PRIMARY KEY AUTOINCREMENT, topic TEXT NOT NULL, payload TEXT NOT NULL, created_at REAL NOT NULL)`, bảo vệ đa luồng bằng `threading.Lock()`.
  2. **Đẩy hoặc Đệm (`CoreIOTClient._publish_or_buffer()`):** Mọi lệnh `send_telemetry` / `send_attributes` đều kiểm tra trạng thái nối CoreIOT; nếu đang mất Internet hoặc `publish()` lỗi (`rc != 0`), lập tức gọi `self.buffer.enqueue(topic, payload)` chèn xuống SQLite.
  3. **Xả theo lô (`_flush_buffer()`):** Ngay khi `_handle_connect()` nối lại được `app.coreiot.io:1883`, Gateway bật daemon thread `coreiot_flush` đọc từng lô 50 bản tin cũ nhất (`peek_batch(limit=50)` sắp theo `ORDER BY id ASC`).
  4. **Xóa có xác nhận:** Chỉ những `row_id` nào đã `publish(..., qos=1)` thành công mới được gom vào `sent_ids` để `delete_ids(sent_ids)`. Nếu giữa chừng lại rớt mạng tiếp, các bản tin còn lại vẫn nằm nguyên trong SQLite chờ lần nối lại kế tiếp.

### 10.3. Vì sao bắt buộc chạy lệnh `Sleep 0` trên Tasmota Yolo UNO?

- Mặc định **Tasmota** bật chế độ tiết kiệm điện **`Dynamic Sleep = 50 ms`**: sau mỗi lượt chạy `loop()`, Tasmota chủ động cho CPU ngủ nghỉ **`50 ms`** trước khi chạy vòng tiếp theo.
- Với cảm biến đọc chậm (như nhiệt độ, độ ẩm 5 giây/lần), `50 ms` chẳng ảnh hưởng gì; **nhưng với động cơ bước `28BYJ-48` thì là thảm họa:**
  - Hàm `LockerLoop()` nhích mỗi vòng tối đa **1 bước** half-step, cần **`1024 bước`** mới xoay được góc $90^\circ$ khóa/mở cửa.
  - Chu kỳ yêu cầu mỗi bước là **`1,8 ms`** → đáng lẽ quay $90^\circ$ chỉ mất $1024 \times 1.8\text{ ms} \approx \mathbf{1,84\text{ giây}}$.
  - Nếu vẫn bật `Sleep 50 ms`, mỗi vòng `loop()` bị kéo dài thành $\ge 50\text{ ms}$ → $1024 \times 50\text{ ms} \approx \mathbf{51,2\text{ giây}}$ (chậm hơn gần **28 lần**, động cơ rung giật từng nấc và làm quá thời gian chờ mở chốt!).
- Chạy lệnh `Backlog Sleep 0; TelePeriod 10` trong Console Tasmota sẽ tắt hoàn toàn khoảng nghỉ `50 ms` (`Sleep: 0`), giúp `LockerLoop()` chạy ở tốc độ vi giây để động cơ quay êm đúng `1,84 giây`, đồng thời gửi MQTT telemetry `10s/lần` thay vì `300s/lần`.

### 10.4. Ba bộ đếm Timeout chống kẹt máy trạng thái (`firmware/cam_edge/src/bay_fsm.cpp`)

Trong `bay_fsm_tick(now_ms)` (dòng `320–342`), firmware cài sẵn 3 bộ đếm an toàn để tủ không bao giờ bị "đơ" ngoài thực tế:

| Hằng số trong `bay_fsm.cpp` | Giá trị | Bối cảnh & Hành động tự phục hồi |
| :--- | :---: | :--- |
| **`DEPOSIT_TIMEOUT_MS`** | `60000 ms` (`60 s`) | Shipper bấm mở tủ gửi hàng (`OPEN_DEPOSIT`) nhưng quá 60s không bỏ hàng vào (hoặc bỏ quên đóng cửa) → tự động đặt lại `fragile=false`, khóa chốt đưa tủ về **`EMPTY`**. |
| **`QR_WAIT_MS`** | `6000 ms` (`6 s`) | Khi đang kiểm định (`VERIFYING`), nếu mất kết nối Gateway/QR Service không nhận được `qrResult` quá `6s` → tự gán `qr_status = UNVERIFIED` để dựa vào kết quả TinyML mở/khóa tủ, không kẹt shipper. |
| **`VERIFYING_TIMEOUT_MS`** | `30000 ms` (`30 s`) | Lưới an toàn cuối cùng: nếu TinyML bị lỗi cứng không bao giờ gọi `bay_fsm_on_ai_result()` quá `30s` → ép chuyển **`REJECTED`** mở chốt cho shipper lấy lại hàng. |

### 10.5. Kiến trúc 4 lớp Bảo mật trong hệ thống

1. **Bảo mật Broker LAN (`gateway/mosquitto/mosquitto.conf` & `passwd`):** tắt hoàn toàn kết nối ẩn danh (`allow_anonymous false`), bắt buộc xác thực user/password được băm theo chuẩn **PBKDF2-SHA512** bằng công cụ `mosquitto_passwd`.
2. **Bảo vệ thông tin nhạy cảm khỏi Git (`.gitignore`):** tệp `.env` (chứa `COREIOT_ACCESS_TOKEN`), `gateway/mosquitto/passwd`, `wifi_secrets.h` và cơ sở dữ liệu `.db` đều bị `.gitignore` loại trừ; thiết bị biên lưu mật khẩu trong vùng **NVS** cục bộ.
3. **Bảo mật OTP (`gateway/app/otp.py`):** tuyệt đối **không lưu mã OTP bản rõ** trong SQLite; chỉ lưu mã băm **`SHA-256` kèm `salt` ngẫu nhiên 8 byte** mỗi lượt cấp; tự hết hạn sau `300s`; giới hạn chống dò mã (sai liên tiếp `3` lần sẽ khóa `60s` và ghi sự kiện `OTP_BRUTEFORCE`).
4. **Tùy chọn mã hóa tầng vô tuyến ESP-NOW:** hỗ trợ bật mã hóa phần cứng **AES-CCMP** bằng khóa `PMK` / `LMK` cho liên kết ngang hàng (đã tách sẵn cờ `BENCH_ENCRYPT=0|1` trong `tests/espnow_bench` để đo đạc so sánh hiệu năng).

### 10.6. Chi tiết `ota_server.py` & Luồng tự kéo firmware từ CoreIOT

- **`gateway/bridge/ota_server.py`:** dùng lớp chuẩn `ThreadingHTTPServer` + `SimpleHTTPRequestHandler` của Python chạy trên luồng nền (daemon thread tên `"ota_http"`) tại cổng **`8000`** (`0.0.0.0:8000`), phục vụ trực tiếp thư mục `gateway/ota_bins/` qua HTTP nội bộ (hỗ trợ nhiều mạch cùng tải song song).
- **Quy trình Bridge làm trung gian OTA từ CoreIOT cho `LOCKER_CAM` (`gateway_bridge.py` dòng `340–396`):**
  1. `_on_coreiot_attributes()` lắng nghe `v1/gateway/attributes`: khi thấy Admin gán `fw_title` & `fw_version` cho `LOCKER_CAM` trên CoreIOT, lập tức tạo thread `cam_ota_fetch`.
  2. Gateway dùng `urllib.request` gọi `HTTP GET` tới địa chỉ `/api/v1/{COREIOT_ACCESS_TOKEN}/firmware?title=...&version=...` tải file `.bin` về lưu thành `gateway/ota_bins/cam_<ver>.bin`.
  3. Gọi `_resolve_ota_lan_host()` tự dò đúng IPv4 card mạng LAN của Laptop, tạo URL nội bộ `http://<IP_Laptop>:8000/cam_<ver>.bin` rồi gửi lệnh MQTT `otaUpgrade` (kèm `version`, `checksum`, `checksum_alg`) xuống `local/locker_cam/cmd`.
  4. `LOCKER_CAM` chạy `execute_http_ota()` dùng `HTTPClient` gọi **`HTTP GET`** vào URL trên Laptop để kéo firmware về ghi vào khe Flash dự phòng.

### 10.7. Khuôn mẫu 5 bước chuẩn cho mọi chương trình MQTT Pub/Sub

Mọi đoạn code MQTT (từ C++ `PubSubClient` trên ESP32 đến Python `paho-mqtt` trên PC) đều chỉ xoay quanh đúng **5 bước**:

```text
[1. INIT]      Gán địa chỉ Broker (host:port) + hàm Callback nhận tin + LWT (nếu có)
   │
   ▼
[2. CONNECT]   Kết nối Broker (ClientID duy nhất, user, pass) ──(rớt)──► thử lại mỗi 5s
   │ (thành công)
   ▼
[3. SUBSCRIBE] Đăng ký các topic muốn NGHE (luôn gọi lại bên trong nhánh Connect OK)
   │
   ├──► [4. CALLBACK] Có tin tới topic đã sub ─► hàm Callback tự chạy ─► đọc JSON & xử lý
   │
   └──► [5. PUBLISH + LOOP] Gọi publish(topic, payload, retain) để GỬI tin;
                            gọi loop() liên tục để giữ KeepAlive & nhận tin đến.
```

**Giải thích nhanh đoạn code kết nối trong `mqtt_link.cpp` (dòng `258–279`):**
- `s_mqtt.connect("LOCKER_CAM", u, p, TOPIC_LWT, 0, true, "offline")`: 7 tham số gồm `ClientID` (`"LOCKER_CAM"`), `user`, `pass`, `willTopic` (`local/locker_cam/lwt`), `willQos` (`0`), `willRetain` (`true`), `willMessage` (`"offline"`).
- Ngay khi `connect()` trả `true`, CAM làm liền **3 việc**: (1) `publish(TOPIC_LWT, "online", true)` để đè trạng thái sống lên Broker, (2) `subscribe(TOPIC_CMD)` để bắt đầu nghe lệnh điều khiển, và (3) `publish_state(...)` báo trạng thái tủ hiện tại lên Gateway.
- `s_mqtt.loop()` ở dòng `279` bắt buộc phải gọi đều đặn trong vòng lặp `task_net` để bơm ping KeepAlive và kích hoạt hàm `handle_cmd_message()` mỗi khi Gateway gửi lệnh xuống.

| Bước | Phía `ESP32-S3-CAM` (`mqtt_link.cpp`) | Phía PC Gateway (`gateway_bridge.py`) |
| :--- | :--- | :--- |
| **1. Init & LWT** | `setBufferSize(1024)`, `setCallback(handle_cmd_message)` *(226–227)* | `username_pw_set`, `will_set`, `on_message = _on_local_message` *(92–98)* |
| **2. Connect** | `s_mqtt.connect("LOCKER_CAM", u, p, TOPIC_LWT, 0, true, "offline")` *(267)* | `self.local.connect_async(host, port, keepalive=30)` *(112)* |
| **3. Subscribe** | `s_mqtt.subscribe(TOPIC_CMD)` *(270)* | `client.subscribe(topic, qos=1)` trong `_on_local_connect()` *(143–154)* |
| **4. Callback** | `handle_cmd_message(topic, payload, len)` *(93–168)* | `_on_local_message(client, userdata, msg)` *(166+)* |
| **5. Pub & Loop** | `s_mqtt.publish(...)` + `s_mqtt.loop()` trong `task_net` *(279)* | `self.local.publish(...)` + `self.local.loop_start()` *(113)* |


---

# MỤC TỔNG HỢP VẤN ĐÁP (TV2)

> Phần này tách biệt hoàn toàn với 10 phần phía trên để bạn dùng làm **tài liệu ghép vào Báo cáo BTL chuẩn mẫu HCMUT** và **sổ tay ôn tập vấn đáp trực tiếp với giảng viên hướng dẫn (TS. Lê Trọng Nhân)**.

---

## A. Khung Nội dung Báo cáo Chuẩn Mẫu HCMUT (Phần việc TV2)

### A.1. Bảng Phân công & Tự đánh giá Yếu tố công nghệ (Bảng A & B)
- **Đề tài:** `TỦ GIAO NHẬN HÀNG THÔNG MINH AIOT PHÁT HIỆN HƯ HỎNG TẠI BIÊN` (*Smart Parcel Locker with Damaged Box Detection*)
- **Giảng viên hướng dẫn:** TS. Lê Trọng Nhân
- **Phân công TV2 (34% đóng góp):** Hạ tầng kết nối, thiết bị chấp hành/cảm biến Yolo UNO (`LOCKER_NODE`), giao thức biên ESP-NOW (`T06` – `1.5đ`), PC IoT Gateway (`T08` – `1.0đ`), cập nhật firmware OTA từ xa (`T14` – `2.0đ`), và đồng bộ Gateway CoreIOT ↔ Gateway local (`T15` – `2.0đ`). Tổng phần TV2 phụ trách: **`6.5đ`** trong tổng **`14.0đ`** toàn nhóm *(trần 8.0đ công nghệ + 1.0đ nâng cao `N06`)*.

| Mã | Yếu tố công nghệ | Điểm | Hiện thực | Hướng/Mức đạt & Ghi chú minh chứng |
| :---: | :--- | :---: | :---: | :--- |
| **T01–T03** | Nhóm 1 – Cảm biến (`I2C`, `Modbus RS485`, `BLE`) | `0.5–1.5` | **Không** | Hiện tại chỉ dùng GPIO/xung trực tiếp (IR, HC-SR04). Nếu cần bắt buộc có Nhóm 1, bổ sung nhanh nhất **`T01`** bằng cảm biến I2C (vd. AHT20) cắm song song vào bus I2C trên Yolo UNO. |
| **T06** | Giao tiếp không dây sử dụng ESP-NOW | `1.5` | **Có** | Chương 3 (`3.3`): struct 11 byte `packed` + `CRC-8` + Stop-and-Wait ARQ + heartbeat 2 chiều + tự học MAC (`common/protocol.h`, `xdrv_120_locker.ino`, `espnow_link.cpp`). |
| **T08** | IoT Gateway trên PC: tổng hợp dữ liệu, gửi CoreIOT, nhận & phân phối lệnh | `1.0` | **Có** | Chương 3 (`3.4`): Mosquitto Docker + `gateway_bridge.py` + `offline_buffer.py` + `qr_service.py`. |
| **T14** | Cập nhật firmware OTA cho thiết bị | `2.0` | **Có** | Chương 3 (`3.6.3`): **Đạt 100%** khi cập nhật qua **HTTP OTA Server (`ota_server.py` cổng `8000`) kích hoạt từ CoreIOT** (`OtaUrl` + `Upgrade 1` cho Tasmota; OTA Packages / `otaUpgrade` cho `LOCKER_CAM`). *(Nếu chỉ nạp tay qua Web UI `/up` hoặc `/update` của mạch thì chỉ tính 50%.)* |
| **T15** | IoT Gateway trên CoreIOT đồng bộ Gateway local | `2.0` | **Có** | Chương 3 (`3.4`): Thực hiện đúng **Hướng A** đã được TS. Lê Trọng Nhân xác nhận — 1 Gateway Token duy nhất tách 3 thiết bị con (`LOCKER_01`, `LOCKER_NODE`, `LOCKER_CAM`) qua `v1/gateway/*` + RPC 2 chiều. |

> ⚠️ **Cảnh báo đồng bộ Git trước khi nộp:** Hiện tại trên nhánh `dev` (`5efb505`), các file `firmware/cam_edge/src/ota.cpp`, `tests/rpc_latency.py` đang ở dạng stub 1 dòng và thư mục `tests/espnow_bench/` chưa được merge từ nhánh `feat/tv2-espnow-gateway` (`f0d9244`) / `feat/gateway-db-email-sync` (`46660a7`). Trước khi nộp bài cuối kỳ và chạy demo OTA CAM từ CoreIOT, nhóm **bắt buộc phải gộp đầy đủ các file này về nhánh nộp chính** và nối lại lời gọi `ota_init()`, `ota_loop()`, `ota_start_http()`, `ota_register_web_routes()` vào `main.cpp`, `mqtt_link.cpp`, `web_server.cpp`.

---

### A.2. Nội dung mẫu ghép thẳng vào từng Chương trong Báo cáo HCMUT

#### Chương 1 – Giới thiệu (`1.3`, `1.4`, `1.5`)
- **Mục tiêu định lượng phần hạ tầng (1.3):**
  1. Liên lạc nội bộ ESP-NOW đạt độ trễ khứ hồi (RTT) **≤ 10 ms**, tỉ lệ mất gói sau cơ chế retry **≤ 1%**.
  2. Độ trễ điều khiển đầu-cuối từ CoreIOT Dashboard tới động cơ chốt Yolo UNO **≤ 1,5 giây** trong điều kiện Wi-Fi ổn định.
  3. Sai số đo chiều cao hộp bằng HC-SR04 (lọc trung vị 5 mẫu) **≤ ±1 cm**.
  4. Hệ thống hoạt động liên tục theo mô hình *offline-first*: mất Internet tủ vẫn gửi/nhận bình thường qua Mosquitto LAN & `locker.db`; mất liên lạc `LOCKER_CAM` quá **10 giây**, `LOCKER_NODE` tự động khóa chốt và báo cảnh báo.
- **Bảng 1.1 – Tính năng thuộc phạm vi TV2 (`F0x`):**
  - `F01`: Đo hiện diện hàng hóa (IR + HC-SR04 lọc trung vị 5 mẫu, giữ ổn định 2 giây) và điều khiển chốt xoay 28BYJ-48 (`0°`/`90°`), LED WS2812B, còi Buzzer (`LOCKER_NODE` – `T06`).
  - `F02`: Truyền tin hai chiều tin cậy qua ESP-NOW 11 byte + CRC-8 + ACK/Retry + Watchdog mất heartbeat > 10s (`LOCKER_NODE` ↔ `LOCKER_CAM` – `T06`).
  - `F03`: Vận hành Broker Mosquitto LAN & `gateway_bridge.py` gom 2 thiết bị vật lý thành 3 thiết bị logic (`LOCKER_01`, `LOCKER_NODE`, `LOCKER_CAM`), đệm SQLite khi mất Internet và điều phối RPC 2 chiều (`Gateway PC` – `T08`, `T15`).
  - `F04`: Cập nhật firmware OTA từ xa qua HTTP Server (`ota_server.py`) điều phối từ CoreIOT cho cả `LOCKER_NODE` và `LOCKER_CAM` (`Gateway + Thiết bị` – `T14`).
- **Phạm vi và giới hạn (`1.5`):** Thử nghiệm trên tủ sa bàn 1 ngăn trong phòng lab, nguồn cấp USB/5V–2A, chưa trang bị cảm biến I2C/RS-485 (`T01–T03`) và chưa bật mã hóa TLS cổng `8883` cho MQTT LAN/Cloud.

#### Chương 2 – Phân tích hệ thống (`2.1`, `2.3.2`, `2.3.3`, `2.4`, `2.6`)
- **Kiến trúc tổng thể (`2.1`) & Lớp giao tiếp (`2.3.2`):** Mô hình 3 tầng với **2 MQTT Broker độc lập**:
  1. `LOCKER_NODE` ⇄ `LOCKER_CAM`: **ESP-NOW** (kênh 6 cố định khi ở AP, gói nhị phân `11 B`, không phụ thuộc router Wi-Fi).
  2. `LOCKER_NODE` / `LOCKER_CAM` / `Kiosk` ⇄ `PC Gateway`: **MQTT LAN** qua Docker Mosquitto cổng `1883` (xác thực `allow_anonymous false`). Nhánh Yolo UNO dùng chuẩn Tasmota (`tele/locker_node/*`, `cmnd/locker_node/*`, `stat/locker_node/*`); nhánh CAM dùng topic tự định nghĩa (`local/locker_cam/*`).
  3. `PC Gateway` ⇄ `CoreIOT`: **ThingsBoard/CoreIOT Gateway MQTT API** (`v1/gateway/connect`, `telemetry`, `attributes`, `rpc`) với 1 Access Token duy nhất (`T15`), kèm **HTTP** (cổng `8000` cho OTA `.bin` và cổng `80` `/capture` cho ảnh).
- **Lớp IoT Gateway (`2.3.3`):** Chạy trên PC (Windows/Linux) gồm 4 thành phần: Mosquitto LAN (`docker-compose.yml`), `gateway_bridge.py` (dịch giao thức, đồng bộ DB/OTP/sự kiện, phân phối RPC), `coreiot_client.py` + `offline_buffer.py` (đệm SQLite chống mất dữ liệu khi đứt Internet), `ota_server.py` (phục vụ `.bin`).
- **Bảng 2.2 – Thiết bị phần cứng chính phần TV2:** Yolo UNO (ESP32-S3), ESP32-S3-CAM N16R8 + OV3660, IR LM393, HC-SR04 + cầu phân áp `1kΩ/2kΩ`, động cơ bước 28BYJ-48 + ULN2003, thanh 8 LED WS2812B, Buzzer 5V + transistor `2SC1815` + trở `1kΩ`, PC Gateway.

#### Chương 3 – Hiện thực hệ thống (`3.1`, `3.2.1`, `3.3`, `3.4`, `3.6.3`)
- **Phần cứng & đấu nối (`3.1`):**
  - `D2 (GPIO 5)` → IR LM393; `D4 (GPIO 7)` → HC-SR04 `TRIG`; `D5 (GPIO 8)` → HC-SR04 `ECHO` (qua phân áp `1kΩ/2kΩ` hạ `5V → ~3.3V`).
  - `A0 (GPIO 1)`, `A1 (GPIO 2)`, `D3 (GPIO 6)`, `A3 (GPIO 4)` → ULN2003 IN1–IN4 (dùng tín hiệu digital `HIGH/LOW`; đổi IN3 từ `A2/GPIO 3` sang `D3/GPIO 6` để tránh strapping pin JTAG).
  - `D8 (GPIO 17)` → WS2812B; `D9 (GPIO 18)` → trở `1kΩ` → chân `B` của `2SC1815` (mặt chữ quay về trước, chân xuống dưới thứ tự `E–C–B`: `E` → `GND`, `C` → `-` Buzzer, `+` Buzzer → `+5V`).
- **Firmware Yolo UNO (`3.2.1`):** Tasmota32-S3 tùy biến (`user_config_override.h` bật `USE_LOCKER_DRV`, `USE_WS2812`, `USE_BUZZER`, `USE_BERRY`, tắt `USE_SR04` và `USE_AHT2x`), driver `xdrv_120_locker.ino` chạy trên vòng lặp hợp tác Core 1 (non-blocking stepper `1.8 ms/bước`, đọc cảm biến `100 ms` + `pulseIn` timeout `6000 µs`, debounce `2000 ms`, ESP-NOW `5 Hz`, heartbeat `2000 ms`) kết hợp script Berry `autoexec.be` (cron `*/2 * * * * *` kiểm tra `CamHbMs > 10000 ms` → `Latch 0` + LED tím + `ALERT`).
- **Truyền thông ESP-NOW (`3.3` – `T06`) & IoT Gateway (`3.4` – `T08`, `T15`) & OTA (`3.6.3` – `T14`):** Trích sơ đồ struct 11 byte `protocol.h`, bảng topic 2 tầng, cơ chế `OfflineBuffer`, và 2 luồng OTA qua `ota_server.py` (cổng `8000`) kích hoạt từ CoreIOT.

#### Chương 4, 5, 6 & Tài liệu tham khảo
- **Chương 4 (Đo đạc):** Đo và điền giá trị Min / Avg / Max / P95 cho: (1) ESP-NOW RTT & packet loss (`1 m`, `5 m`, xuyên tường), (2) Độ trễ RPC CoreIOT → động cơ, (3) Sai số HC-SR04 ở các mốc `5 / 10 / 15 / 20 cm`, (4) Offline recovery & Watchdog `> 10s`, (5) Tỉ lệ thành công & thời gian nạp OTA.
- **Chương 5 (Hạn chế & Mở rộng):** Hạn chế hiện tại (chưa có cảm biến I2C/RS-485 Nhóm 1, MQTT chưa bật TLS/mTLS `8883`, `s_empty_dist_mm` lưu trên RAM mất khi reboot); hướng mở rộng nhiều ngăn (`1–1` tách theo Topic wildcard `+` hoặc `1–N` gom cụm 4–6 ngăn kèm trường `bay_id` trong `protocol.h`).
- **Chương 6 (Hướng dẫn chạy):** Khởi động Mosquitto Docker → đồng bộ Wi-Fi/MQTT hai mạch → chạy `gateway_bridge.py` → chạy Kiosk/Admin bằng `.\.venv\Scripts\python.exe -m streamlit run ...` *(tránh bị Windows Smart App Control chặn `streamlit.exe`)* → import `coreiot/rulechain.json` & `dashboard.json`.
- **Tài liệu tham khảo (5 nguồn IEEE gợi ý):**
  - `[1]` Espressif Systems, *"ESP-NOW Wireless Communication Protocol – ESP-IDF Programming Guide,"* [Online]. Available: `https://docs.espressif.com/projects/esp-idf/en/latest/esp32s3/api-reference/network/esp_now.html`
  - `[2]` ThingsBoard, *"MQTT Gateway API Reference,"* [Online]. Available: `https://thingsboard.io/docs/reference/gateway-mqtt-api/`
  - `[3]` OASIS Standard, *"MQTT Version 3.1.1 / 5.0 Protocol Specification,"* [Online]. Available: `https://docs.oasis-open.org/mqtt/`
  - `[4]` Tasmota Project, *"Tasmota Documentation – Commands, Drivers & Berry Scripting,"* [Online]. Available: `https://tasmota.github.io/docs/`
  - `[5]` FreeRTOS, *"FreeRTOS Kernel Documentation – Tasks, Queues and Semaphores,"* [Online]. Available: `https://www.freertos.org/Documentation/`

---

## B. Danh mục Toàn bộ File, Cấu trúc & Phân tách Hàm (Tự viết vs Thư viện)

> **Mẹo vấn đáp:** Giảng viên rất hay hỏi *"Đoạn này em tự viết hay lấy từ thư viện?"* và *"File nào làm nhiệm vụ gì?"*. Bảng dưới đây liệt kê đầy đủ từng file TV2 đảm nhận.

### 1. [common/protocol.h](file:///d:/Hoc_tap/chuyen_nganh/IoT/BTL/IoT-prj-LockerDetectionDamaged/common/protocol.h) — Giao thức ESP-NOW dùng chung
- **Cấu trúc & hằng số tự định nghĩa:**
  - `PROTO_VER = 1`, `ESPNOW_CHANNEL = 6`
  - `MSG_NODE_STATUS = 1`, `MSG_EDGE_CMD = 2`, `MSG_ACK = 3`, `MSG_HEARTBEAT = 4`
  - `CMD_LATCH = 1`, `CMD_LED = 2`, `CMD_BUZZER = 3`, `CMD_CALIB = 4`; `LATCH_LOCK = 0`, `LATCH_OPEN = 1`
  - `node_pkt_t` (struct `packed` đúng 11 byte: `ver, type, seq, ir_state, present, changed, height_mm, latch_pos, crc8`)
  - `edge_cmd_t` (struct `packed` đúng 11 byte: `ver, type, seq, cmd, arg, rgb, crc8`)
- **Hàm tự viết:** `proto_crc8(buf, len)` (tính CRC-8 đa thức `0x07`).
- **Từ thư viện / chuẩn ngôn ngữ:** `<stdint.h>`, `__attribute__((packed))`, `static_assert(sizeof(...) == 11)`.

### 2. [firmware/node_tasmota/platformio_tasmota_cenv.ini](file:///d:/Hoc_tap/chuyen_nganh/IoT/BTL/IoT-prj-LockerDetectionDamaged/firmware/node_tasmota/platformio_tasmota_cenv.ini) & [user_config_override.h](file:///d:/Hoc_tap/chuyen_nganh/IoT/BTL/IoT-prj-LockerDetectionDamaged/firmware/node_tasmota/user_config_override.h)
- **Vai trò:** Cấu hình build firmware Tasmota32-S3 tùy biến (`[env:tasmota32s3-locker]`, `board = esp32s3-qio_opi`), bật `USE_LOCKER_DRV`, `USE_WS2812`, `USE_BUZZER`, `USE_BERRY`, tắt `USE_SR04` và `USE_AHT2x` để nhường GPIO cho driver riêng.

### 3. [firmware/node_tasmota/xdrv_120_locker.ino](file:///d:/Hoc_tap/chuyen_nganh/IoT/BTL/IoT-prj-LockerDetectionDamaged/firmware/node_tasmota/xdrv_120_locker.ino) — Driver Tasmota cho `LOCKER_NODE`
- **Cấu trúc / Biến chính tự định nghĩa:** `RxMsg` (`src_mac[6], len, data[16]`), bảng pha `HALF_STEP_SEQ[8][4]`, `LOCKER_STEPS_90_DEG = 1024`, bộ đệm trung vị `s_dist_buf[5]`, `s_cam_mac[6]`, `s_rx_queue`.
- **Hàm tự viết:**
  - *Cảm biến & chấp hành:* `median5()`, `read_hcsr04_mm()`, `stepper_release()`, `stepper_apply_phase()`, `locker_set_latch()`
  - *ESP-NOW phía Node:* `LockerEspNow::on_recv()` (callback Core 0 đẩy `RxMsg` vào queue), `espnow_register_peer()`, `espnow_init_locker()`, `espnow_enforce_channel()`, `send_ack()`, `send_heartbeat()`, `send_node_status()`, `process_rx_queue()`
  - *Hook & lệnh Tasmota:* `LockerInit()`, `LockerLoop()`, `LockerEvery50ms()`, `CmndLatch()`, `CmndLockerCalib()`, `LockerShow()`, `Xdrv120()`
- **Hàm từ thư viện có sẵn:**
  - *Arduino Core:* `pinMode`, `digitalRead`, `digitalWrite`, `delayMicroseconds`, `pulseIn`, `millis`, `micros`
  - *ESP-IDF ESP-NOW & Wi-Fi:* `esp_now_init`, `esp_now_register_recv_cb`, `esp_now_is_peer_exist`, `esp_now_add_peer`, `esp_now_send`, `esp_wifi_set_channel`, `WiFi.getMode`, `WiFi.status`, `WiFi.channel`
  - *FreeRTOS:* `xQueueCreate`, `xQueueSend`, `xQueueReceive`
  - *Tasmota Core:* `AddLog`, `ExecuteCommand`, `DecodeCommand`, `ResponseCmndNumber`, `ResponseAppend_P`

### 4. [firmware/node_tasmota/berry/autoexec.be](file:///d:/Hoc_tap/chuyen_nganh/IoT/BTL/IoT-prj-LockerDetectionDamaged/firmware/node_tasmota/berry/autoexec.be) — Watchdog Berry trên `LOCKER_NODE`
- **Class & hàm tự viết:** Class `LockerWatchdog` gồm `init()`, `on_hb_age(age_ms)`, `on_tick()`.
- **Hàm từ thư viện Berry/Tasmota có sẵn:** `json.load`, `tasmota.add_cron`, `tasmota.cmd`, `tasmota.publish`, `tasmota.read_sensors`, `tasmota.add_driver`.

### 5. [firmware/cam_edge/include/espnow_link.h](file:///d:/Hoc_tap/chuyen_nganh/IoT/BTL/IoT-prj-LockerDetectionDamaged/firmware/cam_edge/include/espnow_link.h) & [src/espnow_link.cpp](file:///d:/Hoc_tap/chuyen_nganh/IoT/BTL/IoT-prj-LockerDetectionDamaged/firmware/cam_edge/src/espnow_link.cpp) — Giao tiếp ESP-NOW phía CAM
- **Cấu trúc chính:** `TxReq` (`cmd, arg, rgb`), `EspNowStats` (`rx_ok, rx_bad, tx_ok, tx_fail, retries, last_rtt_us, avg_rtt_us`).
- **Hàm tự viết:** `is_broadcast()`, `get_target_mac()`, `learn_node_mac()`, `ensure_peer()`, `handle_rx()`, `on_recv()`, `send_raw()`, `send_heartbeat()`, `deliver_cmd()`, `task_espnow_tx()`, và các API công khai `espnow_link_init()`, `espnow_link_ready()`, `espnow_link_rx_queue()`, `espnow_link_send_cmd()`, `espnow_link_latch()`, `espnow_link_led()`, `espnow_link_buzzer()`, `espnow_link_node_alive()`, `espnow_link_node_age_ms()`, `espnow_link_get_last_status()`, `espnow_link_get_stats()`.
- **Hàm từ thư viện có sẵn:** `esp_now_init`, `esp_now_register_recv_cb`, `esp_now_is_peer_exist`, `esp_now_add_peer`, `esp_now_send`, `esp_random()`, FreeRTOS (`xQueueCreate`, `xQueueSend`, `xQueueReceive`, `xSemaphoreCreateBinary`, `xSemaphoreTake`, `xSemaphoreGive`, `xTaskCreatePinnedToCore`, `xTaskGetTickCount`, `portENTER_CRITICAL`/`portEXIT_CRITICAL`).

### 6. `firmware/cam_edge/include/ota.h` & `src/ota.cpp` *(bản đầy đủ trên nhánh `feat/tv2-espnow-gateway` / `f0d9244`)*
- **Hàm tự viết:** `bytes_to_hex()`, `report_ota()`, `ota_init()`, `ota_start_http()`, `ota_is_busy()`, `execute_http_ota()`, `ota_loop()`, `ota_register_web_routes()`.
- **Hàm từ thư viện có sẵn:** `HTTPClient`, `Update` (`begin`, `write`, `end`, `abort`), `Preferences` (NVS), `esp_ota_mark_app_valid_cancel_rollback()`, `mbedtls` (MD5/SHA-256), `WebServer`, `ESP.restart()`.

### 7. Hạ tầng Broker LAN (`gateway/docker-compose.yml`, `gateway/mosquitto/mosquitto.conf`, `passwd`)
- **Vai trò:** Chạy Eclipse Mosquitto `2.0.15` cổng `1883` trong Docker, bắt buộc đăng nhập (`allow_anonymous false`, mật khẩu băm PBKDF2-SHA512 trong `passwd` tạo bằng `mosquitto_passwd`).

### 8. [gateway/bridge/gateway_bridge.py](file:///d:/Hoc_tap/chuyen_nganh/IoT/BTL/IoT-prj-LockerDetectionDamaged/gateway/bridge/gateway_bridge.py) — Bộ điều phối trung tâm Gateway
- **Class & hàm tự viết:** Class `LockerGatewayBridge` gồm `start()`, `stop()`, `_on_local_connect()`, `_on_local_disconnect()`, `_on_local_message()`, `_handle_lwt()`, `_handle_node_sensor()`, `_handle_node_state()`, `_handle_cam_state()`, `_handle_cam_ota()`, `_handle_cam_rpc_resp()`, `_capture_evidence()`, `_sync_app_storage()`, `check_overdue()`, `_resolve_ota_lan_host()`, `_on_coreiot_attributes()`, `_download_and_push_cam_ota()`, `_apply_offline_cam_rpc()`, `_on_coreiot_rpc()`, và `main()`.
- **Hàm từ thư viện có sẵn:** `paho.mqtt.client.Client` (`username_pw_set`, `will_set`, `reconnect_delay_set`, `connect_async`, `loop_start`, `subscribe`, `publish`), `dotenv.load_dotenv()`, `threading.Lock`/`Thread`, `urllib.request.urlopen()`, `urllib.parse.urlencode()`, `socket.socket`, `json.loads`/`dumps`, `argparse`.

### 9. [gateway/bridge/coreiot_client.py](file:///d:/Hoc_tap/chuyen_nganh/IoT/BTL/IoT-prj-LockerDetectionDamaged/gateway/bridge/coreiot_client.py) — Client giao tiếp CoreIOT API
- **Class & hàm tự viết:** Class `CoreIOTClient` gồm `start()`, `stop()`, `is_connected()`, `connect_device()`, `disconnect_device()`, `send_telemetry()`, `send_attributes()`, `send_rpc_response()`, `_publish_or_buffer()`, `_flush_buffer()`, `_handle_connect()`, `_handle_disconnect()`, `_handle_message()`.
- **Hàm từ thư viện có sẵn:** `paho.mqtt.client.Client`, `json`, `threading`, `time`.

### 10. [gateway/bridge/offline_buffer.py](file:///d:/Hoc_tap/chuyen_nganh/IoT/BTL/IoT-prj-LockerDetectionDamaged/gateway/bridge/offline_buffer.py) — Bộ đệm SQLite khi mất Internet
- **Cấu trúc bảng SQLite:** `buffered_messages (id, topic, payload, created_at)`.
- **Class & hàm tự viết:** Class `OfflineBuffer` gồm `enqueue()`, `peek_batch()`, `delete_ids()`, `count()`, `close()`.
- **Hàm từ thư viện có sẵn:** `sqlite3.connect`, `threading.Lock`, `pathlib.Path`.

### 11. [gateway/bridge/ota_server.py](file:///d:/Hoc_tap/chuyen_nganh/IoT/BTL/IoT-prj-LockerDetectionDamaged/gateway/bridge/ota_server.py) — HTTP OTA Server nội bộ
- **Class & hàm tự viết:** `_QuietHandler`, `start_ota_server_background()`, `main()`.
- **Hàm từ thư viện có sẵn:** `http.server.ThreadingHTTPServer`, `SimpleHTTPRequestHandler`, `functools.partial`, `threading.Thread`.

### 12. Đo đạc thử nghiệm TV2 (`tests/rpc_latency.py`, `tests/espnow_bench/*` từ `f0d9244`)
- **Hàm tự viết:** `percentile()`, `run_benchmark()`, `main()` (`rpc_latency.py`); `fetch_json()`, `main()` (`collect_espnow_stats.py`) và firmware benchmark ESP-NOW RTT/Packet Loss.
- **Hàm từ thư viện có sẵn:** `paho.mqtt.client`, `urllib.request`, `csv`, `time`, `argparse`.

---

## C. Danh mục Công cụ (Tools) & Nền tảng Sử dụng

| Nhóm | Công cụ / Thư viện | Mục đích sử dụng trong phần TV2 |
| :--- | :--- | :--- |
| **Biên dịch & Nạp Firmware** | **PlatformIO**, **`esptool.py`**, **Arduino-ESP32 / ESP-IDF SDK** | Build và nạp C/C++ cho cả `Tasmota32-S3` (`LOCKER_NODE`) lẫn `esp32s3cam` (`LOCKER_CAM`). *(Lưu ý: dùng `python.exe -m platformio` nếu Windows Smart App Control chặn `pio.exe`.)* |
| **Firmware & Ngôn ngữ nhúng** | **Tasmota32-S3**, **Berry Scripting**, **FreeRTOS** | Driver sẵn có LED/Buzzer/MQTT/OTA của Tasmota + script watchdog Berry + đa luồng Queue/Semaphore trên ESP32-S3. |
| **Hạ tầng Broker & Container** | **Docker Desktop**, **Eclipse Mosquitto `2.0.15`**, **`mosquitto_passwd`** | Đóng gói và chạy Broker MQTT LAN cổng `1883` kèm băm mật khẩu người dùng. |
| **PC Gateway & Test** | **Python `.venv`**, **`paho-mqtt`**, **`python-dotenv`**, **`sqlite3`**, **`http.server`** | Chạy `gateway_bridge.py`, `coreiot_client.py`, `offline_buffer.py`, `ota_server.py` và script đo độ trễ. |
| **Cloud & Quản lý mã nguồn** | **CoreIOT (`app.coreiot.io` – ThingsBoard PE)**, **Git / GitHub** | Giám sát 3 thiết bị con, bắn RPC 2 chiều, đẩy OTA Package, quản lý nhánh nhóm. |

---

## D. Sổ tay Trọng tâm Vấn đáp TV2 (Tổng hợp 12 Chủ đề Cốt lõi & Thực chiến)

1. **Phân biệt rạch ròi 3 tầng (Biên – Gateway – Cloud) & 2 file Python chính:**
   - *Biên (`Yolo UNO` + `CAM`)* lo phần cứng, cảm biến và FSM quyết định đóng/mở tủ (chạy độc lập được cả khi mất Internet/Gateway).
   - *Gateway (`PC`)* làm 2 việc: phiên dịch giao thức + gánh tác vụ nặng (QR, OTP, SQLite `locker.db`, Kiosk/Admin, `offline_buffer.db`, HTTP OTA).
   - *Cloud (`CoreIOT`)* là tầng giám sát, RuleChain R1–R5, Notification và điều khiển từ xa (RPC) — **không giữ logic mở/khóa vòng kín**.
   - `gateway_bridge.py` là **"bộ não điều phối"** của Gateway (subscribe LAN, tách 3 thiết bị logic, gọi DB/QR/OTA, phân phối RPC); còn `coreiot_client.py` chỉ là **"lớp giao tiếp MQTT thuần túy"** nói chuyện với `app.coreiot.io` (và đẩy sang `OfflineBuffer` khi mất mạng).

2. **C++ (`PubSubClient`) và Python (`paho-mqtt`) nói chuyện được với nhau thế nào? Bộ Topic & Payload:**
   - Hai ngôn ngữ giao tiếp bình thường vì cùng tuân thủ chuẩn giao thức **MQTT** qua chung 1 Broker Mosquitto (`1883`) và đóng gói dữ liệu bằng chuỗi **JSON** + topic UTF-8.
   - Mỗi bản tin MQTT có 2 phần: **Topic** (*địa chỉ/lệnh gì*, vd `cmnd/locker_node/Latch`) và **Payload** (*nội dung*, vd `1` hoặc chuỗi JSON `{"Locker":{"Height":15.5,...}}`).
   - Hệ thống dùng 3 "ngôn ngữ" topic: **`tele/cmnd/stat`** (chuẩn riêng của Tasmota), **`local/locker_cam/*`** (nhóm tự đặt cho CAM), và **`v1/gateway/*`** (chuẩn bắt buộc của ThingsBoard/CoreIOT).
   - Ngay khi chạy `gateway_bridge.py`, hàm `connect_device()` publish lên **`v1/gateway/connect`** payload `{"device": "LOCKER_01"}` / `LOCKER_NODE` / `LOCKER_CAM` → CoreIOT tự tạo đủ **3 thiết bị con** dưới 1 Gateway Token duy nhất (`T15`).

3. **Vì sao không nối LAN qua Broker CoreIOT? Điều kiện nối Internet:**
   - Broker trên `app.coreiot.io` nằm trên **Internet**, mất mạng là rớt hết thiết bị trong nhà; hơn nữa CoreIOT chỉ nhận topic chuẩn `v1/gateway/*` và `v1/devices/me/*`, **không chuyển tiếp** topic tự do như `local/locker_cam/*` hay `tele/locker_node/*`.
   - Điều kiện nối Gateway lên CoreIOT: PC có Internet không bị chặn outbound **TCP `1883`**, đúng `COREIOT_HOST` + `COREIOT_ACCESS_TOKEN` (Gateway Device) trong `.env`. Nếu muốn nối ESP32 thẳng CoreIOT thì phải đổi toàn bộ topic sang `v1/devices/me/*`, bỏ qua Kiosk/QR/OfflineBuffer.

4. **Cơ chế ESP-NOW (`Core 0 ⇄ Core 1`, tự phân loại Frame, tự học MAC):**
   - Dùng chung struct `packed` 11 byte (`protocol.h`) + `CRC-8` + `seq` + `MSG_ACK` (chờ `50 ms`, retry tối đa `3 lần`) + `MSG_HEARTBEAT` gửi hai chiều mỗi **`2 giây`** (timeout mất liên lạc **`10 giây`**).
   - **Vì sao không tạo task ESP-NOW ở Core 0 trên Yolo UNO mà chip vẫn nhận được gói?** Vì task `wifi` hệ thống của Espressif (`libnet80211.a` + `libespnow.a` trong SDK) tự chạy ngầm trên **Core 0**. Ở tầng MAC 802.11, gói ESP-NOW mang header riêng (*Vendor-Specific Action Frame* của Espressif) nên driver tự tách khỏi gói Wi-Fi TCP/IP và kích hoạt thẳng hàm đã đăng ký qua **`esp_now_register_recv_cb(LockerEspNow::on_recv)`**.
   - `on_recv` ở Core 0 đẩy nhanh gói tin vào **`s_rx_queue`** (`xQueueSend(..., 0)`); sau đó ở Core 1, `process_rx_queue()` rút ra lọc `PROTO_VER`, `type`, kích thước `11 B` và `crc8` rồi mới thực thi.
   - Ban đầu hai mạch gửi Broadcast (`FF:FF:FF:FF:FF:FF`); nhận gói hợp lệ đầu tiên thì lấy `src_mac`, gọi `esp_now_add_peer()` và truyền Unicast qua `esp_now_send(mac, ...)`.

5. **Lập lịch hợp tác (Cooperative Scheduler) trên Core 1 của Tasmota:**
   - Khác với `LOCKER_CAM` (tự tạo 4–5 task FreeRTOS riêng), phần driver ứng dụng trên Yolo UNO bám theo vòng lặp hợp tác của Tasmota ở **Core 1** (không dùng `delay()` dài):
     - `LockerLoop()` (`FUNC_LOOP`): bước động cơ mỗi **`1,8 ms`** (`micros() >= 1800`).
     - `LockerEvery50ms()` (`FUNC_EVERY_50_MSECOND`): `process_rx_queue()` mỗi **`50 ms`**; đọc IR + HC-SR04 mỗi **`100 ms`** (`pulseIn` timeout tối đa **`6 ms`**); gửi `node_pkt_t` **`200 ms`** (`5 Hz`); gửi heartbeat **`2000 ms`**.
     - Watchdog Berry (`autoexec.be`): cron `*/2 * * * * *` mỗi **`2 giây`**.

6. **Cảm biến siêu âm HC-SR04, `LockerCalib` & Chống nhiễu 2 giây:**
   - Công thức `((us * 343UL) / 2000UL)` ([xdrv_120_locker.ino L88](file:///d:/Hoc_tap/chuyen_nganh/IoT/BTL/IoT-prj-LockerDetectionDamaged/firmware/node_tasmota/xdrv_120_locker.ino#L88)): **`us`** là thời gian xung `ECHO` giữ mức `HIGH` (tính bằng `µs`, đo bởi `pulseIn(ECHO, HIGH, 6000)` — `6000 µs = 6 ms` timeout); chia `1000` để đổi vận tốc âm thanh `343 m/s` sang `mm/µs`, nhân `2` vì sóng đi và về → gộp thành **`2000UL`** (`unsigned long` tránh tràn số).
   - Chiều cao hộp `s_height_mm = s_empty_dist_mm - dist_mm` (**không trừ đi `2 cm`**; ngưỡng `s_height_mm > 20` mm ở [L317](file:///d:/Hoc_tap/chuyen_nganh/IoT/BTL/IoT-prj-LockerDetectionDamaged/firmware/node_tasmota/xdrv_120_locker.ino#L317) chỉ để quyết định cờ `cur_present = 1` chống nhiễu).
   - Vì sao `LockerCalib` cho số hơi khác (`200`, `214`, `191`): do giá trị khởi tạo `s_empty_dist_mm = 200` (hoặc timeout `us == 0` trả về `200`), sóng dội đa đường trong hộp kín và ngắt Wi-Fi làm lệch nhẹ `pulseIn()`; cần đợi 1–2s sau khi bật nguồn rồi mới calib, và `s_empty_dist_mm` chỉ lưu trên RAM.
   - Cơ chế giữ ổn định `2000 ms`: dùng biến `now = millis()`, `s_raw_present`, `s_present_since_ms` — hễ giá trị tức thời đổi là reset mốc `s_present_since_ms = now`; chỉ khi giữ yên liên tục `now - s_present_since_ms >= 2000` mới chốt `s_stable_present` và bật `changed = 1`.

7. **Phần cứng động cơ bước & Mạch còi Buzzer trên Yolo UNO:**
   - **Chân `A0/A1/D3/A3` cho động cơ bước:** tín hiệu vẫn là **digital** (`digitalWrite`); chữ `A` chỉ là tên in trên board (tất cả đều là GPIO bình thường nếu không gọi `analogRead`), chọn do các chân `D` khác đã bận và tránh strapping pin `GPIO 0, 3, 45, 46` (IN3 đã dời từ `A2/GPIO 3` sang `D3/GPIO 6`).
   - **Chuỗi half-step `HALF_STEP_SEQ[8][4]`:** mỗi phần tử `[...]` là **1 bước**; chạy hết 1 vòng 8 phần tử là **8 bước**; động cơ `28BYJ-48` có `4096 bước / 360°` nên mở `90°` cần **`1024 bước`** (`128` vòng của mảng). Có thể chỉnh góc nhanh bằng Berry script (`gpio.digital_write`) mà không cần build lại C++, miễn giữ lại biến `phase`.
   - **Transistor `2SC1815` + Buzzer:** nhìn vào **mặt phẳng có chữ**, 3 chân quay xuống → trái sang phải là **`E – C – B`** (`E → GND`, `C → - Buzzer`, `B → trở 1kΩ → D9/GPIO 18`).
   - **Kinh nghiệm gỡ lỗi thực tế:** Tasmota báo `{"Command":"Unknown"}` với `Buzzer` nếu chưa gán **`GPIO 18 = Buzzer`** trong Web UI; nếu chạm tay vào trở mà còi rung nhẹ nhưng không kêu hoặc chạm 5V/GND chỉ kêu *tạch* thì đó là **Buzzer thụ động (Passive)** — bật **`SetOption111 1`** trên Tasmota để phát xung PWM.

8. **Luồng RPC 2 chiều, OTP & Các lỗi trạng thái hay gặp khi demo:**
   - CoreIOT hiện gọi được **12 RPC**: `registerOrder`/`addOrder` (`LOCKER_01`); `reserveLocker`, `unlockLocker`/`unlockBay`, `resetLocker`, `aiResult`, `capture`, `otaUpgrade`, `reboot` (`LOCKER_01`/`LOCKER_CAM`); `calibrate`, `alarm`, `otaUpgrade` (`LOCKER_NODE`).
   - **Logic mở tủ khi đúng OTP** nằm tại **Kiosk ([kiosk.py L293-L297](file:///d:/Hoc_tap/chuyen_nganh/IoT/BTL/IoT-prj-LockerDetectionDamaged/gateway/app/kiosk.py#L293-L297))** gọi `verify_otp()` (`otp.py`) rồi gọi `publish_cam_cmd("unlockLocker", {})` — **không đi qua CoreIOT** nên chạy được khi mất Internet.
   - `kiosk_cmd_pub` hiện `connected` rồi `disconnected` ngay trong log Mosquitto là **bình thường** (kết nối ngắn chỉ để publish 1 gói QoS 1 rồi ngắt ở `ui_theme.py`).
   - Nếu bấm **"Mở tủ từ xa" (`unlockLocker`)** trên Admin/CoreIOT mà chốt không mở: kiểm tra `local/locker_cam/state` — `bay_fsm_on_unlock()` **chỉ cho mở khi CAM đang ở `OCCUPIED`**, nếu CAM đang `EMPTY` thì FSM sẽ bỏ qua lệnh `unlockLocker`.

9. **Cơ chế OTA & Lưu ý đạt 100% điểm `T14`:**
   - **Vì sao OTA dùng HTTP thay vì đẩy `.bin` qua MQTT?** File firmware `1–3 MB` vượt xa buffer của `PubSubClient` trên ESP32; HTTP chạy trên TCP stream cho phép đọc từng khối nhỏ (`1–4 KB`) ghi thẳng vào Flash OTA bằng `Update.write()`, ít tốn RAM và có checksum toàn vẹn.
   - **Phân biệt chấm điểm:** Tự upload qua Web UI (`/up` hoặc `/update`) chỉ tính **50%**; dùng **Server OTA (`ota_server.py` cổng `8000`) kích hoạt từ CoreIOT** được **100%**.
   - **Khác biệt giữa 2 mạch:** CAM dùng thêm **OTA Packages (Shared Attributes `fw_title`/`fw_version`)** để Gateway tự kéo `.bin` từ CoreIOT và báo `fw_state`; còn Yolo UNO chạy sẵn Tasmota nên dùng RPC `otaUpgrade` dịch sang `OtaUrl` + `Upgrade 1`.

10. **Bộ nhớ ESP32-S3-CAM, Stack Task & Chụp ảnh theo sự kiện:**
    - **Mô hình AI (`640.912 B` = `626 KB` `const`) nằm trong Flash** (`16 MB`), **không nằm trong RAM**. Tuy nhiên **PSRAM (`8 MB`) là bắt buộc** vì `SRAM` nội chỉ có `320 KB` không chứa nổi **Tensor Arena (`353 KB`)**, **2 frame buffer JPEG + ảnh giải mã RGB888 `800×600×3` (`~1,44 MB`)** và bộ đệm `img2feat` (`~77 KB`).
    - Các task gọi ảnh/AI (`task_web`, `task_fsm_ai`) vẫn cần **Stack lớn (`8192 B` / `16384 B`)** dù ảnh nằm trên PSRAM, vì giải mã/nén JPEG (`fmt2rgb888`, `fmt2jpg`), chuỗi gọi lồng 10–15 tầng của TFLite Micro `Invoke()` và `JsonDocument` đều cấp phát biến tạm trên **Stack** (thiếu sẽ gây *Stack canary panic*).
    - CAM **không chụp liên tục**, chỉ chụp theo sự kiện: `VERIFYING` (tối đa 3 lần khi conf < 0.70), `NEED_QR` (nếu `QR_SKIP=0`), `_capture_evidence()` khi `OCCUPIED` / `DAMAGED` / `TAMPER` / `PICKUP`, hoặc khi bấm `/capture`.
    - *(Kinh nghiệm gỡ lỗi)*: nếu tủ tự chuyển `REJECTED` dù không chọn hàng dễ vỡ (`fragile=false`) và `box_class=UNKNOWN`, nguyên nhân thường là camera bị lỗi/sụt áp không chụp được → hết `VERIFYING_TIMEOUT_MS` (`30s`) tự trả về `REJECTED`.

11. **Mở rộng từ 1 ngăn lên nhiều ngăn tủ:**
    - **Mô hình 1–1 (mỗi ngăn 1 Yolo UNO + 1 CAM):** tách bằng **topic wildcard `+`** (`local/locker_cam/+/state`, `tele/+/SENSOR`), mỗi mạch đặt `client_id` riêng và khóa/lọc cặp MAC ESP-NOW + thêm `bay_id` để không bắt nhầm ngăn bên cạnh.
    - **Mô hình 1–N (1 Yolo UNO cụm 4–6 ngăn):** tiết kiệm kết nối Wi-Fi, Gateway giữ bảng ánh xạ `(cluster_id, slot) ↔ bay_id`, **bắt buộc** thêm 1 byte `bay_id` vào `node_pkt_t`/`edge_cmd_t` (`common/protocol.h`) để biết lệnh gửi cho khe nào vì cả cụm chỉ có 1 MAC.

12. **Gửi Email OTP (Gateway SMTP vs CoreIOT) & Cách chạy Demo không lỗi trên Windows:**
    - Ở quy mô 1 tủ/1 Gateway, gửi ở Gateway (`notifier.py` dùng Gmail SMTP TLS cổng `465`) chủ động và không lộ `otp_code` qua MQTT cổng `1883`; gửi ở CoreIOT (`to email` → `send email` ở Rule R2) chuẩn phân tầng Cloud khi mở rộng nhiều địa điểm.
    - Nếu Windows **Smart App Control** chặn `streamlit.exe` hoặc `pio.exe`, chạy thay bằng **`.\.venv\Scripts\python.exe -m streamlit run ...`** và **`python.exe -m platformio ...`**; kiểm tra kết nối Broker từ máy khác qua log `docker logs locker_broker` và IPv4 (`ipconfig`, lưu ý phân biệt IP Wi-Fi và IP Mobile Hotspot `192.168.137.1`).
