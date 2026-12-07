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


try:
    from Crypto.Cipher import AES
    _HAS_AES = True
except Exception:
    _HAS_AES = False

AES_KEY = b"Yg&tc%DEuh6%Zc^8"
AES_IV = b"6oyZDr22E3ychjM%"

def aes_dec(raw):
    if not _HAS_AES:
        return b""
    n = len(raw) // 16 * 16
    if n == 0:
        return b""
    return AES.new(AES_KEY, AES.MODE_CBC, AES_IV).decrypt(raw[:n])

def aes_enc(data):
    if not _HAS_AES:
        return data
    p = 16 - (len(data) % 16)
    return AES.new(AES_KEY, AES.MODE_CBC, AES_IV).encrypt(data + bytes([p]) * p)

def build_major_login_res(U, uid=100000001):
    # MajorLoginRes (schema real): account_id, lock/noti/ip_region, token, ttl,
    # server_url, emulator_score, kts, aes_ak, aes_aiv
    return b"".join([
        _pb_int(1, uid),
        _pb_str(2, "BR"),
        _pb_str(3, "BR"),
        _pb_str(4, "BR"),
        _pb_str(8, "ff114_token"),
        _pb_int(9, 86400),
        _pb_str(10, U),
        _pb_int(11, 0),
        _pb_int(21, int(time.time())),
        _tag(22, 2) + _vi(len(AES_KEY)) + AES_KEY,
        _tag(23, 2) + _vi(len(AES_IV)) + AES_IV,
    ])

def build_login_data_res(U, uid=100000001):
    # GetLoginDataRes: account_id, region, nickname, level, exp, likes
    return b"".join([
        _pb_int(1, uid),
        _pb_str(3, "BR"),
        _pb_str(4, "Player114"),
        _pb_int(6, 1),
        _pb_int(7, 0),
        _pb_int(21, 0),
    ])

MAX = 400
MODE = {"v": "json", "ml": "pb"}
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
            body = text[:4000]
        elif raw:
            body = "base64:" + base64.b64encode(raw[:3000]).decode()
        else:
            body = ""
        path = u.path.rstrip("/") or "/"

        if path == "/__log":
            with LOCK:
                return self.send_json(200, {"total": len(LOG), "requests": LOG[-150:]})
        if path.startswith("/__mode/ml/"):
            MODE["ml"] = path.split("/__mode/ml/", 1)[1]
            return self.send_json(200, {"ml": MODE["ml"]})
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

        if "getlogindata" in low:
            out = build_login_data_res(PUBLIC)
            if MODE["ml"] == "enc":
                out = aes_enc(out)
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(len(out)))
            self.end_headers()
            self.wfile.write(out)
            return

        if "majorlogin" in low or "major_login" in low:
            raw_b = raw
            try:
                txt = raw.decode("utf-8", "ignore").strip()
                if txt and all(ch in "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/=" for ch in txt):
                    raw_b = base64.b64decode(txt + "=" * (-len(txt) % 4))
            except Exception:
                pass
            dec = aes_dec(raw_b)
            printable = "".join(chr(x) if 32 <= x < 127 else "." for x in dec)
            rec({"t": time.strftime("%H:%M:%S"), "m": "DECRYPT", "p": "/MajorLogin",
                 "q": "", "host": "local", "ct": "aes", "n": len(dec),
                 "b": printable[:1500]})
            out = build_major_login_res(PUBLIC)
            if MODE["ml"] == "enc":
                out = aes_enc(out)
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(len(out)))
            self.end_headers()
            self.wfile.write(out)
            return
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
