# ĐẶC TẢ HỆ THỐNG VÀ PHÂN CÔNG CÔNG VIỆC BÀI TẬP LỚN
**Môn học:** Internet of Things (IoT) – Học kỳ 261 (Năm học 2025 – 2026)  
**Giảng viên hướng dẫn:** TS. Lê Trọng Nhân  
**Tên đề tài:** Tủ Giao Nhận Hàng Thông Minh AIoT (Smart Parcel Locker) – Kiểm định hàng bằng Edge AI, mạng ESP-NOW và IoT Gateway đồng bộ CoreIOT  
**Mô hình kết nối:** Qua IoT Gateway (theo Mục 2 – Thông báo BTL)

> Sơ đồ kiến trúc tổng thể và các luồng tuần tự xem thêm tại `kien_truc_he_thong_2_du_an.md` (Mục 2).

---

## PHẦN 1: ĐẶT VẤN ĐỀ & MỤC TIÊU

### 1.1. Vấn đề thực tế
* Lượng đơn hàng thương mại điện tử tăng mạnh, nhưng việc giao nhận vẫn phụ thuộc vào việc **người nhận có mặt đúng lúc**: shipper phải gọi điện, chờ đợi hoặc giao lại nhiều lần; ở chung cư, ký túc xá, văn phòng thì hàng thường bị gửi tạm ở bảo vệ, dễ thất lạc, nhầm lẫn.
* Tủ giao nhận hàng hiện có trên thị trường chủ yếu chỉ **mở/khóa theo mã**, không kiểm tra được **tình trạng hàng khi gửi** (hộp móp méo, rách) và **đúng vận đơn hay không**, dẫn đến tranh chấp trách nhiệm giữa shipper – người nhận.

### 1.2. Mục tiêu giải pháp
Xây dựng mô hình tủ **2 ngăn** có khả năng:
1. **Nhận hàng không cần người nhận có mặt:** shipper chọn ngăn, đặt hàng, tủ tự khóa và gửi **mã OTP** cho người nhận.
2. **Kiểm định hàng tự động bằng AI kép:**
   * **TinyML trên ESP32-S3-CAM** phân loại `Trống / Hộp nguyên vẹn / Hộp móp méo` ngay khi hàng được đặt vào.
   * **AI trên Gateway** đọc **mã QR vận đơn** để đối chiếu đúng đơn hàng.
3. **Lưu bằng chứng giao nhận:** mỗi lần gửi/nhận đều được ghi lại kèm ảnh chụp, thời gian, kết quả AI (giải quyết tranh chấp).
4. **Giám sát – điều khiển từ xa qua CoreIOT:** xem trạng thái ngăn, mở tủ từ xa, nhận cảnh báo (hàng móp, để quá hạn, phá tủ, thiết bị mất kết nối).
5. **Hoạt động tin cậy khi mất mạng:** hai thiết bị biên liên lạc trực tiếp bằng **ESP-NOW**; nhận hàng bằng OTP tại Kiosk vẫn chạy khi mất Internet.

### 1.3. Đối tượng sử dụng
| Tác nhân | Thao tác chính |
| :--- | :--- |
| **Shipper** | Nhập/quét mã vận đơn tại Kiosk → tủ mở ngăn trống → đặt hàng → tủ kiểm định và khóa. |
| **Người nhận** | Nhận Notification có OTP → nhập OTP tại Kiosk (hoặc bấm mở trên Dashboard) → lấy hàng. |
| **Quản trị viên** | Theo dõi Dashboard CoreIOT, xem lịch sử sự kiện kèm ảnh, xử lý cảnh báo, cập nhật firmware OTA. |

---

## PHẦN 2: KIẾN TRÚC HỆ THỐNG

### 2.1. Kiến trúc 3 lớp
| Lớp | Thiết bị | Firmware / Phần mềm | Vai trò |
| :--- | :--- | :--- | :--- |
| **Lớp 1 – Thiết bị** | **YoloUNO (ESP32-S3)** – `LOCKER_NODE` | **Tasmota32-S3 tùy biến** (build bằng PlatformIO) + driver C++ `xdrv_120_locker` + Berry/Rule | "Tay chân" của tủ: đọc 2 IR, 2 HC-SR04, AHT20 (I2C); điều khiển chốt khóa động cơ bước, 8 LED WS2812B, Buzzer. Phát hiện hàng đặt vào ổn định. |
| | **ESP32-S3-CAM N16R8 + OV3660** – `LOCKER_CAM` | **C/C++ Arduino-ESP32 trên PlatformIO** | "Bộ não tại biên": **FSM từng ngăn tủ**, chụp ảnh + cắt ROI, chạy TinyML, Webserver tự viết, OTA. |
| **Lớp 2 – Gateway** | **PC / Laptop** | Mosquitto + Python (Bridge, OpenCV/pyzbar, Streamlit, SQLite) | Gom dữ liệu, đọc QR, cấp/kiểm tra OTP, Kiosk, Event Recorder, đồng bộ CoreIOT, phân phối lệnh RPC. |
| **Lớp 3 – Cloud** | **CoreIOT (ThingsBoard)** | Gateway API, Dashboard, RuleChain, Notification, OTA | Giám sát – điều khiển từ xa, tự động hóa cảnh báo, kho firmware. |

### 2.2. Nguyên tắc thiết kế
1. **Mọi lệnh chấp hành đi qua `LOCKER_CAM`:** Gateway/CoreIOT → MQTT → CAM → ESP-NOW → YoloUNO. FSM trên CAM là nguồn sự thật duy nhất về trạng thái ngăn, tránh xung đột lệnh. Lệnh `cmnd/locker_node/...` gửi thẳng Tasmota chỉ dùng cho **bảo trì / dự phòng**.
2. **Quyết định khóa tủ tại biên** (CAM + Gateway trong LAN) để độ trễ thấp và không phụ thuộc Internet; **RuleChain trên CoreIOT** đảm nhận tự động hóa cấp cao (cảnh báo, quá hạn, phá tủ, liên thiết bị).
3. **Suy giảm từ từ khi mất kết nối (graceful degradation):** mất phần nào thì hệ thống vẫn giữ an toàn hàng hóa (không tự mở khóa).

