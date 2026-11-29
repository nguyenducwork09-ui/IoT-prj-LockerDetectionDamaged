# TỔNG HỢP CƠ CHẾ HOẠT ĐỘNG FIRMWARE & GIAO TIẾP TẠI BIÊN (TÀI LIỆU VIẾT BÁO CÁO)

Tài liệu này tóm tắt các nguyên lý thiết kế phần mềm nhúng, cơ chế lập lịch, chống xung đột đa luồng và giao thức truyền thông trong dự án **Tủ Giao Nhận Hàng Thông Minh AIoT**, dùng làm tư liệu viết báo cáo và trả lời phản biện.

---

## 1. Kiến trúc phần mềm trên YoloUNO (`LOCKER_NODE`): Tasmota + Driver `xdrv_120_locker.ino`

### 1.1. Phân chia trách nhiệm giữa Tasmota và Driver tự viết
Trên mạch `YoloUNO` (ESP32-S3), hệ thống không viết lại toàn bộ từ đầu mà sử dụng nền tảng **Tasmota32-S3** kết hợp với một **Driver C++ tùy biến (`xdrv_120_locker.ino`)**:

| Thành phần | Phần việc đảm nhận | Lý do thiết kế |
| :--- | :--- | :--- |
| **Nền tảng Tasmota có sẵn** | Kết nối Wi-Fi, MQTT LAN (`tele/`, `cmnd/`), Web UI cấu hình, OTA HTTP, Berry (`autoexec.be`), điều khiển **8 LED WS2812B** (`GPIO 17`) và **Còi Buzzer** (`GPIO 18`). | Tận dụng hạ tầng mạng và driver chuẩn đã được kiểm chứng của Tasmota, giảm thời gian phát triển. |
| **Driver tự viết (`xdrv_120_locker.ino`)** | Đọc **HC-SR04** (`GPIO 7/8`) + **IR LM393** (`GPIO 5`), điều khiển **động cơ bước 28BYJ-48** (`GPIO 1, 2, 6, 4`), và giao tiếp **ESP-NOW** với `ESP32-S3-CAM`. | Tasmota gốc không hỗ trợ ULN2003, không có bộ lọc trung vị + xác nhận ổn định 2 giây cho cảm biến tủ, và cần giao thức ESP-NOW tùy biến 11 byte. |

> **Lưu ý cấu hình:** Driver `USE_SR04` mặc định của Tasmota được tắt (`#undef USE_SR04`) và cảm biến IR ở `GPIO 5` được đọc trực tiếp bằng `digitalRead()` trong `xdrv_120_locker.ino` (không gán `Switch1` trong Tasmota) để tránh hai module cùng truy cập một chân GPIO.

---

### 1.2. Cơ chế Bộ lập lịch tuần tự (Cooperative Scheduler) của Tasmota
Tasmota hoạt động trên **một vòng lặp đơn luồng (`loop()`)** và gọi các driver thông qua hàm hook `Xdrv120(uint32_t function)` theo mô hình lập lịch tuần tự không cắt ngang (Non-Preemptive Cooperative Scheduling):

```cpp
// Mô hình vòng lặp chính bên trong Tasmota:
void loop() {
  XdrvCall(FUNC_LOOP);              // 1. Gọi LockerLoop() ở mỗi vòng (~vài trăm µs/lần)
  WebServerLoop();                  // 2. Xử lý HTTP WebServer
  MqttLoop();                       // 3. Xử lý MQTT
  if (millis() - last_50ms >= 50) { // 4. Sau khi xong các việc trên, nếu đã qua >= 50 ms:
    last_50ms = millis();
    XdrvCall(FUNC_EVERY_50_MSECOND); // -> Gọi LockerEvery50ms()
  }
}
```

**Đặc điểm quan trọng:**
* Vì lệnh kiểm tra `millis() - last_50ms >= 50` nằm **sau** `WebServerLoop()` và `MqttLoop()` trên cùng một luồng CPU, nên `LockerEvery50ms()` **chỉ được gọi sau khi Tasmota đã hoàn thành xong công việc của bước trước đó** (không bao giờ cắt ngang giữa chừng).
* Ngược lại, mọi hàm trong driver (`LockerLoop`, `LockerEvery50ms`) bắt buộc phải viết theo kiểu **không chặn lâu (Non-blocking)** để không làm đình trệ vòng lặp chính của Tasmota.

---

### 1.3. Bản chất `Task Wi-Fi` ngầm của ESP-IDF, `loopTask` và cách dùng `s_rx_queue`

Trên chip **ESP32-S3**, tầng dưới cùng luôn chạy hệ điều hành thời gian thực **FreeRTOS** (tích hợp trong SDK gốc **ESP-IDF** của hãng Espressif):

1. **`Task Wi-Fi` từ đâu mà có?**
   * Khi gọi `WiFi.mode(...)` hoặc `WiFi.begin(...)`, thư viện lõi đóng kín của ESP-IDF **tự động tạo ngầm một Task FreeRTOS ở `Core 0`** (tên nội bộ là task `wifi`).
   * Task này trực tiếp quản lý bộ thu phát vô tuyến 2.4 GHz. Khi có gói tin **ESP-NOW** bay tới ăng-ten, chính **`Task Wi-Fi` (ở Core 0)** là luồng nhảy vào gọi hàm callback `on_espnow_recv()` (trên YoloUNO) hoặc `on_recv()` (trên CAM).
