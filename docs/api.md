# Calling Qwen4 from an application

On the server Mac use `POST http://127.0.0.1:8000/v1/chat/completions`. From another PC on the same trusted subnet, use the full address copied from **사내 접속 → 채팅 주소 복사**. The LAN endpoint uses HTTP on port 8001. Set `Content-Type: application/json` and supply the user credential in the `Authorization` header using the `Bearer` scheme. Keep secrets out of the request body.

## 1. Ask for a tool call

```json
{
  "model": "Qwen4-35B-A3B-oQ4e-mtp",
  "reasoning_effort": "low",
  "temperature": 0,
  "max_tokens": 1024,
  "messages": [
    {"role": "system", "content": "Simulated UI. Use one tool. Button 42 is 인쇄 and 81 is 취소."},
    {"role": "user", "content": "인쇄 버튼을 누르세요."}
  ],
  "tools": [{
    "type": "function",
    "function": {
      "name": "tap",
      "description": "Select a button in the simulated UI.",
      "parameters": {
        "type": "object",
        "properties": {"node_id": {"type": "integer", "enum": [42, 81]}},
        "required": ["node_id"],
        "additionalProperties": false
      }
    }
  }],
  "tool_choice": "auto"
}
```

The top-level `reasoning_effort` changes one request. Try `off` and `low` for simple selections, then compare `high` or `xhigh` on ambiguous tasks. Count reasoning and output against the completion budget. If `finish_reason` is `length`, discard the partial call.

## 2. Validate the selection

A possible `choices[0].message` looks like this. The ID is illustrative.

```json
{
  "role": "assistant",
  "content": "",
  "tool_calls": [{
    "id": "call_example",
    "type": "function",
    "function": {"name": "tap", "arguments": "{\"node_id\":42}"}
  }]
}
```

Parse the arguments as JSON. Check the target against the current screen, validate its type and confirm it matches the intended action. The [executable client](../examples/tools.py) uses a fixed function allowlist and in-memory results.

## 3. Return the result

Append the assistant message containing the original call, then this tool result to the original messages. Use the ID actually returned by the server.

```json
{
  "role": "tool",
  "tool_call_id": "call_example",
  "content": "{\"label\":\"인쇄\",\"simulated\":true}"
}
```

POST the updated request with `tool_choice` set to `none` to obtain a final answer. The same pattern handles the `find` and `scroll` examples. Tool descriptions and sample output are illustrative. The client performs the simulation.
