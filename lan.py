"""Expose only authenticated Qwen inference on one directly connected private IPv4 subnet."""
import asyncio
import hmac
import ipaddress
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import time

MODEL = "Qwen4-35B-A3B-oQ4e-mtp"
ROUTES = {("GET", "/v1/models"), ("POST", "/v1/chat/completions")}
NETWORKS = [ipaddress.ip_network(c) for c in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")]
BASE = Path.home() / ".omlx"
SETTINGS = BASE / "settings.json"
FOLDER = BASE / "qwen-lan"
PREF = FOLDER / "enabled"
LABEL = "local.ingenuityprint.qwen.lan"
PORT = 8001
MAX_BODY = 32 * 1024**2


def interface(cidr):
    addr = ipaddress.IPv4Interface(cidr)
    if (not any(addr.network.subnet_of(r) for r in NETWORKS)
            or addr.ip in (addr.network.network_address, addr.network.broadcast_address)):
        raise ValueError("Choose a private LAN interface.")
    return addr


def allowed_client(addr, host):
    try:
        return ipaddress.IPv4Address(host) in addr.network
    except ValueError:
        return False


def authorized(path, header):
    if header[:7].lower() != "bearer " or not header.isascii():
        return False
    value = header[7:]
    try:
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
            return False
        settings = json.loads(path.read_bytes())
        server, auth = settings["server"], settings["auth"]
        if (server["host"] != "127.0.0.1" or server["port"] != 8000 or not auth["api_key"]
                or auth["skip_api_key_verification"] is not False
                or auth["allow_unauthenticated_inference"] is not False
                or hmac.compare_digest(value, auth["api_key"]) or len(value) < 32):
            return False
        return any(hmac.compare_digest(value, item["key"]) for item in auth["sub_keys"])
    except (OSError, KeyError, TypeError, ValueError):
        return False


def valid_chat(data):
    if not isinstance(data, dict) or data.get("model") != MODEL:
        return False
    messages = data.get("messages")
    if not isinstance(messages, list) or not messages:
        return False
    for message in messages:
        if not isinstance(message, dict):
            return False
        content = message.get("content")
        if content is None or isinstance(content, str):
            continue
        if not isinstance(content, list):
            return False
        for part in content:
            if not isinstance(part, dict):
                return False
            if part.get("type") == "text" and isinstance(part.get("text"), str):
                continue
            image = part.get("image_url")
            url = image.get("url") if isinstance(image, dict) else image
            if (part.get("type") != "image_url" or not isinstance(url, str)
                    or not re.match(r"^data:image/(png|jpeg|webp);base64,", url)):
                return False
    return True


def application(addr):
    import httpx
    from starlette.requests import Request, ClientDisconnect
    from starlette.responses import JSONResponse, StreamingResponse

    async def forward(request):
        def error(status, message):
            return JSONResponse({"error": {"message": message}}, status_code=status)

        if not request.client or not allowed_client(addr, request.client.host):
            return error(403, "Outside LAN.")
        path = request.scope["path"]
        if (request.method, path) not in ROUTES or request.scope["query_string"]:
            return error(404, "Unknown endpoint.")
        credentials = request.headers.getlist("authorization")
        if len(credentials) != 1 or not authorized(SETTINGS, credentials[0]):
            return error(401, "A valid user key is required.")
        body = None
        if request.method == "POST":
            if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
                return error(415, "Expected JSON.")
            try:
                raw = bytearray()
                async with asyncio.timeout(60):
                    async for chunk in request.stream():
                        if len(raw) + len(chunk) > MAX_BODY:
                            return error(413, "Request too large.")
                        raw.extend(chunk)
                body = json.loads(raw)
                if not valid_chat(body):
                    return error(400, "Expected a Qwen4 chat with text or inline images.")
            except (ValueError, RecursionError, ClientDisconnect, TimeoutError):
                return error(400, "Invalid request.")
        # Verify that the loopback listener still belongs to the managed oMLX job.
        control = Path(__file__).resolve().parents[1] / "MacOS/control"
        if (await asyncio.to_thread(command, str(control), "check-local")).returncode:
            return error(503, "Model server unavailable.")
        # Do not forward client-controlled host, cookies, forwarding headers or query strings.
        client = httpx.AsyncClient(trust_env=False, timeout=httpx.Timeout(900, connect=5))
        try:
            req = client.build_request(request.method, "http://127.0.0.1:8000" + path,
                                       headers={"Authorization": credentials[0]}, json=body)
            upstream = await client.send(req, stream=True, follow_redirects=False)
        except (httpx.HTTPError, ValueError):
            await client.aclose()
            return error(502, "Model server unavailable.")
        if upstream.status_code != 200:
            status = upstream.status_code
            await upstream.aclose()
            await client.aclose()
            return error(status if 400 <= status <= 599 else 502, "Model request failed.")

        async def chunks():
            try:
                async for chunk in upstream.aiter_bytes():
                    yield chunk
            finally:
                await upstream.aclose()
                await client.aclose()

        mime = upstream.headers.get("content-type", "").split(";")[0]
        return StreamingResponse(chunks(), media_type="text/event-stream" if mime == "text/event-stream"
                                 else "application/json", headers={"Cache-Control": "no-store"})

    async def app(scope, receive, send):
        response = await forward(Request(scope, receive))
        await response(scope, receive, send)

    return app


def command(*args):
    return subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, timeout=10)