2. **Hàm `setup()` / `loop()` chạy theo RTOS hay chạy tuần tự?**
   * Khi mới khởi động, lõi Arduino-ESP32 tự tạo sẵn một Task FreeRTOS mặc định tên là **`loopTask` (ghim ở `Core 1`)**:
     ```cpp
     void loopTask(void *arg) {
       setup();      // Chạy tuần tự 1 lần
       for (;;) {
         loop();     // Chạy tuần tự lặp đi lặp lại
       }
     }
     ```
   * **Trên mạch `YoloUNO` (Tasmota):** Toàn bộ vòng lặp Tasmota (Web, MQTT, `LockerLoop`, `LockerEvery50ms`) chạy **tuần tự** bên trong `loopTask` ở **Core 1**, nhưng lại chạy **song song đa nhân** với `Task Wi-Fi` ngầm ở **Core 0**:
     ```text
     [Core 0] Task Wi-Fi (ngầm của ESP-IDF) ──► Bắt sóng ESP-NOW -> gọi on_espnow_recv() -> đẩy vào s_rx_queue
                                                                                                  │
     [Core 1] loopTask (vòng lặp Tasmota)   ──► Chạy tuần tự: LockerLoop -> Web -> MQTT -> LockerEvery50ms (đọc s_rx_queue)
     ```
3. **Tại sao bắt buộc phải có `s_rx_queue`?**
   * Nếu trong `on_espnow_recv()` (đang chạy ở **Core 0 — `Task Wi-Fi`**) gọi thẳng hàm của Tasmota như `ExecuteCommand("Color ...")` trong khi **Core 1 — `loopTask`** đang ghép chuỗi JSON MQTT, hai nhân CPU sẽ ghi đè vào cùng một vùng nhớ chung của Tasmota gây treo mạch (**Race Condition**).
   * Nhờ `s_rx_queue`, `Task Wi-Fi` (Core 0) chỉ bỏ gói tin 11 byte vào hàng đợi rồi thoát ngay (`< 5 µs`), còn việc mở gói tin và gọi lệnh Tasmota (`process_rx_queue()`) được thực hiện hoàn toàn bởi `loopTask` (Core 1) khi đến lượt `LockerEvery50ms()`.

---

### 1.4. Kỹ thuật lập trình Không chặn (Non-blocking) cho Chấp hành & Cảm biến
1. **Động cơ bước 28BYJ-48 (`LockerLoop`):**
   * Để xoay góc `90°` cần `1024 bước` (half-step), mỗi bước cách nhau `1.8 ms` (tổng thời gian ~1.84 giây).
   * Thay vì dùng `delay()` làm treo mạch 1.84 giây, hàm `LockerLoop()` (gắn vào `FUNC_LOOP`) kiểm tra `micros() - s_last_step_us >= 1800`: nếu chưa đủ `1.8 ms` hoặc đã đến vị trí đích (`s_current_step == s_target_step`) thì thoát ngay lập tức (`< 1 µs`); nếu đủ `1.8 ms` thì nhích đúng **1 bước** rồi trả CPU cho Tasmota.
   * Ngay khi quay đủ bước, hàm `stepper_release()` ngắt điện cả 4 cuộn dây (`LOW`) để chống nóng động cơ và tiết kiệm dòng (hộp số giảm tốc của 28BYJ-48 tự giữ chốt cơ học).
2. **Cảm biến siêu âm HC-SR04 & Hồng ngoại IR (`LockerEvery50ms`):**
   * **Cơ chế cửa sổ trượt (Sliding Window Median Filter):** Cứ mỗi **`100 ms`**, HC-SR04 chỉ phát đúng **1 xung đo** (`pulseIn(ECHO, HIGH, 6000)`, timeout tối đa **6 ms** ứng với tầm ~1 m) và ghi đè vào 1 ô kế tiếp trong mảng vòng 5 phần tử `s_dist_buf[5]`, sau đó gọi `median5()` lấy trung vị của **5 mẫu gần nhất (trong 0.5 giây)** để triệt tiêu nhiễu nhảy số trong lòng tủ hẹp.
   * **Lý do chọn chu kỳ đo `100 ms`:**
     1. Đáp ứng yêu cầu chống dội âm của Datasheet HC-SR04 (khoảng nghỉ giữa 2 lần phát sóng phải **≥ 60 ms** để âm vang trong hộp tủ tắt hẳn, không đập nhầm vào lần đo sau).
     2. Là bội số gọn nhất ≥ 60 ms của nhịp `FUNC_EVERY_50_MSECOND` (`2 × 50 ms = 100 ms`), cho tần số lấy mẫu `10 Hz` (đủ nhanh so với ngưỡng chờ ổn định hộp 2 giây).
     3. Thời gian đo thực tế chỉ `~1 ms` (tối đa `6 ms`) trên chu kỳ `100 ms` nên chỉ tiêu tốn `1–6%` CPU, không gây nghẽn Wi-Fi/MQTT/ESP-NOW.
   * Kết hợp logic **`present = (IR == 1) || (height_mm > 20)`**: IR bắt các gói hàng mỏng/dẹt sát đáy tủ (< 2 cm), còn siêu âm đo chiều cao hộp và bắt các hộp đặt trong lòng tủ.
   * Chỉ khi trạng thái `present` giữ nguyên liên tục **≥ 2000 ms** thì mới chốt `s_stable_present` và bật cờ `changed = 1` để báo cho `ESP32-S3-CAM`.

---

