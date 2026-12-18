# Model CNN v2: phân loại ngăn tủ EMPTY / BOX_OK / BOX_DAMAGED

Model chạy trên **LOCKER_CAM (ESP32-S3-CAM)** ở bước `VERIFYING` của FSM, để kiểm tra hộp vừa đặt vào ngăn có nguyên vẹn không.

|                              |                                                                                              |
| ---------------------------- | -------------------------------------------------------------------------------------------- |
| Kiến trúc                  | MobileNetV2 α = 0.35, học chuyển giao từ ImageNet (lớp conv đầu gộp RGB → xám)     |
| **Đầu vào**         | **ảnh xám 96 × 96** (1 kênh), giá trị 0..255                                     |
| Đầu ra                     | xác suất 3 lớp, theo thứ tự `EMPTY`, `BOX_OK`, `BOX_DAMAGED`                      |
| Định dạng trên ESP32     | TFLite INT8 (2 lớp đầu giữ float để ít sai số), 626 KB, nhúng vào firmware         |
| Độ chính xác (bản INT8) | valid **99,8 %** (7.898 ảnh); test 9–10/10 ảnh gốc (xem mục 3)                    |
| Dữ liệu train              | `ML/dataset` (bản 08/12/2026): 45.010 ảnh 800×600 tăng cường từ 39 ảnh chụp thật |

> **Khác với model cũ (`ML/model_cnn`):** model cũ tìm hộp trước (grabcut / trừ ảnh nền) rồi mới cắt hộp đưa vào CNN. Hộp nghiêng hoặc bóng đổ làm bước tìm hộp sai thì cả hệ thống sai theo. Model v2 **nhìn cả vùng ROI của ngăn tủ** và tự học cả 3 lớp, nên không còn bước tìm hộp và không cần chụp ảnh nền.

---

## 1. Đầu vào

| Thuộc tính  | Giá trị                                                                                                                                                                                   |
| ------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Kích thước | **96 × 96 pixel** (rộng × cao)                                                                                                                                                     |
| Kênh         | 1, ảnh xám                                                                                                                                                                                |
| Shape tensor  | `[1, 96, 96, 1]`                                                                                                                                                                          |
| Kiểu tensor  | `float32`                                                                                                                                                                                 |
| Giá trị     | 0..255. Ghi thẳng giá trị pixel `uint8` vào tensor, **không** chia 255, không trừ mean. Model tự chuẩn hóa về [-1, 1] ở lớp đầu (`Rescaling(1/127.5, offset=-1)`). |
| Thứ tự lưu | row-major (hàng trước), pixel (0,0) ở góc trên-trái                                                                                                                                  |

### Ảnh camera được đưa về 96 × 96 như thế nào

Thư viện `firmware/cam_edge/lib/img2feat` (`img2feat.c`) làm bước này. Lúc build dataset trên PC cũng chạy đúng file C này qua `imgToDF.py --engine c`, nên ảnh lúc train và ảnh trên ESP32 giống hệt nhau.

```
Camera OV3660: JPEG 800×600 (SVGA)
   │  giải mã -> BGR888                                  camera_capture_bgr888()
   ▼
Cắt theo ROI của ngăn tủ (chỉnh trên web /roi, lưu NVS)
   │
   ▼
Đổi sang xám: Y = 0.299 R + 0.587 G + 0.114 B
   │
   ▼
Thu nhỏ về 96×96 kiểu "stretch" (kéo giãn, không giữ tỉ lệ),
lấy trung bình các pixel nguồn rơi vào mỗi ô
   │
   ▼
uint8 96×96  ──>  cnn_predict()  ──>  [p_EMPTY, p_BOX_OK, p_BOX_DAMAGED]
```

Cấu hình tiền xử lý nằm trong `ML/data_v2/preprocessor/config.json`: `size 96`, `grayscale`, `locate none`, `resize_mode stretch`, `standardize none`, `engine c`. Mã kiểm tra khớp cấu hình là `preproc_hash = 0xFB8E5940`.

**Lưu ý khi chỉnh ROI:** ROI phải **bao trọn lòng ngăn tủ**. Ảnh train là toàn khung hình 800×600 của camera nhìn vào ngăn (ảnh gốc 564×598 kéo giãn lên 800×600), nên ROI nên gần với toàn khung hình đó. ROI quá hẹp (cắt mất một phần hộp) hay quá rộng (lấy cả ngăn bên cạnh) đều làm giảm độ chính xác. Xem ảnh 96×96 thực sự đưa vào model tại `http://<ip-cam>/crop`, ngay sau khi gọi `/classify`.

