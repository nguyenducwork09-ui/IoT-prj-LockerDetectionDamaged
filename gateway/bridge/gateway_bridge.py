"""Bridge MQTT LAN <-> CoreIOT Gateway API: tách 3 thiết bị logic (LOCKER_01, LOCKER_NODE, LOCKER_CAM) & phân phối RPC (TV2)."""

from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
import urllib.request
from pathlib import Path
from typing import Any

# Cho phép chạy trực tiếp từ thư mục gốc repo hoặc từ gateway/bridge/
_THIS_DIR = Path(__file__).resolve().parent
_GATEWAY_DIR = _THIS_DIR.parent
for _p in (_THIS_DIR, _GATEWAY_DIR):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import paho.mqtt.client as mqtt
from dotenv import load_dotenv

from coreiot_client import CoreIOTClient
from offline_buffer import OfflineBuffer
from ota_server import start_ota_server_background

# Đọc QR vận đơn khi CAM gửi NEED_QR (gateway/ai/qr_service.py)
_AI_DIR = _GATEWAY_DIR / "ai"
if str(_AI_DIR) not in sys.path:
    sys.path.insert(0, str(_AI_DIR))
from qr_service import QrService

try:
    from app import db as locker_db
    from app import notifier as locker_notifier
    from app import otp as locker_otp
except Exception as exc:  # noqa: BLE001
    print(f"[BRIDGE] Không nạp được app.db/otp/notifier ({exc}) -> chạy không đồng bộ SQLite")
    locker_db = None
    locker_notifier = None
    locker_otp = None

DEV_LOCKER = "LOCKER_01"
DEV_NODE   = "LOCKER_NODE"
DEV_CAM    = "LOCKER_CAM"


