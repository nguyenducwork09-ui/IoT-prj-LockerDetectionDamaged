// MQTT LAN tới Gateway: local/locker_cam/state, cmd, rpc_resp, lwt, ota (TV1 / TV2)
#include "mqtt_link.h"
#include "bay_fsm.h"
#include "espnow_link.h"
#include "ota.h"

#include <ArduinoJson.h>
#include <Preferences.h>
#include <PubSubClient.h>
#include <WiFi.h>

static const char *NVS_MQTT_NS    = "locker_mqtt";
static const char *TOPIC_STATE    = "local/locker_cam/state";
static const char *TOPIC_CMD      = "local/locker_cam/cmd";
static const char *TOPIC_RPC_RESP = "local/locker_cam/rpc_resp";
static const char *TOPIC_LWT      = "local/locker_cam/lwt";
static const char *TOPIC_EVENT    = "local/locker_cam/event";
static const char *TOPIC_OTA      = "local/locker_cam/ota";

static WiFiClient   s_wifi_client;
static PubSubClient s_mqtt(s_wifi_client);
static MqttConfig   s_cfg;

static volatile bool s_reload_cfg     = false;
static volatile bool s_force_pub      = false;
static volatile bool s_pending_reboot = false;
static uint32_t      s_reboot_at_ms   = 0;

static uint32_t    s_last_conn_try_ms = 0;
static uint32_t    s_last_pub_ms      = 0;
static LockerState s_last_state       = LockerState::EMPTY;
static bool        s_last_warn        = false;
static QrStatus    s_last_qr          = QrStatus::NONE;
static uint16_t    s_last_qr_seq      = 0;   // seq NEED_QR đã phát gần nhất

// FSM cần Gateway đọc QR (req Mục 5.2): {"bay":1,"event":"NEED_QR","seq":42}
static void publish_need_qr(const FsmSnapshot &snap) {
  JsonDocument doc;
  doc["bay"]       = 1;
  doc["event"]     = "NEED_QR";
  doc["seq"]       = snap.qr_seq;
  doc["attempt"]   = snap.qr_fail + 1;
  doc["capture"]   = String("http://") + WiFi.localIP().toString() + "/capture";
  String payload;
  serializeJson(doc, payload);
  if (s_mqtt.publish(TOPIC_EVENT, payload.c_str(), false)) {
    s_last_qr_seq = snap.qr_seq;
    Serial.printf("[MQTT] NEED_QR seq=%u\n", snap.qr_seq);
  }
}

static void publish_state(const FsmSnapshot &snap) {
  if (!s_mqtt.connected()) return;
  const EspNowStats ss = espnow_link_get_stats();

  JsonDocument doc;
  doc["state"]           = bay_fsm_state_name(snap.state);
  doc["box_class"]       = bay_fsm_box_class_name(snap.last_box_class);
  doc["box_conf"]        = snap.last_box_conf;
  doc["fragile"]         = snap.fragile;
  doc["damaged_warning"] = snap.damaged_warning;
  // qr_valid theo req Mục 4.3: true / false / "UNVERIFIED" (null khi chưa có)
  switch (snap.qr_status) {
    case QrStatus::VALID:      doc["qr_valid"] = true; break;
    case QrStatus::INVALID:    doc["qr_valid"] = false; break;
    case QrStatus::UNVERIFIED: doc["qr_valid"] = "UNVERIFIED"; break;
    default:                   doc["qr_valid"] = nullptr; break;
  }
  doc["qr_status"]       = bay_fsm_qr_status_name(snap.qr_status);
  doc["height_cm"]       = snap.height_mm / 10.0f;
  doc["espnow_ok"]       = espnow_link_node_alive();
  doc["espnow_rx_ok"]    = ss.rx_ok;
  doc["espnow_tx_ok"]    = ss.tx_ok;
  doc["espnow_tx_fail"]  = ss.tx_fail;
  doc["espnow_retries"]  = ss.retries;
  doc["espnow_rtt_ms"]   = ss.last_rtt_us / 1000.0f;
  doc["espnow_avg_rtt_ms"] = ss.avg_rtt_us / 1000.0f;
  doc["fw_version"]      = CAM_FW_VERSION;
  doc["fw_state"]        = ota_get_state();
  doc["ip"]              = WiFi.localIP().toString();

  String payload;
  serializeJson(doc, payload);
  s_mqtt.publish(TOPIC_STATE, payload.c_str(), false);

  s_last_state  = snap.state;
  s_last_warn   = snap.damaged_warning;
  s_last_qr     = snap.qr_status;
  s_last_pub_ms = millis();
  s_force_pub   = false;
}

