"""Run three simulated UI tool calls against the managed localhost API."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import urllib.request

MODEL = "Qwen4-35B-A3B-oQ4e-mtp"
URL = "http://127.0.0.1:8000/v1/chat/completions"
BUTTONS = {17: "뒤로", 42: "인쇄", 81: "취소"}
CASES = {
    "tap": ("화면에서 인쇄 버튼을 누르세요.", {"node_id": 42}),
    "scroll": ("화면을 아래 방향으로 한 번 스크롤하세요.", {"direction": "down"}),
    "find": ("이름이 취소인 요소를 찾아주세요. 누르지 마세요.", {"label": "취소"}),
}


def tool(name, description, field, kind, choices):
    return {"type": "function", "function": {
        "name": name, "description": description,
        "parameters": {"type": "object", "additionalProperties": False,
                       "required": [field], "properties": {field: {"type": kind, "enum": choices}}}}}


TOOLS = [
    tool("tap", "Simulate tapping a button by integer ID", "node_id", "integer", list(BUTTONS)),
    tool("scroll", "Simulate scrolling one page", "direction", "string", ["up", "down"]),
    tool("find", "Look up a button by its exact label without tapping", "label", "string", list(BUTTONS.values())),
]


def simulate(name, args):
    # Generated arguments are untrusted. No device or subprocess is involved.
    if type(args) is not dict:
        raise ValueError("Expected a JSON object")
    if name == "tap" and set(args) == {"node_id"}:
        node = args["node_id"]
        if type(node) is int and node in BUTTONS:
            return {"label": BUTTONS[node], "simulated": True}
    if name == "scroll" and set(args) == {"direction"} and args["direction"] in ("up", "down"):
        return {"moved": args["direction"], "simulated": True}
    if name == "find" and set(args) == {"label"}:
        for node, label in BUTTONS.items():
            if label == args["label"]:
                return {"node_id": node, "simulated": True}
    raise ValueError("Unknown function or invalid arguments")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def user_key():
    home = Path.home()
    control = home / "Applications/Qwen Console.app/Contents/MacOS/control"
    subprocess.run([str(control), "status"], check=True)
    settings = json.loads((home / ".omlx/settings.json").read_text())
    name = os.getenv("QWEN_KEY_NAME", "IngenuityPrint-local")
    keys = [s["key"] for s in settings["auth"]["sub_keys"] if s["name"] == name]
    if len(keys) != 1 or not keys[0] or keys[0] == settings["auth"]["api_key"]:
        raise ValueError("Create one named user key in API 키 관리, then set QWEN_KEY_NAME.")
    return keys[0]


def chat(key, messages, effort, first):
    payload = {"model": MODEL, "messages": messages, "reasoning_effort": effort,
               "max_tokens": 1024, "temperature": 0, "tools": TOOLS,
               "tool_choice": "auto" if first else "none"}
    request = urllib.request.Request(URL, data=json.dumps(payload).encode(),
                                    headers={"Authorization": "Bearer " + key,
                                             "Content-Type": "application/json"})
    client = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect)
    with client.open(request, timeout=300) as response:
        choice = json.load(response)["choices"][0]
    if choice["finish_reason"] == "length":
        raise ValueError("Truncated response")
    return choice["message"]


def run_case(key, name, effort):
    prompt, expected = CASES[name]
    messages = [{"role": "system", "content": "Use exactly one matching tool for the instruction. "
                 "After the tool result, summarize it in one short Korean sentence. "
                 "This is a simulated screen. Buttons: 17=뒤로, 42=인쇄, 81=취소."},
                {"role": "user", "content": prompt}]
    answer = chat(key, messages, effort, True)
    calls = answer.get("tool_calls") or []
    if len(calls) != 1 or calls[0].get("type") != "function" or not calls[0].get("id"):
        raise ValueError("Expected one identified function call")
    call = calls[0]["function"]
    args = json.loads(call["arguments"])
    if call["name"] != name or args != expected:
        raise ValueError(f"Unexpected selection for {name}. No action taken.")
    result = simulate(call["name"], args)
    print(name, json.dumps(args, ensure_ascii=False), "->", json.dumps(result, ensure_ascii=False))
    messages += [{"role": "assistant", "content": "", "tool_calls": calls},
                 {"role": "tool", "tool_call_id": calls[0]["id"], "content": json.dumps(result, ensure_ascii=False)}]
    final = chat(key, messages, effort, False)
    if final.get("tool_calls") or not final.get("content"):
        raise ValueError("Expected a final text response")
    print(final["content"].strip())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("example", nargs="?", default="all", choices=[*CASES, "all"])
    parser.add_argument("--effort", choices=["off", "low", "high", "xhigh"], default="off")
    args = parser.parse_args()
    token = user_key()
    for which in CASES if args.example == "all" else [args.example]:
        run_case(token, which, args.effort)