---

## 2. Đầu ra

Vector 3 xác suất (`float32`, tổng bằng 1), theo thứ tự cố định:

| Chỉ số | Nhãn           | Ý nghĩa                              | Thư mục trong `ML/dataset` |
| -------: | --------------- | -------------------------------------- | ------------------------------ |
|        0 | `EMPTY`       | Ngăn trống                           | `EMPTY`                      |
|        1 | `BOX_OK`      | Hộp nguyên vẹn                      | `BOX_OK`                     |
|        2 | `BOX_DAMAGED` | Hộp móp, rách, thủng, ố nước... | `BOX_DAMAGED`                |

Thứ tự nhãn **khác** `ML/dataset/classes.json` (dataset dùng `BOX_DAMAGED = 0`). `imgToDF.py` (`FOLDER_TO_LABEL`) tự ánh xạ lại sang thứ tự trên, và firmware dùng thứ tự này (`TINYML_EMPTY = 0, TINYML_BOX_OK = 1, TINYML_BOX_DAMAGED = 2`).

Cách FSM dùng kết quả (`src/main.cpp`, `src/bay_fsm.cpp`):

- conf ≥ 0,7: nhận kết quả.
- conf < 0,7: chụp lại, tối đa 3 lần. Lần cuối vẫn dưới 0,7 thì `REJECTED`.
- Tủ chỉ khóa khi `BOX_OK` **và** QR vận đơn hợp lệ.

---

## 3. Kết quả đánh giá

Train ngày 08/12/2026 trên `ML/dataset` mới (log: `ML/cnn_train_v2.log`). Dừng sớm ở epoch 43, chọn epoch 31.

| Tập                                 | Số ảnh | Float32 (PC) | INT8 (chạy trên ESP32) |
| ------------------------------------ | -------: | -----------: | -----------------------: |
| valid                                |    7.898 |       99,9 % |                   99,8 % |
| test (ảnh gốc, không chỉnh sửa) |       10 |        10/10 |                 9–10/10 |

Ma trận nhầm lẫn của bản INT8 trên valid (hàng = thật, cột = đoán):

|                       | EMPTY | BOX_OK | BOX_DAMAGED |
| --------------------- | ----: | -----: | ----------: |
| **EMPTY**       |  2299 |      0 |           0 |
| **BOX_OK**      |     0 |   2191 |           4 |
| **BOX_DAMAGED** |     0 |      6 |        3398 |

Trên tập test 10 ảnh, có 1 ảnh hộp móp nằm sát ngưỡng: bước export đoán thành `BOX_OK`, còn `eval_cnn.py` đoán đúng (hai bên làm tròn đầu vào hơi khác nhau). Tập test **không có ảnh `EMPTY`**.

Độ bền khi hộp hoặc camera nghiêng, đo bằng `eval_cnn.py --split valid` (xoay cả ảnh, bản INT8):

| Góc xoay |    0° |   15° |   30° |   45° |
| --------- | -----: | -----: | -----: | -----: |
| Accuracy  | 99,8 % | 99,6 % | 99,0 % | 99,3 % |

**Đọc kết quả cho đúng:** con số 99,8 % **lạc quan hơn thực tế nhiều**. Cả dataset sinh ra từ 37 ảnh hộp và **chỉ 2 ảnh ngăn trống**. Valid của hộp tách theo ảnh gốc nên không trùng hộp với train, nhưng vẫn cùng tủ, cùng góc camera, cùng kiểu ánh sáng. Valid của `EMPTY` lại là ảnh sinh từ chính 2 khung hình có trong train. Muốn biết độ chính xác thật thì phải chụp ảnh mới từ camera trong tủ và chạy `eval_cnn.py --images` (mục 5).

## 4. Các file trong `ML/model_cnn_v2/` (do bước train sinh ra)

| File                    | Dùng cho                                                                                                                                                                                                                                         |
| ----------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `cnn_model_data.h`    | **Firmware** nhúng model: mảng `cnn_model_tflite[]` + các macro `CNN_MODEL_*`. `platformio.ini` thêm `-I../../ML/model_cnn_v2`, rồi `src/tinyml.cpp` include file này. Chỉ include trong **đúng 1** file `.cpp`. |
| `box_cnn_int8.tflite` | Model TFLite INT8, cùng nội dung với mảng trong `.h`. Dùng để thử trên PC hoặc nạp qua LittleFS (`cnn_load()`).                                                                                                                    |
| `model.meta`          | Thông tin đi kèm `.tflite` (nhãn, kích thước vào, `preproc_hash`, accuracy)                                                                                                                                                           |
| `cnn.weights.h5`      | Trọng số Keras (float), dùng để train tiếp hoặc fine-tune                                                                                                                                                                                  |
| `saved_model/`        | SavedModel TensorFlow, bước trung gian khi export                                                                                                                                                                                               |
| `config.json`         | Tham số train (alpha, dropout, lr, epoch tốt nhất...)                                                                                                                                                                                          |
| `metrics.json`        | Kết quả đánh giá float và INT8 trên valid/test                                                                                                                                                                                             |
| `history.csv`         | Loss / accuracy / F1 theo từng epoch                                                                                                                                                                                                             |

