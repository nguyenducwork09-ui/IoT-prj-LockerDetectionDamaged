// Webserver cục bộ trên LOCKER_CAM: /, /capture, /roi, /dataset, /wifi (TV1)
#include "web_server.h"
#include "bay_fsm.h"
#include "espnow_link.h"
#include "camera.h"
#include "mqtt_link.h"
#include "ota.h"
#include "tinyml.h"

#include <Arduino.h>
#include <ArduinoJson.h>
#include <img_converters.h>
#include <Preferences.h>
#include <WebServer.h>
#include <WiFi.h>

static const char *NVS_NS = "locker_cam";
static WebServer s_server(80);
static bool s_pending_restart = false;
static uint32_t s_restart_at_ms = 0;

bool wifi_load_credentials(String &ssid, String &pass) {
  Preferences prefs;
  if (!prefs.begin(NVS_NS, true)) {
    ssid = "";
    pass = "";
    return false;
  }
  ssid = prefs.getString("wifi_ssid", "");
  pass = prefs.getString("wifi_pass", "");
  prefs.end();
  return ssid.length() > 0;
}

void wifi_save_credentials(const String &ssid, const String &pass) {
  Preferences prefs;
  if (!prefs.begin(NVS_NS, false)) return;
  prefs.putString("wifi_ssid", ssid);
  prefs.putString("wifi_pass", pass);
  prefs.end();
}

void wifi_clear_credentials() {
  Preferences prefs;
  if (!prefs.begin(NVS_NS, false)) return;
  prefs.remove("wifi_ssid");
  prefs.remove("wifi_pass");
  prefs.end();
}

