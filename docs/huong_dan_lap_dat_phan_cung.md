# HƯỚNG DẪN LẮP ĐẶT & ĐẤU NỐI PHẦN CỨNG — TỦ GIAO NHẬN HÀNG THÔNG MINH AIoT

Tài liệu hướng dẫn chi tiết từng bước đấu dây, lắp đặt cơ khí lên sa bàn tủ và kiểm tra an toàn phần cứng cho 2 bo mạch: **`ESP32-S3-CAM` (`LOCKER_CAM`)** và **`OhStem Yolo UNO` (`LOCKER_NODE`)**.

---

## 1. Danh mục linh kiện cần chuẩn bị

| STT | Linh kiện | Số lượng | Vai trò |
| :---: | :--- | :---: | :--- |
| 1 | **Freenove ESP32-S3-WROOM CAM (N16R8 + OV3660)** | 1 | `LOCKER_CAM`: FSM tủ, chụp ảnh cắt ROI, chạy TinyML, WebServer |
| 2 | **OhStem Yolo UNO (ESP32-S3)** | 1 | `LOCKER_NODE`: đọc cảm biến, điều khiển chốt khóa, LED, còi |
| 3 | **Cảm biến hồng ngoại IR LM393** | 1 | Phát hiện gói hàng mỏng/chạm đáy tủ |
| 4 | **Cảm biến siêu âm HC-SR04** | 1 | Đo chiều cao hộp hàng & phát hiện có hàng |
| 5 | **Động cơ bước 28BYJ-48 + Mạch lái ULN2003** | 1 bộ | Cơ cấu chốt khóa xoay cửa tủ (`0°` khóa / `+90°` mở) |
| 6 | **Thanh 8 LED RGB WS2812B** | 1 | Báo trạng thái tủ (LED 1–2, 7–8) + chiếu sáng chụp ảnh (LED 3–6) |
| 7 | **Buzzer chủ động 5V** + **Transistor 2SC1815** + **Trở 1 kΩ** | 1 bộ | Còi báo mở/khóa tủ, cảnh báo hàng móp / phá tủ |
| 8 | **Điện trở 1 kΩ** và **Điện trở 2 kΩ** | 1 + 1 | Mạch phân áp hạ áp chân `ECHO` HC-SR04 (5V → ~3.3V) |
| 9 | **Nguồn 5V – 2A** (củ sạc / adapter) + dây jumper + testboard | 1 bộ | Nuôi Yolo UNO, động cơ bước và thanh LED (nối `GND` chung) |
| 10 | **Vỏ tủ sa bàn** (formex / bìa cứng / mica, ~20×20×20 cm) | 1 | Tủ 1 ngăn có cửa bản lề và giá đỡ camera trên cao (~35 cm) |

---

## 2. Lắp đặt Mạch 1: `ESP32-S3-CAM` (`LOCKER_CAM`)

* **Không cần cắm dây jumper ngoài.**
* Kiểm tra cáp dẹt camera **OV3660** đã cắm chặt và khóa chốt đen vào khe camera trên mạch.
* Các đèn báo trạng thái có sẵn trên bo mạch:
  * **LED đơn (`GPIO 2`)** & **LED RGB (`GPIO 48`)**:
    * Vàng nhấp nháy → đang kết nối Wi-Fi LAN
    * Xanh dương nhấp nháy → đang phát AP `LOCKER_CAM_SETUP` (`192.168.4.1`)
    * Xanh lá cố định → đã vào Wi-Fi LAN & Camera OK
    * Đỏ nhấp nháy → lỗi khởi tạo camera OV3660
  * **Nút `BOOT` (`GPIO 0`)**: giữ **3 giây** lúc đang chạy để xóa Wi-Fi NVS và quay về AP `LOCKER_CAM_SETUP`.
* **Cấp nguồn:** Cắm cáp USB-C vào **cổng `UART`** (không dùng cổng `USB` OTG nếu muốn tự động nạp code và xem Serial ổn định) nối với Laptop hoặc củ sạc 5V.

---

## 3. Đấu nối dây cho Mạch 2: `OhStem Yolo UNO` (`LOCKER_NODE`)

