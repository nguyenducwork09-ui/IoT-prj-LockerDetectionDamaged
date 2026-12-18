// LOCKER_CAM — ESP32-S3-CAM N16R8 + OV3660 (TV1)
// Kiến trúc FreeRTOS 2 nhân:
//   Core 0: task_web (WebServer), task_net (Wi-Fi watchdog + sau này MQTT/OTA)
//   Core 1: task_fsm_ai (sau này ESP-NOW -> FSM tủ -> TinyML)
#include <Arduino.h>
#include <WiFi.h>
#include <freertos/FreeRTOS.h>
#include <freertos/task.h>
#include <string.h>

#include "bay_fsm.h"
#include "espnow_link.h"
#include "camera.h"
#include "mqtt_link.h"
#include "ota.h"
#include "tinyml.h"
#include "web_server.h"

#if __has_include("wifi_secrets.h")
#include "wifi_secrets.h"
#else
#include "wifi_secrets.example.h"
#endif

#define LED_BUILTIN_PIN 2
#define LED_RGB_PIN     48
#define BOOT_BTN_PIN    0

enum class SystemMode : uint8_t {
  WIFI_CONNECTING,
  AP_SETUP,
  STA_READY,
  CAM_ERROR
};

static volatile SystemMode s_sys_mode = SystemMode::WIFI_CONNECTING;
static bool s_sta_configured = false;
static String s_sta_ssid;
static String s_sta_pass;

static void set_rgb(uint8_t r, uint8_t g, uint8_t b) {
  neopixelWrite(LED_RGB_PIN, r, g, b);
}

static void start_ap_setup() {
  // Dùng WIFI_AP_STA để vừa phát AP LOCKER_CAM_SETUP vừa quét được mạng xung quanh ở /wifi
  // Ngừng STA tự dò kênh (scan nhảy kênh làm đứt ESP-NOW) rồi phát AP ở kênh cố định
  if (WiFi.getMode() == WIFI_STA) {
    WiFi.setAutoReconnect(false);
    WiFi.disconnect(false);
  }
  WiFi.mode(WIFI_AP_STA);
  WiFi.setSleep(false);
  WiFi.softAP("LOCKER_CAM_SETUP", nullptr, ESPNOW_CHANNEL);  // Kênh AP = kênh ESP-NOW khi chưa nối router
  s_sys_mode = SystemMode::AP_SETUP;
  Serial.printf("[WIFI] AP \"LOCKER_CAM_SETUP\" (no password) -> Open http://%s/wifi\n",
                WiFi.softAPIP().toString().c_str());
}

static void connect_wifi_or_ap() {
  s_sys_mode = SystemMode::WIFI_CONNECTING;
  s_sta_configured = wifi_load_credentials(s_sta_ssid, s_sta_pass);

  if (!s_sta_configured) {
    const bool secret_ok = (strlen(WIFI_SSID) > 0) && (strcmp(WIFI_SSID, "YOUR_WIFI_SSID") != 0);
    if (secret_ok) {
      s_sta_ssid = WIFI_SSID;
      s_sta_pass = WIFI_PASS;
      s_sta_configured = true;
      Serial.println("[WIFI] Using fallback credentials from include/wifi_secrets.h");
    }
  } else {
    Serial.println("[WIFI] Loaded credentials from NVS");
  }

  if (s_sta_configured) {
    WiFi.mode(WIFI_STA);
    WiFi.setSleep(false);
    WiFi.setAutoReconnect(true);
    WiFi.begin(s_sta_ssid.c_str(), s_sta_pass.c_str());
    Serial.printf("[WIFI] Connecting to \"%s\"", s_sta_ssid.c_str());

    const uint32_t start = millis();
    while (WiFi.status() != WL_CONNECTED && millis() - start < 12000) {
      vTaskDelay(pdMS_TO_TICKS(300));
      Serial.print(".");
    }
    Serial.println();

    if (WiFi.status() == WL_CONNECTED) {
      s_sys_mode = SystemMode::STA_READY;
      Serial.printf("[WIFI] Connected! Open http://%s/\n", WiFi.localIP().toString().c_str());
      return;
    }
    Serial.println("[WIFI] Connect timeout -> switching to AP mode");
  } else {
    Serial.println("[WIFI] No saved Wi-Fi -> starting AP mode");
  }

  start_ap_setup();
}