### 2.3. Các luồng truyền thông
| # | Kênh | Hai đầu | Nội dung |
| :---: | :--- | :--- | :--- |
| 1 | **ESP-NOW** (mã hóa PMK/LMK, khóa kênh Wi-Fi) | YoloUNO ⇄ CAM | `node_pkt_t` 5 Hz + khi có thay đổi; `edge_cmd_t` lệnh chốt/LED/còi; `ACK`, `HEARTBEAT` |
| 2 | **MQTT LAN** (cổng 1883, user/password) | Thiết bị ⇄ Gateway | Telemetry Tasmota, trạng thái FSM, sự kiện, lệnh |
| 3 | **HTTP LAN** | Gateway → CAM | `GET /capture` lấy ảnh độ phân giải cao để đọc QR và lưu bằng chứng |
| 4 | **MQTT Internet** (1 kết nối, 1 access token) | Gateway ⇄ CoreIOT | `v1/gateway/connect`, `v1/gateway/telemetry`, `v1/gateway/attributes`, `v1/gateway/rpc` |

---

## PHẦN 3: PHẦN CỨNG & SA BÀN

### 3.1. Danh mục linh kiện
| Linh kiện | SL | Ghi chú | Trạng thái |
| :--- | :---: | :--- | :--- |
| YoloUNO (ESP32-S3) | 1 | Node cảm biến – chấp hành | Có sẵn |
| ESP32-S3-CAM N16R8 + OV3660 | 1 | Camera AI | Có sẵn |
| HC-SR04 | 2 | Gắn trần mỗi ngăn, chiếu xuống đo chiều cao hộp | Có sẵn |
| Cảm biến hồng ngoại LM393 | 2 | Gắn sát đáy mỗi ngăn, xác nhận hộp chạm đáy | Có sẵn |
| Động cơ bước 28BYJ-48 + ULN2003 | 1 | Chốt khóa xoay dùng chung 2 cửa (xem 3.3) | Có sẵn |
| Thanh 8 LED WS2812B | 1 | Báo trạng thái + chiếu sáng khi chụp | Có sẵn |
| Buzzer chủ động 5 V + 2SC1815 + R 1 kΩ | 1 | Cảnh báo | Có sẵn |
| Điện trở 1 kΩ, 2 kΩ | 2+2 | Phân áp chân ECHO | Có sẵn |
| **AHT20 / SHT30 (I2C)** | 1 | Nhiệt độ – độ ẩm trong tủ (T01) | **Mua thêm (~25–40k)** |
| Formex/mica/bìa cứng, bản lề, keo nến | – | Vỏ tủ 2 ngăn | Mua thêm |
| *(Tùy chọn)* 28BYJ-48 + ULN2003 thứ 2 | 1 | Nếu muốn 2 cửa mở độc lập | ~40k |

### 3.2. Phân bổ chân YoloUNO (cấu hình trong Tasmota)
| Chức năng | Linh kiện | Chân YoloUNO | Cấu hình |
| :--- | :--- | :--- | :--- |
| Hộp chạm đáy ngăn 1 / 2 | IR LM393 #1 / #2 (cấp 3.3 V) | `D2` / `D3` | `Switch1` / `Switch2` (+ `SwitchMode` phù hợp) |
| Chiều cao hộp ngăn 1 | HC-SR04 #1 | `D4` TRIG, `D5` ECHO (qua phân áp) | Đọc trong driver C++ |
| Chiều cao hộp ngăn 2 | HC-SR04 #2 | `D6` TRIG, `D7` ECHO (qua phân áp) | Đọc trong driver C++ |
| Đèn trạng thái / chiếu sáng | WS2812B (8 LED) | `D8` | `WS2812`, `Pixels 8`, `Scheme 0`, lệnh `Led<x>` |
| Còi | Buzzer qua 2SC1815 | `D9` | `Buzzer` → lệnh `Buzzer <số lần>,<độ dài>` |
| Chốt khóa | ULN2003 IN1–IN4 | `A0`–`A3` | Driver C++ (Tasmota không có sẵn driver ULN2003) |
| Nhiệt độ – độ ẩm | AHT20 | `SDA`, `SCL` | `I2C SDA` / `I2C SCL` – Tasmota tự nhận diện |
| *(Tùy chọn)* Chốt khóa 2 | ULN2003 #2 | `D10`–`D13` | Driver C++ |

* **Phân áp ECHO:** ECHO (5 V) — R1 = 1 kΩ — GPIO — R2 = 2 kΩ — GND → ≈ 3.3 V.
* **Bắt buộc kiểm tra:** đối chiếu tên chân `Dx/Ax` với số GPIO theo **pinout chính thức của YoloUNO**; tránh chân strapping (GPIO 0, 3, 45, 46), chân USB (GPIO 19, 20), chân Flash/PSRAM (GPIO 26–37).
* **Nguồn:** YoloUNO cấp từ củ sạc 5 V – 2 A; giới hạn độ sáng WS2812B ≤ 30 % (`Dimmer 30`); **ngắt điện cuộn dây động cơ sau khi quay xong** (hộp số 28BYJ-48 tự giữ vị trí) để giảm dòng và nhiệt. ESP32-S3-CAM cấp từ USB laptop. **GND chung**.

