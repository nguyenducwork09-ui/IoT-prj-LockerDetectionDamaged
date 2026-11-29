# HƯỚNG DẪN XÓA WI-FI, DỰNG MOSQUITTO BROKER & VẬN HÀNH GATEWAY (TV2)

Tài liệu tổng hợp nhanh các lệnh terminal và thao tác vận hành hàng ngày cho cụm **`ESP32-S3-CAM`**, **`Yolo UNO (Tasmota)`**, **`Mosquitto Broker (Docker)`**, **`Gateway Bridge`** và **`CoreIOT OTA`**.

---

## 1. Xóa cấu hình Wi-Fi cũ & Reset về AP Mode

Khi nạp firmware mới theo cách thông thường (`pio run -t upload`), vùng nhớ lưu Wi-Fi (**NVS / Flash riêng**) **không bị ghi đè**, nên mạch vẫn giữ mạng Wi-Fi cũ. Để xóa về AP Mode:

### A. Trên `ESP32-S3-CAM` (`LOCKER_CAM`)
| Cách | Thao tác / Lệnh | Tác dụng |
| :--- | :--- | :--- |
| **Nút cứng (`BOOT`)** | Khi mạch đang chạy, nhấn giữ nút **`BOOT` (`GPIO 0`) 3 giây** → LED RGB chớp **tím** | Xóa Wi-Fi trong NVS, tự reboot và phát AP **`LOCKER_CAM_SETUP`** (`192.168.4.1`) |
| **Qua Web UI** | Mở `http://<IP_CAM>/wifi` → bấm nút xóa Wi-Fi | Xóa Wi-Fi trong NVS và reboot về AP Mode |
| **Xóa sạch Flash trước khi nạp lại** | Chạy 2 lệnh dưới đây (thay `COM16` bằng đúng cổng COM của CAM): | Xóa sạch cả Wi-Fi, MQTT, ROI, FSM và nạp mới hoàn toàn |

```powershell
& "$env:USERPROFILE\.platformio\penv\Scripts\pio.exe" run -d firmware\cam_edge -t erase --upload-port COM16
& "$env:USERPROFILE\.platformio\penv\Scripts\pio.exe" run -d firmware\cam_edge -t upload --upload-port COM16
```

### B. Trên `Yolo UNO` (`LOCKER_NODE` — Tasmota)
| Cách | Thao tác / Lệnh | Tác dụng |
| :--- | :--- | :--- |
| **Xóa riêng Wi-Fi (Tasmota Console)** | `Backlog Ssid1 ""; Ssid2 ""; Restart 1` | Chỉ xóa Wi-Fi, giữ nguyên cấu hình `WS2812`, `Buzzer`, `MQTT` |
| **Reset mặc định (Tasmota Console)** | `Reset 1` | Xóa cấu hình về mặc định và phát lại AP **`tasmota-xxxxxx`** (`192.168.4.1`) |
| **Nút cứng (`BOOT`)** | Nhấn giữ nút **`BOOT`** khoảng **40 giây** (hoặc bật/tắt nguồn nhanh 6–7 lần) | Reset cấu hình Tasmota về mặc định |
| **Xóa trắng Flash bằng `esptool`** | Lệnh bên dưới (sau đó nạp lại `tasmota32s3-locker.factory.bin`) | Xóa sạch toàn bộ Flash |

```powershell
& "$env:USERPROFILE\.platformio\penv\Scripts\python.exe" -m esptool --chip esp32s3 --port COM11 erase_flash
```

---

## 2. Lấy IP Mosquitto & Cấu hình MQTT trên 2 mạch

### Bước 1: Xem IPv4 Wi-Fi của Laptop (nơi chạy Mosquitto Docker)
```powershell
ipconfig
```
Tìm đúng mục **`Wireless LAN adapter Wi-Fi`** → dòng **`IPv4 Address`** (ví dụ `10.42.183.104` hoặc `192.168.x.x`). Bỏ qua các IP ảo của Bluetooth, WSL hoặc VMware.

### Bước 2: Điền thông số MQTT vào từng mạch
- **Trên `ESP32-S3-CAM` (`http://<IP_CAM>/mqtt`):**
  - `Host`: IPv4 Wi-Fi của Laptop
  - `Port`: `1883`
  - `User`: `locker`
  - `Password`: `locker123` *(mật khẩu tạo ở Mục 3)*