Ops TFLite Micro cần đăng ký (đã có sẵn trong `lib/cnn_infer`): `ADD, CONV_2D, DEPTHWISE_CONV_2D, DEQUANTIZE, FULLY_CONNECTED, MEAN, MUL, QUANTIZE, SOFTMAX`. Vùng nhớ tensor (arena) là 1 MB, cấp trong PSRAM.

---

## 5. Cách dùng

### Trên ESP32 (đã tích hợp sẵn)

```bash
cd firmware/cam_edge
pio run -t upload
```

- `GET http://<ip-cam>/classify`: chụp và phân loại ngay, trả JSON `box_class`, `box_conf`, `probs`, thời gian chạy.
- `GET http://<ip-cam>/crop`: xem ảnh 96×96 vừa đưa vào model.
- `GET http://<ip-cam>/model`: thông tin model đang chạy.

### Trên PC (Python)

```python
import numpy as np, tensorflow as tf
from imgToDF import ImageToDataFrame          # chạy trong thư mục ML/

conv = ImageToDataFrame.load("ML/data_v2/preprocessor")       # tiền xử lý giống ESP32
px01 = conv.process("anh.jpg")[0]                              # (96, 96, 1), giá trị [0, 1]
x = np.rint(px01 * 255).astype(np.float32)[None]               # (1, 96, 96, 1), giá trị 0..255

it = tf.lite.Interpreter("ML/model_cnn_v2/box_cnn_int8.tflite"); it.allocate_tensors()
it.set_tensor(it.get_input_details()[0]["index"], x); it.invoke()
p = it.get_tensor(it.get_output_details()[0]["index"])[0]
print(["EMPTY", "BOX_OK", "BOX_DAMAGED"][p.argmax()], p)
```

### Đánh giá trên ảnh thật chụp từ tủ

```bash
# ảnh xếp theo thư mục lớp: <thư mục>/EMPTY, BOX_OK, BOX_DAMAGED (tên khác xem mục 6.1)
python ML/eval_cnn.py --model ML/model_cnn_v2 --data ML/data_v2 --images <thư mục ảnh thật>

# không có --images: đo trên split đã build (mặc định test), kèm xoay ảnh 0/15/30/45°
python ML/eval_cnn.py --split valid
```

Script in độ chính xác từng lớp và liệt kê từng ảnh bị đoán sai.

---

## 6. Đổi bộ dữ liệu và train lại

Mọi lệnh chạy từ thư mục gốc repo, bằng Python của venv dự án (`.venv/Scripts/python.exe` trên Windows; venv này có sẵn `opencv-python`, `keras`, `torch` CUDA, `tensorflow`). Cần GPU NVIDIA (CUDA) để train; bước export chạy TensorFlow trên CPU.

### 6.1. Chuẩn bị bộ dữ liệu mới

`imgToDF.py` đọc dataset theo cấu trúc thư mục:

```
ML/dataset/
├── train/<lớp>/*.jpg      bắt buộc
├── val/<lớp>/*.jpg        bắt buộc (tên "val", "valid" hay "validation" đều được)
├── test/<lớp>/*.jpg       không bắt buộc
└── metadata.csv           không bắt buộc, cột "path" = đường dẫn ảnh tương đối, vd train/BOX_OK/a.jpg
```

- **Tên thư mục lớp** không phân biệt hoa thường, được ánh xạ sang nhãn qua `FOLDER_TO_LABEL` trong `ML/imgToDF.py`:
  `EMPTY` ← `empty`, `empty_shelf`; `BOX_OK` ← `box_ok`, `ok`, `intact`; `BOX_DAMAGED` ← `box_damaged`, `box_damage`, `damaged`, `damage`.
  Dataset dùng tên khác thì thêm một dòng vào bảng này. Nếu gặp tên lạ, `build` sẽ dừng và báo tên đó.