### 3.3. Thiết kế sa bàn
```text
                [ESP32-S3-CAM gắn trên giá, cao ~35 cm, nhìn xuống cả 2 ngăn]
                                   |
                     ROI ngăn 1    v    ROI ngăn 2
            +-------------------+-------------------+
            | [HC-SR04 #1]      | [HC-SR04 #2]      |  <- gắn trên thành trên, chiếu xuống
            |  LED1-2 trạng thái|  LED7-8 trạng thái|
            |  LED3-6: đèn trắng chiếu sáng khi chụp |
            |                   |                   |
            |    NGĂN 1         |    NGĂN 2         |   kích thước mỗi ngăn ~20x20x20 cm
            |                   |                   |
            | [IR #1] sát đáy   | [IR #2] sát đáy   |
            +---------+---------+---------+---------+
                 Cửa 1  \  [28BYJ-48]  /  Cửa 2
                         \ cần gạt xoay/
```
* **Tủ hở nắp** (hoặc nắp mica trong) để camera gắn trên giá nhìn được cả 2 ngăn; vách ngăn giữa 2 ngăn.
* **Chốt khóa xoay dùng chung:** 1 động cơ đặt giữa 2 cửa, trục gắn cần gạt:
  * `0°` → chặn **cả 2 cửa** (mặc định, khóa).
  * `+90°` → nhả **cửa 1**; `−90°` → nhả **cửa 2**.
  * Hệ quả: **tại một thời điểm chỉ mở 1 ngăn** (FSM đảm bảo điều này). Nếu mua thêm động cơ thứ 2 thì mỗi cửa có chốt riêng.
* **Chiếu sáng cố định khi chụp:** LED 3–6 bật trắng trong lúc chụp → ảnh ổn định, TinyML chính xác hơn.

---

## PHẦN 4: ĐẶC TẢ CHỨC NĂNG CHI TIẾT

### 4.1. Phát hiện hàng tại mỗi ngăn (YoloUNO)
* Driver C++ đọc 2 HC-SR04 luân phiên mỗi 100 ms (tránh nhiễu chéo), **lọc trung vị 5 mẫu**, `pulseIn` timeout 6 ms (đủ cho ngăn cao ≤ 50 cm, không chặn vòng lặp Tasmota).
* Chiều cao hộp: `height_cm = H_empty − distance` (`H_empty` hiệu chỉnh bằng lệnh `LockerCalib` khi ngăn trống, lưu vào Flash).
* **Có hàng** khi `IR = 1` **hoặc** `height_cm > 2 cm`. Trạng thái giữ nguyên **≥ 2 giây** → bật bit tương ứng trong `change_mask` và gửi ngay `node_pkt_t` qua ESP-NOW.

### 4.2. Máy trạng thái từng ngăn (FSM trên ESP32-S3-CAM)

```mermaid
stateDiagram-v2
  [*] --> EMPTY
  EMPTY --> OPEN_DEPOSIT : Shipper chọn ngăn tại Kiosk hoặc RPC reserveBay
  OPEN_DEPOSIT --> EMPTY : Hết 60 giây không đặt hàng, khóa lại
  OPEN_DEPOSIT --> VERIFYING : Có hàng ổn định 2 giây
  VERIFYING --> OCCUPIED : Hộp lành và QR hợp lệ
  VERIFYING --> REJECTED : Hộp móp hoặc QR sai quá 2 lần
  REJECTED --> EMPTY : Shipper lấy lại hàng, ngăn trống
  OCCUPIED --> OPEN_PICKUP : OTP đúng hoặc RPC unlockBay
  OCCUPIED --> TAMPER : Mất hàng khi đang khóa
  OPEN_PICKUP --> EMPTY : Ngăn trống ổn định 2 giây, khóa lại
  TAMPER --> EMPTY : Quản trị viên resetBay
```

| Trạng thái | Chốt khóa | LED ngăn | Còi | Hành động |
| :--- | :--- | :--- | :--- | :--- |
| `EMPTY` | Khóa | Xanh lá | – | Chờ |
| `OPEN_DEPOSIT` | Mở ngăn | Xanh dương nhấp nháy | 1 tiếng | Đếm 60 s |
| `VERIFYING` | Mở ngăn | Trắng (LED 3–6 chiếu sáng) | – | Chụp, cắt ROI, chạy TinyML; gửi sự kiện yêu cầu Gateway đọc QR (chờ tối đa 5 s) |
| `OCCUPIED` | Khóa | Đỏ | 2 tiếng ngắn | Gateway cấp OTP, gửi Notification |
| `REJECTED` | Mở ngăn | Vàng nhấp nháy | 3 tiếng | Ghi sự kiện, cảnh báo khiếu nại |
| `OPEN_PICKUP` | Mở ngăn | Xanh lá nhấp nháy | 1 tiếng | Chờ lấy hàng |
| `TAMPER` | Khóa | Đỏ nhấp nháy nhanh | Kêu liên tục | Cảnh báo phá tủ |

* **Ràng buộc chốt dùng chung:** chỉ một ngăn được ở trạng thái `OPEN_*` / `VERIFYING`; yêu cầu mở ngăn còn lại sẽ vào hàng đợi.
* **Lưu trạng thái vào NVS** (Preferences) sau mỗi lần chuyển trạng thái → khởi động lại không mất thông tin ngăn đang chứa hàng.
* **Gateway mất kết nối khi đang `VERIFYING`:** chỉ dựa vào TinyML, đánh dấu `qr_valid = "UNVERIFIED"` và vẫn khóa tủ; Gateway đồng bộ lại khi có kết nối.

### 4.3. Kiểm định hàng bằng AI kép
| | TinyML trên CAM (T04) | AI trên Gateway (T09) |
| :--- | :--- | :--- |
| Đầu vào | ROI 96×96 xám của ngăn vừa đặt hàng (ROI chỉnh trên Webserver) | Ảnh đầy đủ độ phân giải cao (`/capture`, SVGA–UXGA) |
| Mô hình | MobileNetV1/V2 α nhỏ hoặc FOMO, lượng tử hóa INT8 (Edge Impulse), tăng tốc ESP-NN | OpenCV tiền xử lý (xám, tăng tương phản) + `pyzbar` giải mã QR |
| Đầu ra | `box_class ∈ {EMPTY, BOX_OK, BOX_DAMAGED}`, `box_conf` | `qr_code`, `qr_valid` (so với mã vận đơn shipper đã nhập) |
| Mục tiêu | Độ chính xác ≥ 85 %, thời gian suy luận ≤ 300 ms | Tỉ lệ đọc QR ≥ 95 % ở điều kiện sa bàn |
| Kết hợp | **Khóa tủ khi `BOX_OK` (conf ≥ 0.7) và `qr_valid = true`**; `BOX_DAMAGED` → `REJECTED`; conf thấp → chụp lại tối đa 2 lần | |

