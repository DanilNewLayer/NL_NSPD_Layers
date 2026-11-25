"""Локальный WMS-мост для nspd.gov.ru.

Зачем: периметр nspd.gov.ru отдаёт 403, если в User-Agent встречается токен "QGIS"
(а также требует заголовок Referer). QGIS всегда добавляет "QGIS/<версия>/<ОС>" к
User-Agent, поэтому напрямую слои не открываются.

Мост слушает 127.0.0.1 и проксирует запросы к https://nspd.gov.ru, подменяя
User-Agent и Referer, а в ответах (XML/JSON) переписывая абсолютные ссылки на
nspd.gov.ru на адрес моста, чтобы QGIS и GetMap/GetFeatureInfo тянул тоже через мост.

Используется и отдельно, и внутри плагина QGIS.
"""

from __future__ import annotations

import gzip
import http.server
import re
import socket
import ssl
import threading
import urllib.error
import urllib.request

DEFAULT_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
UPSTREAM = "https://nspd.gov.ru"
PREFIX = "/nspd"

_URL_RE = re.compile(r"https?://nspd\.gov\.ru", re.IGNORECASE)
_LAYERS_RE = re.compile(r"[?&]layers=([0-9]+)")


class _Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "NspdBridge/1.0"

    # --- служебное ---
    def log_message(self, fmt, *args):  # тишина в консоли QGIS
        return

    def do_GET(self):
        self._proxy("GET")

    def do_POST(self):
        self._proxy("POST")

    def do_HEAD(self):
        self._proxy("HEAD")

    # --- основное ---
    def _target_url(self) -> str:
        path = self.path
        if path.startswith(PREFIX):
            path = path[len(PREFIX):]
        if not path.startswith("/"):
            path = "/" + path
        return UPSTREAM + path

    def _referer(self) -> str:
        m = _LAYERS_RE.search(self.path)
        if m:
            return f"{UPSTREAM}/map?active_layers={m.group(1)}"
        return f"{UPSTREAM}/map"

    def _proxy(self, method: str):
        url = self._target_url()
        body = None
        if method == "POST":
            length = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(length) if length else None

        req = urllib.request.Request(url, data=body, method=method)
        req.add_header("User-Agent", self.server.upstream_ua)
        req.add_header("Referer", self._referer())
        req.add_header("Accept", "*/*")
        req.add_header("Accept-Language", "ru-RU,ru;q=0.9,en;q=0.8")
        req.add_header("Accept-Encoding", "identity")
        for name in ("Content-Type",):
            if self.headers.get(name):
                req.add_header(name, self.headers[name])

        try:
            resp = self.server.opener.open(req, timeout=self.server.timeout)
            status = resp.status
            headers = resp.headers
            data = resp.read()
        except urllib.error.HTTPError as exc:
            status = exc.code
            headers = exc.headers
            data = exc.read()
        except Exception as exc:  # noqa: BLE001
            msg = f"bridge error: {exc}".encode("utf-8")
            self.send_response(502)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(msg)))
            self.send_header("Connection", "close")
            self.end_headers()
            if method != "HEAD":
                self.wfile.write(msg)
            return

        if status >= 400 and "getcapabilities" in self.path.lower():
            synth = _synthetic_capabilities(self.path, self.server.mount_url)
            if synth is not None:
                data, ctype = synth
                status = 200
                self.send_response(status)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Connection", "close")
                self.end_headers()
                if method != "HEAD":
                    try:
                        self.wfile.write(data)
                    except (BrokenPipeError, ConnectionResetError):
                        return
                return

        if headers.get("Content-Encoding", "").lower() == "gzip":
            try:
                data = gzip.decompress(data)
            except OSError:
                data = data
            headers_send = {k: v for k, v in headers.items()
                            if k.lower() not in ("content-encoding", "content-length")}
        else:
            headers_send = {k: v for k, v in headers.items()
                            if k.lower() not in ("content-length", "transfer-encoding", "connection")}

        ctype = headers.get("Content-Type", "")
        is_text = any(t in ctype.lower() for t in
                      ("xml", "json", "text", "html", "javascript"))

        if is_text:
            data, ctype = _rewrite_text(data, ctype, self.server.mount_url)

        self.send_response(status)
        if ctype:
            self.send_header("Content-Type", ctype)
        for key, value in headers_send.items():
            if key.lower() == "content-type":
                continue
            self.send_header(key, value)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Connection", "close")
        self.end_headers()
        if method != "HEAD":
            try:
                self.wfile.write(data)
            except (BrokenPipeError, ConnectionResetError):
                return