### 1.5. Vai trò của Berry Script (`berry/autoexec.be`) trong Tasmota
* **Berry** là ngôn ngữ kịch bản (cú pháp tương tự Python) tích hợp sẵn trên Tasmota32, chạy từ hệ thống file nội bộ (LittleFS) nên có thể chỉnh sửa và nạp lại trực tiếp qua giao diện web mà không cần biên dịch lại firmware C++.
* Trong dự án, `berry/autoexec.be` đóng vai trò **Watchdog độc lập giám sát liên lạc với `ESP32-S3-CAM`**:
  * Sử dụng `tasmota.add_cron("*/2 * * * * *", ...)` để chủ động đọc JSON cảm biến qua `tasmota.read_sensors()` mỗi **2 giây** (tránh bị trễ theo chu kỳ `TelePeriod` mặc định 300 giây của Tasmota) và kiểm tra trường `Locker.CamHbMs`.
  * Khi **`CamHbMs > 10000`** (mất nhịp tim ESP-NOW từ CAM quá 10 giây): lập tức khóa chốt an toàn (`tasmota.cmd("Latch 0")`), nhấp nháy thanh 8 LED màu **tím** (`800080` ↔ `180018`), và publish cảnh báo `"CAM_HEARTBEAT_LOST"` lên `tele/locker_node/ALERT` để Gateway báo `DEVICE_OFFLINE` lên CoreIOT.
  * Khi CAM hoạt động trở lại (`CamHbMs <= 10000`): tự động tắt cảnh báo tím, khôi phục đèn xanh lá và gửi `"CAM_HEARTBEAT_RESTORED"`.

---

## 2. Kiến trúc Đa nhiệm FreeRTOS 2 nhân trên `LOCKER_CAM` (ESP32-S3-CAM)

Khác với YoloUNO (giữ nguyên `loopTask` chạy vòng lặp Tasmota), mạch `ESP32-S3-CAM` chỉ dùng `setup()` trong `loopTask` để khởi tạo tuần tự phần cứng (Wi-Fi, ESP-NOW, Camera, TinyML, FSM, OTA, MQTT, WebServer), sau đó tạo **5 Task FreeRTOS riêng biệt** chạy song song trên 2 nhân CPU rồi gọi `vTaskDelete(nullptr)` trong `loop()` để **hủy luôn `loopTask` mặc định** (giải phóng RAM cho hệ thống). Bên trong mỗi task riêng, các lệnh chạy tuần tự trong vòng `for (;;)` của chính task đó:

| Nhân CPU | Tên Task | Stack | Nhiệm vụ chính |
| :---: | :--- | :---: | :--- |
| **Core 0** *(Hệ thống ESP-IDF)* | `Task Wi-Fi` *(ngầm)* | Hệ thống | Quản lý radio 2.4 GHz, bắt gói ESP-NOW gọi `on_recv()` đẩy vào `s_rx_queue` hoặc mở khóa `s_ack_sem`. |
| **Core 0** | `task_espnow_tx` | `4096 B` | Lấy lệnh từ `s_tx_queue` gửi sang YoloUNO, chờ `MSG_ACK` 50 ms, gửi lại tối đa 3 lần, phát `HEARTBEAT` 2 giây/lần. |
| **Core 0** | `task_net` | `8192 B` | Giám sát Wi-Fi STA (tự kết nối lại khi rớt mạng), tắt Modem Sleep (`WiFi.setSleep(false)`), chạy MQTT LAN và luồng tải OTA (`ota_loop()`). |
| **Core 0** | `task_button` | `2048 B` | Đọc nút `BOOT` (`GPIO 0`), giữ ≥ 3 giây để xóa thông tin Wi-Fi trong NVS và khởi động lại về AP mode. |
| **Core 1** *(Ứng dụng, Web & AI)* | `task_web` | `16384 B` | Xử lý HTTP WebServer (`/`, `/status`, `/capture`, `/roi`, `/classify`, `/crop`, `/calib`, `/model`, `/wifi`, `/mqtt`, `/espnow`, `/update`, ...). |
| **Core 1** | `task_fsm_ai` | `16384 B` | Nhận gói `node_pkt_t` từ `espnow_link_rx_queue()`, cập nhật máy trạng thái tủ (`bay_fsm`) và chạy suy luận TinyML (`tinyml.cpp`). |

> **Lý do tối ưu nhân & tài nguyên (`Core 1`, Stack `16 KB`, tắt `Wi-Fi Sleep`):**
> * Trước đây bỏ `task_led` — LED onboard (`GPIO 2` & RGB `GPIO 48`) được điều khiển trực tiếp theo sự kiện trong `bay_fsm.cpp` (chỉ bật trắng `(255, 255, 255)` khi `OPEN_DEPOSIT`/`VERIFYING` hoặc xanh dương khi AP mode) và `CaptureLedGuard` (tự bật tạm `500 ms` khi chạy `POST /calib` hoặc `GET /classify` thủ công).
> * Suy luận CNN (`cnn_predict()`) trên `96×96` mất **~6,2 giây**. Nếu để `task_web` chạy `GET /classify` trên **Core 0** (nơi đặt tác vụ mạng và `IDLE0`), CPU bị chiếm quá ngưỡng **5 giây** sẽ kích hoạt **Task Watchdog Reset** làm sập mạch; đồng thời stack `8 KB` không đủ cho ngăn xếp TensorFlow Lite Micro. Đưa `task_web` sang **Core 1** và cấp stack **`16384 B`** cho cả `task_web` lẫn `task_fsm_ai` giúp suy luận ổn định không bao giờ reset.
> * Thêm **`WiFi.setSleep(false)`** trên `task_net` tắt chế độ ngủ tiết kiệm điện của Wi-Fi STA, rút thời gian phản hồi `GET /capture` từ > 4 giây xuống còn **~0,25 giây**.

* **Đồng bộ tài nguyên dùng chung bằng Mutex:**
  * `s_cam_mutex` (`camera.cpp`): bảo vệ phần cứng OV3660 và vùng ROI khi `task_web` và `task_fsm_ai` cùng chụp ảnh hoặc đọc/lưu NVS.
  * `s_lock` (`tinyml.cpp`): bảo vệ ngữ cảnh `i2f_ctx_t`, bộ đệm `s_crop` và thao tác hiệu chuẩn/suy luận giữa `task_web` (`GET /classify`, `POST /calib`) và `task_fsm_ai`.
  * `s_fsm_mutex` (`bay_fsm.cpp`): bảo vệ trạng thái tủ (`FsmSnapshot`) khi nhiều task cùng truy cập.