- **Trên `Yolo UNO` (Web UI Tasmota → *Configuration → Configure MQTT*):**
  - `Host`: IPv4 Wi-Fi của Laptop
  - `Port`: `1883`
  - `User`: `locker`
  - `Password`: `locker123`
  - `Topic`: **`locker_node`** *(giữ nguyên `Full Topic` là `%prefix%/%topic%/`)*
  - Khuyến nghị chạy thêm trên Tasmota Console:
    ```text
    Backlog Sleep 0; TelePeriod 10
    ```

---

## 3. Lệnh Terminal tạo Broker Mosquitto, Mật khẩu & Test Topic

> **Lưu ý:** MQTT **không có lệnh "tạo topic" trước**. Topic được Broker tự động tạo/định tuyến ngay khi thiết bị hoặc Bridge *publish* / *subscribe*.

### 3.1. Tạo file mật khẩu (`gateway/mosquitto/passwd`)
```powershell
docker run --rm -v "${PWD}\gateway\mosquitto:/mosquitto/config" eclipse-mosquitto:2.0.15 mosquitto_passwd -c -b /mosquitto/config/passwd locker locker123
```
*Giải thích cờ lệnh:*
- `docker run --rm`: chạy container tạm rồi tự xóa sau khi lệnh chạy xong.
- `-v "${PWD}\gateway\mosquitto:/mosquitto/config"`: ánh xạ thư mục `gateway\mosquitto` trên Windows vào `/mosquitto/config` trong container để ghi file `passwd` ra máy thật (file này nằm trong `.gitignore`, không đẩy lên GitHub).
- `mosquitto_passwd`: tạo user và băm mật khẩu (PBKDF2-SHA512) khớp với `password_file /mosquitto/config/passwd` trong `gateway/mosquitto/mosquitto.conf`.
- `-c`: tạo mới / ghi đè file `passwd` (**bỏ `-c`** nếu muốn thêm user thứ 2).
- `-b`: truyền trực tiếp `username` (`locker`) và `password` (`locker123`) qua CLI.

### 3.2. Khởi chạy, xem log & dừng Broker (`locker_broker`)
Dùng cấu hình trong `gateway/docker-compose.yml`:
```powershell
# Tự tải image (nếu chưa có) và chạy container locker_broker ở nền (cổng 1883)
docker compose -f gateway/docker-compose.yml up -d

# Kiểm tra trạng thái container
docker ps --filter "name=locker_broker"

# Xem log kết nối thời gian thực từ Yolo UNO, CAM và Bridge
docker logs -f locker_broker

# Dừng và xóa container khi không dùng
docker compose -f gateway/docker-compose.yml down
```

### 3.3. Nghe (Subscribe) và Gửi thử (Publish) Topic qua Terminal
```powershell
# Nghe toàn bộ mọi topic (#) đi qua Broker (-v: hiện kèm tên topic)
docker exec -it locker_broker mosquitto_sub -h localhost -p 1883 -u locker -P locker123 -t "#" -v

# Chỉ nghe riêng topic của CAM hoặc Yolo UNO
docker exec -it locker_broker mosquitto_sub -h localhost -p 1883 -u locker -P locker123 -t "local/locker_cam/#" -v
docker exec -it locker_broker mosquitto_sub -h localhost -p 1883 -u locker -P locker123 -t "tele/locker_node/#" -v
```

Gửi thử lệnh điều khiển từ terminal:
```powershell
# Mở / đóng chốt Yolo UNO qua Tasmota
docker exec -it locker_broker mosquitto_pub -h localhost -p 1883 -u locker -P locker123 -t "cmnd/locker_node/Latch" -m "1"
docker exec -it locker_broker mosquitto_pub -h localhost -p 1883 -u locker -P locker123 -t "cmnd/locker_node/Latch" -m "0"

# Gửi lệnh mở gửi hàng tới FSM của ESP32-S3-CAM
docker exec -it locker_broker mosquitto_pub -h localhost -p 1883 -u locker -P locker123 -t "local/locker_cam/cmd" -m '{\"method\":\"reserveLocker\",\"params\":{\"fragile\":false},\"id\":1}'
```

