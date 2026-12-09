import base64
import json
import os
import subprocess
import sys
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer

DEFAULT_SUB = "https://vpnkeys.me/sub/happ/for_russia"
SOCKS_PORT = 10808
API_PORT = 10809
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
XRAY_BIN = os.path.join(BASE_DIR, "xray.exe" if os.name == "nt" else "xray")
CONFIG_PATH = os.path.join(BASE_DIR, "current_config.json")

cached_servers = []
xray_proc = None


def parse_vless(uri: str, idx: int):
    parsed = urllib.parse.urlparse(uri)
    uuid = parsed.username
    host = parsed.hostname
    port = parsed.port or 443
    params = dict(urllib.parse.parse_qsl(parsed.query))
    name = urllib.parse.unquote(parsed.fragment) if parsed.fragment else f"VLESS #{idx + 1} ({host})"

    security = params.get("security", "none")
    network = params.get("type", "tcp")

    stream_settings = {"network": network, "security": security}

    if security == "reality":
        stream_settings["realitySettings"] = {
            "show": False,
            "fingerprint": params.get("fp", "chrome"),
            "serverName": params.get("sni", ""),
            "publicKey": params.get("pbk", ""),
            "shortId": params.get("sid", ""),
            "spiderX": params.get("spx", "/")
        }
    elif security == "tls":
        stream_settings["tlsSettings"] = {
            "serverName": params.get("sni", host),
            "fingerprint": params.get("fp", "chrome")
        }

    if network == "ws":
        stream_settings["wsSettings"] = {
            "path": params.get("path", "/"),
            "headers": {"Host": params.get("host", params.get("sni", host))}
        }
    elif network == "grpc":
        stream_settings["grpcSettings"] = {
            "serviceName": params.get("serviceName", "")
        }

    user_obj = {"id": uuid, "encryption": params.get("encryption", "none")}
    if params.get("flow"):
        user_obj["flow"] = params["flow"]

    outbound = {
        "protocol": "vless",
        "settings": {
            "vnext": [{
                "address": host,
                "port": int(port),
                "users": [user_obj]
            }]
        },
        "streamSettings": stream_settings
    }
    return {"name": name, "outbound": outbound}


def fetch_subscription(url: str = DEFAULT_SUB):
    global cached_servers
    req = urllib.request.Request(url, headers={"User-Agent": "Happ/1.0"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        raw = resp.read().decode("utf-8", errors="ignore").strip()

    if "://" not in raw and not raw.startswith("{"):
        try:
            padded = raw + "=" * (-len(raw) % 4)
            raw = base64.b64decode(padded).decode("utf-8", errors="ignore")
        except Exception:
            pass

    servers = []
    if raw.startswith("{") or raw.startswith("["):
        data = json.loads(raw)
        outbounds = data.get("outbounds", data if isinstance(data, list) else [])
        for i, out in enumerate(outbounds):
            if out.get("protocol") in ("vless", "vmess", "trojan", "shadowsocks"):
                servers.append({"name": out.get("tag", f"Server #{i + 1}"), "outbound": out})
    else:
        for i, line in enumerate(raw.splitlines()):
            line = line.strip()
            if line.startswith("vless://"):
                try:
                    servers.append(parse_vless(line, i))
                except Exception:
                    pass

    if servers:
        cached_servers = servers
    return cached_servers


def start_xray(outbound: dict):
    global xray_proc
    stop_xray()

    if not os.path.exists(XRAY_BIN):
        raise FileNotFoundError(f"Не найден {XRAY_BIN}. Положите xray.exe в папку bridge!")

    config = {
        "log": {"loglevel": "warning"},
        "inbounds": [{
            "listen": "127.0.0.1",
            "port": SOCKS_PORT,
            "protocol": "socks",
            "settings": {"auth": "noauth", "udp": True}
        }],
        "outbounds": [
            outbound,
            {"protocol": "freedom", "tag": "direct"}
        ]
    }

    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(config, f, indent=2, ensure_ascii=False)

    creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    xray_proc = subprocess.Popen([XRAY_BIN, "run", "-c", CONFIG_PATH], creationflags=creationflags)


def stop_xray():
    global xray_proc
    if xray_proc and xray_proc.poll() is None:
        xray_proc.terminate()
        xray_proc.wait(timeout=3)
    xray_proc = None


class Handler(BaseHTTPRequestHandler):
    def _send(self, code: int, payload: dict):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self._send(200, {"ok": True})

    def do_GET(self):
        if self.path == "/servers":
            try:
                srvs = cached_servers or fetch_subscription(DEFAULT_SUB)
                self._send(200, {"servers": [{"name": s["name"]} for s in srvs]})
            except Exception as e:
                self._send(500, {"error": str(e)})
        else:
            self._send(404, {"error": "Not found"})

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        data = json.loads(self.rfile.read(length).decode("utf-8")) if length else {}

        if self.path == "/refresh":
            try:
                url = data.get("url") or DEFAULT_SUB
                srvs = fetch_subscription(url)
                self._send(200, {"servers": [{"name": s["name"]} for s in srvs]})
            except Exception as e:
                self._send(500, {"error": str(e)})

        elif self.path == "/connect":
            try:
                url = data.get("url") or DEFAULT_SUB
                idx = int(data.get("index", 0))
                srvs = cached_servers or fetch_subscription(url)
                target = srvs[idx if idx < len(srvs) else 0]
                start_xray(target["outbound"])
                self._send(200, {"ok": True, "server": target["name"]})
            except Exception as e:
                self._send(500, {"error": str(e)})

        elif self.path == "/disconnect":
            stop_xray()
            self._send(200, {"ok": True})

        else:
            self._send(404, {"error": "Not found"})

    def log_message(self, format, *args):
        pass


if __name__ == "__main__":
    print(f"[VPNKeys Bridge] Загрузка подписки {DEFAULT_SUB}...")
    try:
        srvs = fetch_subscription(DEFAULT_SUB)
        print(f"[VPNKeys Bridge] Загружено серверов: {len(srvs)}")
    except Exception as e:
        print(f"[VPNKeys Bridge] Ошибка первичной загрузки: {e}")

    print(f"[VPNKeys Bridge] Локальный сервер запущен на 127.0.0.1:{API_PORT}")
    try:
        HTTPServer(("127.0.0.1", API_PORT), Handler).serve_forever()
    except KeyboardInterrupt:
        stop_xray()
        sys.exit(0)
