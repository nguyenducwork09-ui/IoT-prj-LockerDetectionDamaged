// OTA qua Local Webserver /update (TV2)
#include "ota.h"

#include <Preferences.h>
#include <Update.h>
#include <esp_ota_ops.h>

static const char *NVS_OTA_NS     = "locker_ota";
static const char *NVS_PENDING_K  = "pending_ver";

static String s_state      = "IDLE";
static String s_last_error = "";
static volatile bool s_busy = false;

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

bool ota_is_busy() { return s_busy; }
const char *ota_get_state() { return s_state.c_str(); }
const char *ota_get_last_error() { return s_last_error.c_str(); }

void ota_loop() {
  if (s_web_reboot_pending && static_cast<int32_t>(millis() - s_web_reboot_at_ms) >= 0) {
    s_web_reboot_pending = false;
    ESP.restart();
  }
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