> **NGUYÊN TẮC AN TOÀN ĐIỆN BẮT BUỘC:**
> 1. Chân GPIO của ESP32-S3 chỉ chịu tối đa **3.3V**. Không đưa tín hiệu 5V trực tiếp vào bất kỳ chân GPIO nào.
> 2. Nếu dùng nguồn 5V–2A rời để cấp cho động cơ bước (`ULN2003`) và thanh LED (`WS2812B`), **phải nối chung dây `GND` của nguồn rời với chân `GND` của Yolo UNO**.
> 3. **Tuyệt đối không dùng chân `A2` (`GPIO 3`)** (là chân strapping JTAG); chân `IN3` của ULN2003 đã được chuyển sang **`D3` (`GPIO 6`)**.

### 3.1. Bảng tổng hợp toàn bộ chân trên Yolo UNO

| Linh kiện | Chân trên linh kiện | Nối vào chân trên **Yolo UNO** | Ghi chú |
| :--- | :--- | :--- | :--- |
| **IR LM393** | `VCC` / `GND` / `DO` | **`3.3V`** / **`GND`** / **`D2`** (`GPIO 5`) | Bắt buộc cấp `3.3V`; bỏ trống `AO`. |
| **HC-SR04** | `VCC` / `GND`<br>`TRIG` / `ECHO` | **`5V`** / **`GND`**<br>**`D4`** (`GPIO 7`) / **`D5`** (`GPIO 8`) | `ECHO` **bắt buộc qua cầu phân áp `1kΩ / 2kΩ`** trước khi vào `D5`. |
| **28BYJ-48 + ULN2003** | `+` / `-`<br>`IN1` / `IN2` / `IN3` / `IN4` | **`5V`** / **`GND`**<br>**`A0` / `A1` / `D3` / `A3`** (`GPIO 1, 2, 6, 4`) | Cắm giắc 5 dây của mô-tơ vào ổ trắng trên mạch ULN2003. |
| **8 LED WS2812B** | `5V` / `GND` / `DIN` | **`5V`** / **`GND`** / **`D8`** (`GPIO 17`) | Cắm đúng đầu **`DIN`** theo chiều mũi tên, không cắm nhầm `DOUT`. |
| **Buzzer 5V** | Qua `2SC1815` + trở `1kΩ` | **`D9`** (`GPIO 18`) | Nếu dùng module Buzzer 3 chân có sẵn mạch lái: `I/O -> D9`. |

---

### 3.2. Nguồn `5V` và `GND` chung trên Testboard
* **Tất cả các chân ghi `GND` trên Yolo UNO đều nối thông với nhau** — có thể lấy bất kỳ chân `GND` nào kéo ra **hàng dọc màu xanh (`-`)** trên testboard để cấp mass chung cho toàn bộ linh kiện (kể cả `IR LM393` dùng nguồn `3.3V` cũng dùng chung hàng `-` này).
* **Hai cách cấp nguồn `5V` từ củ sạc điện thoại `5V – 2A` (tổng dòng đỉnh cả tủ ~`650–700 mA`):**
  1. **Cách 1 (Đơn giản nhất):** Cắm thẳng củ sạc `5V – 2A` vào cổng USB-C của **Yolo UNO**, kéo 1 dây từ chân **`5V`** trên Yolo UNO ra **hàng dọc màu đỏ (`+`)** và 1 dây từ chân **`GND`** ra **hàng dọc màu xanh (`-`)** trên testboard để nuôi `HC-SR04`, `ULN2003`, `WS2812B`, `Buzzer`.
  2. **Cách 2 (Tách nguồn rời chống nhiễu khi vẫn cắm USB Laptop):** Dùng mạch USB Breakout / MB102 hoặc cáp USB cũ (dây **Đỏ** = `+5V`, dây **Đen** = `GND`) cắm thẳng vào hàng `+` / `-` trên testboard. **Bắt buộc nối chung hàng `-` (`GND`) với chân `GND` của Yolo UNO**, nhưng **KHÔNG nối `+5V` của nguồn rời vào chân `5V` của Yolo UNO** nếu Yolo UNO đang cắm cáp USB vào Laptop.

---

### 3.3. Sơ đồ đấu nối chi tiết từng linh kiện