### 4.4. Thu thập dữ liệu & huấn luyện (T05)
* **Công cụ tự xây dựng:** trang `/dataset` trên Webserver CAM có nút gán nhãn (`EMPTY / BOX_OK / BOX_DAMAGED`, chọn ngăn) + script `collect_dataset.py` trên Gateway gọi `/capture?roi=<bay>` và lưu ảnh vào thư mục theo nhãn.
* **Dữ liệu:** ≥ 300 ảnh/lớp; nhiều kích thước, màu hộp, vị trí đặt, có/không có QR; hộp móp tạo bằng cách bóp, làm rách các hộp giấy nhỏ.
* **Huấn luyện:** upload lên Edge Impulse → huấn luyện → kiểm thử (confusion matrix) → export **Arduino library** → nhúng vào project PlatformIO.

### 4.5. Cấp & kiểm tra OTP
* Gateway sinh **OTP 6 số** khi ngăn chuyển sang `OCCUPIED`, lưu **bản băm (SHA-256)** + thời hạn trong SQLite; nội dung OTP chỉ xuất hiện trong Notification gửi người nhận.
* Nhập sai **3 lần** → khóa Kiosk 60 s + ghi sự kiện `OTP_BRUTEFORCE` + Notification.
* Kiểm tra OTP **hoàn toàn trong LAN** → nhận hàng vẫn chạy khi mất Internet.

### 4.6. Webserver cục bộ tự hiện thực (T07 – trên CAM)
| Đường dẫn | Chức năng |
| :--- | :--- |
| `/` | Trạng thái 2 ngăn, ảnh chụp mới nhất, nhiệt độ, nút mở/khóa ngăn (trong LAN, có mật khẩu) |
| `/roi` | Kéo-thả khung ROI 2 ngăn trên `<canvas>`, lưu NVS |
| `/dataset` | Chụp và gán nhãn dữ liệu huấn luyện |
| `/capture` | Trả ảnh JPEG (`?roi=1/2` để lấy ảnh đã cắt) |
| `/update` | Nạp firmware `.bin` qua trình duyệt |
| *Lần đầu khởi động* | Phát Wi-Fi AP `LOCKER_CAM_xxxx` (`192.168.4.1`) để nhập SSID/mật khẩu |

### 4.7. Cập nhật firmware OTA (T14)
* **ESP32-S3-CAM:** bảng phân vùng `default_16MB.csv` (`app0` / `app1`). Nhận Shared Attributes `fw_title`, `fw_version`, `fw_checksum`, `fw_size` từ CoreIOT (qua Gateway) → tải firmware → kiểm tra checksum → chuyển phân vùng boot → khởi động lại → báo `fw_state` (`DOWNLOADING → VERIFIED → UPDATED` hoặc `FAILED`). Dự phòng: `/update`.
* **YoloUNO (Tasmota):** Gateway phục vụ file `.bin` qua HTTP; gửi `cmnd/locker_node/OtaUrl http://<gateway_ip>:8000/tasmota32s3-locker.bin` rồi `cmnd/locker_node/Upgrade 1`; báo phiên bản mới qua telemetry `fw_version`.

### 4.8. Hoạt động khi mất kết nối
| Tình huống | Gửi hàng | Nhận hàng | Ghi chú |
| :--- | :--- | :--- | :--- |
| Mất Internet | ✅ đầy đủ (TinyML + QR) | ✅ OTP tại Kiosk | Gateway đệm telemetry/sự kiện, gửi bù khi có mạng; Notification gửi trễ |
| Tắt Gateway / mất router | ⚠️ chỉ TinyML, `qr_valid = UNVERIFIED` | ❌ tạm ngưng | ESP-NOW vẫn chạy (khóa kênh Wi-Fi); hàng vẫn được khóa an toàn |
| Mất CAM (không có heartbeat > 10 s) | ❌ | ❌ | **Rule/Berry trên YoloUNO** giữ nguyên chốt khóa, LED tím nhấp nháy, gửi MQTT cảnh báo → Notification `DEVICE_OFFLINE` |
| Mất điện | – | – | Hộp số giữ chốt; FSM khôi phục từ NVS khi có điện |

---

## PHẦN 5: ĐẶC TẢ GIAO TIẾP (INTERFACE CONTRACT)

### 5.1. Gói tin ESP-NOW – `common/protocol.h` (dùng chung 2 firmware)
```c
#pragma once
#include <stdint.h>

#define PROTO_VER 1
enum : uint8_t { MSG_NODE_STATUS = 1, MSG_EDGE_CMD = 2, MSG_ACK = 3, MSG_HEARTBEAT = 4 };
enum : uint8_t { CMD_LATCH = 1, CMD_LED = 2, CMD_BUZZER = 3, CMD_CALIB = 4 };
enum : uint8_t { LATCH_LOCK_ALL = 0, LATCH_OPEN_BAY1 = 1, LATCH_OPEN_BAY2 = 2 };

typedef struct __attribute__((packed)) {
  uint8_t  ver, type;       // PROTO_VER, MSG_NODE_STATUS
  uint16_t seq;
  uint8_t  ir_mask;         // bit0: ngăn 1, bit1: ngăn 2
  uint8_t  present_mask;    // kết quả hợp nhất IR + siêu âm
  uint8_t  change_mask;     // ngăn vừa thay đổi ổn định 2 giây
  uint16_t height_mm[2];
  uint8_t  latch_pos;       // LATCH_*
  uint8_t  crc8;
} node_pkt_t;               // 14 byte

typedef struct __attribute__((packed)) {
  uint8_t  ver, type;       // PROTO_VER, MSG_EDGE_CMD
  uint16_t seq;
  uint8_t  cmd;             // CMD_*
  uint8_t  bay;             // 0: cả tủ, 1, 2
  uint8_t  arg;             // vị trí chốt / số tiếng còi / ...
  uint32_t rgb;             // màu LED (CMD_LED)
  uint8_t  crc8;
} edge_cmd_t;               // 12 byte
```
* Mỗi `edge_cmd_t` phải nhận `MSG_ACK` (trả lại `seq`) trong 50 ms, nếu không thì **gửi lại tối đa 3 lần**; bỏ qua gói trùng `seq`.
* `MSG_HEARTBEAT` mỗi 2 s từ cả 2 phía; mất 5 heartbeat liên tiếp → coi như mất liên lạc.