static void handle_cmd_message(char *topic, uint8_t *payload, unsigned int length) {
  (void)topic;
  if (!payload || length == 0) return;

  JsonDocument doc;
  DeserializationError err = deserializeJson(doc, reinterpret_cast<const char *>(payload), length);
  if (err) {
    Serial.printf("[MQTT] JSON parse err: %s\n", err.c_str());
    return;
  }

  String method = doc["method"] | "";
  JsonVariantConst params = doc["params"];
  int req_id = doc["id"] | 0;

  bool ok = false;
  String extra_url;

  if (method == "reserveLocker") {
    bool fragile = params["fragile"] | false;
    ok = bay_fsm_on_reserve(fragile);
  } else if (method == "unlockLocker" || method == "unlockBay") {
    ok = bay_fsm_on_unlock();
  } else if (method == "resetLocker") {
    bay_fsm_on_reset();
    ok = true;
  } else if (method == "qrResult") {
    // {"method":"qrResult","params":{"bay":1,"valid":true|false|"UNVERIFIED","code":"SPX123456"}}
    JsonVariantConst v = params["valid"];
    QrStatus q = QrStatus::NONE;
    if (v.is<bool>()) q = v.as<bool>() ? QrStatus::VALID : QrStatus::INVALID;
    else if (v.is<const char *>() && strcmp(v.as<const char *>(), "UNVERIFIED") == 0) q = QrStatus::UNVERIFIED;
    if (q != QrStatus::NONE) {
      bay_fsm_on_qr_result(q);
      ok = true;
    }
  } else if (method == "aiResult") {
    String cls_str = params["box_class"] | "";
    float conf = params["box_conf"] | 0.9f;
    BoxClass cls = BoxClass::UNKNOWN;
    if (cls_str == "BOX_OK") cls = BoxClass::BOX_OK;
    else if (cls_str == "BOX_DAMAGED") cls = BoxClass::BOX_DAMAGED;
    else if (cls_str == "EMPTY") cls = BoxClass::EMPTY_BOX;
    if (cls != BoxClass::UNKNOWN) {
      bay_fsm_on_ai_result(cls, conf);
      ok = true;
    }
  } else if (method == "capture") {
    extra_url = String("http://") + WiFi.localIP().toString() + "/capture";
    ok = true;
  } else if (method == "otaUpgrade") {
    String url      = params["url"] | "";
    String ver      = params["version"] | "";
    String checksum = params["checksum"] | "";
    String alg      = params["checksum_alg"] | "";
    ok = ota_start_http(url, ver, checksum, alg);
  } else if (method == "reboot") {
    ok = true;
    s_pending_reboot = true;
    s_reboot_at_ms   = millis() + 600;
  }

  FsmSnapshot snap = bay_fsm_get_snapshot();
  JsonDocument resp;
  resp["id"]     = req_id;
  resp["result"] = ok ? "ok" : "error";
  resp["state"]  = bay_fsm_state_name(snap.state);
  if (extra_url.length() > 0) {
    resp["url"] = extra_url;
  }

  String resp_str;
  serializeJson(resp, resp_str);
  s_mqtt.publish(TOPIC_RPC_RESP, resp_str.c_str(), false);
  s_force_pub = true;
}

bool mqtt_load_config(MqttConfig &cfg) {
  Preferences prefs;
  if (!prefs.begin(NVS_MQTT_NS, true)) {
    cfg = {"", 1883, "", ""};
    return false;
  }
  cfg.host = prefs.getString("host", "");
  cfg.port = prefs.getUShort("port", 1883);
  cfg.user = prefs.getString("user", "");
  cfg.pass = prefs.getString("pass", "");
  prefs.end();
  return cfg.host.length() > 0;
}