---

## 3. Giao thức truyền thông trực tiếp tại biên ESP-NOW (`common/protocol.h`)

### 3.1. Lý do kết hợp cả MQTT LAN và ESP-NOW
* **YoloUNO và ESP32-S3-CAM đều kết nối MQTT với PC Gateway**, nhưng **mọi lệnh đóng/mở chốt trong luồng vận hành đều đi qua FSM trên `ESP32-S3-CAM` rồi truyền xuống YoloUNO bằng ESP-NOW**:
  1. **Một nguồn sự thật duy nhất (Single Source of Truth):** FSM trên `ESP32-S3-CAM` quản lý toàn bộ trạng thái tủ (`EMPTY`, `OPEN_DEPOSIT`, `VERIFYING`, `OCCUPIED`, `REJECTED`, `OPEN_PICKUP`, `TAMPER`).
  2. **Hoạt động độc lập khi mất Router / sập Gateway:** ESP-NOW truyền trực tiếp từ MAC sang MAC qua sóng 2.4 GHz (độ trễ ~5 ms) không đi qua Router hay PC. Cả hai mạch đều khởi tạo ESP-NOW ngay khi bật nguồn (không phụ thuộc `WL_CONNECTED`) trên kênh cố định `ESPNOW_CHANNEL = 6`.

### 3.2. Cơ chế đảm bảo tin cậy: `CRC-8`, `seq` và `MSG_ACK`
Mỗi gói tin (`node_pkt_t` và `edge_cmd_t`) có kích thước cố định **11 byte** (`__attribute__((packed))`):
* **`crc8` (1 byte cuối):** Mã kiểm lỗi đa thức `0x07` tính trên 10 byte đầu. Gói tin bị nhiễu trên đường truyền sẽ sai `crc8` và bị loại bỏ ngay.
* **Cặp số thứ tự `seq` + gói xác nhận `MSG_ACK` (Stop-and-Wait ARQ):**
  1. **Chống mất lệnh:** Mỗi lệnh `edge_cmd_t` từ CAM gửi xuống YoloUNO được gắn một số thứ tự `seq` tăng dần. CAM chờ `MSG_ACK` mang đúng số `seq` đó trong **50 ms**; nếu không nhận được sẽ tự động gửi lại (tối đa **3 lần**).
  2. **Chống thực thi lặp lệnh:** Khi YoloUNO nhận được lệnh, nó luôn gửi trả `MSG_ACK(seq)` trước, sau đó kiểm tra `seq == s_last_rx_cmd_seq`. Nếu trùng với lệnh vừa thực hiện (do gói `ACK` trước đó bị rớt khiến CAM gửi lại), YoloUNO bỏ qua không thực thi lại lần thứ 2.
* **Lặp cờ `changed = 1`:** Với chiều YoloUNO → CAM (`node_pkt_t` gửi định kỳ 5 Hz không dùng ACK), khi phát hiện trạng thái hàng hóa vừa thay đổi ổn định 2 giây (`changed = 1`), YoloUNO giữ cờ `changed = 1` trong **4 gói liên tiếp (~600 ms)** để đảm bảo CAM không bỏ lỡ sự kiện ngay cả khi rớt 1–2 gói vô tuyến.
* **Canh chừng mất kết nối (`MSG_HEARTBEAT`):** Cả hai phía gửi `MSG_HEARTBEAT` mỗi **2 giây**; quá **10 giây** (5 chu kỳ) không nhận được gói nào sẽ kích hoạt cơ chế an toàn (giữ khóa, báo lỗi).

### 3.3. Cơ chế Callback ESP-NOW (`esp_now_register_recv_cb`), API `<esp_now.h>` và phân biệt với Ngắt cứng (ISR)
1. **API hệ thống có sẵn (`<esp_now.h>`) vs Hàm nghiệp vụ tự viết:**
   * Các hàm bắt đầu bằng `esp_now_...` (`esp_now_init`, `esp_now_register_recv_cb`, `esp_now_add_peer`, `esp_now_send`) đều là API có sẵn của Espressif trong thư viện `<esp_now.h>`.
   * Hàm `esp_now_register_recv_cb(on_recv)` đăng ký một **Callback (hàm gọi lại)** theo mô hình hướng sự kiện (Event-Driven): khi có sóng ESP-NOW tới ăng-ten, phần cứng phát ngắt cứng đánh thức **`Task Wi-Fi` ngầm (Core 0, ưu tiên 23)**, rồi `Task Wi-Fi` gọi `on_recv()` truyền vào `(mac, data, len)`.
2. **Tại sao dùng `xQueueSend()` / `xSemaphoreGive()` (bản thường) thay vì `...FromISR()`?**
   * Trong FreeRTOS, các hàm đuôi `...FromISR` chỉ được dùng trong **Ngắt phần cứng (ISR)**. Vì `on_recv()` của ESP-NOW thực chất chạy trong ngữ cảnh của **Task FreeRTOS (`Task Wi-Fi` ở Core 0)** nên dùng bản thường `xQueueSend()` và `xSemaphoreGive()`.
   * Tuy nhiên, vì `Task Wi-Fi` chịu trách nhiệm toàn bộ truyền thông không dây của chip, `on_recv()` vẫn phải tuân thủ nguyên tắc giống ISR: **chỉ xử lý cực nhanh rồi đẩy dữ liệu qua Queue/Semaphore, không gọi `delay()` hay thao tác nặng**.