static void task_led(void *arg) {
  (void)arg;
  pinMode(LED_BUILTIN_PIN, OUTPUT);
  bool blink = false;

  for (;;) {
    if (web_server_capture_led_active()) {
      digitalWrite(LED_BUILTIN_PIN, HIGH);
      set_rgb(255, 255, 255);  // Bật sáng trắng LED RGB trên CAM khi chụp dataset
      vTaskDelay(pdMS_TO_TICKS(60));
      continue;
    }

    blink = !blink;
    SystemMode mode = s_sys_mode;
    if (!camera_is_ready() && mode == SystemMode::STA_READY) {
      mode = SystemMode::CAM_ERROR;
    }

    switch (mode) {
      case SystemMode::WIFI_CONNECTING:
        digitalWrite(LED_BUILTIN_PIN, blink ? HIGH : LOW);
        set_rgb(blink ? 25 : 0, blink ? 15 : 0, 0);  // Vàng nhấp nháy
        vTaskDelay(pdMS_TO_TICKS(200));
        break;
      case SystemMode::AP_SETUP:
        digitalWrite(LED_BUILTIN_PIN, blink ? HIGH : LOW);
        set_rgb(0, 0, blink ? 30 : 5);               // Xanh dương nhấp nháy
        vTaskDelay(pdMS_TO_TICKS(100));
        break;
      case SystemMode::STA_READY:
        digitalWrite(LED_BUILTIN_PIN, HIGH);         // LED đơn sáng cố định
        set_rgb(0, 25, 0);                           // Xanh lá cố định
        vTaskDelay(pdMS_TO_TICKS(100));
        break;
      case SystemMode::CAM_ERROR:
        digitalWrite(LED_BUILTIN_PIN, blink ? HIGH : LOW);
        set_rgb(blink ? 35 : 0, 0, 0);               // Đỏ nhấp nháy
        vTaskDelay(pdMS_TO_TICKS(250));
        break;
    }
  }
}


// [OTA DEMO] Task LED nhấp nháy để kiểm chứng cập nhật firmware OTA.
// Khi demo OTA: bỏ comment hàm này và dòng xTaskCreatePinnedToCore(task_led_ota_demo, ...)
// trong setup(), đồng thời comment dòng tạo task_led để tránh tranh chấp LED.
// static void task_led_ota_demo(void *arg) {
//   (void)arg;
//   pinMode(LED_BUILTIN_PIN, OUTPUT);
//   bool on = false;

//   for (;;) {
//     on = !on;
//     digitalWrite(LED_BUILTIN_PIN, on ? HIGH : LOW);
//     set_rgb(on ? 40 : 0, 0, on ? 40 : 0);  // Nhấp nháy LED đơn + LED RGB màu tím
//     vTaskDelay(pdMS_TO_TICKS(250));
//   }
// }


static void task_web(void *arg) {
  (void)arg;
  for (;;) {
    web_server_loop();
    vTaskDelay(pdMS_TO_TICKS(5));
  }
}