class LockerGatewayBridge:
    def __init__(
        self,
        start_ota: bool = True,
        db_path: str | None = None,
        evidence_dir: str | None = None,
        overdue_sec: int | None = None,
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
        self.buffer_db   = os.getenv("OFFLINE_BUFFER_DB", "gateway/offline_buffer.db")

        self.db_path = db_path or os.getenv("LOCKER_DB_PATH") or None
        self.evidence_dir = Path(evidence_dir or os.getenv("QR_EVIDENCE_DIR", "gateway/evidence"))
        self.overdue_sec = overdue_sec if overdue_sec is not None else int(os.getenv("OVERDUE_THRESHOLD_SEC", "120"))

        if locker_db is not None:
            locker_db.init_db(self.db_path)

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
        self._present = False
        self._pending_rpc: dict[int, str] = {}
        self._cam_ip = os.getenv("CAM_HOST", "").strip()   # cập nhật từ local/locker_cam/state
        self._last_unlock_source = ""
        self._overdue_sent = False
        self._device_online: dict[str, bool] = {}

        self.qr = QrService(
            publish=lambda topic, payload: self.local.publish(topic, payload, qos=1),
            db_path=self.db_path,
            evidence_dir=str(self.evidence_dir),
        )

        self.buffer = OfflineBuffer(self.buffer_db)
        self.coreiot = CoreIOTClient(
            host=self.coreiot_host,
            port=self.coreiot_port,
            access_token=self.coreiot_token,
            offline_buffer=self.buffer,
            on_rpc=self._on_coreiot_rpc,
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
            "local/kiosk/event",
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
            self._handle_lwt(DEV_NODE, raw)
            return

        if topic == "local/locker_cam/lwt":
            self._handle_lwt(DEV_CAM, raw)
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
            self.coreiot.send_telemetry(DEV_NODE, {"alert": data.get("alert", "")})
        elif topic == "local/locker_cam/state":
            self._handle_cam_state(data)
        elif topic == "local/locker_cam/event":
            if data.get("event") == "NEED_QR":
                self.qr.handle_need_qr(data, self._cam_ip)   # chạy thread riêng, trả qrResult về CAM
            self.coreiot.send_telemetry(DEV_LOCKER, data)
        elif topic == "local/locker_cam/rpc_resp":
            self._handle_cam_rpc_resp(data)
        elif topic == "local/kiosk/event":
            self.coreiot.send_telemetry(DEV_LOCKER, data)
            ev_name = str(data.get("event", "")).upper()
            if locker_notifier is not None and ev_name in ("OTP_BRUTEFORCE", "OTP_REISSUE_REQ"):
                locker_notifier.send_async(
                    locker_notifier.send_alert_email,
                    ev_name,
                    str(data.get("tracking_code", "")),
                    f"Phát sinh từ Kiosk (Ngăn {data.get('bay', 1)})",
                )

    def _handle_lwt(self, device_name: str, raw_status: str) -> None:
        online = raw_status.strip().lower() == "online"
        status_str = "ONLINE" if online else "OFFLINE"
        self.coreiot.send_attributes(device_name, {"online": online, "device_status": status_str})
        self.coreiot.send_telemetry(device_name, {"online": online, "device_status": status_str})

        prev_online = self._device_online.get(device_name)
        self._device_online[device_name] = online
        if not online and prev_online is not False and locker_db is not None:
            locker_db.log_event_db(
                "DEVICE_OFFLINE",
                bay_id=1,
                meta={"device": device_name, "cause": "MQTT LWT Offline"},
                db_path=self.db_path,
            )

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
            self._present = (present == 1)
            self._state["height_cm"] = height_cm
            self._state["occupied"] = (self._state["state"] == "OCCUPIED") or (present == 1)
            self._state["locked"] = (latch == 0)
            locker_tel = {
                "height_cm": height_cm,
                "present": self._present,
                "occupied": self._state["occupied"],
                "locked": self._state["locked"],
            }
        if locker_db is not None:
            locker_db.update_locker_state(
                1,
                height_mm=int(round(height_cm * 10)),
                item_present=1 if present else 0,
                db_path=self.db_path,
            )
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
                "fw_version": str(data.get("fw_version", "")),
                "ip": str(data.get("ip", "")),
            },
        )

        if data.get("ip"):
            self._cam_ip = str(data["ip"])

        fsm_state = str(data.get("state", "EMPTY"))
        now_ms = int(time.time() * 1000)
        with self._lock:
            prev_state = self._state["state"]
            if fsm_state == "OCCUPIED" and prev_state != "OCCUPIED":
                self._state["occupied_since"] = now_ms
                self._overdue_sent = False
            elif fsm_state == "EMPTY":
                self._state["occupied_since"] = 0
                self._state["box_class"] = "EMPTY"
                self._state["box_conf"] = 0.0
                self._state["fragile"] = False
                self._state["damaged_warning"] = False
                self._state["height_cm"] = 0.0
                self._overdue_sent = False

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

        self._sync_app_storage(prev_state, fsm_state, data, locker_payload)
        self.coreiot.send_telemetry(DEV_LOCKER, locker_payload)

    def _capture_evidence(self, tag: str) -> str:
        """Chụp ảnh bằng chứng qua HTTP /capture từ ESP32-CAM nếu kết nối được."""
        host = (self._cam_ip or "").strip()
        if not host:
            return ""
        url = f"http://{host}/capture?roi=1"
        try:
            req = urllib.request.Request(url, headers={"Cache-Control": "no-cache"})
            with urllib.request.urlopen(req, timeout=1.5) as resp:
                if resp.status != 200:
                    return ""
                jpg = resp.read()
            if not jpg:
                return ""
            self.evidence_dir.mkdir(parents=True, exist_ok=True)
            img_path = self.evidence_dir / f"{tag}_{time.strftime('%Y%m%d_%H%M%S')}.jpg"
            img_path.write_bytes(jpg)
            return str(img_path)
        except Exception:
            return ""

    def _sync_app_storage(
        self,
        prev_state: str,
        fsm_state: str,
        raw_data: dict[str, Any],
        locker_payload: dict[str, Any],
    ) -> None:
        """Đồng bộ trạng thái CAM vào locker.db, tự sinh OTP và ghi Event Recorder."""
        if locker_db is None:
            return

        db_state = locker_db.get_locker_state(1, db_path=self.db_path) or {}
        tracking = str(db_state.get("current_tracking") or "")
        if fsm_state == "EMPTY":
            locker_payload["current_tracking"] = ""
            locker_payload["overdue"] = False
        elif tracking:
            locker_payload["current_tracking"] = tracking

        box_class = str(raw_data.get("box_class", locker_payload.get("box_class", "EMPTY")))
        box_conf = float(raw_data.get("box_conf", locker_payload.get("box_conf", 0.0)))
        height_cm = float(locker_payload.get("height_cm", 0.0))
        height_mm = int(round(height_cm * 10))
        locked_int = 1 if locker_payload.get("locked", True) else 0
        damaged_warning = bool(locker_payload.get("damaged_warning", False))
        fragile = bool(locker_payload.get("fragile", False))
        qr_valid = locker_payload.get("qr_valid")

        if fsm_state == "EMPTY":
            locker_db.update_locker_state(
                1, state="EMPTY", current_tracking=None, locked=1, box_class="EMPTY", height_mm=0, item_present=0, db_path=self.db_path
            )
        else:
            inferred_present = 1 if (fsm_state == "OCCUPIED" or height_mm > 20) else None
            locker_db.update_locker_state(
                1, state=fsm_state, locked=locked_int, box_class=box_class, height_mm=height_mm, item_present=inferred_present, db_path=self.db_path
            )

        if fsm_state == prev_state:
            return

        if fsm_state == "OCCUPIED":
            otp_code = ""
            if locker_otp is not None:
                otp_code = locker_otp.generate_otp(
                    1, tracking_code=tracking or "PARCEL_L1", db_path=self.db_path
                )
                locker_payload["otp_code"] = otp_code
                print(f"[BRIDGE->OTP] Đã sinh OTP {otp_code} cho đơn {tracking or 'PARCEL_L1'}")
                if locker_notifier is not None:
                    order = locker_db.get_order(tracking, db_path=self.db_path) if tracking else None
                    locker_notifier.send_async(
                        locker_notifier.send_otp_email,
                        (order or {}).get("recipient_email"),
                        tracking or "PARCEL_L1",
                        otp_code,
                        locker_otp.get_default_otp_validity_sec(),
                    )

            img = self._capture_evidence("deposit")
            locker_db.log_event_db(
                "DEPOSIT",
                bay_id=1,
                image_path=img,
                meta={
                    "tracking_code": tracking,
                    "box_class": box_class,
                    "box_conf": round(box_conf, 3),
                    "qr_valid": qr_valid,
                    "damaged_warning": damaged_warning,
                },
                db_path=self.db_path,
            )
            if damaged_warning:
                locker_db.log_event_db(
                    "DAMAGED",
                    bay_id=1,
                    image_path=img,
                    meta={
                        "tracking_code": tracking,
                        "box_class": box_class,
                        "box_conf": round(box_conf, 3),
                        "damaged_warning": True,
                        "alert": "Hộp móp (hàng thường - đã lưu bằng chứng)",
                    },
                    db_path=self.db_path,
                )
                if locker_notifier is not None:
                    locker_notifier.send_async(
                        locker_notifier.send_alert_email,
                        "DAMAGED",
                        tracking,
                        "Hộp bị móp (hàng thường - đã khóa tủ và lưu bằng chứng)",
                    )

        elif fsm_state == "REJECTED" and box_class == "BOX_DAMAGED":
            img = self._capture_evidence("damaged")
            locker_db.log_event_db(
                "DAMAGED",
                bay_id=1,
                image_path=img,
                meta={
                    "tracking_code": tracking,
                    "box_class": box_class,
                    "box_conf": round(box_conf, 3),
                    "fragile": fragile,
                    "alert": "Từ chối kiện hàng bị móp méo",
                },
                db_path=self.db_path,
            )
            if locker_notifier is not None:
                locker_notifier.send_async(
                    locker_notifier.send_alert_email,
                    "DAMAGED",
                    tracking,
                    "Từ chối kiện hàng dễ vỡ bị móp méo (REJECTED)",
                )

        elif fsm_state == "TAMPER":
            img = self._capture_evidence("tamper")
            locker_db.log_event_db(
                "TAMPER",
                bay_id=1,
                image_path=img,
                meta={
                    "tracking_code": tracking,
                    "height_cm": height_cm,
                    "alert": "Mất hàng bất thường khi tủ đang khóa",
                },
                db_path=self.db_path,
            )
            if locker_notifier is not None:
                locker_notifier.send_async(
                    locker_notifier.send_alert_email,
                    "TAMPER",
                    tracking,
                    "Phát hiện mất hàng bất thường khi tủ đang khóa!",
                )

        elif fsm_state == "EMPTY" and prev_state == "OPEN_PICKUP":
            if self._last_unlock_source == "CoreIOT_RPC":
                img = self._capture_evidence("pickup")
                locker_db.log_event_db(
                    "PICKUP",
                    bay_id=1,
                    image_path=img,
                    meta={"tracking_code": tracking, "method": "CoreIOT_RPC"},
                    db_path=self.db_path,
                )
                if tracking:
                    locker_db.update_order_status(tracking, "DELIVERED", db_path=self.db_path)
            self._last_unlock_source = ""

    def check_overdue(self) -> bool:
        """Kiểm tra hàng lưu quá hạn và đẩy cờ overdue lên CoreIOT + ghi Event Recorder."""
        now_ms = int(time.time() * 1000)
        with self._lock:
            if (
                self._state.get("state") != "OCCUPIED"
                or self._state.get("occupied_since", 0) <= 0
                or self._overdue_sent
            ):
                return False
            elapsed_s = (now_ms - int(self._state["occupied_since"])) / 1000.0
            if elapsed_s < self.overdue_sec:
                return False
            self._overdue_sent = True

        self.coreiot.send_telemetry(DEV_LOCKER, {"overdue": True})
        if locker_db is not None:
            st = locker_db.get_locker_state(1, db_path=self.db_path) or {}
            tracking = st.get("current_tracking") or ""
            locker_db.log_event_db(
                "OVERDUE",
                bay_id=1,
                meta={
                    "tracking_code": tracking,
                    "hours_in_locker": round(elapsed_s / 3600.0, 2),
                    "threshold_sec": self.overdue_sec,
                },
                db_path=self.db_path,
            )
            if locker_notifier is not None:
                locker_notifier.send_async(
                    locker_notifier.send_alert_email,
                    "OVERDUE",
                    tracking,
                    f"Bưu kiện lưu tủ vượt ngưỡng {self.overdue_sec} giây.",
                )
        return True

    def _handle_cam_rpc_resp(self, data: dict[str, Any]) -> None:
        req_id = int(data.get("id", 0))
        with self._lock:
            device = self._pending_rpc.pop(req_id, DEV_LOCKER)
        self.coreiot.send_rpc_response(device, req_id, data)

    def _reset_empty_state(self) -> dict[str, Any]:
        """Đặt lại bộ nhớ trạng thái về EMPTY và trả về payload đẩy CoreIOT."""
        with self._lock:
            self._state["state"] = "EMPTY"
            self._state["locked"] = True
            self._state["occupied"] = False
            self._state["box_class"] = "EMPTY"
            self._state["box_conf"] = 0.0
            self._state["fragile"] = False
            self._state["damaged_warning"] = False
            self._state["height_cm"] = 0.0
            self._state["occupied_since"] = 0
            self._overdue_sent = False
            payload = dict(self._state)
            payload["current_tracking"] = ""
            payload["overdue"] = False
        return payload

    def _apply_offline_cam_rpc(self, device: str, req_id: int, method: str, params: dict[str, Any] | None = None) -> None:
        """Cập nhật SQLite, CoreIOT và điều khiển chốt YoloUNO trực tiếp khi LOCKER_CAM offline."""
        if method == "unlockLocker":
            self.local.publish("cmnd/locker_node/Latch", "1", qos=1)
            self.local.publish("cmnd/locker_node/Buzzer", "1,1", qos=1)
            self.local.publish("cmnd/locker_node/Color", "00FF66", qos=1)
        elif method == "reserveLocker":
            self.local.publish("cmnd/locker_node/Latch", "1", qos=1)
            self.local.publish("cmnd/locker_node/Buzzer", "1,1", qos=1)
            self.local.publish("cmnd/locker_node/Color", "0066FF", qos=1)
        elif method == "resetLocker":
            self.local.publish("cmnd/locker_node/Latch", "0", qos=1)
            self.local.publish("cmnd/locker_node/Color", "00FF00", qos=1)

        if locker_db is None:
            return
        db_st = locker_db.get_locker_state(1, db_path=self.db_path) or {}
        tracking = str(db_st.get("current_tracking") or "")

        if method == "reserveLocker":
            tr = str((params or {}).get("tracking_code") or tracking).strip().upper() or None
            locker_db.update_locker_state(1, state="OPEN_DEPOSIT", current_tracking=tr, locked=0, db_path=self.db_path)
            with self._lock:
                self._state["state"] = "OPEN_DEPOSIT"
                self._state["locked"] = False
                self._state["occupied"] = False
                payload = dict(self._state)
            if tr:
                payload["current_tracking"] = tr
            self.coreiot.send_telemetry(DEV_LOCKER, payload)
            self.coreiot.send_rpc_response(device, req_id, {"result": "ok", "state": "OPEN_DEPOSIT", "mode": "node_direct"})
            print("[BRIDGE->DB] CAM offline: đã gửi Latch=1 (OPEN_DEPOSIT) trực tiếp tới YoloUNO.")

        elif method == "unlockLocker":
            locker_db.update_locker_state(1, state="OPEN_PICKUP", locked=0, db_path=self.db_path)
            locker_db.log_event_db(
                "PICKUP",
                bay_id=1,
                meta={"tracking_code": tracking or "ADMIN", "method": "CoreIOT_RPC"},
                db_path=self.db_path,
            )
            if tracking:
                locker_db.update_order_status(tracking, "DELIVERED", db_path=self.db_path)
            self._last_unlock_source = ""
            with self._lock:
                self._state["state"] = "OPEN_PICKUP"
                self._state["locked"] = False
                self._state["occupied"] = False
                payload = dict(self._state)
            if tracking:
                payload["current_tracking"] = tracking
            self.coreiot.send_telemetry(DEV_LOCKER, payload)
            self.coreiot.send_rpc_response(device, req_id, {"result": "ok", "state": "OPEN_PICKUP", "mode": "node_direct"})
            print("[BRIDGE->DB] CAM offline: đã gửi Latch=1 (OPEN_PICKUP) trực tiếp tới YoloUNO & đồng bộ DB.")

        elif method == "resetLocker":
            locker_db.update_locker_state(
                1, state="EMPTY", current_tracking=None, locked=1, box_class="EMPTY", height_mm=0, db_path=self.db_path
            )
            payload = self._reset_empty_state()
            self.coreiot.send_telemetry(DEV_LOCKER, payload)
            self.coreiot.send_rpc_response(device, req_id, {"result": "ok", "state": "EMPTY", "mode": "node_direct"})
            print("[BRIDGE->DB] CAM offline: đã gửi Latch=0 (EMPTY) trực tiếp tới YoloUNO & đồng bộ DB.")

    def _apply_remote_lock_rpc(self, device: str, req_id: int) -> None:
        """Đóng chốt tủ từ xa (lockLocker/closeLocker): khóa vật lý Latch=0 và đồng bộ DB/CoreIOT."""
        db_st = locker_db.get_locker_state(1, db_path=self.db_path) if locker_db is not None else None
        tracking = str((db_st or {}).get("current_tracking") or "")
        db_has_item = bool(locker_db is not None and locker_db.is_bay_physically_occupied(db_st))

        with self._lock:
            has_item = (
                self._present
                or db_has_item
                or float(self._state.get("height_cm", 0.0)) > 2.0
                or self._state.get("state") == "OCCUPIED"
            )
            cur_state = str(self._state.get("state", "EMPTY"))

        self.local.publish("cmnd/locker_node/Latch", "0", qos=1)
        self.local.publish("cmnd/locker_node/Buzzer", "1,1", qos=1)

        if not has_item:
            # Ngăn tủ trống: đưa luôn CAM & DB về EMPTY
            self.local.publish(
                "local/locker_cam/cmd",
                json.dumps({"method": "resetLocker", "params": {}, "id": req_id}),
                qos=1,
            )
            self.local.publish("cmnd/locker_node/Color", "00FF00", qos=1)
            if locker_db is not None:
                locker_db.update_locker_state(
                    1, state="EMPTY", current_tracking=None, locked=1, box_class="EMPTY", height_mm=0, item_present=0, db_path=self.db_path
                )
                locker_db.log_event_db(
                    "LOCK",
                    bay_id=1,
                    meta={"tracking_code": tracking or "ADMIN", "method": "CoreIOT_RPC", "state": "EMPTY"},
                    db_path=self.db_path,
                )
            payload = self._reset_empty_state()
            self.coreiot.send_telemetry(DEV_LOCKER, payload)
            self.coreiot.send_rpc_response(device, req_id, {"result": "ok", "state": "EMPTY", "locked": True})
            print("[RPC] Đóng tủ từ xa (tủ trống): đã khóa Latch=0 và đưa về EMPTY.")
        else:
            # Còn hàng bên trong: khóa chốt bảo vệ và giữ/khôi phục trạng thái OCCUPIED
            target_state = "OCCUPIED" if cur_state in ("OPEN_PICKUP", "OPEN_DEPOSIT", "VERIFYING", "EMPTY") else cur_state
            self.local.publish("cmnd/locker_node/Color", "FF0000", qos=1)
            if locker_db is not None:
                locker_db.update_locker_state(1, state=target_state, locked=1, db_path=self.db_path)
                locker_db.log_event_db(
                    "LOCK",
                    bay_id=1,
                    meta={"tracking_code": tracking or "ADMIN", "method": "CoreIOT_RPC", "state": target_state},
                    db_path=self.db_path,
                )
            with self._lock:
                self._state["state"] = target_state
                self._state["locked"] = True
                self._state["occupied"] = True
                if target_state == "OCCUPIED" and self._state.get("occupied_since", 0) <= 0:
                    self._state["occupied_since"] = int(time.time() * 1000)
                payload = dict(self._state)
            if tracking:
                payload["current_tracking"] = tracking
            self.coreiot.send_telemetry(DEV_LOCKER, payload)
            self.coreiot.send_rpc_response(device, req_id, {"result": "ok", "state": target_state, "locked": True})
            print(f"[RPC] Đóng tủ từ xa (còn hàng): đã khóa Latch=0, trạng thái={target_state}.")

    # --- CoreIOT RPC -> LAN MQTT ---
    def _on_coreiot_rpc(
        self,
        device: str,
        req_id: int,
        method: str,
        params: dict[str, Any],
    ) -> None:
        print(f"[RPC] CoreIOT -> {device}.{method}({params}) id={req_id}")

        if device in (DEV_LOCKER, DEV_CAM) and method in ("lockLocker", "closeLocker"):
            self._apply_remote_lock_rpc(device, req_id)
            return

        if device in (DEV_LOCKER, DEV_CAM) and method in (
            "reserveLocker",
            "unlockLocker",
            "resetLocker",
            "aiResult",
            "capture",
            "reboot",
        ):
            if method == "unlockLocker":
                self._last_unlock_source = "CoreIOT_RPC"
            elif method == "reserveLocker" and locker_db is not None and params.get("tracking_code"):
                locker_db.update_locker_state(
                    1, current_tracking=str(params["tracking_code"]).strip().upper(), db_path=self.db_path
                )
            with self._lock:
                self._pending_rpc[req_id] = device
            cmd_payload = json.dumps({"method": method, "params": params, "id": req_id})
            self.local.publish("local/locker_cam/cmd", cmd_payload, qos=1)

            if not self._device_online.get(DEV_CAM, False) and method in ("reserveLocker", "unlockLocker", "resetLocker"):
                self._apply_offline_cam_rpc(device, req_id, method, params)
            elif method == "unlockLocker" and self._state.get("state") != "OCCUPIED":
                # Khi CAM đang online nhưng không ở OCCUPIED (VD EMPTY/TAMPER), bay_fsm_on_unlock() sẽ từ chối ->
                # gửi kèm lệnh mở chốt dự phòng trực tiếp xuống YoloUNO để nút "Mở tủ khẩn cấp" luôn mở được cửa
                self.local.publish("cmnd/locker_node/Latch", "1", qos=1)
                self.local.publish("cmnd/locker_node/Buzzer", "1,1", qos=1)
                self.local.publish("cmnd/locker_node/Color", "00FF66", qos=1)
                if locker_db is not None:
                    locker_db.update_locker_state(1, state="OPEN_PICKUP", locked=0, db_path=self.db_path)
                    locker_db.log_event_db(
                        "PICKUP",
                        bay_id=1,
                        meta={"tracking_code": "EMERGENCY", "method": "CoreIOT_Emergency_Latch"},
                        db_path=self.db_path,
                    )
                self.coreiot.send_rpc_response(device, req_id, {"result": "ok", "mode": "emergency_latch"})
                print("[RPC] Mở tủ khẩn cấp (CAM != OCCUPIED): đã gửi Latch=1 trực tiếp tới LOCKER_NODE.")
            elif method == "resetLocker" and self._state.get("state") == "EMPTY":
                # Nếu CAM đã ở EMPTY, resetLocker trên CAM không đổi chốt -> gửi thêm Latch=0 khóa chốt lại
                self.local.publish("cmnd/locker_node/Latch", "0", qos=1)
                self.local.publish("cmnd/locker_node/Color", "00FF00", qos=1)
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
            bridge.check_overdue()
            time.sleep(5)
    except KeyboardInterrupt:
        bridge.stop()


if __name__ == "__main__":
    main()