3. **So sánh `on_recv()` ở hai đầu mạch:**
   * **Trên `Yolo UNO` (`LockerEspNow::on_recv` trong `xdrv_120_locker.ino`):** Tối giản tuyệt đối — chỉ chép mảng byte thô + địa chỉ MAC đẩy vào `s_rx_queue` rồi thoát ngay; toàn bộ việc kiểm `CRC-8`, trả `ACK` và thực thi lệnh chuyển cho `process_rx_queue()` trên Core 1 (Tasmota). *(Hàm được bọc trong `struct LockerEspNow` để bộ chuyển đổi `.ino` của PlatformIO không sinh prototype sớm trước `#include <esp_now.h>`)*.
   * **Trên `ESP32-S3-CAM` (`on_recv` → `handle_rx` trong `espnow_link.cpp`):** Kiểm tra nhanh `PROTO_VER` + `crc8` + tự học MAC đối phương, sau đó tách 2 nhánh: nếu là `MSG_ACK` thì gọi `xSemaphoreGive(s_ack_sem)` báo thức ngay cho `task_espnow_tx` (tránh trễ timeout 50 ms); nếu là `MSG_NODE_STATUS` thì đẩy vào `s_rx_queue` cho `task_fsm_ai` (Core 1).

---

## 4. Phân vai 2 Camera & Cơ chế kiểm định "Nhận có điều kiện"

1. **Phân vai 2 Camera rõ ràng:**
   * **Webcam trên Laptop Kiosk (bên ngoài tủ):** Dùng để Shipper quét mã QR vận đơn trước khi mở tủ. Gateway đối chiếu mã QR với bảng `orders` (`status == 'PENDING'`); hợp lệ mới gửi lệnh MQTT `reserveLocker` (kèm cờ `fragile`) xuống `ESP32-S3-CAM` để mở chốt.
   * **Camera OV3660 trên `ESP32-S3-CAM` (gắn trên nóc tủ nhìn xuống lòng tủ):** Bật đèn trắng (LED 3–6), chụp ảnh cắt theo vùng **ROI** đã lưu trong NVS để chạy mô hình **TinyML** phân loại `EMPTY / BOX_OK / BOX_DAMAGED` và cung cấp ảnh bằng chứng qua HTTP `/capture`.
2. **Xử lý linh hoạt khi hộp có dấu hiệu móp (`fragile` & `damaged_warning`):**
   * Thực tế vỏ hộp carton móp nhẹ chưa chắc làm hỏng hàng hóa bên trong. Do đó FSM trong `bay_fsm.cpp` kết hợp kết quả TinyML với thuộc tính **`fragile` (hàng dễ vỡ)** của đơn hàng:
     * **`BOX_OK` (conf ≥ 0.7):** Khóa tủ (`OCCUPIED`), cấp OTP bình thường.
     * **`BOX_DAMAGED` + `fragile = true` (hàng dễ vỡ):** Từ chối nhận (`REJECTED`), giữ mở chốt và kêu còi để shipper lấy lại hàng.
     * **`BOX_DAMAGED` + `fragile = false` (hàng thông thường):** Vẫn khóa tủ nhận hàng (`OCCUPIED`) để không làm trễ đơn, nhưng bật cờ **`damaged_warning = true`**, lưu ảnh bằng chứng tại thời điểm gửi và gửi cảnh báo kèm ảnh cho người nhận để minh bạch trách nhiệm nếu phát sinh khiếu nại.

---

## 5. Cơ chế kết nối Router/Gateway và Tự động phục hồi sau khi mất mạng (Auto-Recovery)

### 5.1. Hai tầng kết nối từ Thiết bị biên lên Router và PC Gateway
Việc hai mạch (`YoloUNO` và `ESP32-S3-CAM`) kết nối với hệ thống mạng nội bộ diễn ra qua **2 tầng kế tiếp nhau**:

```text
[TẦNG 1: Kết nối vào ROUTER qua Wi-Fi 2.4 GHz (WPA2-PSK + DHCP)]
   ├── Router cấp IP LAN cho Laptop (Gateway) : vd 192.168.1.10
   ├── Router cấp IP LAN cho ESP32-S3-CAM     : vd 192.168.1.11
   └── Router cấp IP LAN cho YoloUNO          : vd 192.168.1.12

[TẦNG 2: Kết nối vào PC GATEWAY (192.168.1.10) trên nền mạng LAN]
   ├── YoloUNO (192.168.1.12)      ──(MQTT TCP cổng 1883)──► Mosquitto Broker trên Laptop
   ├── ESP32-S3-CAM (192.168.1.11) ──(MQTT TCP cổng 1883)──► Mosquitto Broker trên Laptop
   └── Laptop (192.168.1.10)       ──(HTTP GET cổng 80)────► WebServer trên CAM (/capture)
```

1. **Tầng 1 — Kết nối với Router (Wi-Fi Station & DHCP):**
   * Lần đầu khởi động (hoặc khi giữ nút `BOOT` 3 giây), thiết bị phát Wi-Fi AP (`LOCKER_CAM_SETUP` trên CAM, `tasmota-xxxx` trên YoloUNO tại `192.168.4.1`) để người dùng nhập `SSID` và mật khẩu lưu vào bộ nhớ không mất điện (**NVS / Flash**).
   * Ở các lần chạy sau, cả hai mạch hoạt động ở chế độ `WIFI_STA`, xác thực WPA2-PSK với Router và nhận địa chỉ IP nội bộ qua **DHCP**. Khi cùng kết nối vào một Router, cả hai mạch tự động đồng bộ về cùng một kênh sóng vô tuyến 2.4 GHz.