### 5.2. Topic MQTT nội bộ
| Topic | Hướng | Nội dung (JSON) |
| :--- | :--- | :--- |
| `tele/locker_node/SENSOR` | YoloUNO → GW | Chuẩn Tasmota: `AHT2X.Temperature/Humidity`, `Locker.Height1/2`, `Locker.Present` |
| `tele/locker_node/LWT` | YoloUNO → GW | `Online` / `Offline` |
| `cmnd/locker_node/<lệnh>` | GW → YoloUNO | Chỉ bảo trì: `OtaUrl`, `Upgrade`, `LockerCalib`, `Latch` (dự phòng) |
| `local/locker_cam/state` | CAM → GW | `{"bay":1,"state":"OCCUPIED","box_class":"BOX_OK","box_conf":0.93,"height_cm":8.5}` |
| `local/locker_cam/event` | CAM → GW | `{"bay":1,"event":"NEED_QR","seq":42}` |
| `local/locker_cam/cmd` | GW → CAM | `{"method":"unlockBay","params":{"bay":1},"id":17}` / `{"method":"qrResult","params":{"bay":1,"valid":true}}` |
| `local/locker_cam/rpc_resp` | CAM → GW | `{"id":17,"result":"ok"}` |
| `local/gateway/status` | GW (LWT) | `online` / `offline` |

### 5.3. Thiết bị & dữ liệu trên CoreIOT (qua Gateway API)
| Thiết bị con | Ý nghĩa | Telemetry chính | RPC hỗ trợ |
| :--- | :--- | :--- | :--- |
| `LOCKER_01`, `LOCKER_02` | **Ngăn tủ logic** (Gateway tách từ dữ liệu YoloUNO + CAM) | `state`, `occupied`, `locked`, `height_cm`, `box_class`, `box_conf`, `qr_valid`, `occupied_since` | `reserveBay`, `unlockBay`, `resetBay` |
| `LOCKER_NODE` | YoloUNO vật lý | `temperature`, `humidity`, `wifi_rssi`, `uptime`, `fw_version`, `espnow_ok` | `calibrate`, `alarm` |
| `LOCKER_CAM` | ESP32-S3-CAM vật lý | `infer_ms`, `espnow_rtt_ms`, `espnow_loss_pct`, `fw_version`, `fw_state` | `capture`, `reboot` |

> Việc Gateway **chuyển dữ liệu 2 thiết bị vật lý thành 4 thiết bị logic** trên CoreIOT là điểm nhấn của T08/T15 khi trình bày.

### 5.4. RuleChain trên CoreIOT (T12, T13)
| # | Điều kiện | Hành động |
| :---: | :--- | :--- |
| R1 | `LOCKER_CAM` báo `box_class = BOX_DAMAGED` | **Change Originator** → `LOCKER_0x` tương ứng → RPC `alarm` + Notification "Hàng móp, ngăn x" |
| R2 | `LOCKER_0x.state = OCCUPIED` | Notification gửi người nhận kèm OTP |
| R3 | `occupied = true` quá `T_overdue` (demo: 2 phút; thực tế: 48 giờ) | Notification nhắc nhận hàng + RPC LED nhấp nháy |
| R4 | `locked = true` nhưng `occupied` chuyển `false` | Notification "Phá tủ" + RPC `alarm` |
| R5 | `LOCKER_NODE.temperature > 40 °C` | Notification cảnh báo nhiệt độ trong tủ |
| R6 | Thiết bị **inactive** (mất kết nối) | Notification `DEVICE_OFFLINE` |

### 5.5. Cấu trúc repo GitHub & người phụ trách
```text
smart-parcel-locker/
├── common/protocol.h                      (TV2)
├── firmware/
│   ├── node_tasmota/                      (TV2)
│   │   ├── user_config_override.h
│   │   ├── xdrv_120_locker.ino            # ESP-NOW, 2x HC-SR04, động cơ bước
│   │   └── berry/autoexec.be              # watchdog heartbeat, hiệu ứng LED
│   └── cam_edge/                          (TV1, riêng espnow_link.* và ota.* do TV2)
│       ├── platformio.ini                 # board_build.partitions = default_16MB.csv
│       └── src/ main.cpp, camera.cpp, tinyml.cpp, bay_fsm.cpp,
│                web_server.cpp, espnow_link.cpp, ota.cpp, mqtt_link.cpp
├── gateway/
│   ├── mosquitto/ mosquitto.conf, passwd  (TV2)
│   ├── bridge/ gateway_bridge.py, coreiot_client.py, offline_buffer.py, ota_server.py  (TV2)
│   ├── ai/ qr_reader.py                   (TV1)
│   ├── tools/ collect_dataset.py          (TV1)
│   └── app/ kiosk.py, events.py, otp.py, db.py   (TV3)
├── coreiot/ rulechain.json, dashboard.json        (TV3)
├── tests/ espnow_bench/, rpc_latency.py (TV2) · eval_tinyml.ipynb, qr_bench.py (TV1)
└── docs/ báo cáo, hình ảnh, video
```

---

## PHẦN 6: BẢNG ÁNH XẠ YẾU TỐ CÔNG NGHỆ & ĐIỂM MỤC TIÊU