static const char INDEX_HTML[] PROGMEM = R"HTML(<!doctype html>
<html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>LOCKER_CAM</title>
<style>
  body{font-family:system-ui,sans-serif;max-width:860px;margin:20px auto;padding:0 12px;background:#111;color:#eee}
  a.btn,button{display:inline-block;padding:8px 14px;margin:4px 4px 4px 0;background:#2563eb;color:#fff;text-decoration:none;border:0;border-radius:6px;cursor:pointer}
  img{max-width:100%;border:1px solid #333;border-radius:6px;background:#000}
  .meta{color:#9ca3af;font-size:14px;margin-bottom:12px}
</style></head><body>
<h2>LOCKER_CAM — ESP32-S3-WROOM</h2>
<div class="meta" id="info">Đang tải thông tin...</div>
<div>
  <a class="btn" href="/roi">Căn khung ROI (/roi)</a>
  <a class="btn" href="/dataset">Xem thử ROI (/dataset)</a>
  <a class="btn" href="/wifi">Cấu hình Wi-Fi (/wifi)</a>
  <a class="btn" href="/mqtt">Cấu hình MQTT (/mqtt)</a>
  <a class="btn" href="/capture" target="_blank">Ảnh gốc (/capture)</a>
  <a class="btn" href="/capture?roi=1" target="_blank">Ảnh ROI (/capture?roi=1)</a>
  <a class="btn" href="/espnow" target="_blank">Trạng thái ESP-NOW (/espnow)</a>
  <button onclick="refreshImg()">Chụp lại</button>
</div>
<div style="margin-top:8px;padding:8px;border:1px solid #333;border-radius:6px;background:#18181b">
  <div class="meta" style="margin-bottom:6px">Bảng test nhanh Phần cứng & FSM (ESP-NOW -> YoloUNO):</div>
  <button onclick="fsmAct('reserve',0)">1. Mở gửi hàng (Thường)</button>
  <button onclick="fsmAct('reserve',1)">1b. Mở gửi hàng (Dễ vỡ)</button>
  <button onclick="fsmAct('ai_ok',0)">2a. Giả lập AI: BOX_OK</button>
  <button onclick="fsmAct('ai_dmg',0)">2b. Giả lập AI: BOX_DAMAGED</button>
  <button onclick="fsmAct('qr_ok',0)">2c. Giả lập QR: hợp lệ</button>
  <button onclick="fsmAct('qr_bad',0)">2d. Giả lập QR: sai</button>
  <button onclick="fsmAct('unlock',0)">3. Mở lấy hàng (OTP đúng)</button>
  <button onclick="fsmAct('reset',0)" style="background:#dc2626">Reset về EMPTY</button>
</div>
<p><img id="preview" src="/capture" alt="preview"></p>
<script>
function refreshImg(){document.getElementById('preview').src='/capture?t='+Date.now();}
function loadInfo(){
  fetch('/status').then(r=>r.json()).then(d=>{
    document.getElementById('info').textContent =
      `FSM: ${d.fsm_state} (fragile=${d.fragile}, warn=${d.damaged_warning}) | MQTT: ${d.mqtt_connected?'OK ('+d.mqtt_host+')':'OFF'} | IP: ${d.ip} | PSRAM: ${(d.psram_free/1048576).toFixed(2)} MB | Khung: ${d.w}x${d.h} | ROI: (${d.roi.x},${d.roi.y},${d.roi.w},${d.roi.h})`;
  });
}
function fsmAct(act,fragile){
  fetch(`/fsm?action=${act}&fragile=${fragile}`,{method:'POST'}).then(r=>r.json()).then(()=>loadInfo());
}
loadInfo();
setInterval(loadInfo, 2000);
</script></body></html>)HTML";

static const char ROI_HTML[] PROGMEM = R"HTML(<!doctype html>
<html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Căn khung ROI</title>
<style>
  body{font-family:system-ui,sans-serif;max-width:900px;margin:20px auto;padding:0 12px;background:#111;color:#eee}
  button,a{padding:8px 14px;margin:4px 6px 8px 0;background:#2563eb;color:#fff;border:0;border-radius:6px;cursor:pointer;text-decoration:none;display:inline-block}
  button.sec{background:#4b5563}
  canvas{border:1px solid #444;max-width:100%;cursor:crosshair;touch-action:none}
</style></head><body>
<h2>Kéo chuột chọn vùng lòng tủ (ROI)</h2>
<div>
  <button onclick="reloadImg()">Tải ảnh mới</button>
  <button onclick="saveRoi()">Lưu ROI vào NVS</button>
  <button class="sec" onclick="resetRoi()">Đặt lại toàn khung</button>
  <a class="sec" href="/dataset">Xem ảnh đã cắt (/dataset)</a>
  <a class="sec" href="/">Trang chủ</a>
</div>
<p id="coords">ROI: ...</p>
<canvas id="cv"></canvas>
<script>
const cv = document.getElementById('cv'), ctx = cv.getContext('2d');
let img = new Image(), roi = {x:0,y:0,w:800,h:600}, drag=false, sx=0, sy=0;

function draw(){
  if(!img.width) return;
  ctx.drawImage(img, 0, 0);
  ctx.strokeStyle = '#22c55e'; ctx.lineWidth = 3;
  ctx.strokeRect(roi.x, roi.y, roi.w, roi.h);
  document.getElementById('coords').textContent = `ROI: x=${roi.x}, y=${roi.y}, w=${roi.w}, h=${roi.h}`;
}
function reloadImg(){
  img.onload = ()=>{ cv.width = img.width; cv.height = img.height; draw(); };
  img.src = '/capture?t=' + Date.now();
}
function pos(e){
  const r = cv.getBoundingClientRect(), t = e.touches ? e.touches[0] : e;
  return { x: Math.round((t.clientX - r.left) * cv.width / r.width),
           y: Math.round((t.clientY - r.top) * cv.height / r.height) };
}
cv.addEventListener('pointerdown', e=>{ drag=true; const p=pos(e); sx=p.x; sy=p.y; });
cv.addEventListener('pointermove', e=>{
  if(!drag) return;
  const p=pos(e);
  roi = { x: Math.min(sx,p.x), y: Math.min(sy,p.y), w: Math.abs(p.x-sx), h: Math.abs(p.y-sy) };
  draw();
});
window.addEventListener('pointerup', ()=>{ drag=false; });

function saveRoi(){
  const body = `x=${roi.x}&y=${roi.y}&w=${roi.w}&h=${roi.h}`;
  fetch('/roi', {method:'POST', headers:{'Content-Type':'application/x-www-form-urlencoded'}, body})
    .then(r=>r.json()).then(d=>{ roi=d.roi; draw(); alert('Đã lưu ROI!'); });
}
function resetRoi(){
  fetch('/roi?reset=1', {method:'POST'}).then(r=>r.json()).then(d=>{ roi=d.roi; draw(); });
}
fetch('/status').then(r=>r.json()).then(d=>{ roi = d.roi; reloadImg(); });
</script></body></html>)HTML";

static const char DATASET_HTML[] PROGMEM = R"HTML(<!doctype html>
<html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Dataset Preview</title>
<style>
  body{font-family:system-ui,sans-serif;max-width:860px;margin:20px auto;padding:0 12px;background:#111;color:#eee}
  button,a{padding:8px 14px;margin:4px 6px 8px 0;background:#2563eb;color:#fff;border:0;border-radius:6px;cursor:pointer;text-decoration:none;display:inline-block}
  img{max-width:100%;border:1px solid #333;border-radius:6px}
</style></head><body>
<h2>Ảnh cắt theo ROI (/capture?roi=1)</h2>
<div>
  <button onclick="tick()">Chụp thử</button>
  <button onclick="toggleAuto(this)">Bật live (1 fps)</button>
  <a href="/roi">Chỉnh ROI</a>
  <a href="/">Trang chủ</a>
</div>
<p>Chạy script trên PC để lưu hàng loạt vào <code>dataset/</code>:<br>
<code>python gateway/tools/collect_dataset.py --ip <span id="ip"></span></code></p>
<p><img id="img" src="/capture?roi=1" alt="roi"></p>
<script>
document.getElementById('ip').textContent = location.hostname;
let timer = null;
function tick(){ document.getElementById('img').src = '/capture?roi=1&t=' + Date.now(); }
function toggleAuto(btn){
  if(timer){ clearInterval(timer); timer=null; btn.textContent='Bật live (1 fps)'; }
  else { tick(); timer=setInterval(tick, 1000); btn.textContent='Tắt live'; }
}
</script></body></html>)HTML";

static const char WIFI_HTML[] PROGMEM = R"HTML(<!doctype html>
<html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Cấu hình Wi-Fi — LOCKER_CAM</title>
<style>
  body{font-family:system-ui,sans-serif;max-width:560px;margin:20px auto;padding:0 12px;background:#111;color:#eee}
  label{display:block;margin-top:12px;font-size:14px;color:#cbd5e1}
  input{width:100%;box-sizing:border-box;padding:9px 10px;margin-top:4px;background:#1f2937;color:#fff;border:1px solid #374151;border-radius:6px}
  button,a.btn{display:inline-block;padding:8px 14px;margin:10px 6px 4px 0;background:#2563eb;color:#fff;text-decoration:none;border:0;border-radius:6px;cursor:pointer;font-size:14px}
  button.sec,a.sec{background:#4b5563}
  button.danger{background:#dc2626}
  .list{margin-top:10px;border:1px solid #333;border-radius:6px;overflow:hidden}
  .net{padding:8px 10px;border-bottom:1px solid #222;cursor:pointer;display:flex;justify-content:space-between;background:#18181b}
  .net:hover{background:#27272a}
  .net:last-child{border-bottom:0}
  .msg{margin-top:12px;padding:10px;border-radius:6px;background:#1e293b;display:none}
</style></head><body>
<h2>Cấu hình Wi-Fi LAN cho LOCKER_CAM</h2>
<p id="cur" style="color:#9ca3af;font-size:14px">Đang kiểm tra...</p>
<div>
  <button type="button" onclick="scanWifi()">Quét mạng Wi-Fi</button>
  <a class="btn sec" href="/">Trang chủ</a>
</div>
<div id="nets" class="list" style="display:none"></div>
<form onsubmit="saveWifi(event)">
  <label>Tên Wi-Fi (SSID)
    <input id="ssid" name="ssid" required placeholder="Nhập hoặc chọn mạng ở trên">
  </label>
  <label>Mật khẩu Wi-Fi
    <input id="pass" name="pass" type="password" placeholder="Để trống nếu Wi-Fi mở">
  </label>
  <div>
    <button type="submit">Lưu & Kết nối lại</button>
    <button type="button" class="danger" onclick="resetWifi()">Xóa Wi-Fi (về AP)</button>
  </div>
</form>
<div id="msg" class="msg"></div>
<script>
function showMsg(t){ const m=document.getElementById('msg'); m.textContent=t; m.style.display='block'; }
fetch('/status').then(r=>r.json()).then(d=>{
  document.getElementById('cur').textContent =
    `Chế độ: ${d.wifi_mode} | IP: ${d.ip}` + (d.saved_ssid ? ` | SSID đã lưu: ${d.saved_ssid}` : ' | Chưa lưu SSID');
  if(d.saved_ssid) document.getElementById('ssid').value = d.saved_ssid;
});
function scanWifi(){
  const box=document.getElementById('nets');
  box.style.display='block'; box.innerHTML='<div class="net">Đang quét...</div>';
  fetch('/wifi/scan').then(r=>r.json()).then(list=>{
    if(!list.length){ box.innerHTML='<div class="net">Không tìm thấy mạng nào</div>'; return; }
    box.innerHTML='';
    list.forEach(n=>{
      const el=document.createElement('div'); el.className='net';
      el.innerHTML=`<span>${n.ssid} ${n.secure?'🔒':''}</span><span style="color:#9ca3af">${n.rssi} dBm</span>`;
      el.onclick=()=>{ document.getElementById('ssid').value=n.ssid; document.getElementById('pass').focus(); };
      box.appendChild(el);
    });
  }).catch(()=>{ box.innerHTML='<div class="net">Lỗi quét Wi-Fi</div>'; });
}
function saveWifi(e){
  e.preventDefault();
  const ssid=document.getElementById('ssid').value.trim();
  const pass=document.getElementById('pass').value;
  const body=`ssid=${encodeURIComponent(ssid)}&pass=${encodeURIComponent(pass)}`;
  fetch('/wifi', {method:'POST', headers:{'Content-Type':'application/x-www-form-urlencoded'}, body})
    .then(r=>r.json()).then(d=>showMsg(d.msg || 'Đã lưu, CAM đang khởi động lại...'));
}
function resetWifi(){
  fetch('/wifi?reset=1', {method:'POST'}).then(r=>r.json()).then(d=>showMsg(d.msg || 'Đã xóa, CAM đang về chế độ AP...'));
}
</script></body></html>)HTML";

static const char MQTT_HTML[] PROGMEM = R"HTML(<!doctype html>
<html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Cấu hình MQTT — LOCKER_CAM</title>
<style>
  body{font-family:system-ui,sans-serif;max-width:560px;margin:20px auto;padding:0 12px;background:#111;color:#eee}
  label{display:block;margin-top:12px;font-size:14px;color:#cbd5e1}
  input{width:100%;box-sizing:border-box;padding:9px 10px;margin-top:4px;background:#1f2937;color:#fff;border:1px solid #374151;border-radius:6px}
  button,a.btn{display:inline-block;padding:8px 14px;margin:12px 6px 4px 0;background:#2563eb;color:#fff;text-decoration:none;border:0;border-radius:6px;cursor:pointer;font-size:14px}
  a.sec{background:#4b5563}
  button.danger{background:#dc2626}
  .msg{margin-top:12px;padding:10px;border-radius:6px;background:#1e293b;display:none}
</style></head><body>
<h2>Cấu hình MQTT LAN (PC Gateway)</h2>
<p id="cur" style="color:#9ca3af;font-size:14px">Đang kiểm tra...</p>
<div><a class="btn sec" href="/">Trang chủ</a></div>
<form onsubmit="saveMqtt(event)">
  <label>IP / Host Mosquitto trên Laptop
    <input id="host" required placeholder="vd: 10.42.183.104">
  </label>
  <label>Cổng (Port)
    <input id="port" type="number" value="1883" required>
  </label>
  <label>Username
    <input id="user" placeholder="vd: locker (để trống nếu không xác thực)">
  </label>
  <label>Password
    <input id="pass" type="password" placeholder="Nhập mật khẩu mới (để trống nếu giữ/không dùng)">
  </label>
  <div>
    <button type="submit">Lưu & Kết nối MQTT</button>
    <button type="button" class="danger" onclick="clearMqtt()">Xóa cấu hình MQTT</button>
  </div>
</form>
<div id="msg" class="msg"></div>
<script>
function showMsg(t){ const m=document.getElementById('msg'); m.textContent=t; m.style.display='block'; }
function loadMqtt(){
  fetch('/mqtt/config').then(r=>r.json()).then(d=>{
    document.getElementById('cur').textContent =
      `Trạng thái: ${d.connected ? 'ĐÃ KẾT NỐI' : 'Chưa kết nối'} | Broker: ${d.host || '(chưa đặt)'}:${d.port}`;
    if(d.host) document.getElementById('host').value = d.host;
    if(d.port) document.getElementById('port').value = d.port;
    if(d.user) document.getElementById('user').value = d.user;
  });
}
function saveMqtt(e){
  e.preventDefault();
  const body = `host=${encodeURIComponent(document.getElementById('host').value.trim())}`
    + `&port=${encodeURIComponent(document.getElementById('port').value)}`
    + `&user=${encodeURIComponent(document.getElementById('user').value.trim())}`
    + `&pass=${encodeURIComponent(document.getElementById('pass').value)}`;
  fetch('/mqtt',{method:'POST',headers:{'Content-Type':'application/x-www-form-urlencoded'},body})
    .then(r=>r.json()).then(d=>{ showMsg(d.msg); setTimeout(loadMqtt, 1500); });
}
function clearMqtt(){
  fetch('/mqtt?reset=1',{method:'POST'}).then(r=>r.json()).then(d=>{ showMsg(d.msg); loadMqtt(); });
}
loadMqtt();
</script></body></html>)HTML";

static void handle_root() {
  s_server.send_P(200, "text/html", INDEX_HTML);
}

static void handle_status() {
  RoiRect r;
  camera_get_roi(&r);
  const bool sta_ok = (WiFi.status() == WL_CONNECTED);
  String ip = sta_ok ? WiFi.localIP().toString() : WiFi.softAPIP().toString();
  String saved_ssid, saved_pass;
  wifi_load_credentials(saved_ssid, saved_pass);

  FsmSnapshot fsm = bay_fsm_get_snapshot();

  MqttConfig mcfg;
  mqtt_load_config(mcfg);

  JsonDocument doc;
  doc["cam_ready"] = camera_is_ready();
  doc["ip"] = ip;
  doc["wifi_mode"] = sta_ok ? "STA" : "AP";
  doc["saved_ssid"] = saved_ssid;
  doc["mqtt_connected"] = mqtt_link_connected();
  doc["mqtt_host"] = mcfg.host;
  doc["fsm_state"] = bay_fsm_state_name(fsm.state);
  doc["qr_status"] = bay_fsm_qr_status_name(fsm.qr_status);
  doc["box_class"] = bay_fsm_box_class_name(fsm.last_box_class);
  doc["box_conf"] = fsm.last_box_conf;
  doc["tinyml_ready"] = tinyml_ready();
  doc["fragile"] = fsm.fragile;
  doc["damaged_warning"] = fsm.damaged_warning;
  doc["psram_free"] = static_cast<unsigned>(ESP.getFreePsram());
  doc["w"] = camera_frame_width();
  doc["h"] = camera_frame_height();
  JsonObject roi = doc["roi"].to<JsonObject>();
  roi["x"] = r.x;
  roi["y"] = r.y;
  roi["w"] = r.w;
  roi["h"] = r.h;

  String out;
  serializeJson(doc, out);
  s_server.send(200, "application/json", out);
}

static void send_all(WiFiClient &client, const uint8_t *buf, size_t len) {
  size_t sent = 0;
  uint32_t last_progress_ms = millis();
  while (sent < len && client.connected()) {
    size_t chunk = len - sent;
    if (chunk > 1360) chunk = 1360;
    size_t n = client.write(buf + sent, chunk);
    if (n > 0) {
      sent += n;
      last_progress_ms = millis();
      if (sent < len) vTaskDelay(pdMS_TO_TICKS(5));
    } else {
      if (millis() - last_progress_ms > 3000) break;
      vTaskDelay(1);
    }
  }
}

static void handle_capture() {
  if (!camera_is_ready()) {
    s_server.send(503, "text/plain", "Camera not ready");
    return;
  }
  bool use_roi = s_server.hasArg("roi") && s_server.arg("roi") == "1";
  uint8_t *jpg_buf = nullptr;
  size_t   jpg_len = 0;
  if (!camera_capture_jpeg(use_roi, &jpg_buf, &jpg_len) || !jpg_buf || jpg_len == 0) {
    if (jpg_buf) free(jpg_buf);
    s_server.send(500, "text/plain", "Capture failed");
    return;
  }

  s_server.sendHeader("Cache-Control", "no-store, no-cache, must-revalidate");
  s_server.setContentLength(jpg_len);
  s_server.send(200, "image/jpeg", "");
  WiFiClient client = s_server.client();
  send_all(client, jpg_buf, jpg_len);
  free(jpg_buf);
}

static void handle_roi_get() {
  s_server.send_P(200, "text/html", ROI_HTML);
}

static void handle_roi_post() {
  if (s_server.hasArg("reset") && s_server.arg("reset") == "1") {
    camera_reset_roi();
  } else {
    RoiRect r;
    camera_get_roi(&r);
    if (s_server.hasArg("x")) r.x = s_server.arg("x").toInt();
    if (s_server.hasArg("y")) r.y = s_server.arg("y").toInt();
    if (s_server.hasArg("w")) r.w = s_server.arg("w").toInt();
    if (s_server.hasArg("h")) r.h = s_server.arg("h").toInt();
    camera_set_roi(r);
  }
  tinyml_on_roi_changed();  // ảnh nền TinyML chụp theo ROI cũ -> xóa, cần POST /calib lại
  RoiRect saved;
  camera_get_roi(&saved);
  char buf[128];
  snprintf(buf, sizeof(buf),
           "{\"ok\":true,\"roi\":{\"x\":%d,\"y\":%d,\"w\":%d,\"h\":%d}}",
           saved.x, saved.y, saved.w, saved.h);
  s_server.send(200, "application/json", buf);
}

static void handle_dataset() {
  s_server.send_P(200, "text/html", DATASET_HTML);
}

static void handle_wifi_get() {
  s_server.send_P(200, "text/html", WIFI_HTML);
}

static void handle_wifi_scan() {
  int n = WiFi.scanNetworks();
  JsonDocument doc;
  JsonArray arr = doc.to<JsonArray>();
  for (int i = 0; i < n; ++i) {
    String ssid = WiFi.SSID(i);
    if (ssid.length() == 0) continue;
    JsonObject obj = arr.add<JsonObject>();
    obj["ssid"] = ssid;
    obj["rssi"] = WiFi.RSSI(i);
    obj["secure"] = (WiFi.encryptionType(i) != WIFI_AUTH_OPEN);
  }
  WiFi.scanDelete();
  String out;
  serializeJson(doc, out);
  s_server.send(200, "application/json", out);
}

static void handle_wifi_post() {
  if (s_server.hasArg("reset") && s_server.arg("reset") == "1") {
    wifi_clear_credentials();
    s_server.send(200, "application/json",
                  "{\"ok\":true,\"msg\":\"Đã xóa Wi-Fi trong NVS. CAM đang khởi động lại về AP LOCKER_CAM_SETUP...\"}");
    s_pending_restart = true;
    s_restart_at_ms = millis() + 800;
    return;
  }

  String ssid = s_server.hasArg("ssid") ? s_server.arg("ssid") : "";
  String pass = s_server.hasArg("pass") ? s_server.arg("pass") : "";
  ssid.trim();
  if (ssid.length() == 0) {
    s_server.send(400, "application/json", "{\"ok\":false,\"msg\":\"Thiếu tên Wi-Fi (SSID)\"}");
    return;
  }

  wifi_save_credentials(ssid, pass);
  s_server.send(200, "application/json",
                "{\"ok\":true,\"msg\":\"Đã lưu Wi-Fi! CAM đang khởi động lại để kết nối (nếu lỗi sẽ phát lại AP LOCKER_CAM_SETUP)...\"}");
  s_pending_restart = true;
  s_restart_at_ms = millis() + 800;
}

// --- Kiểm tra liên kết ESP-NOW (GET /espnow, POST /espnow/latch?open=0|1) ---
static void handle_espnow_get() {
  node_pkt_t st = {};
  const bool has = espnow_link_get_last_status(&st);
  const EspNowStats ss = espnow_link_get_stats();

  JsonDocument doc;
  doc["ready"] = espnow_link_ready();
  doc["channel"] = WiFi.channel();
  doc["node_alive"] = espnow_link_node_alive();
  doc["node_age_ms"] = espnow_link_node_age_ms();
  if (has) {
    JsonObject n = doc["node"].to<JsonObject>();
    n["present"] = st.present;
    n["ir"] = st.ir_state;
    n["height_mm"] = st.height_mm;
    n["latch_pos"] = st.latch_pos;
  }
  JsonObject s = doc["stats"].to<JsonObject>();
  s["rx_ok"] = ss.rx_ok;
  s["rx_bad"] = ss.rx_bad;
  s["tx_ok"] = ss.tx_ok;
  s["tx_fail"] = ss.tx_fail;
  s["retries"] = ss.retries;
  s["rtt_ms"] = ss.last_rtt_us / 1000.0f;
  s["avg_rtt_ms"] = ss.avg_rtt_us / 1000.0f;

  String out;
  serializeJson(doc, out);
  s_server.send(200, "application/json", out);
}

static void handle_espnow_latch() {
  const bool open = s_server.hasArg("open") && s_server.arg("open") == "1";
  const bool queued = espnow_link_latch(open);
  s_server.send(queued ? 200 : 503, "application/json",
                queued ? "{\"ok\":true,\"msg\":\"Da dua lenh vao hang doi ESP-NOW\"}"
                       : "{\"ok\":false,\"msg\":\"ESP-NOW chua san sang\"}");
}

static void handle_fsm_post() {
  String act = s_server.hasArg("action") ? s_server.arg("action") : "";
  bool fragile = s_server.hasArg("fragile") && s_server.arg("fragile") == "1";
  bool ok = true;

  if (act == "reserve") {
    ok = bay_fsm_on_reserve(fragile);
  } else if (act == "unlock") {
    ok = bay_fsm_on_unlock();
  } else if (act == "reset") {
    bay_fsm_on_reset();
  } else if (act == "ai_ok") {
    bay_fsm_on_ai_result(BoxClass::BOX_OK, 0.95f);
  } else if (act == "ai_dmg") {
    bay_fsm_on_ai_result(BoxClass::BOX_DAMAGED, 0.92f);
  } else if (act == "qr_ok") {
    bay_fsm_on_qr_result(QrStatus::VALID);
  } else if (act == "qr_bad") {
    bay_fsm_on_qr_result(QrStatus::INVALID);
  } else {
    ok = false;
  }

  FsmSnapshot snap = bay_fsm_get_snapshot();
  JsonDocument doc;
  doc["ok"] = ok;
  doc["fsm_state"] = bay_fsm_state_name(snap.state);
  doc["fragile"] = snap.fragile;
  doc["damaged_warning"] = snap.damaged_warning;
  String out;
  serializeJson(doc, out);
  s_server.send(200, "application/json", out);
}

static void handle_mqtt_get() {
  s_server.send_P(200, "text/html", MQTT_HTML);
}

static void handle_mqtt_info() {
  MqttConfig cfg;
  mqtt_load_config(cfg);
  JsonDocument doc;
  doc["host"]      = cfg.host;
  doc["port"]      = cfg.port;
  doc["user"]      = cfg.user;
  doc["connected"] = mqtt_link_connected();
  String out;
  serializeJson(doc, out);
  s_server.send(200, "application/json", out);
}

static void handle_mqtt_post() {
  if (s_server.hasArg("reset") && s_server.arg("reset") == "1") {
    mqtt_clear_config();
    s_server.send(200, "application/json", "{\"ok\":true,\"msg\":\"Đã xóa cấu hình MQTT.\"}");
    return;
  }

  MqttConfig cur;
  mqtt_load_config(cur);

  MqttConfig next;
  next.host = s_server.hasArg("host") ? s_server.arg("host") : "";
  next.host.trim();
  int p = s_server.hasArg("port") ? s_server.arg("port").toInt() : 1883;
  next.port = (p > 0 && p <= 65535) ? static_cast<uint16_t>(p) : 1883;
  next.user = s_server.hasArg("user") ? s_server.arg("user") : "";
  next.user.trim();
  next.pass = s_server.hasArg("pass") ? s_server.arg("pass") : "";
  if (next.pass.length() == 0 && next.user.length() > 0 && next.user == cur.user) {
    next.pass = cur.pass;  // Giữ mật khẩu cũ nếu người dùng để trống khi cập nhật host/port
  }

  if (next.host.length() == 0) {
    s_server.send(400, "application/json", "{\"ok\":false,\"msg\":\"Thiếu địa chỉ IP/Host của Mosquitto!\"}");
    return;
  }

  mqtt_save_config(next);
  s_server.send(200, "application/json", "{\"ok\":true,\"msg\":\"Đã lưu MQTT! CAM đang kết nối tới broker...\"}");
}

// ── TinyML ───────────────────────────────────────────────────────────────────────────────────
// GET /classify : chụp + chạy CNN ngay (không qua FSM) -> JSON
static void handle_classify() {
  if (!tinyml_ready()) {
    s_server.send(503, "application/json", tinyml_info_json());
    return;
  }
  TinymlResult r;
  if (!tinyml_classify(&r)) {
    s_server.send(500, "application/json", "{\"ok\":false,\"error\":\"classify failed\"}");
    return;
  }
  JsonDocument doc;
  doc["box_class"] = tinyml_label(r.cls);
  doc["box_conf"] = r.conf;
  JsonObject probs = doc["probs"].to<JsonObject>();
  for (int k = 0; k < TINYML_N_CLASSES; k++) probs[tinyml_label(k)] = r.probs[k];
  doc["box_found"] = r.box_found;
  doc["background"] = tinyml_has_background();
  JsonObject ms = doc["ms"].to<JsonObject>();
  ms["capture"] = r.ms_capture;
  ms["crop"] = r.ms_crop;
  ms["cnn"] = r.ms_cnn;
  String out;
  serializeJson(doc, out);
  s_server.send(200, "application/json", out);
}

// GET /crop : ảnh 96x96 xám vừa đưa vào CNN – so với ảnh lúc train để biết cắt hộp có đúng không
static void handle_crop() {
  int n = 0;
  const uint8_t *px = tinyml_last_crop(&n);
  uint8_t *jpg = nullptr;
  size_t len = 0;
  if (!fmt2jpg(const_cast<uint8_t *>(px), static_cast<size_t>(n) * n, n, n, PIXFORMAT_GRAYSCALE, 95, &jpg, &len)) {
    s_server.send(500, "text/plain", "encode failed");
    return;
  }
  s_server.sendHeader("Cache-Control", "no-store");
  s_server.setContentLength(len);
  s_server.send(200, "image/jpeg", "");
  WiFiClient client = s_server.client();
  send_all(client, jpg, len);
  free(jpg);
}

// POST /calib : chụp ảnh nền khi ngăn TRỐNG; POST /calib?clear=1 : xóa ảnh nền
static void handle_calib() {
  if (s_server.hasArg("clear")) {
    tinyml_clear_background();
    s_server.send(200, "application/json", "{\"ok\":true,\"background\":false}");
  } else if (tinyml_calibrate_background()) {
    s_server.send(200, "application/json", "{\"ok\":true,\"background\":true}");
  } else {
    s_server.send(500, "application/json", "{\"ok\":false}");
  }
}

void web_server_init() {
  s_server.on("/classify", HTTP_GET, handle_classify);
  s_server.on("/crop", HTTP_GET, handle_crop);
  s_server.on("/calib", HTTP_POST, handle_calib);
  s_server.on("/model", HTTP_GET, []() { s_server.send(200, "application/json", tinyml_info_json()); });
  s_server.on("/", HTTP_GET, handle_root);
  s_server.on("/status", HTTP_GET, handle_status);
  s_server.on("/capture", HTTP_GET, handle_capture);
  s_server.on("/roi", HTTP_GET, handle_roi_get);
  s_server.on("/roi", HTTP_POST, handle_roi_post);
  s_server.on("/dataset", HTTP_GET, handle_dataset);
  s_server.on("/espnow", HTTP_GET, handle_espnow_get);
  s_server.on("/espnow/latch", HTTP_POST, handle_espnow_latch);
  s_server.on("/fsm", HTTP_POST, handle_fsm_post);
  s_server.on("/wifi", HTTP_GET, handle_wifi_get);
  s_server.on("/wifi/scan", HTTP_GET, handle_wifi_scan);
  s_server.on("/wifi", HTTP_POST, handle_wifi_post);
  s_server.on("/mqtt", HTTP_GET, handle_mqtt_get);
  s_server.on("/mqtt/config", HTTP_GET, handle_mqtt_info);
  s_server.on("/mqtt", HTTP_POST, handle_mqtt_post);
  ota_register_web_routes(s_server);
  s_server.begin();
  Serial.println("[HTTP] Webserver started on port 80");
}

void web_server_loop() {
  s_server.handleClient();
  if (s_pending_restart && static_cast<int32_t>(millis() - s_restart_at_ms) >= 0) {
    s_pending_restart = false;
    ESP.restart();
  }
}