2. **Tầng 2 — Kết nối với PC Gateway (MQTT & HTTP REST):**
   * **Giao thức MQTT (TCP cổng `1883`, có xác thực user/password):**
     * `YoloUNO` publish số đo cảm biến định kỳ lên `tele/locker_node/SENSOR`, lắng nghe lệnh tại `cmnd/locker_node/#`, và đăng ký **LWT (Last Will and Testament)** tại `tele/locker_node/LWT` (Mosquitto tự phát `"Offline"` nếu mạch sập nguồn).
     * `ESP32-S3-CAM` publish trạng thái FSM lên `local/locker_cam/state` và lắng nghe lệnh điều khiển (`reserveLocker`, `unlockLocker`, `resetLocker`) tại `local/locker_cam/cmd`.
   * **Giao thức HTTP (`GET /capture` cổng `80`):** Dùng riêng để PC Gateway tải ảnh JPEG độ phân giải cao từ `ESP32-S3-CAM` làm bằng chứng giao nhận mà không làm nghẽn băng thông MQTT.

---

### 5.2. Cơ chế Tự động kết nối lại sau khi mất mạng (Auto-Reconnect ở 3 chặng)

Hệ thống được thiết kế để **tự động phục hồi hoàn toàn không cần thao tác thủ công** trong cả trường hợp rớt Wi-Fi tạm thời lẫn mất điện diện rộng:

#### Chặng 1: Tự nối lại vào Router Wi-Fi (và tự thoát khỏi AP tạm)
* **Trường hợp đang chạy bình thường mà Router mất mạng/tắt nguồn lâu:**
  * Trên `ESP32-S3-CAM`, `task_net` (`main.cpp`) giữ nguyên chế độ `WIFI_STA` (LED RGB nháy vàng) và gọi `WiFi.reconnect()` mỗi **5 giây**.
  * Trên `YoloUNO`, bộ quản lý Wi-Fi của Tasmota liên tục đọc SSID/Password trong Flash để dò và kết nối lại cho tới khi Router phát sóng trở lại.
* **Trường hợp mất điện toàn bộ rồi có điện lại (Mạch khởi động nhanh hơn Router):**
  * Khi có điện lại, ESP32-S3 chỉ mất ~1 giây để boot, trong khi Router Wi-Fi thường mất 1–2 phút mới phát sóng. Sau 12 giây đầu không thấy Router, `ESP32-S3-CAM` tạm bật chế độ `WIFI_AP_STA` (`LOCKER_CAM_SETUP` ở kênh cố định `ESPNOW_CHANNEL = 6`).
  * Tuy nhiên, vì trong NVS đã có cấu hình Wi-Fi lưu sẵn (`s_sta_configured == true`), cứ mỗi **20 giây** (khi không có người dùng nào đang kết nối vào AP `WiFi.softAPgetStationNum() == 0`), `task_net` sẽ tự gọi `WiFi.begin(ssid, pass)` để thử kết nối lại với Router.
  * Ngay khi Router khởi động xong và kết nối thành công (`WL_CONNECTED`), CAM **tự động tắt AP** (`WiFi.softAPdisconnect(true)`), chuyển hẳn về `WIFI_STA` và báo đèn **xanh lá** (`STA_READY`).

#### Chặng 2: Tự nối lại liên kết ESP-NOW giữa 2 mạch
* **Đồng bộ kênh khi mất Router:** Khi không có Router, cả `espnow_enforce_channel()` trên YoloUNO lẫn AP trên CAM đều đưa bộ thu phát về cùng **kênh cố định `ESPNOW_CHANNEL = 6`**, nên liên kết ESP-NOW vẫn duy trì ngay cả khi Router tắt.
* **Tự học lại địa chỉ MAC (Auto-Discovery) & Phục hồi Heartbeat:**
  * Khi mới khởi động hoặc vừa reset, cả hai mạch gửi gói trạng thái/heartbeat (`MSG_HEARTBEAT` mỗi 2 giây) qua địa chỉ Broadcast (`FF:FF:FF:FF:FF:FF`).
  * Ngay khi nhận được gói hợp lệ đầu tiên từ đối phương, `learn_node_mac()` (trên CAM) và `process_rx_queue()` (trên YoloUNO) tự trích xuất địa chỉ MAC nguồn (`src_mac`) để đăng ký vào danh sách Peer (`esp_now_add_peer`) và chuyển sang truyền trực tiếp có `MSG_ACK`.
  * Trên YoloUNO, nếu trước đó mất heartbeat CAM quá 10 giây (`CamHbMs > 10000`) khiến script Berry (`autoexec.be`) khóa chốt và nháy đèn tím, thì ngay khi nhận lại gói từ CAM (`CamHbMs <= 10000`), hệ thống tự động thoát trạng thái cảnh báo, khôi phục đèn và bắn bản tin `"CAM_HEARTBEAT_RESTORED"`.

#### Chặng 3: Tự nối lại MQTT vào PC Gateway và gửi bù lên CoreIOT
* **Thiết bị biên ⇄ PC Gateway:** Khi Wi-Fi vừa có lại (hoặc Mosquitto trên Laptop vừa khởi động lại), mỗi 5 giây các mạch tự kiểm tra `!mqtt.connected()` → mở lại kết nối TCP tới `<IP_Laptop>:1883`, **Subscribe lại** các topic nhận lệnh và **Publish ngay trạng thái FSM hiện tại** (được khôi phục từ NVS) để Gateway đồng bộ.
* **PC Gateway ⇄ Cloud CoreIOT:** Khi mất Internet, module `offline_buffer.py` trên Gateway lưu đệm toàn bộ telemetry và sự kiện vào cơ sở dữ liệu **SQLite** cục bộ; ngay khi có Internet trở lại, Gateway tự kết nối lại MQTT lên CoreIOT và đẩy bù (flush) toàn bộ dữ liệu theo đúng thứ tự thời gian.

---

## 6. Sơ đồ đấu nối phần cứng trên `OhStem Yolo UNO` (`LOCKER_NODE`)

