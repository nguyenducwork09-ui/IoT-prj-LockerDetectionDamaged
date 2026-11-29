"""Client MQTT kết nối CoreIOT Gateway API: v1/gateway/connect, telemetry, attributes, rpc (TV2)."""

from __future__ import annotations

import json
import threading
import time
from typing import Any, Callable

import paho.mqtt.client as mqtt

from offline_buffer import OfflineBuffer

RpcHandler = Callable[[str, int, str, dict[str, Any]], None]
AttrHandler = Callable[[str, dict[str, Any]], None]


class CoreIOTClient:
    def __init__(
        self,
        host: str,
        port: int,
        access_token: str,
        offline_buffer: OfflineBuffer,
        on_rpc: RpcHandler | None = None,
        on_attributes: AttrHandler | None = None,
    ) -> None:
        self.host = host.strip()
        self.port = int(port)
        self.access_token = access_token.strip()
        self.buffer = offline_buffer
        self.on_rpc = on_rpc
        self.on_attributes = on_attributes

        self.enabled = bool(self.access_token) and not self.access_token.startswith("YOUR_")
        self._connected = False
        self._devices: set[str] = set()
        self._lock = threading.Lock()
        self._client: mqtt.Client | None = None

        if self.enabled:
            client = mqtt.Client(
                callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
                client_id="smart_locker_gateway",
            )
            client.username_pw_set(self.access_token, "")
            client.reconnect_delay_set(min_delay=2, max_delay=30)
            client.on_connect = self._handle_connect
            client.on_disconnect = self._handle_disconnect
            client.on_message = self._handle_message
            self._client = client

    def start(self) -> None:
        if not self.enabled or not self._client:
            print(
                "[COREIOT] Chưa cấu hình COREIOT_ACCESS_TOKEN trong .env -> tạm chạy offline (vẫn đệm vào SQLite)."
            )
            return
        print(f"[COREIOT] Đang kết nối tới {self.host}:{self.port} ...")
        self._client.connect_async(self.host, self.port, keepalive=60)
        self._client.loop_start()

    def stop(self) -> None:
        if self._client:
            self._client.loop_stop()
            self._client.disconnect()

    def is_connected(self) -> bool:
        return self.enabled and self._connected

    def connect_device(self, device: str) -> None:
        with self._lock:
            self._devices.add(device)
        if self.is_connected() and self._client:
            self._client.publish("v1/gateway/connect", json.dumps({"device": device}), qos=1)

    def disconnect_device(self, device: str) -> None:
        with self._lock:
            self._devices.discard(device)
        if self.is_connected() and self._client:
            self._client.publish("v1/gateway/disconnect", json.dumps({"device": device}), qos=1)

    def send_telemetry(
        self,
        device: str,
        values: dict[str, Any],
        ts_ms: int | None = None,
    ) -> None:
        if not values:
            return
        payload = json.dumps(
            {device: [{"ts": ts_ms or int(time.time() * 1000), "values": values}]}
        )
        self._publish_or_buffer("v1/gateway/telemetry", payload)

    def send_attributes(self, device: str, attrs: dict[str, Any]) -> None:
        if not attrs:
            return
        payload = json.dumps({device: attrs})
        self._publish_or_buffer("v1/gateway/attributes", payload)

    def send_rpc_response(self, device: str, req_id: int, data: dict[str, Any]) -> None:
        if not self.is_connected() or not self._client:
            return
        payload = json.dumps({"device": device, "id": req_id, "data": data})
        self._client.publish("v1/gateway/rpc", payload, qos=1)

    def _publish_or_buffer(self, topic: str, payload: str) -> None:
        if self.is_connected() and self._client:
            info = self._client.publish(topic, payload, qos=1)
            if info.rc == mqtt.MQTT_ERR_SUCCESS:
                return
        self.buffer.enqueue(topic, payload)

    def _flush_buffer(self) -> None:
        if not self.is_connected() or not self._client:
            return
        total = self.buffer.count()
        if total == 0:
            return
        print(f"[COREIOT] Đang gửi bù {total} bản tin từ bộ đệm SQLite...")
        while self.is_connected():
            batch = self.buffer.peek_batch(limit=50)
            if not batch:
                break
            sent_ids: list[int] = []
            for row_id, topic, payload in batch:
                info = self._client.publish(topic, payload, qos=1)
                if info.rc != mqtt.MQTT_ERR_SUCCESS:
                    break
                sent_ids.append(row_id)
            self.buffer.delete_ids(sent_ids)
            if len(sent_ids) < len(batch):
                break

    def _handle_connect(
        self,
        client: mqtt.Client,
        userdata: Any,
        flags: mqtt.ConnectFlags,
        reason_code: mqtt.ReasonCode,
        properties: Any,
    ) -> None:
        if reason_code.is_failure:
            print(f"[COREIOT] Kết nối thất bại: {reason_code}")
            self._connected = False
            return

        self._connected = True
        print(f"[COREIOT] Đã kết nối tới {self.host}:{self.port}")
        client.subscribe("v1/gateway/rpc", qos=1)
        client.subscribe("v1/gateway/attributes", qos=1)

        with self._lock:
            devices = list(self._devices)
        for dev in devices:
            client.publish("v1/gateway/connect", json.dumps({"device": dev}), qos=1)

        threading.Thread(target=self._flush_buffer, name="coreiot_flush", daemon=True).start()

    def _handle_disconnect(
        self,
        client: mqtt.Client,
        userdata: Any,
        disconnect_flags: mqtt.DisconnectFlags,
        reason_code: mqtt.ReasonCode,
        properties: Any,
    ) -> None:
        self._connected = False
        print(f"[COREIOT] Mất kết nối ({reason_code}), sẽ tự động kết nối lại...")

    def _handle_message(
        self,
        client: mqtt.Client,
        userdata: Any,
        msg: mqtt.MQTTMessage,
    ) -> None:
        if msg.topic == "v1/gateway/attributes" and self.on_attributes:
            try:
                doc = json.loads(msg.payload.decode("utf-8"))
                device = str(doc.get("device", ""))
                data = doc.get("data", {}) or {}
                if device and isinstance(data, dict):
                    self.on_attributes(device, data)
            except Exception as exc:
                print(f"[COREIOT] Lỗi parse Shared Attributes: {exc}")
            return

        if msg.topic != "v1/gateway/rpc" or not self.on_rpc:
            return
        try:
            doc = json.loads(msg.payload.decode("utf-8"))
            device = str(doc.get("device", ""))
            data = doc.get("data", {}) or {}
            req_id = int(data.get("id", 0))
            method = str(data.get("method", ""))
            params = data.get("params") or {}
            if not isinstance(params, dict):
                params = {}
            self.on_rpc(device, req_id, method, params)
        except Exception as exc:
            print(f"[COREIOT] Lỗi parse RPC: {exc}")