### 3.4. Bảng tra cứu nhanh các Topic MQTT nội bộ
| Topic | Hướng | Vai trò |
| :--- | :--- | :--- |
| `tele/locker_node/LWT` | Yolo UNO → Broker | `Online` / `Offline` |
| `tele/locker_node/SENSOR` | Yolo UNO → Broker | JSON `Locker`: `Height`, `Ir`, `Present`, `Latch`, `CamHbMs` |
| `tele/locker_node/STATE` | Yolo UNO → Broker | `UptimeSec`, `Wifi.RSSI`, `Wifi.Signal` |
| `tele/locker_node/ALERT` | Yolo UNO (Berry) → Broker | `CAM_HEARTBEAT_LOST` / `CAM_HEARTBEAT_RESTORED` |
| `cmnd/locker_node/<Lệnh>` | Gateway/Admin → Yolo UNO | `Latch`, `LockerCalib`, `Color`, `Buzzer`, `OtaUrl`, `Upgrade` |
| `local/locker_cam/lwt` | CAM → Broker | `online` / `offline` |
| `local/locker_cam/state` | CAM → Broker | Trạng thái FSM, `box_class`, `box_conf`, `qr_valid`, `espnow_rtt_ms`, `fw_version`, `fw_state`, `ip` |
| `local/locker_cam/event` | CAM → Broker | Sự kiện `NEED_QR` để Gateway chụp `/capture` đọc mã vận đơn |
| `local/locker_cam/cmd` | Gateway → CAM | `reserveLocker`, `unlockLocker`, `resetLocker`, `aiResult`, `qrResult`, `capture`, `otaUpgrade`, `reboot` |
| `local/locker_cam/rpc_resp` | CAM → Gateway | Kết quả thực thi RPC (`id`, `result`, `state`, `url`) |
| `local/locker_cam/ota` | CAM → Gateway | Tiến trình OTA (`fw_state`, `fw_version`, `fw_error`) |
| `local/gateway/status` | Gateway Bridge (LWT) | `online` / `offline` |

---

## 4. Chạy Gateway Bridge, OTA & Đo đạc kiểm thử (TV2)

### 4.1. Cấu hình `.env` & chạy Bridge đồng bộ CoreIOT
1. Tạo file `.env` từ `.env.example` và điền `COREIOT_ACCESS_TOKEN` (của Gateway device trên `app.coreiot.io`) cùng `LOCAL_MQTT_USER=locker`, `LOCAL_MQTT_PASS=locker123`.
2. Khởi chạy Bridge (tự mở kèm HTTP OTA Server cổng `8000` tại `gateway/ota_bins/`):
   ```powershell
   .\.venv\Scripts\python.exe gateway\bridge\gateway_bridge.py
   ```
   *(Nếu không cần OTA HTTP server, thêm cờ `--no-ota`).*

### 4.2. Cập nhật OTA (T14)
- **OTA `ESP32-S3-CAM`:**
  - Qua Web trình duyệt (dự phòng LAN): mở `http://<IP_CAM>/update` → chọn file `firmware/cam_edge/.pio/build/esp32s3cam/firmware.bin`.
  - Qua CoreIOT OTA: gán firmware cho thiết bị con `LOCKER_CAM` trên CoreIOT → `gateway_bridge.py` tự nhận Shared Attributes `fw_title`/`fw_version`, tải `.bin` về `gateway/ota_bins/` và gửi lệnh `otaUpgrade` xuống CAM.
- **OTA `Yolo UNO`:**
  - Đặt file `tasmota32s3-locker.bin` vào `gateway/ota_bins/`, rồi gọi RPC `otaUpgrade` tới `LOCKER_NODE` với `{"url":"http://<IP_LAPTOP>:8000/tasmota32s3-locker.bin"}` (hoặc vào Web Tasmota → *Firmware Upgrade*).

### 4.3. Chạy kịch bản đo đạc (Mục 8 đặc tả)
```powershell
# Thử nghiệm 2: Đo độ trễ RPC LAN -> LOCKER_CAM (xuất tests/rpc_latency_results.csv)
.\.venv\Scripts\python.exe tests\rpc_latency.py --count 20 --method capture

# Thử nghiệm 1 (trên firmware thật): Thu thập RTT & mất gói từ /espnow của CAM
.\.venv\Scripts\python.exe tests\espnow_bench\collect_espnow_stats.py --cam-ip <IP_CAM> --samples 20 --trigger-latch

# Thử nghiệm 1 (benchmark 1000 gói ping-pong chuyên dụng):
& "$env:USERPROFILE\.platformio\penv\Scripts\pio.exe" run -d tests\espnow_bench -e bench_responder -t upload --upload-port <COM_NODE>
& "$env:USERPROFILE\.platformio\penv\Scripts\pio.exe" run -d tests\espnow_bench -e bench_sender -t upload --upload-port <COM_CAM>
```
