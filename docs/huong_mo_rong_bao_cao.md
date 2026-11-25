# ĐỊNH HƯỚNG MỞ RỘNG HỆ THỐNG (BỔ SUNG BÁO CÁO)

Trong phạm vi bài tập lớn hiện tại, hệ thống được xây dựng dưới dạng mô hình **1 ngăn tủ (`LOCKER_01`)** nhằm chứng minh đầy đủ kiến trúc 3 lớp (Thiết bị biên – Gateway – Cloud CoreIOT) và kiểm định hàng bằng AI. Khi triển khai thực tế với nhiều khách hàng, nhiều đơn hàng và nhiều ngăn tủ, hệ thống có thể mở rộng tự nhiên mà không cần thay đổi kiến trúc cốt lõi.

---

## 1. Quản lý danh sách mã vận đơn hợp lệ & Xác thực khi mở tủ

Thay vì cho phép mở tủ tự do hoặc nhập tay, hệ thống sử dụng bảng **`orders`** trong cơ sở dữ liệu **SQLite** tại Gateway (`gateway/app/db.py`) để quản lý danh sách đơn hàng hợp lệ ngay từ đầu:

| Trường dữ liệu | Kiểu | Ý nghĩa |
| :--- | :--- | :--- |
| `tracking_code` | `TEXT (PRIMARY KEY)` | Mã vận đơn duy nhất (nội dung mã QR dán trên gói hàng, vd: `VD_001`) |
| `customer_name` | `TEXT` | Tên người nhận hàng |
| `customer_contact` | `TEXT` | Kênh liên hệ nhận OTP (SĐT / Email / Chat ID) |
| `locker_id` | `TEXT` | Ngăn tủ được phân bổ (`LOCKER_01`, `LOCKER_02`, ...) |
| `status` | `TEXT` | Trạng thái đơn: `PENDING` (chờ gửi) → `IN_LOCKER` (đã vào tủ) → `PICKED_UP` (đã nhận) |
| `created_at` | `DATETIME` | Thời điểm tạo đơn |

### Cơ chế nạp và kiểm tra mã vận đơn
* **Khởi tạo dữ liệu đơn hàng:** Quản trị viên có thể thêm đơn hàng qua trang quản trị trên Kiosk hoặc đồng bộ từ **CoreIOT Shared Attributes** xuống Gateway. Dữ liệu được lưu đệm (cache) tại SQLite trên Gateway để đảm bảo việc kiểm tra QR vẫn hoạt động bình thường ngay cả khi mất kết nối Internet.
* **Xác thực khi shipper gửi hàng:**
  1. Shipper đưa gói hàng có mã QR vào trước camera tại Kiosk.
  2. Module `qr_reader.py` giải mã chuỗi `tracking_code`.
  3. Gateway truy vấn bảng `orders`: **chỉ khi `tracking_code` tồn tại và `status == 'PENDING'`** thì mới gửi lệnh `reserveLocker` mở chốt tủ (`OPEN_DEPOSIT`). Mã lạ, mã sai hoặc mã đã sử dụng (`IN_LOCKER` / `PICKED_UP`) bị từ chối ngay tại bước mở cửa.
  4. Sau khi đặt hàng vào tủ và `LOCKER_CAM` xác nhận hộp nguyên vẹn (`BOX_OK`), tủ khóa lại (`OCCUPIED`) và đơn chuyển sang `IN_LOCKER`.

---

## 2. Mở rộng cho nhiều khách hàng và nhiều mã vận đơn

Khi có nhiều khách hàng sử dụng chung hệ thống tủ, mỗi mã vận đơn `tracking_code` được ánh xạ 1-1 với thông tin người nhận (`customer_contact`):

* **Cấp phát OTP riêng biệt theo từng đơn:** Khi đơn hàng `VD_001` chuyển sang `IN_LOCKER`, Gateway sinh mã OTP 6 số, lưu bản băm **SHA-256** gắn trực tiếp với `(tracking_code, locker_id)` và gửi Notification đến **đúng khách hàng** của đơn `VD_001`.
* **Chống nhầm lẫn & bảo mật:** Khi người nhận nhập OTP tại Kiosk, Gateway đối chiếu bản băm OTP để xác định chính xác đơn hàng và ngăn tủ tương ứng, sau đó cập nhật trạng thái đơn sang `PICKED_UP` và vô hiệu hóa OTP ngay lập tức.

---

## 3. Mở rộng quy mô nhiều ngăn tủ (Multi-Locker)

Kiến trúc hiện tại đã tách biệt thiết bị vật lý và thiết bị logic trên CoreIOT (`LOCKER_01`, `LOCKER_NODE`, `LOCKER_CAM`), do đó việc mở rộng lên tủ nhiều ngăn (`LOCKER_01` ... `LOCKER_N`) chỉ cần nhân bản phần cứng và điều phối tại Gateway:

```text
[Shipper quét QR] ──► [Gateway tra bảng orders: hợp lệ?]
                              │ (Có)
                              ▼
                  [Tìm 1 ngăn tủ đang EMPTY]
                              │
                              ▼
            [Mở chốt ngăn LOCKER_k -> Đặt hàng]
                              │
                              ▼
        [TinyML trên CAM_k kiểm tra BOX_OK / BOX_DAMAGED]
                              │ (BOX_OK)
                              ▼
      [Khóa LOCKER_k -> Lưu (tracking_code, LOCKER_k, OTP_hash)]
                              │
                              ▼
     [Gửi Notification kèm OTP & số ngăn LOCKER_k cho khách hàng]
```

* **Phân bổ ngăn tự động (Auto-Allocation):** Shipper không cần chọn ngăn thủ công; khi quét QR hợp lệ, Gateway tự động chọn một ngăn đang ở trạng thái `EMPTY` (có thể mở rộng thêm phân loại kích thước ngăn S/M/L theo đơn hàng) và mở đúng ngăn đó.
* **Nhận hàng nhanh theo OTP:** Khách hàng chỉ cần nhập mã OTP tại Kiosk chung; Gateway tự tra ra ngăn tủ `LOCKER_k` đang chứa đơn hàng và gửi lệnh `unlockLocker` tới đúng `LOCKER_CAM_k` tương ứng.
* **Giảm tải phần cứng (tùy chọn tối ưu chi phí):** Nếu mở rộng nhiều ngăn sát nhau, có thể dùng 1 mạch ESP32-S3-CAM gắn trên cơ cấu trượt hoặc 1 gateway quản lý nhiều node `LOCKER_NODE` qua ESP-NOW (mỗi node mang ID riêng) kết hợp bảng `orders` tập trung trên Gateway.

---

## 4. Tích hợp với hệ thống giao vận thực tế (API Webhook)

Trong triển khai thương mại, bảng `orders` trên Gateway không cần nhập thủ công mà có thể đồng bộ tự động qua **REST API / Webhook** từ hệ thống quản lý đơn hàng của đơn vị vận chuyển (Shopee Express, GHN, GHTK, Viettel Post...):
* Khi shipper nhận tuyến giao đến chung cư/tòa nhà, hệ thống đối tác đẩy danh sách `tracking_code` hợp lệ xuống CoreIOT / Gateway.
* Khi khách hàng lấy hàng xong (`PICKED_UP`), Gateway gửi webhook cập nhật trạng thái giao hàng thành công kèm ảnh bằng chứng.