#### A. Cảm biến hồng ngoại `IR LM393` (3 chân)
```text
  ┌──────────────┐
  │  IR LM393    │
  └─┬────┬────┬──┘
   VCC  GND  OUT(DO)
    │    │    │
    │    │    └──► Chân D2 (GPIO 5) trên Yolo UNO
    │    └───────► Hàng '-' (GND chung trên testboard)
    └────────────► Chân 3.3V trên Yolo UNO (bắt buộc 3.3V, không cắm 5V)
```
* **Cơ chế hoạt động (Mạch Photodiode kéo xuống + Biến trở ngưỡng `V_ref` + IC so sánh `LM393`):**
  * Bên trong module, Photodiode mắc nối tiếp với điện trở kéo lên $R = 10\text{ k}\Omega$ từ $+3.3\text{ V}$ xuống `GND`, tạo ra điện áp đo $V_{\text{in}} = V_{CC} - I \cdot R$ đưa vào chân `(+)` của IC `LM393`. Biến trở màu xanh ($10\text{ k}\Omega$) tạo điện áp ngưỡng chuẩn $V_{\text{ref}}$ ($0\text{–}3.3\text{ V}$) đưa vào chân `(-)` của `LM393`.
  * Khi **tủ trống:** Không có tia hồng ngoại dội về → Photodiode gần như hở mạch ($I \approx 0$) → $V_{\text{in}} \approx 3.3\text{ V} > V_{\text{ref}}$ → `LM393` xuất mức **`HIGH` (`3.3V`)**, đèn báo vật cản tắt (`s_ir_state = 0`).
  * Khi **có gói hàng che gần đầu dò:** Tia IR 940 nm phản xạ vào Photodiode làm Photodiode dẫn điện mạnh (dòng $I$ tăng lớn qua $R$ xuống `GND`) → kéo điện áp $V_{\text{in}}$ tụt xuống thấp hơn $V_{\text{ref}}$ → `LM393` lật ngõ ra `DO` xuống mức **`LOW` (`0V`)** (Active-LOW) và bật sáng đèn báo vật cản (`s_ir_state = 1`).
  * **Chỉnh độ nhạy bằng biến trở xanh:** Vặn tăng $V_{\text{ref}}$ (gần `3.3V`) thì rất nhạy/bắt xa; vặn giảm $V_{\text{ref}}$ (gần `0V`) thì bớt nhạy/chỉ bắt gần. Lúc tủ trống, vặn hạ $V_{\text{ref}}$ cho tới khi đèn báo vừa tắt hẳn để bỏ qua thành tủ đối diện.
  * **Vai trò trong dự án:** Bắt các gói hàng mỏng/dẹt (< 2 cm) sát đáy tủ mà siêu âm HC-SR04 khó phân biệt với mặt sàn.

#### B. Cảm biến siêu âm `HC-SR04` (4 chân) & Cầu phân áp `ECHO` (5V → ~3.3V)
```text
   ┌─────────────────┐
   │    HC-SR04      │
   └─┬───┬───┬───┬───┘
    VCC Trig Echo Gnd
     │   │    │    │
     │   │    │    └───────────────────────────► Hàng '-' (GND chung)
     │   │    │
     │   │    └──[ Trở 1 kΩ ]──┬───────────────► Chân D5 (GPIO 8) trên Yolo UNO (~3.3V)
     │   │                     │
     │   │                [ Trở 2 kΩ ]
     │   │                     │
     │   │                    GND
     │   │
     │   └─────────────────────────────────────► Chân D4 (GPIO 7) trên Yolo UNO (nối thẳng)
     │
     └─────────────────────────────────────────► Hàng '+' (+5V)
```
* **Cơ chế hoạt động (Time-of-Flight 40 kHz):**
  * Yolo UNO kéo chân **`Trig`** lên `HIGH` trong **10 µs** → HC-SR04 phát ra 8 xung sóng siêu âm `40 kHz` chiếu thẳng từ trần tủ xuống đáy.
  * Sóng đập vào mặt trên hộp hàng và dội ngược lại đầu thu; trong suốt thời gian sóng đi + về, HC-SR04 giữ chân **`Echo`** ở mức `HIGH` (`5V`).
  * Yolo UNO dùng `pulseIn(ECHO, HIGH, 6000)` đo độ rộng xung $t$ (µs) rồi tính khoảng cách: $d\text{ (mm)} = \frac{t \times 343}{2000}$, từ đó suy ra chiều cao hộp `height_mm = s_empty_dist_mm - d`.