| Mã | Yếu tố công nghệ (Thông báo BTL) | Hiện thực trong hệ thống | Minh chứng dự kiến | Điểm | Phụ trách |
| :--- | :--- | :--- | :--- | :---: | :---: |
| **T01** | Cảm biến I2C trên Tasmota | AHT20 trên YoloUNO chạy Tasmota | Ảnh cấu hình Module, Web UI, log MQTT | **0.5** | TV2 |
| **T04** | TinyML chạy trên thiết bị | Phân loại hộp 3 lớp trên CAM | Log suy luận, video | **1.0** | TV1 |
| **T05** | Công cụ thu thập dữ liệu, huấn luyện, export | Trang `/dataset` + `collect_dataset.py` + Edge Impulse | Ảnh dataset, confusion matrix | **1.0** | TV1 |
| **T06** | ESP-NOW | YoloUNO (driver C++ trong Tasmota) ⇄ CAM | Log gói tin, bảng đo độ trễ / mất gói | **1.5** | TV2 |
| **T07** | Webserver trên thiết bị (tự hiện thực) | Webserver C++ trên CAM | Ảnh giao diện, mã nguồn | **1.0** | TV1 |
| **T08** | IoT Gateway trên PC | Mosquitto + `gateway_bridge.py` | Sơ đồ, log, video | **1.0** | TV2 |
| **T09** | AI trên Gateway | Đọc QR vận đơn, gửi kết quả lên CoreIOT | Log, ảnh nhận diện | **1.0** | TV1 |
| **T10** | Giao diện local trên Gateway | Kiosk Streamlit: trạng thái ngăn, gửi hàng, nhập OTP | Ảnh giao diện, video | **1.0** | TV3 |
| **T11** | Dashboard từ template CoreIOT | Trạng thái 4 thiết bị, biểu đồ, nút RPC | Ảnh Dashboard | **1.0** | TV3 |
| **T12** | RuleChain | R1–R6 (Mục 5.4) | Ảnh RuleChain, video | **1.0** | TV3 |
| **T13** | Notification khi vượt ngưỡng | OTP, hàng móp, quá hạn, phá tủ, nhiệt độ, offline | Ảnh thông báo | **0.5** | TV3 |
| **T14** | OTA | CoreIOT OTA cho CAM + `OtaUrl` cho Tasmota | Video cập nhật, log `fw_state` | **2.0** | TV2 |
| **T15** | Gateway CoreIOT đồng bộ Gateway local | Gateway API, 4 thiết bị con, RPC 2 chiều | Ảnh danh sách thiết bị, log | **2.0** | TV2 |
| **N06** | *(Nâng cao)* Dashboard riêng detect & record sự kiện | Event Recorder (Mục 7, TV3) | Ảnh giao diện, video | **+1.0** | TV3 |
| | **Tổng** | | | **14.5** (trần 8.0) **+ 1.0** | |

> **Lõi an toàn:** T06 + T08 + T11 + T12 + T13 + T14 + T15 = **9.0 điểm** ≥ trần 8.0, không phụ thuộc AI. Các yếu tố AI và giao diện là phần dự phòng.

---

## PHẦN 7: EVENT RECORDER (N06)
| Sự kiện | Phát hiện bởi | Dữ liệu ghi nhận |
| :--- | :--- | :--- |
| `DEPOSIT` – gửi hàng | FSM → `OCCUPIED` | thời gian, ngăn, ảnh, `box_class`, `qr_code`, mã vận đơn |
| `PICKUP` – nhận hàng | FSM → `EMPTY` sau `OPEN_PICKUP` | thời gian, ngăn, ảnh trước/sau, cách mở (OTP / RPC) |
| `DAMAGED` | TinyML | ảnh, độ tin cậy |
| `QR_MISMATCH` | AI Gateway | ảnh, mã đọc được, mã mong đợi |
| `TAMPER` | FSM | ảnh, thời gian |
| `OTP_BRUTEFORCE` | Kiosk | số lần sai, thời gian |
| `OVERDUE` | Gateway / RuleChain | thời gian lưu tủ |
| `DEVICE_OFFLINE` | LWT / heartbeat | thiết bị, thời gian mất – có lại |

**Giao diện** (trang riêng, khác Kiosk T10): dòng thời gian sự kiện kèm ảnh thu nhỏ, lọc theo ngăn/loại/thời gian, xem ảnh lớn, thống kê (số đơn/ngày, thời gian lưu tủ trung bình, tỉ lệ hàng móp), xuất CSV.

---

## PHẦN 8: KẾ HOẠCH ĐO ĐẠC – THỬ NGHIỆM (Mục 4 báo cáo)
| # | Thử nghiệm | Cách đo | Chỉ tiêu | Phụ trách |
| :---: | :--- | :--- | :--- | :---: |
| 1 | Độ trễ & mất gói ESP-NOW | 1000 gói ping-pong ở 1 m / 5 m / qua tường; có và không mã hóa | RTT ≤ 10 ms, mất gói ≤ 1 % | TV2 |
| 2 | Độ trễ đầu-cuối RPC | Bấm Dashboard → động cơ bắt đầu quay (đo bằng timestamp log) | ≤ 1.5 s | TV2 |
| 3 | Độ tin cậy offline | Lần lượt rút Internet / tắt Gateway / tắt CAM, chạy kịch bản 4.8 | Đạt 100 % kịch bản | TV2 |
| 4 | OTA | 10 lần cập nhật mỗi thiết bị | Thời gian, tỉ lệ thành công | TV2 |
| 5 | Độ chính xác TinyML | Tập test tách riêng; confusion matrix; thời gian suy luận | ≥ 85 %, ≤ 300 ms | TV1 |
| 6 | Đọc QR | Thay đổi kích thước mã, góc nghiêng, ánh sáng | ≥ 95 % | TV1 |
| 7 | Sai số HC-SR04 | So với thước ở 5–20 cm | ≤ ±1 cm | TV2 |
| 8 | Chức năng ứng dụng | Kịch bản gửi – nhận – sai OTP – quá hạn – phá tủ | Đúng 100 % luồng | TV3 |

---

## PHẦN 9: PHÂN CÔNG CÔNG VIỆC (NHÓM 3 THÀNH VIÊN)

### 9.1. Tổng quan vai trò
| Thành viên | Vai trò | Mã yếu tố phụ trách | Điểm phụ trách | Tỷ trọng |
| :--- | :--- | :--- | :---: | :---: |
| **Thành viên 1 (Nhóm trưởng)** | **Edge AI & Firmware Camera** | T04, T05, T07, T09 | 4.0 | 33 % |
| **Thành viên 2** | **IoT Infrastructure & Network** | T01, T06, T08, T14, T15 | 7.0 | 34 % |
| **Thành viên 3** | **Cloud CoreIOT & Ứng dụng** | T10, T11, T12, T13, N06 | 3.5 + 1.0 | 33 % |

