// Cấu hình build Tasmota32-S3 tùy biến cho LOCKER_NODE — OhStem Yolo UNO (TV2)
// Copy file này vào tasmota/user_config_override.h trong repo Tasmota trước khi build.
#ifndef _USER_CONFIG_OVERRIDE_H_
#define _USER_CONFIG_OVERRIDE_H_

// --- Driver tùy biến tủ giao nhận hàng (xdrv_120_locker.ino) ---
#ifndef USE_LOCKER_DRV
#define USE_LOCKER_DRV
#endif

// --- Thanh 8 LED WS2812B (Yolo UNO D8 = GPIO 17) ---
#ifndef USE_WS2812
#define USE_WS2812
#endif
#undef  USE_WS2812_HARDWARE
#define USE_WS2812_HARDWARE  NEO_HW_WS2812
#undef  USE_WS2812_CTYPE
#define USE_WS2812_CTYPE     NEO_GRB

// --- Buzzer chủ động 5V qua 2SC1815 (Yolo UNO D9 = GPIO 18) ---
#ifndef USE_BUZZER
#define USE_BUZZER
#endif

// --- Berry Scripting cho watchdog heartbeat CAM & hiệu ứng LED (berry/autoexec.be) ---
#ifndef USE_BERRY
#define USE_BERRY
#endif

// --- Tắt driver HC-SR04 mặc định của Tasmota để tránh xung đột với xdrv_120_locker.ino ---
// (xdrv_120_locker.ino tự đọc HC-SR04 ở D4=GPIO7 TRIG, D5=GPIO8 ECHO với timeout 6ms + lọc trung vị 5 mẫu)
#ifdef USE_SR04
#undef USE_SR04
#endif

// --- Tắt cảm biến nhiệt độ/độ ẩm (đã bỏ theo đặc tả 1 ngăn) ---
#ifdef USE_AHT2x
#undef USE_AHT2x
#endif

// --- Ánh xạ chân OhStem Yolo UNO (variants/yolo_uno/pins_arduino.h) ---
// Tránh toàn bộ strapping pin (GPIO 0, 3, 45, 46), USB (GPIO 19, 20), Flash/PSRAM (GPIO 26-37).
// D2  = GPIO 5  -> IR LM393 (đọc trực tiếp trong xdrv_120_locker.ino, để None trong template Tasmota)
// D4  = GPIO 7  -> HC-SR04 TRIG
// D5  = GPIO 8  -> HC-SR04 ECHO (qua mạch phân áp 1kOhm / 2kOhm -> ~3.3V)
// D8  = GPIO 17 -> WS2812B (8 LED, Dimmer <= 30%)
// D9  = GPIO 18 -> Buzzer qua 2SC1815 + R 1kOhm
// A0  = GPIO 1  -> ULN2003 IN1 (28BYJ-48)
// A1  = GPIO 2  -> ULN2003 IN2 (28BYJ-48)
// D3  = GPIO 6  -> ULN2003 IN3 (28BYJ-48) — đổi từ A2 (GPIO 3) để tránh strapping pin JTAG
// A3  = GPIO 4  -> ULN2003 IN4 (28BYJ-48)
// Onboard: LED_BUILTIN (D13) = GPIO 48, RGB_LED = GPIO 45

#endif  // _USER_CONFIG_OVERRIDE_H_