* **Lưu ý mức áp ngưỡng của ESP32-S3:** Ngưỡng nhận mức `HIGH (1)` tối thiểu của ESP32-S3 là $V_{IH} = 0.75 \times 3.3\text{ V} = \mathbf{2.475\text{ V}}$. **Không nên chia đôi xuống `2.5 V`** (bằng 2 trở `1 kΩ / 1 kΩ`) vì thực tế xung `Echo` chỉ đạt `~4.6 V` → chia đôi còn `2.3 V` gây đọc chập chờn. Luôn giữ tỉ lệ **`R1 : R2 = 1 : 2`** (nếu không có trở `2 kΩ`, mắc **2 con `1 kΩ` nối tiếp** cho nhánh dưới `R2`).

#### C. Động cơ bước `28BYJ-48` + Mạch lái `ULN2003`
* Cắm giắc 5 dây của mô-tơ `28BYJ-48` vào ổ trắng trên mạch `ULN2003`.
* Nguồn trên `ULN2003`: chân **`+`** → hàng `+5V`, chân **`-`** → hàng `GND`.
* 4 chân điều khiển nối vào Yolo UNO: **`IN1 → A0 (GPIO 1)`**, **`IN2 → A1 (GPIO 2)`**, **`IN3 → D3 (GPIO 6)`** *(bỏ qua `A2`)*, **`IN4 → A3 (GPIO 4)`**.
* **Cơ chế hoạt động & điều khiển:**
  * **Cấu tạo:** Ở giữa là trục nam châm vĩnh cửu (Rotor), bao quanh bởi 4 cuộn nam châm điện cố định (Stator, dây đỏ nối chung `+5V`). IC công suất **`ULN2003`** đóng vai trò 4 công tắc điện tử nối cuộn dây xuống `GND` khi Yolo UNO xuất `3.3V` vào `IN1..IN4`. Hộp số giảm tốc `1:64` giúp tăng lực gạt chốt và tự khóa cơ học khi mất điện.
  * **3 kiểu kích pha:**
    * *Wave-drive (4 pha, 1 cuộn):* `1000 → 0100 → 0010 → 0001` (`512 bước = 90°`, yếu nhất).
    * *Full-step (4 pha, 2 cuộn):* `1100 → 0110 → 0011 → 1001` (`512 bước = 90°`, khỏe và nhanh nhất, ~1.0 s).
    * *Half-step (8 pha — đang dùng trong code):* `1000 → 1100 → 0100 → 0110 → 0010 → 0011 → 0001 → 1001` (`1024 bước = 90°`, êm và mịn).
  * **Tốc độ & giới hạn vật lý:** Quét xuôi `0→7` để mở `+90°`, quét ngược `7→0` để khóa `0°`, nghỉ `1.8 ms/bước` (~1.84 giây cho 90°, bắt buộc đặt `Sleep 0` trên Tasmota để không bị trễ 50 ms/bước). Tốc độ tối đa vật lý của `28BYJ-48` là ~12–15 vòng/phút (~0.9–1.0 s cho 90°); ép nhỏ hơn `< 800 µs` (Half-step) sẽ gây trượt bước.
  * Khi quay đủ số bước, hàm `stepper_release()` kéo cả 4 chân về `LOW` (`0000`) để ngắt điện cuộn dây chống nóng và tiết kiệm dòng. *(Nếu gắn lên cửa bị ngược chiều mở/khóa, cắm đảo 4 dây `IN1..IN4` thành `IN4..IN1` hoặc đổi `LOCKER_STEPS_90_DEG` thành `-1024`)*.

#### D. Thanh 8 LED `WS2812B`
* **`5V`** → hàng `+5V`, **`GND`** → hàng `GND`, **`DIN`** (đầu có mũi tên đi vào) → **`D8` (`GPIO 17`)**.

#### E. Mạch Transistor `2SC1815` kích `Buzzer chủ động 5V`
Cầm con transistor **`2SC1815`** sao cho **mặt phẳng có chữ hướng về phía bạn**, 3 chân quay xuống dưới → thứ tự chân từ **Trái sang Phải** là **`E – C – B`**:

```text
                                      +5V
                                       │
                                 (+) [BUZZER] (-)
                                       │
                                       ▼
                                Chân C (chân giữa)
                                       │
Yolo UNO D9 (GPIO 18) ─[ Trở 1 kΩ ]─► Chân B (chân phải)   [2SC1815: E - C - B]
                                       │
                                Chân E (chân trái)
                                       │
                                       ▼
                                      GND
```
* Chân **`E`** (trái) → `GND`.
* Chân **`C`** (giữa) → chân Âm (`-`, chân ngắn) của Buzzer.
* Chân **`B`** (phải) → qua điện trở `1 kΩ` → chân **`D9` (`GPIO 18`)**.
* Chân Dương (`+`, chân dài / có ký hiệu `+`) của Buzzer → `+5V`.
*(Nếu dùng module Buzzer 3 chân có sẵn transistor: `VCC → +5V`, `GND → GND`, `I/O → D9 (GPIO 18)`).*

---

## 4. Bố trí cơ khí trên sa bàn tủ (`~20 × 20 × 20 cm`)

```text
             [ESP32-S3-CAM gắn trên giá cao ~35 cm, nhìn thẳng xuống lòng tủ]
                                       │
                                  Vùng ROI tủ
                                       ▼
                        +-----------------------------+
                        |          [HC-SR04]          |  <- chính giữa trần tủ, hướng thẳng xuống đáy
                        |  LED 1-2, 7-8: trạng thái   |  <- gắn thành trên / viền trước
                        |  LED 3-6: đèn trắng chụp    |  <- chiếu vào lòng tủ
                        |                             |
                        |           NGĂN TỦ           |  kích thước ~20 x 20 x 20 cm
                        |                             |
                        |      [IR LM393] sát đáy     |  <- gắn ngửa từ sàn hoặc chiếu chéo 45° qua tâm
                        +--------------+--------------+
                                   Cửa │ [28BYJ-48]
                                       └─ cần gạt chốt xoay (0° khóa / +90° mở)
```

### Mẹo lắp đặt để cảm biến & AI hoạt động ổn định
1. **Camera (`ESP32-S3-CAM`):**
   * Tủ để **hở nóc** (hoặc dùng nắp mica trong suốt không lóa) để camera đặt ở độ cao `~35 cm` nhìn bao quát toàn bộ đáy tủ.
   * Cố định chắc chân giá camera trước khi căn khung **ROI** tại `http://<IP_CAM>/roi`.
2. **Cảm biến hồng ngoại (`IR LM393`) chống dội thành tủ:**
   * **Cách tối ưu:** Khoét lỗ nhỏ chính giữa đáy tủ, gắn đầu IR **ngửa thẳng lên trên** (ngang mặt sàn) — khi tủ trống phía trên thoáng nên không bao giờ dội giả; khi đặt hộp lên sàn đáy hộp áp sát `0–1 cm` bắt dính ngay.
   * **Hoặc gắn góc đáy chiếu chéo 45° qua tâm tủ:** Khi tủ trống, vặn **biến trở màu xanh** trên module IR giảm độ nhạy cho tới khi đèn báo vật cản vừa tắt hẳn; dán 1 miếng băng keo đen nhám ở thành đối diện để hấp thụ tia IR.
3. **Cảm biến siêu âm (`HC-SR04`):**
   * Gắn chính giữa thanh trần tủ, hướng vuông góc thẳng xuống mặt sàn tủ.
   * Tránh để dây điện lơ lửng trước 2 mắt siêu âm.
4. **Chốt khóa động cơ bước (`28BYJ-48`):**
   * Gắn cần gạt bằng nhựa/que kem lên trục động cơ sao cho ở vị trí khởi động (`0°`) cần gạt **chặn ngang mép cửa tủ (khóa)**, khi xoay `+90°` cần gạt **nhả cửa ra (mở)**.

---

## 5. Quy trình kiểm tra từng bước sau khi lắp xong

### Bước 1: Kiểm tra trước khi cấp nguồn (nguội)
* Đo/soi lại bằng mắt: không chập `5V` với `GND`, không cắm nhầm `5V` vào `3.3V`, chân `ECHO` đã qua cầu phân áp `1kΩ/2kΩ`, `ULN2003` đúng thứ tự `A0, A1, D3, A3`.

