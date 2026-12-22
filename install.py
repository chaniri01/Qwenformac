"""One-command, local-only installer and controller for Apple Silicon."""
import argparse
import concurrent.futures
import datetime
import fcntl
import hashlib
import json
import os
from pathlib import Path
import platform
import plistlib
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
import urllib.error

HERE = Path(__file__).resolve().parent
HOME = Path.home()
BASE = HOME / ".omlx"
APPS = HOME / "Applications"
CONSOLE = APPS / "Qwen Console.app"
CACHE = HOME / "Library/Caches/Qwenformac"
MANIFEST = json.loads((HERE / "model-lock.json").read_text())
MODEL = MANIFEST["repo"].split("/")[1]
VERSION = "0.8.8"
IMAGES = {
    15: ("macos15-sequoia", 393616166, "4cb3db5b249fb812f899fea5bbcb99cee7193a025a2e6262a8b1b7226d9f31a5"),
    26: ("macos26-27", 405713781, "cfe85a3fd7f022ed467a80c406fa28447befdd90d72889a1d761f0ef5e4614de"),
}


class SetupError(Exception):
    pass


def check(ok, message):
    if not ok:
        raise SetupError(message)


def private_dir(path):
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    check(not path.is_symlink() and path.stat().st_uid == os.getuid()
          and not path.stat().st_mode & 0o077, f"Expected a private directory owned by you: {path}")


def create_json(path, obj):
    # Publish a complete, private file without replacing an existing profile.
    with tempfile.NamedTemporaryFile(dir=path.parent, mode="w", delete=False) as f:
        json.dump(obj, f, indent=2)
    try:
        os.link(f.name, path)
    finally:
        os.unlink(f.name)