| Linh kiện | Chân linh kiện | Chân trên **Yolo UNO** | Lưu ý kỹ thuật |
| :--- | :--- | :--- | :--- |
| **IR LM393** | `VCC` / `GND` / `DO` | **`3.3V`** / **`GND`** / **`D2` (`GPIO 5`)** | Cấp nguồn `3.3V` để mức logic `DO` không vượt quá 3.3V. |
| **HC-SR04** | `VCC` / `GND`<br>`TRIG` / `ECHO` | **`5V`** / **`GND`**<br>**`D4` (`GPIO 7`)** / **`D5` (`GPIO 8`)** | Chân `ECHO` (5V) bắt buộc đi qua **cầu phân áp `1 kΩ / 2 kΩ`** hạ xuống `~3.3V` trước khi vào `D5`. |
| **28BYJ-48 + ULN2003** | `+` / `-`<br>`IN1, IN2, IN3, IN4` | **`5V`** / **`GND`**<br>**`A0, A1, D3, A3`** (`GPIO 1, 2, 6, 4`) | Dùng **`D3` (`GPIO 6`)** cho `IN3` thay vì `A2` (`GPIO 3`) để tránh xung đột chân strapping khi khởi động. |
| **8 LED WS2812B** | `5V` / `GND` / `DIN` | **`5V`** / **`GND`** / **`D8` (`GPIO 17`)** | Nối đúng chiều mũi tên vào chân `DIN`, giới hạn độ sáng `Dimmer <= 30%`. |
| **Buzzer 5V** | Qua `2SC1815` + `1 kΩ` | **`D9` (`GPIO 18`)** | `D9` → trở `1 kΩ` → cực `B`; cực `E` → `GND`; cực `C` → âm Buzzer; dương Buzzer → `5V`. |

---

## 7. Tổ chức Bộ nhớ Flash (16 MB), RAM/PSRAM và Lưu trữ trên `ESP32-S3-CAM`

### 7.1. Bảng phân vùng Flash 16 MB (`default_16MB.csv`)
Bảng phân vùng không cố định cứng trong silicon của ESP32-S3, mà được quy định bởi tệp cấu hình `board_build.partitions = default_16MB.csv` trong `firmware/cam_edge/platformio.ini` (tổng 16 MB QIO Flash + 8 MB OPI PSRAM) và được `esptool` ghi vào đầu Flash ở địa chỉ `0x8000`:

| Phân vùng | Địa chỉ đầu | Kích thước | Vai trò & Dữ liệu lưu trữ |
| :--- | :--- | :---: | :--- |
| *(Hệ thống)* | `0x0000` | `36 KB` | Bootloader (`0x0000`) và Bảng phân vùng Partition Table (`0x8000`). |
| **`nvs`** | `0x9000` | `20 KB` | Lưu cấu hình key-value bền vững qua `Preferences` (khả dụng thực tế ~15–16 KB do giữ 1 page 4 KB để chống mòn Flash). |
| **`otadata`** | `0xE000` | `8 KB` | Lưu con trỏ khe boot hiện tại (`app0` hay `app1`) và trạng thái xác thực / rollback OTA. |
| **`app0`** (`ota_0`) | `0x10000` | `6,25 MB` | Khe chứa firmware chính (hiện tại chiếm ~`1,85 MB` ≈ `28,2%`, đã bao gồm mảng model CNN `cnn_model_data.h` `641 KB`). |
| **`app1`** (`ota_1`) | `0x650000` | `6,25 MB` | Khe dự phòng cho cơ chế **OTA kép A/B**: firmware mới luôn ghi vào khe không chạy rồi mới đổi con trỏ boot sang khe mới. |
| **`spiffs`** | `0xC90000` | `3,375 MB` | Phân vùng tệp tin, được firmware mount bằng hệ thống tệp **LittleFS** để lưu ảnh nền `/tinyml_bg.bin` (~`18 KB`, còn trống hơn `3,3 MB`). |
| **`coredump`** | `0xFF0000` | `64 KB` | Vùng lưu ảnh bộ nhớ khi hệ thống gặp lỗi nghiêm trọng (Crash Dump). |

### 7.2. Phân tách lưu trữ: **NVS (`Preferences`)** vs **LittleFS**
1. **Dữ liệu nhỏ (cấu hình & trạng thái) → lưu trong NVS (`20 KB`):**
   * `locker_cam`: thông số Wi-Fi STA (`wifi_ssid`, `wifi_pass`) và tọa độ vùng quan sát ROI (`roi_x`, `roi_y`, `roi_w`, `roi_h`).
   * `locker_mqtt`: cấu hình Broker Mosquitto LAN (`host`, `port`, `user`, `pass`).
   * `locker_fsm`: trạng thái tủ (`state`), cờ hàng dễ vỡ (`fragile`) và cảnh báo móp (`dmg_warn`) để phục hồi đúng trạng thái sau khi mất điện.
   * `locker_ota`: phiên bản đích đang chờ xác nhận sau khởi động lại (`pending_ver`).
2. **Dữ liệu nhị phân lớn (ảnh nền trừ nền `tinyml.cpp`) → lưu trong LittleFS (`/tinyml_bg.bin`):**
   * **Lý do kỹ thuật:** Ảnh nền RGB thu nhỏ theo ROI có kích thước lên tới `I2F_WORK_MAX × I2F_WORK_MAX × 3` (tối đa `80 × 80 × 3 = 19.200 byte`, thực tế với ROI chuẩn là `75 × 80 × 3 = 18.000 byte`). Kích thước blob này vượt giới hạn thực tế của phân vùng `nvs` `20 KB`, khiến `nvs_set_blob` thất bại (trả lỗi `ESP_ERR_NVS_VALUE_TOO_LONG` và có thể gây panic trên Core 1 nếu cố ghi).
   * **Cấu trúc tệp `/tinyml_bg.bin`:** gồm `BgFileHeader` (`28 byte`: `magic = 0x42473031`, tọa độ ROI lúc chụp, `bg_w`, `bg_h`) theo sau bởi `bg_w × bg_h × 3` byte RGB. Khi khởi động lại, nếu phát hiện ROI đã thay đổi, firmware tự động bỏ qua ảnh nền cũ và yêu cầu `POST /calib` lại.
   * **An toàn bộ đệm PSRAM:** Khi ghi `/tinyml_bg.bin`, `save_background()` chép từng khối **`512 byte`** từ `s_ctx->bg` (nằm trong PSRAM) qua mảng đệm `chunk[512]` trên stack (SRAM nội) trước khi ghi xuống Flash để đảm bảo an toàn truy cập SPI Flash.

