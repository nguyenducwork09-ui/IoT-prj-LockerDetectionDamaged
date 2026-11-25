"""HTTP server phục vụ file .bin OTA cho Tasmota (TV2)."""

from __future__ import annotations

import argparse
import functools
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


class _QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, fmt: str, *args: object) -> None:
        print(f"[OTA-HTTP] {self.address_string()} - {fmt % args}")


def start_ota_server_background(
    host: str = "0.0.0.0",
    port: int = 8000,
    bin_dir: str = "gateway/ota_bins",
) -> ThreadingHTTPServer:
    root = Path(bin_dir).resolve()
    root.mkdir(parents=True, exist_ok=True)
    handler = functools.partial(_QuietHandler, directory=str(root))
    server = ThreadingHTTPServer((host, port), handler)
    thread = threading.Thread(target=server.serve_forever, name="ota_http", daemon=True)
    thread.start()
    print(f"[OTA-HTTP] Phục vụ file .bin tại http://{host}:{port}/ (thư mục: {root})")
    return server


def main() -> None:
    parser = argparse.ArgumentParser(description="HTTP OTA server cho LOCKER_NODE (Tasmota)")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--dir", default="gateway/ota_bins")
    args = parser.parse_args()

    srv = start_ota_server_background(args.host, args.port, args.dir)
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        print("\n[OTA-HTTP] Đang dừng server...")
        srv.shutdown()
        srv.server_close()


if __name__ == "__main__":
    main()
