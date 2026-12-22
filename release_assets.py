"""Create and restore the pinned public GitHub release with Python and macOS curl."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import zipfile

REPO = "chaniri01/Qwenformac"
TAG = "offline-v1"
SUPPORT = "qwen4-support.zip"
BLOCK = 8 * 1024**2


class AssetError(Exception):
    pass


def safe_name(name):
    if name in ("", ".", "..") or Path(name).name != name:
        raise AssetError("Invalid release filename.")
    return name


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(BLOCK), b""):
            h.update(block)
    return h.hexdigest()


def verify_existing(path, size, sha256):
    if (path.is_symlink() or not path.is_file() or path.stat().st_size != size
            or digest(path) != sha256):
        raise AssetError(f"Missing or damaged file: {path}")


def pack_model(source, files, target, part_size=1750 * 1024**2):
    """Split only the files in model-lock.json. Never package the local profile."""
    if not 0 < part_size < 2**31:
        raise AssetError("Invalid part size.")
    target.mkdir(parents=True, exist_ok=False)
    assets, parts = {}, {}
    with zipfile.ZipFile(target / SUPPORT, "x") as archive:
        for name, spec in files.items():
            path = source / safe_name(name)
            if path.is_symlink() or not path.is_file() or path.stat().st_size != spec["size"]:
                raise AssetError(f"Unexpected source file: {name}")
            if not name.endswith(".safetensors"):
                data = path.read_bytes()
                if hashlib.sha256(data).hexdigest() != spec["sha256"]:
                    raise AssetError(f"Invalid metadata: {name}")
                archive.writestr(zipfile.ZipInfo(name), data)
                continue
            parts[name] = []
            original = hashlib.sha256()
            with path.open("rb") as src:
                for i, offset in enumerate(range(0, spec["size"], part_size), 1):
                    part = f"{name}.part{i:02}"
                    size = min(spec["size"] - offset, part_size)
                    h = hashlib.sha256()
                    with (target / part).open("xb") as out:
                        remaining = size
                        while remaining:
                            data = src.read(min(remaining, BLOCK))
                            if not data:
                                raise AssetError(f"Truncated input: {name}")
                            out.write(data)
                            h.update(data)
                            original.update(data)
                            remaining -= len(data)
                    assets[part] = {"size": size, "sha256": h.hexdigest()}
                    parts[name].append(part)
                if src.read(1) or original.hexdigest() != spec["sha256"]:
                    raise AssetError(f"Invalid source weights: {name}")
            print("Packed and verified", name, flush=True)
    assets[SUPPORT] = {"size": (target / SUPPORT).stat().st_size, "sha256": digest(target / SUPPORT)}
    return {"repo": REPO, "tag": TAG, "parts": parts, "assets": assets}


def build_release(source, images, target):
    """Maintainer helper. Supply an existing model folder and the two original DMGs."""
    from install import IMAGES, MANIFEST, VERSION
    lock = pack_model(source, MANIFEST["files"], target)
    for label, size, sha in IMAGES.values():
        name = f"oMLX-{VERSION}-{label}.dmg"
        shutil.copyfile(images / name, target / name)
        verify_existing(target / name, size, sha)
        lock["assets"][name] = {"size": size, "sha256": sha}
    Path("release-lock.json").write_text(json.dumps(lock, indent=2) + "\n")


class Assets:
    def __init__(self, lock, *, cache=None, directory=None):
        if (lock["repo"], lock["tag"]) != (REPO, TAG):
            raise AssetError("Unexpected release ID.")
        if directory is None and cache is None:
            raise AssetError("Missing cache directory.")
        self.lock = lock
        self.directory = directory
        self.cache = cache

    def download(self, name, path):
        size = self.lock["assets"][name]["size"]
        print(f"Downloading {name} ({size / 1e9:.2f} GB)")
        url = f"https://github.com/{REPO}/releases/download/{TAG}/{safe_name(name)}"
        # -q must come first so a local curlrc cannot inject credentials or options.
        result = subprocess.run([
            "/usr/bin/curl", "-q", "--fail", "--location", "--progress-bar",
            "--proto", "=https", "--proto-redir", "=https", "--retry", "3",
            "--connect-timeout", "25", "--speed-limit", "5000", "--speed-time", "120",
            "--max-filesize", str(size), "--output", str(path), url,
        ], stdin=subprocess.DEVNULL)
        if result.returncode:
            raise AssetError(f"Cannot download {name} (curl {result.returncode}). "
                             "Check GitHub Releases access and disk space, or use QWEN_ASSET_DIR. See README.")

    def asset(self, name):
        spec = self.lock["assets"].get(safe_name(name))
        if spec is None:
            raise AssetError(f"Unlisted release asset: {name}")
        root = self.directory if self.directory is not None else self.cache
        path = root / name
        if self.directory is not None or path.exists() or path.is_symlink():
            verify_existing(path, **spec)
            return path
        with tempfile.TemporaryDirectory(dir=root) as temp:
            pending = Path(temp) / name
            self.download(name, pending)
            verify_existing(pending, **spec)
            pending.replace(path)
        return path

    def restore(self, name, dest, size, sha256):
        parts = self.lock["parts"].get(safe_name(name))
        with tempfile.TemporaryDirectory(dir=dest.parent) as temp:
            pending = Path(temp) / name
            with pending.open("xb") as out:
                if parts:
                    for part in parts:
                        with self.asset(part).open("rb") as src:
                            shutil.copyfileobj(src, out, BLOCK)
                else:
                    with zipfile.ZipFile(self.asset(SUPPORT)) as archive:
                        with archive.open(name) as src:
                            shutil.copyfileobj(src, out, BLOCK)
            verify_existing(pending, size, sha256)
            pending.replace(dest)
        if parts and self.directory is None:
            for part in parts:
                (self.cache / part).unlink()
