"""Bridge MQTT LAN <-> CoreIOT Gateway API: tách 3 thiết bị logic (LOCKER_01, LOCKER_NODE, LOCKER_CAM) & phân phối RPC (TV2)."""

from __future__ import annotations

import argparse
import json
import os
import socket
import sys
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

# Cho phép chạy trực tiếp từ thư mục gốc repo hoặc từ gateway/bridge/
_THIS_DIR = Path(__file__).resolve().parent
if str(_THIS_DIR) not in sys.path:
    sys.path.insert(0, str(_THIS_DIR))

import paho.mqtt.client as mqtt
from dotenv import load_dotenv

from coreiot_client import CoreIOTClient
from offline_buffer import OfflineBuffer
from ota_server import start_ota_server_background

# Đọc QR vận đơn khi CAM gửi NEED_QR (gateway/ai/qr_service.py)
_AI_DIR = _THIS_DIR.parent / "ai"
if str(_AI_DIR) not in sys.path:
    sys.path.insert(0, str(_AI_DIR))
from qr_service import QrService

# Đồng bộ DB & OTP cục bộ (gateway/app/db.py, gateway/app/otp.py)
_GATEWAY_DIR = _THIS_DIR.parent
if str(_GATEWAY_DIR) not in sys.path:
    sys.path.insert(0, str(_GATEWAY_DIR))
try:
    from app.db import (
        init_db,
        get_locker_state,
        update_locker_state,
        log_event_db,
        add_order,
        get_order,
    )
    from app.otp import generate_otp
    _HAS_APP_DB = True
except Exception as exc:  # noqa: BLE001
    print(f"[DB] Không nạp được app.db/app.otp, bỏ qua đồng bộ SQLite: {exc}")
    _HAS_APP_DB = False

DEV_LOCKER = "LOCKER_01"
DEV_NODE   = "LOCKER_NODE"
DEV_CAM    = "LOCKER_CAM"


