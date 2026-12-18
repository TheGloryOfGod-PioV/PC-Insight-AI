"""WSGI entry point. Each browser owns one isolated Python engine and database."""
from contextlib import contextmanager
from hashlib import sha256
from http.cookies import SimpleCookie, CookieError
from pathlib import Path
from threading import Lock, Event, Thread
from urllib.parse import urlsplit
import gzip
import hmac
import json
import os
import re
import secrets
import time

from . import services
from .catalog import CatalogSource
from .engine import Bridge, Engine
from .money import Clarify
from .portable import LIMIT
from .webfiles import Download

RPC_LIMIT = 15 * 1024 * 1024  # 10 MiB attachment, base64 and its metadata
IDLE = 30 * 60
MAX_ACTIVE = 12
ROOT = Path(__file__).resolve().parent
MIME = {"pdf": "application/pdf", "csv": "text/csv; charset=utf-8", "json": "application/json"}
HEADERS = [
    ("Cache-Control", "no-store"),
    ("X-Content-Type-Options", "nosniff"),
    ("Referrer-Policy", "no-referrer"),
    ("X-Frame-Options", "DENY"),
    ("Cross-Origin-Resource-Policy", "same-origin"),
    ("Content-Security-Policy", "default-src 'none'; img-src data:; style-src 'unsafe-inline'; "
     "script-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"),
]


def accepts_gzip(header):
    wildcard = False
    for item in header.lower().split(","):
        coding, *options = (part.strip() for part in item.split(";"))
        if coding not in ("gzip", "*"):
            continue
        quality = 1.0
        for option in options:
            key, sep, value = option.partition("=")
            if key.strip() == "q":
                try:
                    quality = float(value) if sep else 0
                except ValueError:
                    quality = 0
        if coding == "gzip":
            return 0 < quality <= 1
        wildcard = 0 < quality <= 1
    return wildcard


class BrowserKey:
    """Only local Windows sessions can use a separate per-workspace vault entry."""
    def __init__(self, profile, local):
        self.profile = profile
        self.value = ""
        self.vault = None
        if local:
            try:
                vault = services.windows_vault()
                self.value = vault.get_password("PCInsightAI-Web", profile) or ""
                self.vault = vault
            except Exception:
                pass

    def get(self):
        return self.value

    def set(self, value):
        if self.vault:
            try:
                if value:
                    self.vault.set_password("PCInsightAI-Web", self.profile, value)
                elif self.value:
                    self.vault.delete_password("PCInsightAI-Web", self.profile)
            except Exception as exc:
                raise Clarify("Windows 자격 증명 관리자에서 웹용 키를 변경하지 못했습니다.") from exc
        self.value = value


class Workspace:
    def __init__(self, profile, directory, parts, local):
        self.lock = Lock()
        self.busy = 0
        self.used = time.monotonic()
        self.directory = directory / profile
        self.parts = parts
        self.local = local
        self.engine = None
        self.keys = None

    def call(self, action, payload):
        with self.lock:
            if not self.keys:
                self.keys = BrowserKey(self.directory.name, self.local)
            with services.use_keys(self.keys):
                if self.engine is None:
                    self.directory.mkdir(mode=0o700, exist_ok=True)
                    db = self.directory / "workspace.sqlite3"
                    for path in (self.directory, db):
                        if path.is_symlink() or path.is_junction() or (path.is_file() and path.stat().st_nlink != 1):
                            raise OSError("Unexpected link in workspace")
                    # A local server shares its daily allowance across browsers on this PC.
                    budget = (self.directory.parent if self.local else self.directory) / "token-usage"
                    self.engine = Engine(self.parts, db, token_dir=budget, allow_hardware=self.local, web=True)
                bridge = Bridge(self.engine)

                def run(name, args):
                    reply = bridge.call(name, args)
                    if reply["ok"] and isinstance(reply["data"], dict) and "estimateDirty" in reply["data"]:
                        reply["data"]["web"] = dict(localHardware=self.local, persistentKey=bool(self.keys.vault))
                    return reply

                if action != "bootstrap":
                    return run(action, payload)
                # One round trip, fixed read operations only. A quota lookup failure
                # must not prevent access to the rest of the local workspace.
                initial = {}
                for field, command in (("dialogue", "lab.dialogue"), ("state", "state"), ("lab", "lab.status")):
                    reply = run(command, {})
                    if not reply["ok"]:
                        return reply
                    initial[field] = reply["data"]
                initial["quota"] = run("chatStatus", {}).get("data")
                return {"ok": True, "data": initial}

    def close(self):
        with self.lock:
            if self.engine:
                self.engine.close()
                self.engine = None
            self.keys = None


