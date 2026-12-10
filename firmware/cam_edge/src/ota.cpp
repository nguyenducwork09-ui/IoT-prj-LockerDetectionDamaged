// OTA từ CoreIOT qua Gateway & Web /update, báo fw_state (TV2)
#include "ota.h"
#include "mqtt_link.h"

#include <HTTPClient.h>
#include <Preferences.h>
#include <Update.h>
#include <WiFi.h>
#include <esp_ota_ops.h>
#include <freertos/FreeRTOS.h>
#include <freertos/task.h>
#include <mbedtls/md5.h>
#include <mbedtls/sha256.h>
#include <stdlib.h>

static const char *NVS_OTA_NS     = "locker_ota";
static const char *NVS_PENDING_K  = "pending_ver";

static String s_state      = "IDLE";
static String s_last_error = "";
static volatile bool s_busy    = false;
static volatile bool s_pending = false;

static String s_req_url;
static String s_req_ver;
static String s_req_checksum;
static String s_req_alg;

static volatile bool s_web_reboot_pending = false;
static uint32_t      s_web_reboot_at_ms   = 0;
static bool          s_web_upload_ok      = false;
static String        s_web_upload_err     = "";

static const char UPDATE_HTML[] PROGMEM = R"rawliteral(<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>LOCKER_CAM OTA Update</title>
<style>
  body{font-family:system-ui,Arial,sans-serif;max-width:520px;margin:28px auto;padding:0 16px;color:#1e293b}
  .card{border:1px solid #cbd5e1;border-radius:10px;padding:18px;background:#f8fafc}
  h2{margin:0 0 12px;font-size:20px}
  .meta{font-size:14px;color:#475569;margin-bottom:14px}
  input[type=file]{margin:10px 0 14px;width:100%}
  button{background:#2563eb;color:#fff;border:0;border-radius:6px;padding:10px 16px;font-weight:600;cursor:pointer}
  button:disabled{background:#94a3b8;cursor:not-allowed}
  .bar-wrap{width:100%;height:14px;background:#e2e8f0;border-radius:7px;overflow:hidden;margin-top:14px}
  .bar{height:100%;width:0;background:#16a34a;transition:width .15s}
  #status{margin-top:10px;font-size:14px;font-weight:600}
  a{color:#2563eb;text-decoration:none;display:inline-block;margin-top:14px;font-size:14px}
</style>
</head>
<body>
<div class="card">
  <h2>Cập nhật Firmware LOCKER_CAM (OTA)</h2>
  <div class="meta">Phiên bản hiện tại: <b>%VER%</b> | Trạng thái OTA: <b>%STATE%</b></div>
  <form id="f">
    <input type="file" id="bin" name="firmware" accept=".bin" required>
    <button type="submit" id="btn">Tải lên & Nạp Firmware</button>
  </form>
  <div class="bar-wrap"><div class="bar" id="bar"></div></div>
  <div id="status"></div>
  <a href="/">&larr; Quay lại trang chính</a>
</div>
<script>
const f=document.getElementById('f'),btn=document.getElementById('btn'),bar=document.getElementById('bar'),st=document.getElementById('status');
f.onsubmit=function(e){
  e.preventDefault();
  const file=document.getElementById('bin').files[0];
  if(!file)return;
  btn.disabled=true;
  st.textContent='Đang tải lên 0%...';
  const fd=new FormData();
  fd.append('firmware',file,file.name);
  const xhr=new XMLHttpRequest();
  xhr.open('POST','/update',true);
  xhr.upload.onprogress=function(ev){
    if(ev.lengthComputable){
      const p=Math.round(ev.loaded*100/ev.total);
      bar.style.width=p+'%';
      st.textContent='Đang tải lên '+p+'%...';
    }
  };
  xhr.onload=function(){
    try{
      const r=JSON.parse(xhr.responseText);
      st.textContent=r.msg||(xhr.status===200?'Thành công, đang khởi động lại...':'Lỗi OTA');
    }catch(_){
      st.textContent=xhr.status===200?'Thành công, đang khởi động lại...':'Lỗi HTTP '+xhr.status;
    }
    if(xhr.status!==200)btn.disabled=false;
  };
  xhr.onerror=function(){st.textContent='Lỗi kết nối tới CAM';btn.disabled=false;};
  xhr.send(fd);
};
</script>
</body>
</html>)rawliteral";

static String bytes_to_hex(const uint8_t *buf, size_t len) {
  static const char kHexChars[] = "0123456789abcdef";
  String out;
  out.reserve(len * 2);
  for (size_t i = 0; i < len; ++i) {
    out += kHexChars[(buf[i] >> 4) & 0x0F];
    out += kHexChars[buf[i] & 0x0F];
  }
  return out;
}

static void report_ota(const char *state, const char *target_ver, const char *err_msg) {
  s_state = state;
  s_last_error = err_msg ? err_msg : "";
  mqtt_link_publish_ota_state(state, target_ver ? target_ver : "", err_msg ? err_msg : "");
}

void ota_init() {
  esp_ota_mark_app_valid_cancel_rollback();

  Preferences prefs;
  if (prefs.begin(NVS_OTA_NS, false)) {
    String pending_ver = prefs.getString(NVS_PENDING_K, "");
    if (pending_ver.length() > 0) {
      s_state = "UPDATED";
      prefs.remove(NVS_PENDING_K);
      Serial.printf("[OTA] Boot verified after OTA -> running %s (target=%s)\n",
                    CAM_FW_VERSION, pending_ver.c_str());
    } else {
      s_state = "IDLE";
    }
    prefs.end();
  } else {
    s_state = "IDLE";
  }
}

bool ota_start_http(const String &url, const String &target_ver, const String &checksum, const String &checksum_alg) {
  if (s_busy || url.isEmpty()) {
    return false;
  }
  s_req_url      = url;
  s_req_ver      = target_ver;
  s_req_checksum = checksum;
  s_req_checksum.trim();
  s_req_alg      = checksum_alg;
  s_req_alg.trim();
  s_last_error   = "";
  s_busy         = true;
  s_pending      = true;
  return true;
}

bool ota_is_busy() { return s_busy; }
const char *ota_get_state() { return s_state.c_str(); }
const char *ota_get_last_error() { return s_last_error.c_str(); }

static void execute_http_ota() {
  const String url      = s_req_url;
  const String ver      = s_req_ver;
  const String checksum = s_req_checksum;
  String alg            = s_req_alg;
  alg.toUpperCase();

  report_ota("DOWNLOADING", ver.c_str(), "");
  Serial.printf("[OTA] Downloading %s (ver=%s)\n", url.c_str(), ver.c_str());

  if (WiFi.status() != WL_CONNECTED) {
    report_ota("FAILED", ver.c_str(), "wifi disconnected");
    s_busy = false;
    return;
  }

  HTTPClient http;
  http.setFollowRedirects(HTTPC_STRICT_FOLLOW_REDIRECTS);
  http.setTimeout(15000);
  if (!http.begin(url)) {
    report_ota("FAILED", ver.c_str(), "http begin failed");
    s_busy = false;
    return;
  }

  const int code = http.GET();
  if (code != HTTP_CODE_OK) {
    char msg[48];
    snprintf(msg, sizeof(msg), "http status %d", code);
    http.end();
    report_ota("FAILED", ver.c_str(), msg);
    s_busy = false;
    return;
  }

  const int content_len = http.getSize();
  const size_t update_size = (content_len > 0) ? static_cast<size_t>(content_len) : UPDATE_SIZE_UNKNOWN;
  if (!Update.begin(update_size, U_FLASH)) {
    String err = Update.errorString();
    http.end();
    report_ota("FAILED", ver.c_str(), err.c_str());
    s_busy = false;
    return;
  }

  uint8_t *buf = static_cast<uint8_t *>(malloc(2048));
  if (!buf) {
    Update.abort();
    http.end();
    report_ota("FAILED", ver.c_str(), "oom");
    s_busy = false;
    return;
  }

  const bool check_hash = checksum.length() > 0;
  const bool use_md5    = check_hash && (alg == "MD5" || (alg.length() == 0 && checksum.length() == 32));
  const bool use_sha256 = check_hash && !use_md5;

  mbedtls_md5_context md5_ctx;
  mbedtls_sha256_context sha_ctx;
  if (use_md5) {
    mbedtls_md5_init(&md5_ctx);
    mbedtls_md5_starts_ret(&md5_ctx);
  } else if (use_sha256) {
    mbedtls_sha256_init(&sha_ctx);
    mbedtls_sha256_starts_ret(&sha_ctx, 0);
  }

  WiFiClient *stream = http.getStreamPtr();
  int remaining = content_len;
  bool write_ok = true;
  uint32_t last_data_ms = millis();

  while (http.connected() && (remaining > 0 || content_len == -1)) {
    const size_t avail = stream->available();
    if (avail > 0) {
      const size_t to_read = avail > 2048 ? 2048 : avail;
      const int n = stream->readBytes(buf, to_read);
      if (n > 0) {
        last_data_ms = millis();
        if (Update.write(buf, static_cast<size_t>(n)) != static_cast<size_t>(n)) {
          write_ok = false;
          break;
        }
        if (use_md5) mbedtls_md5_update_ret(&md5_ctx, buf, static_cast<size_t>(n));
        if (use_sha256) mbedtls_sha256_update_ret(&sha_ctx, buf, static_cast<size_t>(n));
        if (remaining > 0) remaining -= n;
      }
    } else {
      if (millis() - last_data_ms > 15000) {
        write_ok = false;
        break;
      }
      vTaskDelay(1);
    }
    vTaskDelay(1);
  }

  free(buf);
  http.end();

  if (!write_ok || (content_len > 0 && remaining != 0)) {
    if (use_md5) mbedtls_md5_free(&md5_ctx);
    if (use_sha256) mbedtls_sha256_free(&sha_ctx);
    Update.abort();
    report_ota("FAILED", ver.c_str(), "stream incomplete");
    s_busy = false;
    return;
  }

  report_ota("DOWNLOADED", ver.c_str(), "");

  if (check_hash) {
    String actual;
    if (use_md5) {
      uint8_t digest[16];
      mbedtls_md5_finish_ret(&md5_ctx, digest);
      mbedtls_md5_free(&md5_ctx);
      actual = bytes_to_hex(digest, sizeof(digest));
    } else {
      uint8_t digest[32];
      mbedtls_sha256_finish_ret(&sha_ctx, digest);
      mbedtls_sha256_free(&sha_ctx);
      actual = bytes_to_hex(digest, sizeof(digest));
    }
    if (!actual.equalsIgnoreCase(checksum)) {
      Update.abort();
      Serial.printf("[OTA] Checksum mismatch: expected=%s actual=%s\n", checksum.c_str(), actual.c_str());
      report_ota("FAILED", ver.c_str(), "checksum mismatch");
      s_busy = false;
      return;
    }
  }

  if (!Update.end(true)) {
    String err = Update.errorString();
    report_ota("FAILED", ver.c_str(), err.c_str());
    s_busy = false;
    return;
  }

  report_ota("VERIFIED", ver.c_str(), "");

  Preferences prefs;
  if (prefs.begin(NVS_OTA_NS, false)) {
    prefs.putString(NVS_PENDING_K, ver.length() > 0 ? ver : String(CAM_FW_VERSION));
    prefs.end();
  }

  report_ota("UPDATING", ver.c_str(), "");
  vTaskDelay(pdMS_TO_TICKS(500));
  ESP.restart();
}

void ota_loop() {
  if (s_web_reboot_pending && static_cast<int32_t>(millis() - s_web_reboot_at_ms) >= 0) {
    s_web_reboot_pending = false;
    ESP.restart();
  }
  if (!s_pending) return;
  s_pending = false;
  execute_http_ota();
}

void ota_register_web_routes(WebServer &server) {
  server.on("/update", HTTP_GET, [&server]() {
    String html = FPSTR(UPDATE_HTML);
    html.replace("%VER%", CAM_FW_VERSION);
    html.replace("%STATE%", s_state);
    server.send(200, "text/html", html);
  });

  server.on(
      "/update", HTTP_POST,
      [&server]() {
        if (s_web_upload_ok) {
          server.send(200, "application/json",
                      "{\"ok\":true,\"msg\":\"Nạp OTA thành công! Đang khởi động lại...\"}");
          s_web_reboot_pending = true;
          s_web_reboot_at_ms   = millis() + 800;
        } else {
          String err = s_web_upload_err.length() ? s_web_upload_err : String("OTA failed");
          err.replace("\"", "'");
          server.send(500, "application/json", String("{\"ok\":false,\"msg\":\"") + err + "\"}");
        }
      },
      [&server]() {
        HTTPUpload &upload = server.upload();
        if (upload.status == UPLOAD_FILE_START) {
          s_web_upload_ok  = false;
          s_web_upload_err = "";
          if (s_busy) {
            s_web_upload_err = "OTA dang ban";
            return;
          }
          s_busy = true;
          Serial.printf("[OTA-WEB] Start upload: %s\n", upload.filename.c_str());
          if (!Update.begin(UPDATE_SIZE_UNKNOWN, U_FLASH)) {
            s_web_upload_err = Update.errorString();
            s_busy = false;
          }
        } else if (upload.status == UPLOAD_FILE_WRITE) {
          if (s_web_upload_err.isEmpty() && Update.write(upload.buf, upload.currentSize) != upload.currentSize) {
            s_web_upload_err = Update.errorString();
          }
        } else if (upload.status == UPLOAD_FILE_END) {
          if (s_web_upload_err.isEmpty()) {
            if (Update.end(true)) {
              s_web_upload_ok = true;
              Preferences prefs;
              if (prefs.begin(NVS_OTA_NS, false)) {
                prefs.putString(NVS_PENDING_K, "web");
                prefs.end();
              }
              Serial.printf("[OTA-WEB] Success (%u bytes)\n", (unsigned)upload.totalSize);
            } else {
              s_web_upload_err = Update.errorString();
            }
          } else {
            Update.abort();
          }
          s_busy = false;
        } else if (upload.status == UPLOAD_FILE_ABORTED) {
          Update.abort();
          s_web_upload_err = "Upload aborted";
          s_busy = false;
        }
      });
}