def _rewrite_text(data: bytes, ctype: str, mount_url: str) -> tuple[bytes, str]:
    """Перекодирует cp1251 -> utf-8 и заменяет абсолютные ссылки на мост."""
    text = None
    for enc in ("utf-8", "cp1251"):
        try:
            text = data.decode(enc)
            if enc != "utf-8":
                ctype = "text/xml; charset=utf-8" if "xml" in ctype.lower() else ctype
                if "charset" in ctype.lower():
                    ctype = re.sub(r"charset=[^;]+", "charset=utf-8", ctype)
                else:
                    ctype += "; charset=utf-8"
                text = text.replace('encoding="windows-1251"', 'encoding="utf-8"')
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        return data, ctype
    text = _URL_RE.sub(mount_url.rstrip("/"), text)
    return text.encode("utf-8"), ctype


_WMS_LAYER_RE = re.compile(r"/api/aeggis/v\d+/(\d+)/wms")

# Слои-подложки, у которых GetMap работает, а GetCapabilities сервер отдаёт 500.
# Для них мост собирает минимальные capabilities сам.
SYNTH_TITLES = {
    36344: "Ортофотопланы 2000",
    36345: "Ортофотопланы 10000",
}

_CAPS_TEMPLATE = """<?xml version="1.0" encoding="UTF-8"?>
<WMS_Capabilities version="1.3.0" xmlns="http://www.opengis.net/wms"
 xmlns:xlink="http://www.w3.org/1999/xlink">
<Service><Name>WMS</Name><Title>WMS Service</Title>
<OnlineResource xlink:href="{url}"/></Service>
<Capability>
<Request>
<GetCapabilities><Format>text/xml</Format><DCPType><HTTP><Get><OnlineResource xlink:href="{url}?"/></Get></HTTP></DCPType></GetCapabilities>
<GetMap><Format>image/png</Format><DCPType><HTTP><Get><OnlineResource xlink:href="{url}?"/></Get></HTTP></DCPType></GetMap>
</Request>
<Exception><Format>XML</Format></Exception>
<Layer queryable="0"><Name>{lid}</Name><Title>{title}</Title><CRS>EPSG:3857</CRS>
<EX_GeographicBoundingBox><westBoundLongitude>-180</westBoundLongitude>
<eastBoundLongitude>180</eastBoundLongitude>
<southBoundLatitude>-85.0511287798066</southBoundLatitude>
<northBoundLatitude>85.0511287798066</northBoundLatitude></EX_GeographicBoundingBox>
<BoundingBox CRS="EPSG:3857" minx="-20037508.34" miny="-20037508.34"
 maxx="20037508.34" maxy="20037508.34"/>
</Layer>
</Capability></WMS_Capabilities>
"""


def _synthetic_capabilities(path: str, mount_url: str):
    """Собирает capabilities для слоя, у которого сервер их не отдаёт."""
    m = _WMS_LAYER_RE.search(path)
    if not m:
        return None
    lid = int(m.group(1))
    title = SYNTH_TITLES.get(lid)
    if not title:
        return None
    url = mount_url.rstrip("/") + m.group(0)
    xml = _CAPS_TEMPLATE.format(url=url, lid=lid, title=title)
    return xml.encode("utf-8"), "text/xml; charset=utf-8"


class BridgeServer(http.server.ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, port: int = 8899, host: str = "127.0.0.1",
                 upstream_ua: str = DEFAULT_UA, timeout: float = 40.0):
        super().__init__((host, port), _Handler)
        self.upstream_ua = upstream_ua
        self.timeout = timeout
        ctx = ssl.create_default_context()
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPSHandler(context=ctx))
        self.mount_url = f"http://{host}:{self.server_address[1]}{PREFIX}"
        self._thread = None

    # удобные методы для плагина
    def start(self):
        self._thread = threading.Thread(target=self.serve_forever,
                                        name="nspd-bridge", daemon=True)
        self._thread.start()
        return self

    def stop(self):
        self.shutdown()
        self.server_close()

    @property
    def port(self) -> int:
        return self.server_address[1]

    def mount(self, path: str = "") -> str:
        return self.mount_url + path


def _free_port(start: int = 8899) -> int:
    for port in range(start, start + 50):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            if sock.connect_ex(("127.0.0.1", port)) != 0:
                return port
    raise RuntimeError("нет свободного порта")


if __name__ == "__main__":
    bridge = BridgeServer(port=_free_port()).start()
    print(f"bridge: {bridge.mount_url}  (Ctrl+C для выхода)")
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        bridge.stop()