class WebApp:
    """One process with a bounded set of active profiles. Idle profiles reopen from SQLite."""
    def __init__(self, directory, origin, *, parts=None, local=False):
        self.origin = origin.rstrip("/")
        url = urlsplit(self.origin)
        if url.username or url.password or url.path or url.query or url.fragment or not url.hostname:
            raise ValueError("접속 주소를 확인하세요.")
        self.host = url.netloc.lower()
        self.loopback = url.scheme == "http" and url.hostname in ("127.0.0.1", "localhost")
        if not self.loopback and url.scheme != "https":
            raise ValueError("원격 서비스에는 HTTPS 주소가 필요합니다.")
        if local and not self.loopback:
            raise ValueError("원격 서비스에서 서버 PC를 수집할 수 없습니다.")
        self.local = local and os.name == "nt"
        self.directory = Path(directory).resolve() / ("local" if self.local else "browser")
        self.directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        if self.directory.is_symlink() or self.directory.is_junction():
            raise OSError("Unexpected data directory")
        self.parts = CatalogSource(parts if parts is not None else ROOT.parent / "data" / "parts")
        self.page = (ROOT / "web" / "index.html").read_bytes()
        self.compressed_page = gzip.compress(self.page, compresslevel=6, mtime=0)
        secret = self.directory / ".session-key"
        if not secret.exists():
            with secret.open("xb") as stream:
                stream.write(secrets.token_bytes(32))
        if secret.is_symlink() or secret.stat().st_nlink != 1 or secret.stat().st_size != 32:
            raise OSError("Check session secret")
        self.secret = secret.read_bytes()
        self.cookie = ("pci_" if self.loopback else "__Host-pci_") + sha256(self.origin.encode()).hexdigest()[:12]
        self.lock = Lock()
        self.workspaces = {}
        self.done = Event()
        self.reaper = Thread(target=self._cleanup, daemon=True)
        self.reaper.start()

    def _cleanup(self):
        while not self.done.wait(60):
            with self.lock:
                for profile, ws in list(self.workspaces.items()):
                    if not ws.busy and time.monotonic() - ws.used > IDLE:
                        self.workspaces.pop(profile).close()

    def close(self):
        self.done.set()
        self.reaper.join()
        with self.lock:
            for ws in self.workspaces.values():
                ws.close()
            self.workspaces.clear()

    @contextmanager
    def workspace(self, profile):
        with self.lock:
            if profile not in self.workspaces:
                if len(self.workspaces) >= MAX_ACTIVE:
                    raise Clarify("사용 중인 작업 공간이 많습니다. 잠시 뒤 다시 접속하세요.")
                self.workspaces[profile] = Workspace(profile, self.directory, self.parts, self.local)
            ws = self.workspaces[profile]
            ws.busy += 1
        try:
            yield ws
        finally:
            with self.lock:
                ws.busy -= 1
                ws.used = time.monotonic()

    def _sign(self, token):
        return hmac.new(self.secret, (self.origin + token).encode(), sha256).hexdigest()

    def _token(self, env):
        try:
            item = SimpleCookie(env.get("HTTP_COOKIE", "")).get(self.cookie)
            if item and re.fullmatch(r"[a-f0-9]{64}\.[a-f0-9]{64}", item.value):
                token, signature = item.value.split(".")
                if hmac.compare_digest(self._sign(token), signature):
                    return token
        except CookieError:
            pass
        return ""

    def __call__(self, env, start):
        def send(body, mime="application/json; charset=utf-8", status="200 OK", extra=()):
            is_json = not isinstance(body, bytes)
            if is_json:
                body = json.dumps(body, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()
            # Never cache dynamic responses or recompress binary downloads.
            headers = [*HEADERS, ("Content-Type", mime), *extra]
            if body is self.page or (is_json and len(body) >= 1024 and status == "200 OK"):
                headers.append(("Vary", "Accept-Encoding"))
                if accepts_gzip(env.get("HTTP_ACCEPT_ENCODING", "")):
                    body = self.compressed_page if body is self.page else gzip.compress(body, compresslevel=1, mtime=0)
                    headers.append(("Content-Encoding", "gzip"))
            start(status, [*headers, ("Content-Length", str(len(body)))])
            return [body]

        def error(message, status="400 Bad Request"):
            return send({"ok": False, "error": message}, status=status)

        if env.get("HTTP_HOST", "").lower() != self.host:
            return error("등록된 웹 주소로 접속하세요.", "403 Forbidden")
        if self.loopback and (env.get("REMOTE_ADDR") not in ("127.0.0.1", "::1") or
                              any(k.startswith(("HTTP_FORWARDED", "HTTP_X_FORWARDED_")) for k in env)):
            return error("이 PC에서만 접속할 수 있습니다.", "403 Forbidden")
        path, method = env["PATH_INFO"], env["REQUEST_METHOD"]
        if path == "/healthz" and method == "GET":
            return send({"ok": True})
        token = self._token(env)
        if path == "/" and method == "GET":
            token = token or secrets.token_hex(32)
            cookie = f"{self.cookie}={token}.{self._sign(token)}; Path=/; Max-Age=31536000; HttpOnly; SameSite=Lax"
            if not self.loopback:
                cookie += "; Secure"
            return send(self.page, "text/html; charset=utf-8", extra=[("Set-Cookie", cookie)])
        if path not in ("/api/rpc", "/api/backup"):
            return error("페이지를 찾을 수 없습니다.", "404 Not Found")
        if method != "POST":
            return error("POST 요청이 필요합니다.", "405 Method Not Allowed")
        if env.get("HTTP_ORIGIN") != self.origin or env.get("HTTP_X_PC_INSIGHT") != "web":
            return error("같은 웹 화면에서 다시 시도하세요.", "403 Forbidden")
        if not token:
            return error("브라우저 쿠키를 허용하고 새로고침하세요.", "401 Unauthorized")
        upload = path == "/api/backup"
        if env.get("CONTENT_TYPE", "").split(";")[0] != ("application/octet-stream" if upload else "application/json"):
            return error("요청 형식을 확인하세요.", "415 Unsupported Media Type")
        try:
            size = int(env.get("CONTENT_LENGTH") or 0)
            if not 0 < size <= (LIMIT if upload else RPC_LIMIT):
                return error("파일 크기를 확인하세요.", "413 Content Too Large")
            data = env["wsgi.input"].read(size)
            if len(data) != size:
                return error("전송이 중단됐습니다.")
            if upload:
                action, payload = "lab.backup", {"action": "preview", "upload": data}
            else:
                request = json.loads(data.decode("utf-8"))
                if not isinstance(request, dict):
                    return error("요청 형식을 확인하세요.")
                action, payload = request.get("action"), request.get("payload", {})
                if not isinstance(action, str) or not isinstance(payload, dict):
                    return error("요청 형식을 확인하세요.")
            # Keep room for timestamped backups and token records on Windows paths.
            profile = sha256(token.encode()).hexdigest()[:32]
            with self.workspace(profile) as ws:
                result = ws.call(action, payload)
            file = result.get("data")
            if isinstance(file, Download):
                mime = MIME[file.name.rsplit(".", 1)[-1]]
                return send(file.data, mime, extra=[("Content-Disposition", f'attachment; filename="{file.name}"')])
            return send(result)
        except Clarify as exc:
            return error(str(exc))
        except (ValueError, RecursionError):
            return error("요청 내용을 확인하세요.")
        except Exception:
            return error("웹 작업 공간을 열지 못했습니다. 저장 위치와 서버 상태를 확인하세요.", "500 Internal Server Error")