class LockerGatewayBridge:
    def __init__(
        self,
        start_ota: bool = True,
        locker_db_path: str | None = None,
    ) -> None:
        load_dotenv()

        self.local_host = os.getenv("LOCAL_MQTT_HOST", "127.0.0.1")
        self.local_port = int(os.getenv("LOCAL_MQTT_PORT", "1883"))
        self.local_user = os.getenv("LOCAL_MQTT_USER", "")
        self.local_pass = os.getenv("LOCAL_MQTT_PASS", "")

        self.coreiot_host  = os.getenv("COREIOT_HOST", "app.coreiot.io")
        self.coreiot_port  = int(os.getenv("COREIOT_PORT", "1883"))
        self.coreiot_token = os.getenv("COREIOT_ACCESS_TOKEN", "")

        self.ota_host    = os.getenv("OTA_HOST", "0.0.0.0")
        self.ota_port    = int(os.getenv("OTA_PORT", "8000"))
        self.ota_bin_dir = os.getenv("OTA_BIN_DIR", "gateway/ota_bins")
        self.buffer_db      = os.getenv("OFFLINE_BUFFER_DB", "gateway/offline_buffer.db")
        self.locker_db_path = locker_db_path or os.getenv("LOCKER_DB_PATH") or None
        if _HAS_APP_DB:
            init_db(db_path=self.locker_db_path)

        self.start_ota = start_ota
        self._ota_srv = None

        self._lock = threading.Lock()
        self._state: dict[str, Any] = {
            "state": "EMPTY",
            "occupied": False,
            "locked": True,
            "height_cm": 0.0,
            "box_class": "UNKNOWN",
            "box_conf": 0.0,
            "fragile": False,
            "damaged_warning": False,
            "occupied_since": 0,
        }
        self._pending_rpc: dict[int, str] = {}
        self._cam_ip = ""   # cập nhật từ local/locker_cam/state

        self.qr = QrService(
            publish=lambda topic, payload: self.local.publish(topic, payload, qos=1),
            db_path=self.locker_db_path,
        )

        self.buffer = OfflineBuffer(self.buffer_db)
        self.coreiot = CoreIOTClient(
            host=self.coreiot_host,
            port=self.coreiot_port,
            access_token=self.coreiot_token,
            offline_buffer=self.buffer,
            on_rpc=self._on_coreiot_rpc,
            on_attributes=self._on_coreiot_attributes,
        )

        self.local = mqtt.Client(
            callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
            client_id="gateway_bridge_lan",
        )
        if self.local_user:
            self.local.username_pw_set(self.local_user, self.local_pass)
        self.local.will_set("local/gateway/status", "offline", qos=1, retain=True)
        self.local.reconnect_delay_set(min_delay=2, max_delay=15)
        self.local.on_connect = self._on_local_connect
        self.local.on_disconnect = self._on_local_disconnect
        self.local.on_message = self._on_local_message

    def start(self) -> None:
        if self.start_ota:
            self._ota_srv = start_ota_server_background(
                self.ota_host, self.ota_port, self.ota_bin_dir
            )

        self.coreiot.connect_device(DEV_LOCKER)
        self.coreiot.connect_device(DEV_NODE)
        self.coreiot.connect_device(DEV_CAM)
        self.coreiot.start()

        print(f"[LAN-MQTT] Kết nối tới {self.local_host}:{self.local_port} ...")
        self.local.connect_async(self.local_host, self.local_port, keepalive=30)
        self.local.loop_start()

    def stop(self) -> None:
        print("\n[GATEWAY] Đang dừng bridge...")
        try:
            self.local.publish("local/gateway/status", "offline", qos=1, retain=True)
        except Exception:
            pass
        self.local.loop_stop()
        self.local.disconnect()
        self.coreiot.stop()
        if self._ota_srv:
            self._ota_srv.shutdown()
            self._ota_srv.server_close()
        self.buffer.close()

    # --- Mosquitto LAN handlers ---
    def _on_local_connect(
        self,
        client: mqtt.Client,
        userdata: Any,
        flags: mqtt.ConnectFlags,
        reason_code: mqtt.ReasonCode,
        properties: Any,
    ) -> None:
        if reason_code.is_failure:
            print(f"[LAN-MQTT] Kết nối Mosquitto thất bại: {reason_code}")
            return
        print(f"[LAN-MQTT] Đã kết nối Mosquitto {self.local_host}:{self.local_port}")
        client.publish("local/gateway/status", "online", qos=1, retain=True)
        for topic in (
            "tele/locker_node/SENSOR",
            "tele/locker_node/STATE",
            "tele/locker_node/LWT",
            "tele/locker_node/ALERT",
            "local/locker_cam/state",
            "local/locker_cam/event",
            "local/locker_cam/lwt",
            "local/locker_cam/rpc_resp",
            "local/locker_cam/ota",
        ):
            client.subscribe(topic, qos=1)

    def _on_local_disconnect(
        self,
        client: mqtt.Client,
        userdata: Any,
        disconnect_flags: mqtt.DisconnectFlags,
        reason_code: mqtt.ReasonCode,
        properties: Any,
    ) -> None:
        print(f"[LAN-MQTT] Mất kết nối Mosquitto ({reason_code})")

    def _on_local_message(
        self,
        client: mqtt.Client,
        userdata: Any,
        msg: mqtt.MQTTMessage,
    ) -> None:
        topic = msg.topic
        raw = msg.payload.decode("utf-8", errors="replace").strip()
        if not raw:
            return

        if topic == "tele/locker_node/LWT":
            online = raw.lower() == "online"
            self.coreiot.send_attributes(DEV_NODE, {"online": online})
            self.coreiot.send_telemetry(DEV_NODE, {"online": online})
            if not online and _HAS_APP_DB:
                log_event_db(
                    "DEVICE_OFFLINE",
                    bay_id=1,
                    meta=f"device={DEV_NODE};reason=lwt_offline",
                    db_path=self.locker_db_path,
                )
            return

        if topic == "local/locker_cam/lwt":
            online = raw.lower() == "online"
            self.coreiot.send_attributes(DEV_CAM, {"online": online})
            self.coreiot.send_telemetry(DEV_CAM, {"online": online})
            if not online and _HAS_APP_DB:
                log_event_db(
                    "DEVICE_OFFLINE",
                    bay_id=1,
                    meta=f"device={DEV_CAM};reason=lwt_offline",
                    db_path=self.locker_db_path,
                )
            return

        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            print(f"[LAN-MQTT] Payload không phải JSON ({topic}): {raw[:80]}")
            return

        if topic == "tele/locker_node/SENSOR":
            self._handle_node_sensor(data)
        elif topic == "tele/locker_node/STATE":
            self._handle_node_state(data)
        elif topic == "tele/locker_node/ALERT":
            alert_name = str(data.get("alert", ""))
            self.coreiot.send_telemetry(DEV_NODE, {"alert": alert_name})
            if alert_name == "CAM_HEARTBEAT_LOST" and _HAS_APP_DB:
                log_event_db(
                    "DEVICE_OFFLINE",
                    bay_id=1,
                    meta=f"device={DEV_CAM};reason=CAM_HEARTBEAT_LOST",
                    db_path=self.locker_db_path,
                )
        elif topic == "local/locker_cam/state":
            self._handle_cam_state(data)
        elif topic == "local/locker_cam/event":
            if data.get("event") == "NEED_QR":
                self.qr.handle_need_qr(data, self._cam_ip)   # chạy thread riêng, trả qrResult về CAM
            self.coreiot.send_telemetry(DEV_LOCKER, data)
        elif topic == "local/locker_cam/rpc_resp":
            self._handle_cam_rpc_resp(data)
        elif topic == "local/locker_cam/ota":
            self._handle_cam_ota(data)

    def _handle_node_sensor(self, data: dict[str, Any]) -> None:
        locker = data.get("Locker")
        if not isinstance(locker, dict):
            return
        height_cm = float(locker.get("Height", 0.0))
        ir = int(locker.get("Ir", 0))
        present = int(locker.get("Present", 0))
        latch = int(locker.get("Latch", 0))
        cam_hb_ms = int(locker.get("CamHbMs", 0))
        espnow_ok = cam_hb_ms <= 10000

        self.coreiot.send_telemetry(
            DEV_NODE,
            {
                "height_cm": height_cm,
                "ir": ir,
                "present": present,
                "latch": latch,
                "cam_hb_ms": cam_hb_ms,
                "espnow_ok": espnow_ok,
            },
        )

        with self._lock:
            self._state["height_cm"] = height_cm
            self._state["occupied"] = (self._state["state"] == "OCCUPIED") or (present == 1)
            self._state["locked"] = (latch == 0)
            locker_tel = {
                "height_cm": height_cm,
                "occupied": self._state["occupied"],
                "locked": self._state["locked"],
            }
        self.coreiot.send_telemetry(DEV_LOCKER, locker_tel)

    def _handle_node_state(self, data: dict[str, Any]) -> None:
        wifi = data.get("Wifi") or {}
        tel: dict[str, Any] = {}
        if "UptimeSec" in data:
            tel["uptime"] = int(data["UptimeSec"])
        if "RSSI" in wifi:
            tel["wifi_rssi"] = int(wifi["RSSI"])
        if "Signal" in wifi:
            tel["wifi_signal_dbm"] = int(wifi["Signal"])
        if tel:
            self.coreiot.send_telemetry(DEV_NODE, tel)

    def _handle_cam_state(self, data: dict[str, Any]) -> None:
        rx_ok = int(data.get("espnow_rx_ok", 0))
        tx_ok = int(data.get("espnow_tx_ok", 0))
        tx_fail = int(data.get("espnow_tx_fail", 0))
        retries = int(data.get("espnow_retries", 0))
        total_tx = tx_ok + tx_fail
        loss_pct = round((tx_fail * 100.0 / total_tx), 2) if total_tx > 0 else 0.0

        self.coreiot.send_telemetry(
            DEV_CAM,
            {
                "espnow_ok": bool(data.get("espnow_ok", False)),
                "espnow_rx_ok": rx_ok,
                "espnow_tx_ok": tx_ok,
                "espnow_tx_fail": tx_fail,
                "espnow_retries": retries,
                "espnow_loss_pct": loss_pct,
                "espnow_rtt_ms": round(float(data.get("espnow_rtt_ms", 0.0)), 2),
                "fw_version": str(data.get("fw_version", "")),
                "fw_state": str(data.get("fw_state", "IDLE")),
                "ip": str(data.get("ip", "")),
            },
        )

        if data.get("ip"):
            self._cam_ip = str(data["ip"])

        fsm_state = str(data.get("state", "EMPTY"))
        now_ms = int(time.time() * 1000)
        with self._lock:
            prev_state = self._state["state"]
            prev_damaged = bool(self._state.get("damaged_warning", False))
            if fsm_state == "OCCUPIED" and prev_state != "OCCUPIED":
                self._state["occupied_since"] = now_ms
            elif fsm_state == "EMPTY":
                self._state["occupied_since"] = 0

            self._state["state"] = fsm_state
            self._state["occupied"] = fsm_state in ("OCCUPIED", "VERIFYING", "TAMPER")
            self._state["locked"] = fsm_state in ("EMPTY", "OCCUPIED", "TAMPER")
            self._state["box_class"] = str(data.get("box_class", "UNKNOWN"))
            self._state["box_conf"] = float(data.get("box_conf", 0.0))
            self._state["fragile"] = bool(data.get("fragile", False))
            self._state["damaged_warning"] = bool(data.get("damaged_warning", False))
            if "qr_valid" in data:
                self._state["qr_valid"] = data["qr_valid"]   # true / false / "UNVERIFIED" / null
            if "height_cm" in data:
                self._state["height_cm"] = float(data["height_cm"])

            locker_payload = dict(self._state)
            locker_payload["height_mm"] = int(round(self._state["height_cm"] * 10))

        self._sync_cam_state_to_db(prev_state, prev_damaged, fsm_state, locker_payload)
        self.coreiot.send_telemetry(DEV_LOCKER, locker_payload)

    def _sync_cam_state_to_db(
        self,
        prev_state: str,
        prev_damaged: bool,
        fsm_state: str,
        locker_payload: dict[str, Any],
    ) -> None:
        """Đồng bộ trạng thái từ LOCKER_CAM xuống locker.db, sinh OTP khi có kiện mới và ghi nhật ký sự kiện."""
        if not _HAS_APP_DB:
            return
        try:
            prev_db = get_locker_state(bay_id=1, db_path=self.locker_db_path) or {}
            tracking = str(prev_db.get("current_tracking") or "")

            update_locker_state(
                bay_id=1,
                state=fsm_state,
                current_tracking="" if fsm_state == "EMPTY" else None,
                locked=1 if locker_payload.get("locked") else 0,
                box_class=str(locker_payload.get("box_class", "UNKNOWN")),
                height_mm=int(locker_payload.get("height_mm", 0)),
                db_path=self.locker_db_path,
            )

            locker_payload["current_tracking"] = "" if fsm_state == "EMPTY" else tracking

            if fsm_state == "OCCUPIED" and prev_state != "OCCUPIED":
                otp_tracking = tracking or "DEFAULT"
                otp_code = generate_otp(
                    bay_id=1,
                    tracking_code=otp_tracking,
                    validity_seconds=300,
                    db_path=self.locker_db_path,
                )
                order_row = get_order(otp_tracking, db_path=self.locker_db_path) or {}
                recipient_email = str(order_row.get("recipient_email") or "")
                locker_payload["otp_code"] = otp_code
                locker_payload["current_tracking"] = otp_tracking
                if recipient_email:
                    locker_payload["recipient_email"] = recipient_email
                log_event_db(
                    "DEPOSIT",
                    bay_id=1,
                    meta=f"tracking={otp_tracking};box_class={locker_payload.get('box_class', 'UNKNOWN')};otp={otp_code}",
                    db_path=self.locker_db_path,
                )
            elif fsm_state == "EMPTY" and prev_state in ("OCCUPIED", "OPENING", "TAMPER"):
                log_event_db(
                    "PICKUP",
                    bay_id=1,
                    meta=f"prev_state={prev_state};tracking={tracking}",
                    db_path=self.locker_db_path,
                )

            if fsm_state == "TAMPER" and prev_state != "TAMPER":
                log_event_db(
                    "TAMPER",
                    bay_id=1,
                    meta=f"prev_state={prev_state};tracking={tracking}",
                    db_path=self.locker_db_path,
                )

            if locker_payload.get("damaged_warning") and not prev_damaged:
                log_event_db(
                    "DAMAGED",
                    bay_id=1,
                    meta=f"state={fsm_state};tracking={tracking or 'DEFAULT'};box_class={locker_payload.get('box_class', 'UNKNOWN')}",
                    db_path=self.locker_db_path,
                )
        except Exception as exc:  # noqa: BLE001
            print(f"[DB] Lỗi đồng bộ trạng thái CAM -> SQLite: {exc}")

    def _handle_cam_ota(self, data: dict[str, Any]) -> None:
        tel: dict[str, Any] = {
            "fw_state": str(data.get("fw_state", "")),
            "fw_version": str(data.get("fw_version", "")),
        }
        if data.get("fw_error"):
            tel["fw_error"] = str(data["fw_error"])
        self.coreiot.send_telemetry(DEV_CAM, tel)
        self.coreiot.send_attributes(DEV_CAM, tel)

    def _handle_cam_rpc_resp(self, data: dict[str, Any]) -> None:
        req_id = int(data.get("id", 0))
        with self._lock:
            device = self._pending_rpc.pop(req_id, DEV_LOCKER)
        self.coreiot.send_rpc_response(device, req_id, data)

    def _resolve_ota_lan_host(self) -> str:
        override = os.getenv("OTA_PUBLIC_HOST", "").strip()
        if override:
            return override
        if self.local_host not in ("", "127.0.0.1", "0.0.0.0", "localhost"):
            return self.local_host
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                sock.connect((self.coreiot_host or "8.8.8.8", 80))
                return str(sock.getsockname()[0])
        except OSError:
            return "127.0.0.1"

    def _on_coreiot_attributes(self, device: str, attrs: dict[str, Any]) -> None:
        if device != DEV_CAM:
            return
        if "fw_title" in attrs and "fw_version" in attrs:
            threading.Thread(
                target=self._download_and_push_cam_ota,
                args=(dict(attrs),),
                name="cam_ota_fetch",
                daemon=True,
            ).start()

    def _download_and_push_cam_ota(self, attrs: dict[str, Any]) -> None:
        fw_title = str(attrs.get("fw_title", "")).strip()
        fw_version = str(attrs.get("fw_version", "")).strip()
        if not fw_title or not fw_version or not self.coreiot.enabled:
            return

        checksum = str(attrs.get("fw_checksum", "")).strip()
        checksum_alg = str(attrs.get("fw_checksum_algorithm", "")).strip()

        scheme = "https" if self.coreiot_port == 8883 else "http"
        port_part = "" if self.coreiot_port in (1883, 8883) else f":{self.coreiot_port}"
        query = urllib.parse.urlencode({"title": fw_title, "version": fw_version})
        dl_url = f"{scheme}://{self.coreiot_host}{port_part}/api/v1/{self.coreiot_token}/firmware?{query}"

        safe_ver = "".join(c if c.isalnum() or c in "._-" else "_" for c in fw_version)
        filename = f"cam_{safe_ver}.bin"
        bin_dir = Path(self.ota_bin_dir).resolve()
        bin_dir.mkdir(parents=True, exist_ok=True)
        dest_path = bin_dir / filename

        self.coreiot.send_telemetry(DEV_CAM, {"fw_state": "DOWNLOADING"})
        print(f"[OTA-CAM] Tải firmware từ CoreIOT: title={fw_title} ver={fw_version} ...")
        try:
            with urllib.request.urlopen(dl_url, timeout=30) as resp:
                data = resp.read()
            dest_path.write_bytes(data)
        except Exception as exc:
            err_msg = f"coreiot download failed: {exc}"
            print(f"[OTA-CAM] {err_msg}")
            self.coreiot.send_telemetry(DEV_CAM, {"fw_state": "FAILED", "fw_error": err_msg})
            return

        lan_ip = self._resolve_ota_lan_host()
        local_url = f"http://{lan_ip}:{self.ota_port}/{filename}"
        print(f"[OTA-CAM] Đã lưu {len(data)} bytes -> đẩy lệnh otaUpgrade tới CAM ({local_url})")
        cmd_payload = json.dumps({
            "method": "otaUpgrade",
            "params": {
                "url": local_url,
                "version": fw_version,
                "checksum": checksum,
                "checksum_alg": checksum_alg,
            },
            "id": int(time.time()),
        })
        self.local.publish("local/locker_cam/cmd", cmd_payload, qos=1)

    # --- CoreIOT RPC -> LAN MQTT ---
    def _on_coreiot_rpc(
        self,
        device: str,
        req_id: int,
        method: str,
        params: dict[str, Any],
    ) -> None:
        print(f"[RPC] CoreIOT -> {device}.{method}({params}) id={req_id}")

        if device == DEV_LOCKER and method in ("registerOrder", "addOrder"):
            tracking_code = str(
                params.get("tracking_code") or params.get("trackingCode") or ""
            ).strip().upper()
            recipient_name = str(
                params.get("recipient_name") or params.get("recipientName") or "Khach hang"
            ).strip()
            recipient_phone = str(
                params.get("recipient_phone") or params.get("recipientPhone") or "0900000000"
            ).strip()
            recipient_email = str(
                params.get("recipient_email")
                or params.get("recipientEmail")
                or params.get("email")
                or ""
            ).strip()
            if not tracking_code:
                self.coreiot.send_rpc_response(
                    device, req_id, {"result": "error", "msg": "missing tracking_code"}
                )
                return
            if not _HAS_APP_DB:
                self.coreiot.send_rpc_response(
                    device, req_id, {"result": "error", "msg": "local db unavailable"}
                )
                return
            try:
                add_order(
                    tracking_code,
                    recipient_name,
                    recipient_phone=recipient_phone,
                    recipient_email=recipient_email,
                    db_path=self.locker_db_path,
                )
                self.coreiot.send_rpc_response(
                    device,
                    req_id,
                    {
                        "result": "ok",
                        "tracking_code": tracking_code,
                        "recipient_email": recipient_email,
                    },
                )
            except Exception as exc:  # noqa: BLE001
                self.coreiot.send_rpc_response(
                    device, req_id, {"result": "error", "msg": str(exc)}
                )
            return

        if device in (DEV_LOCKER, DEV_CAM) and method in (
            "reserveLocker",
            "unlockLocker",
            "unlockBay",
            "resetLocker",
            "aiResult",
            "capture",
            "otaUpgrade",
            "reboot",
        ):
            mapped_method = "unlockLocker" if method == "unlockBay" else method
            with self._lock:
                self._pending_rpc[req_id] = device
            cmd_payload = json.dumps({"method": mapped_method, "params": params, "id": req_id})
            self.local.publish("local/locker_cam/cmd", cmd_payload, qos=1)
            return

        if device == DEV_NODE:
            if method == "calibrate":
                self.local.publish("cmnd/locker_node/LockerCalib", "", qos=1)
                self.coreiot.send_rpc_response(device, req_id, {"result": "ok"})
            elif method == "alarm":
                self.local.publish("cmnd/locker_node/Color", "FF0000", qos=1)
                self.local.publish("cmnd/locker_node/Buzzer", "5,1", qos=1)
                self.coreiot.send_rpc_response(device, req_id, {"result": "ok"})
            elif method == "otaUpgrade":
                url = str(params.get("url", ""))
                if url:
                    self.local.publish("cmnd/locker_node/OtaUrl", url, qos=1)
                    self.local.publish("cmnd/locker_node/Upgrade", "1", qos=1)
                    self.coreiot.send_rpc_response(device, req_id, {"result": "ok"})
                else:
                    self.coreiot.send_rpc_response(
                        device, req_id, {"result": "error", "msg": "missing url"}
                    )
            else:
                self.coreiot.send_rpc_response(
                    device, req_id, {"result": "error", "msg": f"unknown method {method}"}
                )
            return

        self.coreiot.send_rpc_response(
            device, req_id, {"result": "error", "msg": f"unsupported rpc {device}.{method}"}
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="Smart Parcel Locker Gateway Bridge")
    parser.add_argument("--no-ota", action="store_true", help="Không chạy HTTP OTA server")
    args = parser.parse_args()

    bridge = LockerGatewayBridge(start_ota=not args.no_ota)
    bridge.start()
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        bridge.stop()


if __name__ == "__main__":
    main()