static void task_net(void *arg) {
  (void)arg;
  uint32_t sta_fail_ticks = 0;
  uint32_t ap_retry_ticks = 0;
  uint32_t last_wifi_ms   = 0;
  for (;;) {
    mqtt_link_loop();

    const uint32_t now = millis();
    if (now - last_wifi_ms >= 5000) {
      last_wifi_ms = now;
      if (s_sta_configured) {
        if (WiFi.status() == WL_CONNECTED) {
          sta_fail_ticks = 0;
          ap_retry_ticks = 0;
          // Nếu trước đó đang phát AP tạm (do mất Router/Hotspot), khởi động sạch về WIFI_STA
          // để ngăn xếp nhận ESP-NOW hoạt động nguyên vẹn trên đúng kênh Hotspot (FSM tự khôi phục từ NVS)
          if (WiFi.getMode() == WIFI_AP_STA) {
            Serial.printf("[WIFI] Router restored (%s) -> restarting cleanly into STA...\n",
                          WiFi.localIP().toString().c_str());
            WiFi.softAPdisconnect(true);
            vTaskDelay(pdMS_TO_TICKS(200));
            ESP.restart();
          }
          s_sys_mode = SystemMode::STA_READY;
        } else if (WiFi.getMode() == WIFI_STA) {
          sta_fail_ticks++;
          s_sys_mode = SystemMode::WIFI_CONNECTING;
          if (sta_fail_ticks <= 2) {
            // Thử nối lại nhanh 2 lần (~10s) phòng mạng chập chờn ngắn
            Serial.printf("[WIFI] Disconnected, reconnecting (%lu/2)...\n", (unsigned long)sta_fail_ticks);
            WiFi.reconnect();
          } else {
            // Mất Router/Hotspot lâu -> dừng scan nhảy kênh, chuyển về AP ở kênh cố định ESPNOW_CHANNEL
            // để ESP-NOW với YoloUNO tiếp tục hoạt động ổn định
            sta_fail_ticks = 0;
            ap_retry_ticks = 0;
            Serial.println("[WIFI] Router lost -> switching to AP_STA on fixed ESPNOW_CHANNEL");
            start_ap_setup();
          }
        } else if (WiFi.getMode() == WIFI_AP_STA && WiFi.softAPgetStationNum() <= 1) {
          // Đang ở AP tạm (kênh cố định ESPNOW_CHANNEL cho ESP-NOW): mỗi ~20s quét nhanh xem Router/Hotspot đã lên lại chưa.
          // Cho phép <= 1 station để khi LOCKER_NODE đang nối SSId2=LOCKER_CAM_SETUP vẫn dò và kéo cả 2 về Hotspot.
          ap_retry_ticks++;
          if (ap_retry_ticks >= 4) {
            ap_retry_ticks = 0;
            const int n = WiFi.scanNetworks(false, false, false, 120);
            bool found = false;
            for (int i = 0; i < n; ++i) {
              if (WiFi.SSID(i) == s_sta_ssid) {
                found = true;
                break;
              }
            }
            WiFi.scanDelete();
            if (found) {
              Serial.printf("[WIFI] Found \"%s\" again! Closing AP and restarting into STA...\n", s_sta_ssid.c_str());
              WiFi.softAPdisconnect(true);
              vTaskDelay(pdMS_TO_TICKS(200));
              ESP.restart();
            }
          }
        }
      }
    }
    ota_loop();
    vTaskDelay(pdMS_TO_TICKS(50));
  }
}

// TinyML khi FSM vào VERIFYING (req 4.3): chờ LED trắng ổn định rồi chụp + chạy CNN;
// conf thấp -> chụp lại, tối đa AI_MAX_TRIES lần; lần cuối gửi kết quả cho FSM dù conf thấp.
static constexpr uint32_t AI_SETTLE_MS  = 400;
static constexpr uint32_t AI_RETRY_MS   = 300;
static constexpr int      AI_MAX_TRIES  = 3;      // 1 lần + chụp lại tối đa 2 lần
static constexpr float    AI_CONF_MIN   = 0.70f;  // trùng AI_CONF_THRESHOLD trong bay_fsm.cpp

static BoxClass to_box_class(int cls) {
  switch (cls) {
    case TINYML_EMPTY:       return BoxClass::EMPTY_BOX;
    case TINYML_BOX_OK:      return BoxClass::BOX_OK;
    case TINYML_BOX_DAMAGED: return BoxClass::BOX_DAMAGED;
    default:                 return BoxClass::UNKNOWN;
  }
}

static void run_ai_if_verifying() {
  static bool     s_active = false;
  static int      s_tries = 0;
  static uint32_t s_next_ms = 0;

  if (bay_fsm_get_snapshot().state != LockerState::VERIFYING) {
    s_active = false;
    return;
  }
  const uint32_t now = millis();
  if (!s_active) {                       // vừa vào VERIFYING
    s_active = true;
    s_tries = 0;
    s_next_ms = now + AI_SETTLE_MS;
  }
  if (!tinyml_ready() || s_tries >= AI_MAX_TRIES || static_cast<int32_t>(now - s_next_ms) < 0) return;

  s_tries++;
  s_next_ms = now + AI_RETRY_MS;
  TinymlResult r;
  if (!tinyml_classify(&r)) {
    Serial.printf("[AI] Lần %d: chụp/suy luận lỗi\n", s_tries);
    return;
  }
  Serial.printf("[AI] Lần %d: %s conf=%.2f (chụp %lu ms, cắt %lu ms, CNN %lu ms)\n", s_tries,
                tinyml_label(r.cls), r.conf, (unsigned long)r.ms_capture, (unsigned long)r.ms_crop,
                (unsigned long)r.ms_cnn);
  if (r.conf >= AI_CONF_MIN || s_tries >= AI_MAX_TRIES) {
    bay_fsm_on_ai_result(to_box_class(r.cls), r.conf);
    mqtt_link_request_publish_state();
  }
}

