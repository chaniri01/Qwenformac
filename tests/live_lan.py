"""Exercise the installed LAN service using a disposable user key, without logging secrets."""
import http.client
import json
from pathlib import Path
import secrets
import subprocess
import sys
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import lan


def request(host, port, path, key=None, data=None, method="GET"):
    headers = {}
    if key:
        headers["Authorization"] = "Bearer " + key
    if data is not None:
        headers["Content-Type"] = "application/json"
    conn = http.client.HTTPConnection(host, port, timeout=180)
    try:
        conn.request(method, path, json.dumps(data).encode() if data is not None else None, headers)
        resp = conn.getresponse()
        return resp.status, resp.read()
    finally:
        conn.close()


def main():
    control = Path.home() / "Applications/Qwen Console.app/Contents/MacOS/control"
    subprocess.run([str(control), "check-local"], check=True)
    addr = str(lan.active_interface().ip)
    status = subprocess.check_output([str(control), "status"], text=True)
    assert f"LAN: http://{addr}:{lan.PORT}/v1" in status

    def api(*args):
        return request(addr, lan.PORT, *args)

    def administrative(method, data):
        admin = json.loads(lan.SETTINGS.read_bytes())["auth"]["api_key"]
        result, _ = request("127.0.0.1", 8000, "/admin/api/sub-keys", admin, data, method)
        if not 200 <= result < 300:
            raise RuntimeError(f"Key management failed with status {result}")

    assert api("/v1/models")[0] == 401
    assert api("/v1/models", "invalid")[0] == 401
    assert api("/v1/chat/completions", None, {}, "POST")[0] == 401
    print("PASS missing and invalid keys refused")
    key = "ip-" + secrets.token_hex(32)
    administrative("POST", {"key": key, "name": "lan-test-" + uuid.uuid4().hex})
    try:
        assert api("/admin", key)[0] == 404
        assert api("/admin/api/models", key)[0] == 404
        assert api("/v1/models?redirect=1", key)[0] == 404
        print("PASS admin and unlisted routes unavailable")
        code, body = api("/v1/models", key)
        assert code == 200 and lan.MODEL.encode() in body, code
        print("PASS user key and model list")
        data = {"model": lan.MODEL, "messages": [{"role":"user","content":"Reply with just 42."}],
                "temperature": 0, "reasoning_effort": "off", "max_tokens": 32}
        code, body = api("/v1/chat/completions", key, data, "POST")
        assert code == 200 and "42" in json.loads(body)["choices"][0]["message"]["content"], code
        data["stream"] = True
        code, body = api("/v1/chat/completions", key, data, "POST")
        assert code == 200 and b"data: " in body and b"[DONE]" in body, code
        print("PASS authenticated chat and SSE")
    finally:
        administrative("DELETE", {"key": key})
    assert api("/v1/models", key)[0] == 401
    print("PASS revoked key refused")


if __name__ == "__main__":
    main()