void mqtt_save_config(const MqttConfig &cfg) {
  Preferences prefs;
  if (!prefs.begin(NVS_MQTT_NS, false)) return;
  prefs.putString("host", cfg.host);
  prefs.putUShort("port", cfg.port ? cfg.port : 1883);
  prefs.putString("user", cfg.user);
  prefs.putString("pass", cfg.pass);
  prefs.end();
  s_reload_cfg = true;
}

void mqtt_clear_config() {
  Preferences prefs;
  if (!prefs.begin(NVS_MQTT_NS, false)) return;
  prefs.clear();
  prefs.end();
  s_reload_cfg = true;
}

void mqtt_link_request_publish_state() {
  s_force_pub = true;
}

void mqtt_link_publish_ota_state(const char *fw_state, const char *target_ver, const char *err_msg) {
  if (!s_mqtt.connected()) return;
  JsonDocument doc;
  doc["fw_version"] = CAM_FW_VERSION;
  doc["fw_state"]   = fw_state ? fw_state : "";
  if (target_ver && target_ver[0] != '\0') doc["target_version"] = target_ver;
  if (err_msg && err_msg[0] != '\0') doc["fw_error"] = err_msg;
  String payload;
  serializeJson(doc, payload);
  s_mqtt.publish(TOPIC_OTA, payload.c_str(), false);
  s_mqtt.loop();
}

bool mqtt_link_connected() {
  return s_mqtt.connected();
}

void mqtt_link_init() {
  mqtt_load_config(s_cfg);
  s_mqtt.setBufferSize(1024);
  s_mqtt.setCallback(handle_cmd_message);
  if (s_cfg.host.length() > 0) {
    Serial.printf("[MQTT] Config loaded: %s:%u (user=%s)\n",
                  s_cfg.host.c_str(), s_cfg.port,
                  s_cfg.user.length() ? s_cfg.user.c_str() : "<none>");
  } else {
    Serial.println("[MQTT] No broker host configured yet (/mqtt)");
  }
}

void mqtt_link_loop() {
  if (s_pending_reboot && static_cast<int32_t>(millis() - s_reboot_at_ms) >= 0) {
    s_pending_reboot = false;
    ESP.restart();
  }

  if (s_reload_cfg) {
    if (s_mqtt.connected()) {
      s_mqtt.publish(TOPIC_LWT, "offline", true);
      s_mqtt.disconnect();
    }
    mqtt_load_config(s_cfg);
    s_last_conn_try_ms = 0;
    s_reload_cfg = false;
  }

  if (WiFi.status() != WL_CONNECTED || s_cfg.host.length() == 0) {
    return;
  }

  const uint32_t now = millis();
  if (!s_mqtt.connected()) {
    if (s_last_conn_try_ms != 0 && (now - s_last_conn_try_ms < 5000)) {
      return;
    }
    s_last_conn_try_ms = now;
    s_mqtt.setServer(s_cfg.host.c_str(), s_cfg.port);
    const char *u = s_cfg.user.length() ? s_cfg.user.c_str() : nullptr;
    const char *p = s_cfg.pass.length() ? s_cfg.pass.c_str() : nullptr;

    if (s_mqtt.connect("LOCKER_CAM", u, p, TOPIC_LWT, 0, true, "offline")) {
      Serial.printf("[MQTT] Connected to %s:%u\n", s_cfg.host.c_str(), s_cfg.port);
      s_mqtt.publish(TOPIC_LWT, "online", true);
      s_mqtt.subscribe(TOPIC_CMD);
      publish_state(bay_fsm_get_snapshot());
    } else {
      Serial.printf("[MQTT] Connect %s:%u failed rc=%d\n",
                    s_cfg.host.c_str(), s_cfg.port, s_mqtt.state());
    }
    return;
  }

  s_mqtt.loop();

  FsmSnapshot snap = bay_fsm_get_snapshot();
  if (snap.state == LockerState::VERIFYING && snap.qr_status == QrStatus::PENDING &&
      snap.qr_seq != s_last_qr_seq) {
    publish_need_qr(snap);
  }
  if (snap.state != s_last_state ||
      snap.damaged_warning != s_last_warn ||
      snap.qr_status != s_last_qr ||
      s_force_pub ||
      (now - s_last_pub_ms >= 15000)) {
    publish_state(snap);
  }
}