def prepare_profile(base):
    private_dir(base)
    settings = base / "settings.json"
    model_settings = base / "model_settings.json"
    if not settings.exists():
        check(not model_settings.exists(), "Existing oMLX data without settings. Check ~/.omlx first.")
        create_json(settings, {
            "server": {"host": "127.0.0.1", "port": 8000},
            "auth": {"api_key": "omlx-" + secrets.token_hex(32),
                     "skip_api_key_verification": False, "allow_unauthenticated_inference": False,
                     "sub_keys": [{"key": "ip-" + secrets.token_hex(32), "name": "IngenuityPrint-local",
                                   "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat()}]},
            "ui": {"language": "ko"},
            "scheduler": {"max_concurrent_requests": 1},
            "memory": {"memory_guard_tier": "custom", "memory_guard_custom_ceiling_gb": 40,
                       "prefill_memory_guard": True},
            "cache": {"enabled": True, "hot_cache_only": True, "hot_cache_max_size": "2GB"},
            "logging": {"save_to_disk": False}
        })
        create_json(model_settings, {"version": 4, "models": {MODEL: {
            "max_context_window": 131072, "max_tokens": 6000, "enable_thinking": False,
            "qwen4_ple_ssd_offload": True, "turboquant_kv_enabled": True,
            "turboquant_kv_scheme": "affine8", "turboquant_kv_bits": 8,
            "is_default": True, "is_pinned": True, "dflash_enabled": False, "trust_remote_code": False
        }}})
    check(not settings.is_symlink() and settings.stat().st_uid == os.getuid()
          and not settings.stat().st_mode & 0o077, "Unsafe permissions on ~/.omlx/settings.json.")
    data = json.loads(settings.read_text())
    auth, server = data.get("auth", {}), data.get("server", {})
    check(server.get("host") == "127.0.0.1" and server.get("port") == 8000
          and auth.get("api_key") and auth.get("skip_api_key_verification") is False
          and auth.get("allow_unauthenticated_inference") is False
          and model_settings.is_file() and not model_settings.is_symlink()
          and MODEL in json.loads(model_settings.read_text()).get("models", {}),
          "Existing oMLX profile differs. Kept your profile unchanged. See README.")
    return auth["api_key"]


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(8 * 1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def fetch(url, path, size, sha256):
    check(not path.is_symlink(), "Refusing a symbolic link in the download folder.")
    if not path.exists() or path.stat().st_size < size:
        print(f"Downloading {path.name} ({size / 1e9:.2f} GB)")
        subprocess.run(["/usr/bin/curl", "-q", "-fsSL", "--proto", "=https", "--proto-redir", "=https",
                        "--retry", "3", "--speed-limit", "5000", "--speed-time", "120",
                        "--connect-timeout", "25", "-C", "-", "-o", str(path), url], check=True)
    check(path.stat().st_size == size and digest(path) == sha256,
          f"Integrity check failed. Move the damaged file aside and retry: {path}")


def prepare_model(base, force=False):
    parent = base / "models"
    private_dir(parent)
    target = parent / MODEL
    check(not target.is_symlink(), "Expected a local model directory.")
    stage = target if target.exists() else base / (".install-" + MODEL)
    private_dir(stage)
    files = MANIFEST["files"]
    stamp = base / ".qwenformac-verified.json"
    def fingerprint():
        return [digest(HERE / "model-lock.json")] + [
            [p.name, p.stat().st_size, p.stat().st_mtime_ns, p.stat().st_ino]
            for p in (stage / name for name in files) if p.is_file() and not p.is_symlink()]
    if stage == target and not force and stamp.is_file() and json.loads(stamp.read_text()) == fingerprint():
        print("Model already verified.")
        return
    remaining = sum(max(0, entry["size"] - (stage / name).stat().st_size)
                    if (stage / name).exists() else entry["size"] for name, entry in files.items())
    check(shutil.disk_usage(base).free >= remaining + 2 * 1024**3,
          f"Free at least {remaining / 1e9 + 2.2:.1f} GB for the model and working space.")
    prefix = "https://huggingface.co/{repo}/resolve/{revision}/".format(**MANIFEST)
    def verify(name):
        check(Path(name).name == name and name not in (".", ".."), "Invalid file name.")
        if stage == target:
            check((stage/name).is_file() and (stage/name).stat().st_size == files[name]["size"],
                  f"Existing model is incomplete: {name}. See README.")
        fetch(prefix + name, stage/name, **files[name])
        if name.endswith(".safetensors"):
            print("Verified", name)
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(verify, files))
    record = fingerprint()
    if stage != target:
        stage.rename(target)
    tmp = stamp.with_suffix(".new")
    create_json(tmp, record)
    tmp.replace(stamp)


def verify_engine(app):
    info = plistlib.loads((app / "Contents/Info.plist").read_bytes())
    check(info.get("CFBundleShortVersionString") == VERSION,
          f"Expected oMLX {VERSION}. Preserved the existing version at {app}.")
    subprocess.run(["/usr/bin/codesign", "--verify", "--deep", "--strict", "-R",
                    '=anchor apple generic and certificate leaf[subject.OU] = "PSK5Q5T46L"', str(app)], check=True)
    check((app / "Contents/MacOS/omlx-cli").is_file(), "oMLX CLI missing.")


def prepare_engine(major):
    for candidate in (Path("/Applications/oMLX.app"), APPS / "oMLX.app"):
        if candidate.exists():
            verify_engine(candidate)
            return
    tag, size, sha = IMAGES[26 if major >= 26 else 15]
    dmg = CACHE / f"oMLX-{VERSION}-{tag}.dmg"
    fetch(f"https://github.com/jundot/omlx/releases/download/v{VERSION}/{dmg.name}", dmg, size, sha)
    with tempfile.TemporaryDirectory(dir=CACHE) as tmp:
        mount = Path(tmp) / "volume"
        mount.mkdir()
        subprocess.run(["/usr/bin/hdiutil", "attach", "-readonly", "-nobrowse",
                        "-mountpoint", str(mount), str(dmg)], check=True, stdout=subprocess.DEVNULL)
        try:
            app = mount / "oMLX.app"
            verify_engine(app)
            subprocess.run(["/usr/sbin/spctl", "--assess", "-t", "execute", str(app)], check=True)
            staged = Path(tmp) / "oMLX.app"
            subprocess.run(["/usr/bin/ditto", str(app), str(staged)], check=True)
            verify_engine(staged)
            staged.rename(APPS / "oMLX.app")
        finally:
            subprocess.run(["/usr/bin/hdiutil", "detach", str(mount)], check=True)

def install_console():
    src = HERE / "console"
    sources = sorted(src.glob("*.swift"))
    revision = hashlib.sha256(b"".join(p.read_bytes() for p in sources) + Path(__file__).read_bytes()).hexdigest()
    meta = "Contents/Info.plist"
    bundle_id = "local.ingenuityprint.QwenConsole"
    previous = None
    if CONSOLE.exists():
        old = plistlib.loads((CONSOLE / meta).read_bytes())
        check(old.get("CFBundleIdentifier") == bundle_id, "Another application has the same name.")
        if old.get("SourceRevision") == revision:
            subprocess.run(["/usr/bin/codesign", "--verify", "--deep", "--strict", str(CONSOLE)], check=True)
            return False
        check(old.get("SourceRevision") or (old.get("CFBundleVersion") == "1"
              and (CONSOLE / "Contents/Resources/Source/Core.swift").is_file()),
              "Unrecognized Qwen Console bundle. Move it aside before installing.")
        previous = CACHE / ("Qwen Console-" + str(time.time_ns()) + ".app")
    print("Building Qwen Console with Apple Swift...")
    with tempfile.TemporaryDirectory(dir=APPS) as tmp:
        bundle = Path(tmp) / CONSOLE.name
        bin_dir = bundle / "Contents/MacOS"
        bin_dir.mkdir(parents=True)
        for output, inputs in [("QwenConsole", ["Core","Clipboard","Keys","Console"]),
                               ("control", ["Core","Control"])]:
            subprocess.run(["/usr/bin/swiftc", "-module-cache-path", str(CACHE / "swift-cache"),
                            *(str(src / (file + ".swift")) for file in inputs),
                            "-o", str(bin_dir / output)], check=True)
        (bundle / meta).write_bytes(plistlib.dumps({
            "CFBundleIdentifier":bundle_id, "CFBundleExecutable":"QwenConsole",
            "CFBundleName":"Qwen Console", "CFBundlePackageType":"APPL",
            "CFBundleShortVersionString":"1.1", "CFBundleVersion":"2",
            "LSMinimumSystemVersion":"15.0", "NSPrincipalClass":"NSApplication",
            "SourceRevision":revision}))
        subprocess.run(["/usr/bin/codesign","--force","--sign","-",str(bundle)], check=True)
        subprocess.run(["/usr/bin/codesign","--verify","--deep","--strict",str(bundle)], check=True)
        if previous:
            CONSOLE.rename(previous)
            print("Saved the previous console at", previous)
        try:
            bundle.rename(CONSOLE)
        except OSError:
            if previous and not CONSOLE.exists():
                previous.rename(CONSOLE)
            raise
    return True


class LocalOnly(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def ready(admin):
    client = urllib.request.build_opener(urllib.request.ProxyHandler({}), LocalOnly)
    url = "http://127.0.0.1:8000"
    try:
        client.open(url + "/v1/models", timeout=8).close()
        raise SetupError("Anonymous access is enabled. Check oMLX authentication.")
    except urllib.error.HTTPError as e:
        check(e.code == 401, f"Unexpected status from the local server: {e.code}")
    headers = {"Authorization":"Bearer " + admin}
    for _ in range(180):
        request = urllib.request.Request(url + "/admin/api/models", headers=headers)
        with client.open(request, timeout=20) as response:
            models = json.load(response)["models"]
        model = next((m for m in models if m["id"] == MODEL), None)
        check(model, "Model not discovered. Check the model directory in oMLX.")
        if model["loaded"]:
            print("Ready:", MODEL, "at", url + "/v1/chat/completions")
            return
        if not model["settings"].get("is_pinned"):
            print("Server ready. Load the unpinned model from the dashboard.")
            return
        time.sleep(1)
    raise SetupError("The model is still loading. Check the oMLX dashboard.")


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("action", nargs="?", choices=["start","stop","status","verify"], default="start")
    args.add_argument("--no-gui", action="store_true")
    options = args.parse_args()
    os.umask(0o077)
    check(os.geteuid() != 0, "Run as your regular macOS login, without sudo.")
    major = int(platform.mac_ver()[0].split(".")[0])
    check(major in (15,26,27), "This release targets macOS 15, 26 or 27.")
    private_dir(CACHE)
    with (CACHE/"run.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        control = CONSOLE / "Contents/MacOS/control"
        if options.action in ("status","stop"):
            check(control.is_file(), "Run ./start first.")
            subprocess.run([str(control),options.action], check=True)
            return
        APPS.mkdir(exist_ok=True)
        admin = prepare_profile(BASE)
        prepare_engine(major)
        prepare_model(BASE, options.action == "verify")
        fresh = install_console()
        if options.action == "verify":
            print("Verified runtime, model and console.")
            return
        subprocess.run([str(control),"start"],check=True)
        if not options.no_gui:
            subprocess.run(["/usr/bin/open", *(["-n"] if fresh else []), str(CONSOLE)],check=True)
        print("Checking access and model readiness...")
        ready(admin)


if __name__ == "__main__":
    try:
        main()
    except BlockingIOError:
        sys.exit("Another setup is already running.")
    except (SetupError, OSError, ValueError, subprocess.CalledProcessError) as exc:
        sys.exit(f"Setup stopped: {exc}")