### 7.3. Quản lý Bộ nhớ chạy: SRAM nội (`320 KB`) & PSRAM (`8 MB`)
* **SRAM nội (`320 KB` DRAM):** Tĩnh chiếm ~`73,3 KB` (`22,4%`). Các ngăn xếp FreeRTOS (`task_web` `16 KB`, `task_fsm_ai` `16 KB`, `task_net` `8 KB`, `task_espnow_tx` `4 KB`, `task_button` `2 KB`), queue/mutex và ngăn xếp Wi-Fi/TCP được cấp phát trong SRAM để đảm bảo tốc độ truy cập và an toàn khi ngắt/Flash hoạt động.
* **PSRAM OPI (`8 MB`):** Chứa các bộ đệm dữ liệu lớn gồm 2 frame buffer camera OV3660 SVGA (`800×600`), bộ đệm giải mã/cắt JPEG ROI (`camera.cpp`), ngữ cảnh `i2f_ctx_t` (`~77 KB`), và vùng nhớ Arena của TensorFlow Lite Micro (`353 KB`). Sau khi khởi tạo đầy đủ, hệ thống vẫn còn trống **`~7,06 MB` PSRAM**.

---

## 8. Cơ chế Cập nhật Firmware Từ xa (OTA) & Tự phục hồi (Anti-Rollback)

### 8.1. Hai kênh cập nhật OTA trên `LOCKER_CAM` (`firmware/cam_edge/src/ota.cpp`)
Firmware hiện tại (`CAM_FW_VERSION = "1.1.0"`) hỗ trợ cả cập nhật tự động từ Cloud lẫn nạp thủ công qua mạng LAN:

1. **Kênh 1 — OTA từ Cloud CoreIOT qua PC Gateway (HTTP Stream + Checksum):**
   ```text
   CoreIOT Shared Attributes (fw_title, fw_version, fw_checksum, fw_checksum_algorithm)
        │
        ▼ (MQTT v1/gateway/attributes)
   PC Gateway (gateway_bridge.py) ──► Tải .bin về gateway/ota_bins/ & mở HTTP Server LAN
        │
        ▼ (MQTT local/locker_cam/cmd: method="otaUpgrade", url, version, checksum)
   ESP32-S3-CAM (task_net -> ota_loop() -> execute_http_ota())
        ├── 1. Tải stream HTTP từng khối 2 KB (timeout không dữ liệu 15 s)
        ├── 2. Ghi trực tiếp vào khe app0/app1 còn lại (Update.begin / Update.write)
        ├── 3. Tính song song mã băm MD5 hoặc SHA-256 (mbedtls) để kiểm tra toàn vẹn
        ├── 4. Khớp checksum -> Update.end(true) chuyển con trỏ boot trong otadata
        └── 5. Lưu pending_ver vào NVS (locker_ota) và ESP.restart()
   ```
2. **Kênh 2 — OTA Web cục bộ (`GET/POST /update`):**
   * Người quản trị mở `http://<IP_CAM>/update` trên trình duyệt, chọn file `.bin` và tải lên trực tiếp qua HTTP multipart với thanh tiến độ phần trăm; `task_web` ghi tuần tự vào khe OTA dự phòng qua `Update.write()` và khởi động lại sau `800 ms`.

### 8.2. Báo cáo trạng thái `fw_state` & Cơ chế Anti-Rollback chống Brick
* **Chu trình trạng thái `fw_state`** (publish tới `local/locker_cam/ota` và đồng bộ lên CoreIOT):
  * `IDLE` → `DOWNLOADING` → `DOWNLOADED` → `VERIFIED` → `UPDATING` → *(khởi động lại)* → `UPDATED` (hoặc `FAILED` kèm chuỗi lỗi `fw_error` nếu mất Wi-Fi, HTTP lỗi, sai checksum hoặc đứt luồng).
* **Chống hỏng mạch (Anti-Rollback):**
  * Khi ESP32-S3 khởi động vào firmware mới ở `setup()`, hàm `ota_init()` kiểm tra NVS `locker_ota/pending_ver` để phát hiện vừa nâng cấp xong (đặt `s_state = "UPDATED"` và publish báo lên Gateway) và gọi **`esp_ota_mark_app_valid_cancel_rollback()`**.
  * Nếu bản firmware mới bị lỗi nghiêm trọng khiến chip crash/treo trước khi chạy tới `ota_init()`, Bootloader ESP-IDF ở lần khởi động lại tiếp theo sẽ phát hiện ảnh chưa được đánh dấu hợp lệ và **tự động lùi (rollback) về firmware ổn định ở khe cũ** (`app0` ↔ `app1`).

### 8.3. OTA trên `Yolo UNO` (`LOCKER_NODE`)
* Mạch `Yolo UNO` sử dụng cơ chế HTTP OTA tích hợp sẵn của **Tasmota32**: cấu hình địa chỉ file firmware qua lệnh `OtaUrl <url>` và kích hoạt nâng cấp bằng `Upgrade 1` qua giao diện Web Tasmota hoặc qua MQTT (`cmnd/locker_node/OtaUrl`, `cmnd/locker_node/Upgrade`).
