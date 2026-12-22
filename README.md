# Qwen for Mac

Run Qwen4 on Apple Silicon with a Korean macOS console, user API keys and an OpenAI-compatible endpoint. The local model server and admin UI stay on **127.0.0.1:8000**. Use **`./start --lan`** to let clients on the same trusted private subnet use the model over HTTP on port **8001**.

## Start

Clone the public repository and start a LAN server in one command. No GitHub login, SSH key, access token or GitHub CLI is required. Use `./start --local` instead on a shared or untrusted network. HTTP leaves API keys, prompts and replies unencrypted.

```sh
git clone --depth 1 https://github.com/chaniri01/Qwenformac.git && cd Qwenformac && ./start --lan
```

For an existing clone, run `git pull --ff-only && ./start --lan` inside the repository. For a browser install, [download the installer ZIP](https://github.com/chaniri01/Qwenformac/releases/download/offline-v1/Qwenformac-mac.zip), extract it and run `bash start --lan` inside the extracted folder. The original offline-v1 source archives at the bottom of the release contain an older installer that asks for credentials.

**Requirements** — Apple Silicon, a logged-in macOS 15, 26 or 27 desktop, Apple Command Line Tools already installed, and port 8000 free. Target a 48 GB or larger Mac with at least 45 GB free on its internal disk. Run as your regular user. On a restricted network, have IT provision Command Line Tools before setup. The installer uses Apple's Python and Swift. It does not require Homebrew or pip.

## Install from GitHub Releases

The first run downloads about 35.6 GB from [the public offline-v1 release](https://github.com/chaniri01/Qwenformac/releases/tag/offline-v1). It installs the matching signed oMLX 0.8.8 image, restores the full Qwen4-35B-A3B-oQ4e-mtp model, builds Qwen Console and generates local credentials. Wait for `Ready`. The Git clone contains the installer and checksums. The model and disk images are release attachments. Setup never downloads files from Hugging Face or another repository.

- **Network access** — The installer uses macOS curl to fetch public HTTPS release URLs and follow GitHub's redirects to its asset hosts. GitHub API access is unnecessary. The local Qwen API still requires a key.
- **Interrupted transfer** — Run `./start` again. Completed shards and verified parts are reused. An unfinished part restarts. The installer removes its own cached weight parts after each shard passes verification. A complete installation needs no further release downloads for normal startup.

### Browser download or disconnected installation

If you need to transfer files manually, open [offline-v1](https://github.com/chaniri01/Qwenformac/releases/tag/offline-v1) in a browser. Save the following 23 attachments together without renaming or unpacking them. Disable automatic ZIP expansion in the browser if needed.

| Files | Count |
| --- | ---: |
| `model-00001-of-00007.safetensors.part01` through `model-00007-of-00007.safetensors.part03` (parts 01, 02 and 03 for each of seven shards) | 21 |
| `qwen4-support.zip` | 1 |
| `oMLX-0.8.8-macos15-sequoia.dmg` for macOS 15 or `oMLX-0.8.8-macos26-27.dmg` for macOS 26 or 27 | 1 |

From the repository, use the absolute path of that folder. The example assumes you saved the files in `~/Downloads/QwenAssets`.

```sh
QWEN_ASSET_DIR="$HOME/Downloads/QwenAssets" ./start --lan
```

This mode reads only the supplied directory for installation files. It never falls back to a network download and leaves those files intact. Allow about 80 GB free before downloading if both copies will share a disk. Use a separate disk for the attachments to reduce internal storage use. The installer checks [release-lock.json](release-lock.json) for each attachment and [model-lock.json](model-lock.json) for each of the 22 restored files. See [third-party notices](THIRD-PARTY-NOTICES.txt) for provenance and licensing.

## Share the model on a trusted LAN

<img src="docs/lan.png" alt="LAN sharing switch and address copy buttons with a sample address" width="488">

1. On the server Mac, use **사내 접속 → 사내망에서 사용** or run `./start --lan`. Use **API 주소 복사** for the base URL or **채팅 주소 복사** for IngenuityPrint. The IP in this illustration is an example.
2. Under **API 키 관리**, issue a separate key for each client. Send the key privately and use it as a bearer credential. The LAN service rejects missing, invalid, revoked and administrator keys. Keep the administrator key on the server Mac.
3. From a second PC on the same IPv4 subnet, open the copied base URL plus `/models` without credentials. A 401 response confirms reachability. A client with a valid user key should receive the model list. If the connection times out, check the Mac's incoming connection permissions, port 8001 and network client isolation.

Only `GET /v1/models` and `POST /v1/chat/completions` are available over the LAN. Chat supports streaming, tool calls, reasoning settings, text and inline PNG, JPEG or WebP screenshots. The request body limit is 32 MiB. The service uses the pinned runtime's libraries and forwards authorized requests to the local model server.

The listener binds to the private IPv4 address of the default Wi-Fi or Ethernet interface. It accepts clients in that interface's subnet. Avoid port forwarding. Turn sharing off before moving the Mac to another network. A matching IP and subnet alone do not identify a trusted network. If the address changes, enable sharing again and copy the new URL.

## Everyday controls

| Action | Console or Terminal |
| --- | --- |
| Open after login | Finder → Go → Go to Folder → `~/Applications` → **Qwen Console** |
| Start / stop | **서버 시작** / **서버 중지**. Stopping interrupts pending requests. |
| Start with the console | `./start` uses local access on first use and remembers LAN sharing for the same address and subnet |
| Share on a trusted subnet | `./start --lan` or turn on **사내 접속** |
| Disable sharing while keeping local inference | `./start --local` or turn off **사내 접속** |
| Start without opening a window | `./start --no-gui` |
| Check the managed process and listening port | `./start status` |
| Stop the managed server | `./start stop` |
| Install missing components and recheck every model file | `./start verify` |
| Manage model settings | **서버와 로그인 → 관리자 키 복사 → 관리 화면 열기**. Paste into [oMLX](http://127.0.0.1:8000/admin), then open **설정 → 모델 설정**. |

Closing the console leaves the service running for this login session. After logging out or rebooting, run `./start` or open Qwen Console and select **서버 시작**. Use one service manager. Starting a second server in the oMLX menu bar app may occupy the same port.

## Issue and rotate API keys

<img src="docs/keys.png" alt="Korean Qwen Console key management tab with sample users" width="488">

1. Open **API 키 관리**. Enter a unique name in **새 키 이름** and select **키 발급**. Create a separate name for each client.
2. Select **복사** next to the client name. Paste the user key into the client's secret field. The console clears an unchanged clipboard after 45 seconds or when its window closes.
3. To rotate a key, issue a replacement with a new name, update the client, verify a request, then select **폐기 → 키 폐기** on the old row. Revocation is immediate for subsequent requests. Running the installer again preserves the revocation.
4. **사용 키 복사** on the first tab is a shortcut to the initial `IngenuityPrint-local` key. **관리자 키 복사** is for the dashboard owner. Keep the administrator credential private.

The macOS login owns the local plaintext credentials in `~/.omlx/settings.json` (mode 0600). Protect that account. oMLX subkeys allow inference and [some model operations](https://github.com/jundot/omlx/blob/v0.8.8/docs/admin-api.md). Issuing a key does not open network access. Do not paste keys into issues, shell history or versioned files.

## IngenuityPrint

Set `LM_STUDIO_API_KEY` privately in the client using the user's key. The current adapter expects the full chat endpoint. For another PC, replace the example URL below with the value from **사내 접속 → 채팅 주소 복사**.

```dotenv
INGENUITY_LLM=lmstudio
LM_STUDIO_URL=http://192.168.10.20:8001/v1/chat/completions
LM_STUDIO_MODEL=Qwen4-35B-A3B-oQ4e-mtp
```

For a client that appends its own route, use **API 주소 복사**. Clients running directly on the server Mac can use `http://127.0.0.1:8000/v1/chat/completions` and the **사용 키 복사** shortcut.

## Try function calling

Run all three [tool examples](examples/tools.py) against the real local model.

```sh
python3 examples/tools.py
```

| Example | Request | Expected function and validated arguments |
| --- | --- | --- |
| `python3 examples/tools.py tap` | 인쇄 버튼을 누르세요 | `tap({"node_id":42})` |
| `python3 examples/tools.py scroll` | 아래 방향으로 한 번 스크롤하세요 | `scroll({"direction":"down"})` |
| `python3 examples/tools.py find --effort high` | 취소 버튼을 찾아주세요. 누르지 마세요 | `find({"label":"취소"})` |

The examples send a synthetic screen. The client checks one function name and its arguments against an allowlist, simulates the action, sends a `role: tool` result with the matching `tool_call_id`, then prints the final response. No phone, printer or ADB action is performed. Model wording can vary. Unknown targets, extra arguments and unexpected calls stop the example.

The example reads the default user key locally. After rotation, specify the **name** of your new key.

```sh
QWEN_KEY_NAME=tester python3 examples/tools.py tap --effort low
```

See the [HTTP walkthrough](docs/api.md) for a full request, response and tool-result exchange.

## Defaults and troubleshooting

- The initial profile uses one concurrent request, a 40 GiB process guard, 131,072 context tokens, 6,000 default output tokens, SSD N-gram offload, 8-bit affine KV, a 2 GB RAM-only hot cache and disk logging off. The guard is a runtime setting. Leave memory for macOS and other apps.
- Thinking defaults to off. To override it per request, set `reasoning_effort` to `off`, `low`, `high` or `xhigh`. The client must send the field. Reserve output space within the context window.
- If the profile or runtime differs, setup stops. Inspect the existing installation before proceeding. Settings are under `~/.omlx`. A clean install puts the engine and console in `~/Applications`. A matching signed engine under `/Applications` is reused. Older console bundles are backed up under `~/Library/Caches/Qwenformac` when upgraded.
- If **연결 확인 필요** appears, check for another listener on port 8000 and verify that authenticated loopback mode is enabled. The console only stops the service it manages.
- If integrity checks fail, move the named damaged download aside and rerun. For an incomplete installed model, stop the server and move the entire affected folder out of `~/.omlx/models` before reinstalling. The model revision and file digests are pinned in [model-lock.json](model-lock.json).
- For 401 responses, check the key name and whether it was revoked. For a timeout, reduce the prompt or output budget and check the queue. Long prompts can consume much of a client's timeout before generation starts.

## Verification

Run `./tests/run` for installer, LAN policy, UI state, clipboard, argument-validation and build checks. Run `./tests/run --live` after setup to issue and revoke a temporary key and exercise all three tools with the default client key. Run `python3 -B tests/live_lan.py` on the server Mac with sharing enabled to exercise LAN authentication, revocation, route restrictions, chat and streaming through the LAN IP. This test uses a temporary key and a live local oMLX instance. Check reachability from another PC separately.