static void task_fsm_ai(void *arg) {
  (void)arg;
  for (;;) {
    bay_fsm_tick(millis());
    // Nhận trạng thái từ YoloUNO (ESP-NOW) -> FSM
    QueueHandle_t rxq = espnow_link_rx_queue();
    node_pkt_t pkt;
    while (rxq && xQueueReceive(rxq, &pkt, 0) == pdTRUE) {
      if (pkt.changed) {
        Serial.printf("[NODE] present=%u ir=%u height=%umm latch=%u (changed)\n",
                      pkt.present, pkt.ir_state, pkt.height_mm, pkt.latch_pos);
      }
      bay_fsm_on_node_status(pkt.present, pkt.changed, pkt.height_mm);
    }
    run_ai_if_verifying();         // TinyML -> bay_fsm_on_ai_result()
    tinyml_service_web_request();  // Xử lý yêu cầu /classify từ web ngay trên Core 1
    vTaskDelay(pdMS_TO_TICKS(20));
  }
}

static void task_button(void *arg) {
  (void)arg;
  pinMode(BOOT_BTN_PIN, INPUT_PULLUP);
  uint32_t pressed_ms = 0;

  for (;;) {
    if (digitalRead(BOOT_BTN_PIN) == LOW) {
      if (pressed_ms == 0) {
        Serial.println("[BTN] Dang giu BOOT (giu 3s de xoa Wi-Fi va ve AP mode)...");
      }
      pressed_ms += 100;
      if (pressed_ms >= 3000) {
        Serial.println("[BTN] Da xoa Wi-Fi trong NVS -> khoi dong lai ve AP mode!");
        wifi_clear_credentials();
        set_rgb(30, 0, 30);  // Tím báo hiệu đã nhận lệnh reset Wi-Fi
        vTaskDelay(pdMS_TO_TICKS(300));
        ESP.restart();
      }
    } else {
      pressed_ms = 0;
    }
    vTaskDelay(pdMS_TO_TICKS(100));
  }
}

void setup() {
  Serial.begin(115200);
  vTaskDelay(pdMS_TO_TICKS(500));

  Serial.println("\n=== LOCKER_CAM (ESP32-S3-WROOM, FreeRTOS) ===");
  Serial.printf("[MEM] Flash: %u MB | PSRAM: %s (%u bytes free)\n",
                ESP.getFlashChipSize() / (1024 * 1024),
                psramFound() ? "OK" : "NOT FOUND",
                ESP.getFreePsram());

  // Tạo task LED sớm để báo trạng thái ngay cả trong lúc đang kết nối Wi-Fi
  xTaskCreatePinnedToCore(task_led, "task_led", 2048, nullptr, 1, nullptr, 0);
  // [OTA DEMO] Comment dòng task_led ở trên và bỏ comment dòng dưới để demo OTA LED nhấp nháy:
  // xTaskCreatePinnedToCore(task_led_ota_demo, "task_led_ota", 2048, nullptr, 1, nullptr, 0);

  connect_wifi_or_ap();
  espnow_link_init();  // Bật ESP-NOW ngay sau khi Wi-Fi sẵn sàng, không phụ thuộc có nối được router hay không
  if (camera_init() && !tinyml_init()) {
    Serial.println("[ML] TinyML lỗi -> /classify trả 503, FSM chỉ nhận kết quả AI qua MQTT/web");
  }
  bay_fsm_init();
  ota_init();
  mqtt_link_init();
  web_server_init();

  xTaskCreatePinnedToCore(task_web,    "task_web",    8192, nullptr, 1, nullptr, 0);
  xTaskCreatePinnedToCore(task_net,    "task_net",    8192, nullptr, 1, nullptr, 0);
  xTaskCreatePinnedToCore(task_button, "task_button", 2048, nullptr, 1, nullptr, 0);
  xTaskCreatePinnedToCore(task_fsm_ai, "task_fsm_ai", 8192, nullptr, 2, nullptr, 1);

  Serial.println("[RTOS] Tasks started (Core 0: Web/Net, Core 1: FSM/AI)");
}

void loop() {
  // Giải phóng Arduino loopTask vì mọi tác vụ đã chạy trên các task FreeRTOS riêng
  vTaskDelete(nullptr);
}
