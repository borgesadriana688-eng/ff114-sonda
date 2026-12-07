import os, json, time, threading, base64
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

PORT = int(os.environ.get("PORT", "3000"))
PUBLIC = os.environ.get("PUBLIC_URL", "https://ff114-sonda.onrender.com").rstrip("/")
U = PUBLIC

def _vi(n):
    out = b""
    n = int(n)
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            out += bytes([b | 0x80])
        else:
            return out + bytes([b])

def _tag(f, w):
    return _vi((f << 3) | w)

def _pb_bool(f, v):
    return _tag(f, 0) + _vi(1 if v else 0)

def _pb_int(f, v):
    return _tag(f, 0) + _vi(v)

def _pb_str(f, s):
    b = str(s).encode()
    return _tag(f, 2) + _vi(len(b)) + b

def build_verinfo(U):
    # ordem de declaracao da classe HttpVerInfo extraida do global-metadata.dat
    return b"".join([
        _pb_bool(1, True),                 # is_server_open
        _pb_str(5, U + "/cdn/billboard/"), # billboard_cdn_url
        _pb_str(8, "1.114.1"),             # remote_version
        _pb_str(9, "1.114.1"),             # remote_option_version
        _pb_str(10, "1.114.1"),            # remote_option_version_astc
        _pb_str(11, U + "/cdn/"),          # backup_cdn_url
        _pb_str(23, U + "/cdn/img/"),      # img_cdn_url
        _pb_str(24, U),                    # core_url
        _pb_str(38, "OB50"),               # latest_release_version
    ])

MAX = 400
MODE = {"v": "json"}
LOG = []
LOCK = threading.Lock()

def cfg():
    try:
        return json.load(open("config.json"))
    except Exception:
        return {}

def rec(e):
    with LOCK:
        LOG.append(e)
        if len(LOG) > MAX:
            del LOG[:len(LOG)-MAX]
    try:
        with open("requests.log", "a") as f:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")
    except Exception:
        pass

class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(self, *a):
        pass
    def send_json(self, code, obj):
        b = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)
    def read_body(self):
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except Exception:
            n = 0
        raw = self.rfile.read(n) if n > 0 else b""
        try:
            return raw.decode("utf-8"), raw
        except Exception:
            return None, raw
    def handle_any(self, method):
        u = urlparse(self.path)
        text, raw = self.read_body()
        if text is not None:
            body = text[:2000]
        elif raw:
            body = "base64:" + base64.b64encode(raw[:600]).decode()
        else:
            body = ""
        path = u.path.rstrip("/") or "/"

        if path == "/__log":
            with LOCK:
                return self.send_json(200, {"total": len(LOG), "requests": LOG[-150:]})
        if path.startswith("/__mode/"):
            MODE["v"] = path.split("/__mode/",1)[1]
            return self.send_json(200, {"mode": MODE["v"]})
        if path == "/__clear":
            with LOCK:
                LOG.clear()
            return self.send_json(200, {"ok": True})
        if path == "/health":
            return self.send_json(200, {"ok": True, "public": PUBLIC, "logged": len(LOG)})

        rec({"t": time.strftime("%H:%M:%S"), "m": method, "p": u.path,
             "q": u.query, "host": self.headers.get("Host"),
             "ct": self.headers.get("Content-Type"), "n": len(raw), "b": body})

        c = cfg()
        low = u.path.lower()
        if low.startswith("/live") or "version" in low or "ver.php" in low:
            v = c.get("version", {})
            m = MODE["v"]
            if m == "pb":
                b = build_verinfo(U)
                self.send_response(200)
                self.send_header("Content-Type", "application/octet-stream")
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)
                return
            if m == "empty":
                return self.send_json(200, {})
            if m == "text":
                b = b"OK"
                self.send_response(200); self.send_header("Content-Type","text/plain")
                self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b); return
            if m == "gzip":
                import gzip
                b = gzip.compress(json.dumps(v).encode())
                self.send_response(200); self.send_header("Content-Type","application/json")
                self.send_header("Content-Encoding","gzip")
                self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b); return
            return self.send_json(200, v)
        if low.startswith("/cdn") or low.endswith((".zip",".bin",".obb",".bundle",".unity3d",".dat",".csv",".txt",".xml",".png",".jpg")):
            return self.send_json(404, {"error": "not_found", "path": u.path})
        return self.send_json(200, c.get("default", {}))
    def do_GET(self): self.handle_any("GET")
    def do_POST(self): self.handle_any("POST")
    def do_HEAD(self): self.handle_any("HEAD")
    def do_PUT(self): self.handle_any("PUT")
    def do_OPTIONS(self): self.handle_any("OPTIONS")

if __name__ == "__main__":
    print("sonda 1.114 on %s" % PORT, flush=True)
    ThreadingHTTPServer(("0.0.0.0", PORT), H).serve_forever()
