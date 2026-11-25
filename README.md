# Smart Parcel Locker – Tủ Giao Nhận Hàng Thông Minh AIoT

Bài tập lớn môn **Internet of Things (IoT)** – HK 261. Tủ 1 ngăn kiểm định hàng bằng Edge AI (TinyML trên ESP32-S3-CAM + đọc QR trên Gateway), liên lạc giữa 2 thiết bị biên bằng **ESP-NOW**, đồng bộ lên **CoreIOT** qua IoT Gateway trên PC.

Đặc tả đầy đủ: [req/dac_ta_tu_giao_nhan_hang.md](req/dac_ta_tu_giao_nhan_hang.md).

## Kiến trúc tóm tắt

```
YoloUNO (Tasmota)  ⇄ ESP-NOW ⇄  ESP32-S3-CAM  ⇄ MQTT/HTTP LAN ⇄  Gateway (PC)  ⇄ MQTT ⇄  CoreIOT
 LOCKER_NODE                     LOCKER_CAM                       Mosquitto + Python        Dashboard, RuleChain,
 cảm biến, chốt, LED, còi        FSM tủ, camera, TinyML           QR, OTP, Kiosk, sự kiện   Notification, OTA
```

Mọi lệnh chấp hành đều đi qua `LOCKER_CAM`: FSM trên CAM là nguồn sự thật duy nhất về trạng thái tủ.

## Cấu trúc thư mục

```
.
├── common/            Định nghĩa dùng chung cho cả 2 firmware
├── firmware/
│   ├── node_tasmota/  Firmware YoloUNO (Tasmota32-S3 tùy biến)
│   └── cam_edge/      Firmware ESP32-S3-CAM (PlatformIO, Arduino-ESP32)
├── gateway/           Phần mềm chạy trên PC Gateway
│   ├── mosquitto/     Broker MQTT nội bộ
│   ├── bridge/        Cầu nối LAN ⇄ CoreIOT, OTA
│   ├── ai/            AI trên Gateway (đọc QR)
│   ├── tools/         Công cụ thu thập dataset
│   └── app/           Kiosk, OTP, Event Recorder, CSDL
├── coreiot/           Cấu hình export từ CoreIOT
├── tests/             Đo đạc – thử nghiệm
├── docs/              Báo cáo, hình ảnh, video
├── MLP/               Thử nghiệm xử lý dữ liệu / mô hình
└── req/               Đặc tả đề tài
```

### `common/` – TV2
| File | Nội dung |
| :--- | :--- |
| `protocol.h` | Gói tin ESP-NOW `node_pkt_t` (11 byte), `edge_cmd_t` (11 byte), mã lệnh, mã chốt. **Giao diện chốt giữa TV1 và TV2 – không tự ý sửa.** |

### `firmware/node_tasmota/` – YoloUNO (`LOCKER_NODE`) – TV2
| File | Nội dung |
| :--- | :--- |
| `platformio_tasmota_cenv.ini` | Cấu hình build Tasmota32-S3 tùy biến (`[env:tasmota32s3-locker]`, `board = esp32s3-qio_opi`) |
| `user_config_override.h` | Bật `USE_LOCKER_DRV`, `USE_WS2812`, `USE_BUZZER`, `USE_BERRY`; tắt `USE_SR04` và `USE_AHT2x` |
| `xdrv_120_locker.ino` | Driver C++: đọc HC-SR04 (lọc trung vị 5 mẫu), ESP-NOW với CAM, điều khiển động cơ bước 28BYJ-48 (`A0/A1/D3/A3`), lệnh `Latch` / `LockerCalib` |
| `berry/autoexec.be` | Script Berry: watchdog mất heartbeat CAM (giữ khóa, LED tím, cảnh báo), hiệu ứng LED |