### Bước 2: Nạp và kiểm tra riêng `Yolo UNO` (`LOCKER_NODE`)
1. Nạp file `tasmota32s3-locker.factory.bin` qua `esptool`:
   ```powershell
   & "$env:USERPROFILE\.platformio\penv\Scripts\python.exe" -m esptool --chip esp32s3 --baud 460800 write-flash 0x0 "D:\Hoc_tap\chuyen_nganh\IoT\BTL\Tasmota\Tasmota\build_output\firmware\tasmota32s3-locker.factory.bin"
   ```
2. Kết nối AP `tasmota-xxxx` (`192.168.4.1`), cấu hình Wi-Fi LAN (router đặt **kênh 6 cố định**).
3. Vào IP của Tasmota → *Configure Module / Template*:
   * `GPIO 17` = **`WS2812`**
   * `GPIO 18` = **`Buzzer`**
   * Các chân `GPIO 1, 2, 4, 5, 6, 7, 8` để **`None`**.
4. Vào *Consoles → Manage File system*: Upload file `firmware/node_tasmota/berry/autoexec.be` và khởi động lại.
5. Vào *Consoles → Console*, chạy lệnh thiết lập gộp rồi test từng phần cứng:
   * Thiết lập chuẩn (bao gồm **`Sleep 0`** để động cơ bước quay nhanh ~1.8 giây thay vì bị trễ theo chu kỳ ngủ 50 ms mặc định của Tasmota):
     ```text
     Backlog Pixels 8; Dimmer 30; Scheme 0; Sleep 0; WifiConfig 4; TelePeriod 30
     ```
     *(Ghi chú: Để dễ đổi Wi-Fi qua AP `tasmota-xxxx` khi đổi chỗ trình diễn, có thể đặt `WifiConfig 2` hoặc lưu sẵn Wi-Fi thứ 2 vào mục `AP2` trong Configure WiFi; nâng cấp firmware không dây dùng mục **Firmware Upgrade → Upgrade by file upload** chọn file `tasmota32s3-locker.bin`)*.
   * `Color 00FF00` (kiểm tra 8 LED sáng xanh lá).
   * `Buzzer 2,1` (kiểm tra còi kêu 2 tiếng).
   * `Latch 1` rồi `Latch 0` (kiểm tra động cơ bước xoay `+90°` rồi về `0°`, 4 đèn trên ULN2003 tự tắt sau khi dừng).
   * Khi tủ trống hoàn toàn, gõ `LockerCalib` (kiểm tra trả về khoảng `200` mm). Đặt thử 1 hộp giấy vào tủ giữ 2 giây, gõ `Status 10` xem trường `"Locker":{"Height":...,"Ir":...,"Present":1,...}` đã nhảy đúng chưa.

### Bước 3: Nạp và kiểm tra liên kết 2 mạch (`ESP32-S3-CAM` ⇄ `Yolo UNO`)
1. Nạp firmware `firmware/cam_edge` lên `ESP32-S3-CAM`.
2. Kết nối AP `LOCKER_CAM_SETUP` → vào `http://192.168.4.1/wifi` nhập cùng mạng Wi-Fi LAN với Yolo UNO.
3. Mở `http://<IP_CAM>/espnow`: kiểm tra `"node_alive": true` và `"rx_ok"` tăng đều ~5 gói/giây.
4. Mở `http://<IP_CAM>/`:
   * Vào `/roi` kéo khung chọn lòng tủ rồi bấm **Lưu ROI vào NVS**.
   * Quay lại `/` dùng **Bảng test nhanh FSM**: bấm **1. Mở gửi hàng** (chốt Yolo UNO tự mở + LED xanh dương + 1 tiếng bíp) → đặt hộp vào tủ giữ yên **2 giây** (tự nhảy sang `VERIFYING` + bật đèn trắng) → bấm **2a. Giả lập AI: BOX_OK** (chốt tự khóa + LED đỏ + 2 tiếng bíp).
   * Rút nguồn `ESP32-S3-CAM` chờ 12 giây → kiểm tra `Yolo UNO` tự khóa chốt và nháy thanh LED **màu tím** (watchdog `autoexec.be` hoạt động).