- **Kích thước ảnh tùy ý.** Ảnh nào cũng được cắt ROI (nếu có `--roi`), đổi sang xám rồi kéo giãn về 96×96. Tuy vậy, ảnh nên **trông giống khung hình camera sau khi cắt ROI** (cùng góc nhìn, cùng tỉ lệ khung), vì trên ESP32 ảnh ROI cũng bị kéo giãn y như vậy.
- **Không cần đổi thứ tự nhãn trong `classes.json`.** Thứ tự đầu ra của model luôn là `EMPTY, BOX_OK, BOX_DAMAGED`, khớp với firmware.

**Thay dataset cũ: xóa hẳn thư mục cũ, đừng chép đè.** Windows không phân biệt hoa thường, nên `box_ok` (cũ) và `BOX_OK` (mới) là **cùng một thư mục**, và ảnh cũ sẽ trộn vào ảnh mới. Để tránh việc này, `build` mặc định (`--manifest auto`) **chỉ lấy ảnh có tên trong `ML/dataset/metadata.csv`** nếu file đó tồn tại, rồi in ra số ảnh bị bỏ qua:

```
manifest: dùng 45010/45010 ảnh trong metadata, bỏ qua 10000 ảnh không có tên trong metadata
```

- Dataset tự chụp, không có `metadata.csv`: `build` quét mọi ảnh trong thư mục.
- Có `metadata.csv` nhưng muốn dùng hết ảnh: thêm `--manifest none`.
- Muốn dùng một danh sách ảnh riêng: `--manifest duong/dan/list.csv` (CSV có cột `path`).
- Nếu dòng cảnh báo báo **thiếu** ảnh so với metadata, nghĩa là chép dataset chưa đủ.

### 6.2. Các bước train lại

Các file Python cần có trong `ML/`: `imgToDF.py`, `cnnModel.py`, `eval_cnn.py`, và thư viện C `firmware/cam_edge/lib/img2feat` (để `--engine c` chạy được). `cnnModel.py` không cần file nào khác trong `ML/`.

Lệnh dưới đây viết cho **PowerShell**, chạy ở thư mục gốc repo. Mỗi lệnh vừa in tiến độ ra màn hình vừa ghi vào file log.

```powershell
# 1. Ảnh -> DataFrame 96x96 xám, tiền xử lý bằng đúng mã C của ESP32
#    (khoảng 10 phút cho 45k ảnh 800x600). Ghi đè ML/data_v2/{train,valid,test}.parquet
#    Các file .parquet KHÔNG có trong git (quá 100 MB) -> clone repo về phải chạy bước này trước.
.venv\Scripts\python.exe ML\imgToDF.py build ML\dataset -o ML\data_v2 --locate none --engine c --standardize none 2>&1 | Tee-Object ML\build_data_v2.log

# 2. Train + export INT8 + sinh cnn_model_data.h vào ML/model_cnn_v2
#    (khoảng 70 phút cho 37k ảnh trên RTX 3050).
.venv\Scripts\python.exe ML\cnnModel.py train --data ML\data_v2 --out ML\model_cnn_v2 2>&1 | Tee-Object ML\cnn_train_v2.log

# 3. (khuyên dùng) kiểm tra độ bền khi xoay ảnh và xem các ảnh đoán sai
.venv\Scripts\python.exe ML\eval_cnn.py --model ML\model_cnn_v2 --data ML\data_v2 --split valid

# 4. Build và nạp lại firmware: platformio.ini đã trỏ -I../../ML/model_cnn_v2, không cần sửa gì
cd firmware\cam_edge; pio run -t upload
```

Khi đang train, màn hình in từng epoch, ví dụ:

```
train 37102 | valid 7898 | ảnh 96x96 xám | class weight {...}
  [head    ] epoch   1  loss 0.312 acc 0.871 | valid loss 0.182 acc 0.925 F1 0.921 | 182.4s  *
  ...
Huấn luyện xong trong 4209s, epoch tốt nhất 31 (valid F1 0.999)
>>> Export TFLite INT8 (backend TensorFlow):
...
Đã lưu: ML\model_cnn_v2\box_cnn_int8.tflite, ML\model_cnn_v2\model.meta, ML\model_cnn_v2\cnn_model_data.h
```

Nếu lệnh kết thúc ngay mà không có dòng `epoch` nào, đọc `Traceback` ở cuối log. Lỗi thường gặp:

| Lỗi                                             | Cách sửa                                                                                             |
| ------------------------------------------------ | ------------------------------------------------------------------------------------------------------ |
| `Cần ML\data_v2/train và ML\data_v2/valid`   | Chưa chạy bước 1                                                                                   |
| `No module named 'cv2'` / `'keras'`          | Đang dùng sai Python. Dùng `.venv\Scripts\python.exe`                                             |
| `Không thấy GPU CUDA`                        | Driver NVIDIA hoặc bản torch chưa có CUDA; thêm `--allow-cpu` nếu chấp nhận train rất chậm |
| `Thư mục lớp không ánh xạ được nhãn` | Thêm tên thư mục vào `FOLDER_TO_LABEL` (mục 6.1)                                               |

Kết quả nằm cuối `ML/cnn_train_v2.log` (valid/test, bản float và INT8) và trong `ML/model_cnn_v2/metrics.json`. Sau khi nạp firmware, mở `http://<ip-cam>/model` để kiểm tra model mới đã lên board.

**Firmware cần `ML/model_cnn_v2/cnn_model_data.h` để build.** Đừng xóa thư mục `ML/model_cnn_v2`. Lỡ xóa thì chạy lại bước 2, hoặc lấy lại từ git: `git restore ML/model_cnn_v2`.

**Không được đổi tham số tiền xử lý một mình.** `--size`, `--rgb`, `--locate`, `--resize-mode`, `--standardize` phải khớp với `src/tinyml.cpp` (đang là 96, xám, `none`, `stretch`, `none`). Nếu đổi thì phải sửa `tinyml.cpp` theo, nếu không firmware sẽ đưa vào model ảnh khác với ảnh lúc train. Hash `CNN_MODEL_PREPROC_HASH` trong `.h` ghi lại cấu hình này. Khi chỉ đổi dữ liệu thì hash giữ nguyên `0xFB8E5940`.

**Muốn giữ model cũ để so sánh:** đổi `-o`/`--out` sang thư mục khác (vd `ML/data_v3`, `ML/model_cnn_v3`), so kết quả, rồi trỏ `platformio.ini` (`-I../../ML/model_cnn_v3`) sang model muốn dùng. `model_cnn_v2` đã commit vào git, nên ghi đè vẫn lấy lại được bản cũ (`git restore ML/model_cnn_v2`). `data_v2/*.parquet` thì không có trong git, nhưng chạy lại bước 1 là sinh lại được.

Tham số train hay chỉnh (`ML/cnnModel.py train --help`): `--epochs-head` (10), `--epochs-ft` (60), `--patience` (12), `--batch` (64), `--alpha` (0.35; tăng thì model lớn hơn, chậm hơn trên ESP32), `--lr-ft` (1e-4).

Quá trình train gồm 2 pha: 10 epoch chỉ train đầu phân loại, sau đó fine-tune toàn mạng tối đa 60 epoch, dừng sớm sau 12 epoch không cải thiện. Epoch tốt nhất được chọn theo macro-F1 trên valid. Augmentation chạy trên GPU: lật ngang, xoay ±25°, zoom 0,9–1,15, dịch ±8 %, độ tương phản và độ sáng. Dataset hiện tại đã có sẵn xoay/lật/đổi màu, nên augmentation này cộng thêm vào.

---

## 7. Hạn chế và việc nên làm tiếp

1. **Ít ảnh gốc, nhất là ngăn trống (2 ảnh).** Model đã thuộc lòng nền của 2 khung hình đó. Nền khác (tủ khác, ánh sáng khác, camera lệch) có thể bị đoán là có hộp. Ví dụ: ảnh ngăn trống của dataset tổng hợp cũ gần như toàn bị đoán thành `BOX_DAMAGED`. Cần chụp thêm ảnh ngăn trống ở nhiều điều kiện, rồi đo bằng `eval_cnn.py --images`.
2. **Thiên lệch nhãn dán** (theo `ML/dataset/README.md`): hộp móp phần lớn có nhãn vận đơn trắng, hộp OK phần lớn là hộp nâu trơn. Model có thể đang học "có nhãn trắng thì là móp". Hệ thống thật luôn có nhãn vận đơn (để quét QR), nên cần thử với hộp **lành có dán nhãn**.
3. ROI trên ESP32 phải gần với khung hình lúc chụp dataset (mục 1). Nên xem ảnh `/crop` trên board để so với ảnh trong `ML/dataset`.
4. Ảnh xám 96×96 làm mất màu, nên vết **ố nước** khó thấy hơn. Nếu cần, thử input RGB (`--rgb`) hoặc 128×128. Khi đó phải sửa `tinyml.cpp`, export lại và kiểm tra RAM/thời gian chạy trên ESP32.
5. Thời gian suy luận trên ESP32-S3 **chưa đo trên board thật**. Đặc tả yêu cầu ≤ 300 ms; xem trường `ms.cnn` trong kết quả `/classify`.