### `firmware/cam_edge/` – ESP32-S3-CAM (`LOCKER_CAM`) – TV1
| File | Nội dung | Phụ trách |
| :--- | :--- | :---: |
| `platformio.ini` | Cấu hình build, phân vùng `default_16MB.csv` (2 app cho OTA), PSRAM OPI, `PubSubClient`, `ArduinoJson`, include `common/` | TV1 |
| `src/main.cpp` | Khởi tạo, vòng lặp chính | TV1 |
| `src/camera.cpp` | Camera OV3660, chụp ảnh, cắt ROI tủ | TV1 |
| `src/tinyml.cpp` | Suy luận `EMPTY / BOX_OK / BOX_DAMAGED` (model Edge Impulse INT8) | TV1 |
| `src/bay_fsm.cpp` | Máy trạng thái tủ 1 ngăn (req Mục 4.2), lưu NVS | TV1 |
| `src/web_server.cpp` | Webserver tự viết: `/`, `/roi`, `/dataset`, `/capture`, `/update`, AP cấu hình Wi-Fi | TV1 |
| `src/mqtt_link.cpp` | MQTT LAN tới Gateway (`local/locker_cam/*`) | TV1 |
| `src/espnow_link.cpp` | ESP-NOW phía CAM: ACK, gửi lại, heartbeat, mã hóa | **TV2** |
| `src/ota.cpp` | OTA từ CoreIOT (qua Gateway), báo `fw_state` | **TV2** |

### `gateway/` – PC Gateway
| Thư mục / File | Nội dung | Phụ trách |
| :--- | :--- | :---: |
| `mosquitto/mosquitto.conf` | Broker MQTT LAN cổng 1883, bắt buộc xác thực | TV2 |
| `mosquitto/passwd` | **Không commit** – tự tạo bằng `mosquitto_passwd -c passwd <user>` | TV2 |
| `bridge/gateway_bridge.py` | Gom dữ liệu YoloUNO + CAM, tách thành 3 thiết bị logic (`LOCKER_01`, `LOCKER_NODE`, `LOCKER_CAM`), phân phối RPC | TV2 |
| `bridge/coreiot_client.py` | Kết nối CoreIOT Gateway API (`v1/gateway/*`) | TV2 |
| `bridge/offline_buffer.py` | Đệm telemetry/sự kiện khi mất Internet, gửi bù | TV2 |
| `bridge/ota_server.py` | HTTP server phục vụ file `.bin` OTA cho Tasmota | TV2 |
| `ai/qr_reader.py` | Đọc QR vận đơn (OpenCV + pyzbar), API `read_qr(image) -> (code, ok)` | TV1 |
| `tools/collect_dataset.py` | Gọi `/capture?roi=1` trên CAM, lưu ảnh theo nhãn | TV1 |
| `app/kiosk.py` | Kiosk Streamlit (T10): gửi hàng, nhập OTP, trạng thái tủ | TV3 |
| `app/otp.py` | Sinh OTP 6 số, băm SHA-256, hết hạn, chống dò mã | TV3 |
| `app/events.py` | Event Recorder (N06), API `log_event(type, image, meta)` | TV3 |
| `app/db.py` | Truy cập SQLite (OTP, sự kiện) | TV3 |

### `coreiot/` – TV3
| File | Nội dung |
| :--- | :--- |
| `dashboard.json` | Dashboard export từ CoreIOT (T11) |
| `rulechain.json` | RuleChain R1–R5 export từ CoreIOT (T12, T13) |

### `tests/` – Đo đạc thử nghiệm (req Phần 8)
| File / Thư mục | Thử nghiệm | Phụ trách |
| :--- | :--- | :---: |
| `espnow_bench/` | #1 – Độ trễ & mất gói ESP-NOW | TV2 |
| `rpc_latency.py` | #2 – Độ trễ đầu-cuối RPC | TV2 |
| `eval_tinyml.ipynb` | #5 – Độ chính xác & thời gian suy luận TinyML | TV1 |
| `qr_bench.py` | #6 – Tỉ lệ đọc QR | TV1 |

## Giao diện chốt giữa các thành viên

Các giao diện sau phải thống nhất trước khi code; muốn thay đổi thì báo cả nhóm:

| Giao diện | Vị trí | Hạn chốt |
| :--- | :--- | :--- |
| Gói tin ESP-NOW | `common/protocol.h` | Tuần 11 |
| Topic & JSON MQTT nội bộ | req Mục 5.2 | Tuần 11 |
| Thiết bị, telemetry, RPC CoreIOT | req Mục 5.3 | Tuần 11 |
| `read_qr(image) -> (code, ok)` | `gateway/ai/qr_reader.py` | Tuần 13 |
| `log_event(type, image, meta)` | `gateway/app/events.py` | Tuần 13 |

## Lưu ý

- Không commit bí mật: `.env` (access token CoreIOT, mật khẩu MQTT), `gateway/mosquitto/passwd`.
- `.gitignore` đang bỏ qua `*.bin`, `*.db`, `dataset/`. Firmware phát hành nên đưa lên GitHub Releases thay vì commit.
