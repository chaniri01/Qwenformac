# Qwen for Mac

Run Qwen4 on Apple Silicon with a Korean macOS console, local API keys and an OpenAI-compatible HTTP endpoint. The server listens on **127.0.0.1:8000**. Only clients on the same Mac can connect. This installer does not change IngenuityPrint or publish your service.

## Start

From the downloaded repository, run one command in Terminal.

```sh
./start
```

If you have SSH access to this private repository, you can clone and start in one line.

```sh
git clone git@github.com:chaniri01/Qwenformac.git && cd Qwenformac && ./start
```

For a ZIP download, use `bash start` inside the extracted folder if executable permissions were lost.

**Requirements** — Apple Silicon, a logged-in macOS 15, 26 or 27 desktop, Apple Command Line Tools already installed, and port 8000 free. Target a 48 GB or larger Mac with at least 45 GB free on its internal disk. Run as your regular user. On a restricted network, have IT provision Command Line Tools before setup. The installer uses Apple's Python and Swift. It does not require Homebrew or pip.

## Install from GitHub Releases

The first run downloads about 35.6 GB from [this private repository's offline-v1 release](https://github.com/chaniri01/Qwenformac/releases/tag/offline-v1). It installs the matching signed oMLX 0.8.8 image, restores the full Qwen4-35B-A3B-oQ4e-mtp model, builds Qwen Console and generates local credentials. Wait for `Ready`. The Git clone contains the installer and checksums. The model and disk images are release attachments. Setup never downloads files from Hugging Face or another repository.

- **GitHub CLI installed** — Run `gh auth status` to check your account. If needed, use `gh auth login --hostname github.com` with an account that can read the private repository. Then run `./start`. SSH clone access alone does not authenticate release downloads.
- **No GitHub CLI** — Run `./start` and enter a fine-grained GitHub token with read-only Contents permission for this repository at the hidden prompt. The installer can also use an existing `GH_TOKEN` or `GITHUB_TOKEN`. It never saves the GitHub token in the oMLX profile. Keep tokens out of command lines, screenshots and Git.
- **Interrupted transfer** — Run `./start` again. Completed shards and verified parts are reused. An unfinished part restarts. The installer removes its own cached weight parts after each shard passes verification. A complete installation needs no further release downloads for normal startup.

### Browser download or disconnected installation

Automatic downloads require the GitHub API and GitHub's release download hosts. If the API is blocked, open [offline-v1](https://github.com/chaniri01/Qwenformac/releases/tag/offline-v1) in an authenticated browser. Save the following 23 attachments together without renaming or unpacking them. Disable automatic ZIP expansion in the browser if needed.

| Files | Count |
| --- | ---: |
| `model-00001-of-00007.safetensors.part01` through `model-00007-of-00007.safetensors.part03` (parts 01, 02 and 03 for each of seven shards) | 21 |
| `qwen4-support.zip` | 1 |
| `oMLX-0.8.8-macos15-sequoia.dmg` for macOS 15 or `oMLX-0.8.8-macos26-27.dmg` for macOS 26 or 27 | 1 |

From the repository, use the absolute path of that folder. The example assumes you saved the files in `~/Downloads/QwenAssets`.

```sh
QWEN_ASSET_DIR="$HOME/Downloads/QwenAssets" ./start
```

This mode reads only the supplied directory for installation files. It never falls back to a network download and leaves those files intact. Allow about 80 GB free before downloading if both copies will share a disk. Use a separate disk for the attachments to reduce internal storage use. The installer checks [release-lock.json](release-lock.json) for each attachment and [model-lock.json](model-lock.json) for each of the 22 restored files. See [third-party notices](THIRD-PARTY-NOTICES.txt) for provenance and licensing.

## Everyday controls

| Action | Console or Terminal |
| --- | --- |
| Open after login | Finder → Go → Go to Folder → `~/Applications` → **Qwen Console** |
| Start / stop | **서버 시작** / **서버 중지**. Stopping interrupts pending requests. |
| Start with the console | `./start` |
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

Use **사용 키 복사** and set `LM_STUDIO_API_KEY` privately in the client. The current adapter expects the full chat endpoint. The other settings are:

```dotenv
INGENUITY_LLM=lmstudio
LM_STUDIO_URL=http://127.0.0.1:8000/v1/chat/completions
LM_STUDIO_MODEL=Qwen4-35B-A3B-oQ4e-mtp
```

For a client that appends its own route, use `http://127.0.0.1:8000/v1` as its base URL. A client running on another computer cannot use this loopback address.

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

Run `./tests/run` for installer, UI state, clipboard, argument-validation and build checks. Run `./tests/run --live` after setup to issue and revoke a temporary key and exercise all three tools with the default client key. This uses a real local oMLX instance. The UI illustration is rendered with sample names.