def active_interface():
    route = command("/sbin/route", "-n", "get", "default").stdout
    match = re.search(r"interface:\s+(en\d+)\s", route)
    if not match:
        raise ValueError("Connect Wi-Fi or Ethernet on a private LAN.")
    info = command("/sbin/ifconfig", match[1]).stdout
    match = re.search(r"\binet ([0-9.]+) netmask (0x[0-9a-f]+)", info)
    if not match:
        raise ValueError("No IPv4 LAN address.")
    mask = ipaddress.IPv4Address(int(match[2], 16))
    return interface(f"{match[1]}/{mask}")


def serve(addr):
    import uvicorn
    if addr != active_interface():
        raise ValueError("LAN address changed.")
    uvicorn.run(application(addr), host=str(addr.ip), port=PORT, http="h11", ws="none",
                proxy_headers=False, lifespan="off",
                access_log=False, log_level="critical", limit_concurrency=12, timeout_keep_alive=10,
                timeout_graceful_shutdown=3)


def job():
    item = command("/bin/launchctl", "list", LABEL)
    if item.returncode:
        return None
    if str(Path(__file__).resolve()) not in item.stdout:
        raise ValueError("Another program owns the LAN launch label.")
    return item.stdout


def listening():
    info = job()
    if not info:
        return None
    pid = re.search(r'"PID" = (\d+);', info)
    if not pid:
        return None
    result = command("/usr/sbin/lsof", "-nP", "-a", "-p", pid[1], f"-iTCP:{PORT}",
                     "-sTCP:LISTEN", "-Fpn")
    match = re.search(rf"^n([\d.]+):{PORT}$", result.stdout, re.MULTILINE)
    if not match:
        return None
    return f"http://{match[1]}:{PORT}/v1"


def stop():
    if job() is None:
        return
    if command("/bin/launchctl", "remove", LABEL).returncode:
        raise ValueError("Could not stop LAN service.")
    for _ in range(50):
        if job() is None:
            return
        time.sleep(.1)
    raise ValueError("Timed out stopping LAN service.")


def manage(action):
    if action == "status":
        return listening()
    if action in ("off", "stop"):
        if action == "off":
            PREF.unlink(missing_ok=True)
        stop()
        return None
    if action not in ("on", "resume"):
        raise ValueError("Unknown LAN action.")
    if action == "resume" and not PREF.is_file():
        return None
    addr = active_interface()
    if action == "resume" and PREF.read_text() != str(addr):
        stop()
        raise ValueError("LAN changed. Enable sharing again on a trusted network.")
    url = listening()
    if url == f"http://{addr.ip}:{PORT}/v1":
        return url
    stop()
    result = command("/bin/launchctl", "submit", "-l", LABEL, "--", sys.executable, "-I", "-B",
                     str(Path(__file__).resolve()), "serve", str(addr))
    if result.returncode:
        raise ValueError("Could not launch LAN service.")
    for _ in range(60):
        time.sleep(.2)
        url = listening()
        if url:
            PREF.write_text(str(addr))
            return url
    stop()
    raise ValueError(f"Cannot listen on {addr.ip}:{PORT}. Check port and network access.")


if __name__ == "__main__":
    import fcntl
    os.umask(0o077)
    site = Path(sys.executable).parents[2] / "framework-mlx-base/lib/python3.11/site-packages"
    sys.path.insert(0, str(site))
    try:
        FOLDER.mkdir(mode=0o700, exist_ok=True)
        info = FOLDER.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise ValueError("Unsafe LAN configuration directory.")
        if sys.argv[1] == "serve":
            serve(interface(sys.argv[2]))
        else:
            with (FOLDER / "control.lock").open("a") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX)
                print(manage(sys.argv[1]) or "")
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        sys.exit(str(exc))