> TV2 phụ trách nhiều điểm nhưng các yếu tố T14/T15 có khối lượng vừa phải; TV1 gánh phần AI tốn công thu dữ liệu, TV3 gánh phần ứng dụng, báo cáo tổng hợp và video, nên tỷ trọng công sức cân bằng.

### 9.2. Chi tiết nhiệm vụ

#### Thành viên 1 – Edge AI & Firmware Camera
| # | Công việc | Sản phẩm bàn giao | Tiêu chí hoàn thành |
| :---: | :--- | :--- | :--- |
| 1.1 | Khung firmware CAM (PlatformIO): camera OV3660, PSRAM, cấu hình ảnh | `cam_edge/` chạy được | Chụp ảnh ổn định ≥ 5 fps QVGA |
| 1.2 | Webserver tự hiện thực: `/`, `/roi`, `/dataset`, `/capture`, `/update`, Wi-Fi AP lần đầu | `web_server.cpp` | Chỉnh ROI lưu được sau reset |
| 1.3 | **FSM từng ngăn** (`bay_fsm.cpp`) theo Mục 4.2, lưu NVS, hàng đợi mở ngăn | `bay_fsm.cpp` | Chạy đúng toàn bộ chuyển trạng thái với dữ liệu giả lập |
| 1.4 | Thu thập dataset (`collect_dataset.py` + trang `/dataset`), ≥ 300 ảnh/lớp | Bộ dữ liệu + mô tả | Đủ 3 lớp, cân bằng |
| 1.5 | Huấn luyện, lượng tử hóa INT8, export, nhúng TinyML | `tinyml.cpp` + thư viện model | ≥ 85 %, ≤ 300 ms |
| 1.6 | AI Gateway đọc QR vận đơn (`qr_reader.py`) | Script + API cho Bridge | ≥ 95 % ở sa bàn |
| 1.7 | Đo đạc thử nghiệm 5, 6; quản lý repo, tổng hợp báo cáo | Số liệu, báo cáo PDF | – |

#### Thành viên 2 – IoT Infrastructure & Network
| # | Công việc | Sản phẩm bàn giao | Tiêu chí hoàn thành |
| :---: | :--- | :--- | :--- |
| 2.1 | Đấu nối phần cứng YoloUNO, phân áp ECHO, mạch còi 2SC1815, cơ cấu chốt khóa | Sơ đồ nguyên lý + mạch chạy | Mọi cảm biến/chấp hành hoạt động |
| 2.2 | Nạp & cấu hình Tasmota: Switch, WS2812, Buzzer, I2C AHT20, MQTT | Bản backup cấu hình | Telemetry lên Mosquitto đúng định dạng |
| 2.3 | Build Tasmota tùy biến (PlatformIO) + driver `xdrv_120_locker.ino`: ESP-NOW, 2 HC-SR04 + lọc trung vị, động cơ bước không chặn, lệnh `Latch`/`LockerCalib` | Firmware `.bin` + mã nguồn | Hoạt động ổn định ≥ 1 giờ |
| 2.4 | `common/protocol.h` + `espnow_link.cpp` phía CAM: ACK, gửi lại, heartbeat, mã hóa | Thư viện dùng chung | Mất gói ≤ 1 % |
| 2.5 | Berry/Rule: watchdog mất CAM, hiệu ứng LED | `autoexec.be` | Đúng kịch bản 4.8 |
| 2.6 | Mosquitto có xác thực + `gateway_bridge.py`: gom dữ liệu, tách 4 thiết bị logic, đệm offline, phân phối RPC | `gateway/bridge/` | Đồng bộ CoreIOT đúng, gửi bù khi có mạng |
| 2.7 | OTA: `ota.cpp` (CoreIOT OTA) cho CAM, `ota_server.py` + `OtaUrl` cho Tasmota | Mã nguồn + video | Cập nhật thành công cả 2 thiết bị |
| 2.8 | Đo đạc thử nghiệm 1, 2, 3, 4, 7 | Bảng số liệu, biểu đồ | – |

#### Thành viên 3 – Cloud CoreIOT & Ứng dụng
| # | Công việc | Sản phẩm bàn giao | Tiêu chí hoàn thành |
| :---: | :--- | :--- | :--- |
| 3.1 | Tạo thiết bị Gateway trên CoreIOT, Device Profile, Shared Attributes, upload gói OTA (phối hợp TV2) | Cấu hình CoreIOT | 4 thiết bị con tự tạo khi Gateway kết nối |
| 3.2 | Dashboard từ template: trạng thái 2 ngăn, ảnh/kết quả AI, nhiệt độ, sức khỏe thiết bị, nút RPC | `dashboard.json` | Điều khiển 2 chiều được |
| 3.3 | RuleChain R1–R6 + Notification (email / Telegram / web) | `rulechain.json` | Mỗi rule có video minh chứng |
| 3.4 | Kiosk Streamlit (T10): luồng gửi hàng (nhập mã vận đơn → chọn ngăn), nhập OTP, trạng thái ngăn | `kiosk.py` | Chạy được khi mất Internet |
| 3.5 | Module OTP (`otp.py`): sinh, băm, hết hạn, chống dò mã | `otp.py` | Đúng Mục 4.5 |
| 3.6 | Event Recorder (N06): SQLite, trang lịch sử kèm ảnh, thống kê, xuất CSV | `events.py`, `db.py` | Đủ 8 loại sự kiện |
| 3.7 | Thử nghiệm 8; kịch bản và dựng video demo | Video 5–10 phút | Mỗi yếu tố đăng ký có cảnh minh chứng |

### 9.3. Giao diện phối hợp giữa các thành viên
| Giao diện | Bên cung cấp → Bên sử dụng | Chốt trước |
| :--- | :--- | :--- |
| `common/protocol.h` | TV2 → TV1 | Hết tuần 11 |
| Topic & JSON MQTT nội bộ (Mục 5.2) | TV2 ⇄ TV1, TV3 | Hết tuần 11 |
| Tên thiết bị, telemetry, RPC CoreIOT (Mục 5.3) | TV2 ⇄ TV3 | Hết tuần 11 |
| Hàm `read_qr(image) -> (code, ok)` | TV1 → TV2 (Bridge gọi) | Tuần 13 |
| API ghi sự kiện `log_event(type, bay, image, meta)` | TV3 → TV2, TV1 | Tuần 13 |

### 9.4. Tiến độ theo tuần (Tuần 10 – Tuần 16)
| Giai đoạn | Tuần | Thành viên 1 | Thành viên 2 | Thành viên 3 | Mốc kiểm tra |
| :--- | :---: | :--- | :--- | :--- | :--- |
| **1. Khởi động** | 10 – 11 | Khung firmware CAM, chụp ảnh | Đấu nối phần cứng, cấu hình Tasmota, chốt `protocol.h` & topic | Tạo Gateway/thiết bị trên CoreIOT, phác Dashboard | Đăng ký đề tài; đặc tả giao tiếp chốt |
| **2. Lõi hạ tầng** | 12 – 13 | Webserver + FSM (dữ liệu giả lập), bắt đầu thu dataset | Driver ESP-NOW + động cơ, Bridge + đồng bộ CoreIOT, OTA thử nghiệm | Dashboard, RuleChain R1–R6, Notification | **Đạt lõi 9.0 điểm** (T06, T08, T11–T15); trình bày đề cương (nếu đăng ký) |
| **3. AI & Ứng dụng** | 14 | Huấn luyện + nhúng TinyML, `qr_reader.py` | Watchdog fail-safe, đệm offline, hỗ trợ tích hợp | Kiosk + OTP, Event Recorder | Chạy trọn luồng gửi – nhận hàng |
| **4. Đo đạc & Nộp** | 15 – 16 | Thử nghiệm 5, 6; tổng hợp báo cáo | Thử nghiệm 1–4, 7 | Thử nghiệm 8; video demo | Nộp PDF + GitHub + video trên LMS (tuần 16) |

### 9.5. Kịch bản video demo (gợi ý ~8 phút)
| Cảnh | Nội dung | Yếu tố minh chứng |
| :---: | :--- | :--- |
| 1 | Giới thiệu sa bàn, kiến trúc, Web UI Tasmota hiển thị nhiệt độ | T01 |
| 2 | Shipper gửi hàng tại Kiosk → ngăn mở → đặt hộp → AI kiểm định → khóa | T04, T06, T09, T10 |
| 3 | Người nhận nhận Notification OTP → nhập OTP → lấy hàng | T10, T13 |
| 4 | Đặt hộp móp → bị từ chối, còi kêu, cảnh báo | T04, T12, T13 |
| 5 | Dashboard CoreIOT: 4 thiết bị con, mở ngăn từ xa | T11, T15 |
| 6 | Webserver CAM: chỉnh ROI, trang thu dataset; Edge Impulse | T05, T07 |
| 7 | Rút dây Internet / tắt Gateway: tủ vẫn hoạt động | T06, T08 |
| 8 | Cập nhật OTA cả 2 thiết bị | T14 |
| 9 | Event Recorder: lịch sử kèm ảnh, thống kê | N06 |

### 9.6. Câu hỏi vấn đáp cần chuẩn bị
* **TV1:** Vì sao chọn ảnh xám 96×96, INT8? Xử lý thế nào khi độ tin cậy thấp? Tại sao cần cả TinyML và AI Gateway?
* **TV2:** Vì sao ESP-NOW cần cùng kênh Wi-Fi? Cơ chế ACK/gửi lại? Gateway API khác kết nối trực tiếp thế nào? OTA dùng 2 phân vùng để làm gì, xử lý khi firmware lỗi?
* **TV3:** RuleChain dùng những node nào, Change Originator để làm gì? OTP được bảo vệ thế nào? N06 khác T10 ở điểm nào?

---

## PHẦN 10: RỦI RO & PHƯƠNG ÁN DỰ PHÒNG
| Rủi ro | Mức | Phương án |
| :--- | :---: | :--- |
| Build Tasmota tùy biến gặp lỗi | Trung bình | Dùng ESP-NOW trên firmware C++ thuần cho YoloUNO (mất T01, vẫn đủ trần 8 điểm) |
| TinyML độ chính xác thấp | Trung bình | Tăng dữ liệu, cố định ánh sáng (LED 3–6), giảm còn 2 lớp `EMPTY / BOX` + kiểm tra móp bằng chiều cao HC-SR04 |
| Cơ cấu chốt dùng chung kẹt | Thấp | Mua thêm 1 bộ động cơ, mỗi cửa một chốt |
| Wi-Fi phòng học chặn cổng / đổi kênh | Trung bình | Dùng điện thoại phát Wi-Fi làm router cố định kênh |
| CoreIOT gián đoạn khi demo | Thấp | Quay trước video minh chứng; Kiosk + ESP-NOW vẫn demo được |
| Thiếu nguồn khi động cơ + LED cùng chạy | Thấp | Giới hạn độ sáng LED, ngắt cuộn dây sau khi quay |

---

## PHẦN 11: GHI CHÚ KHI VIẾT BÁO CÁO
* Ghi rõ **phần kế thừa** (Tasmota, Edge Impulse SDK, thư viện ThingsBoard/PubSubClient, mã mẫu CoreIOT) và **phần nhóm tự phát triển**.
* Ghi rõ **phạm vi sử dụng công cụ AI** hỗ trợ lập trình/soạn thảo.
* Mỗi yếu tố trong bảng Phần 6 phải có **minh chứng** (ảnh, log, video, mã nguồn); đưa vào **Bảng tự đánh giá yếu tố công nghệ** và **Bảng phân công công việc**.
* Tối thiểu **5 tài liệu tham khảo** (Tasmota docs, ESP-NOW – Espressif, ThingsBoard Gateway API, Edge Impulse, bài báo về smart parcel locker).
