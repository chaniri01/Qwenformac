import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock


def meta(data):
    return {"size": len(data), "sha256": hashlib.sha256(data).hexdigest()}


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.source = self.root / "source"
        self.source.mkdir()
        self.target = self.root / "assets"
        self.sample = {"weights.safetensors": b"abcdefgh", "config.json": b"abc", ".gitattributes": b"data"}
        self.files = {k: meta(v) for k, v in self.sample.items()}
        for name, b in self.sample.items():
            (self.source / name).write_bytes(b)

    def test_parts_and_support_roundtrip_without_any_network(self):
        import release_assets as r
        lock = r.pack_model(self.source, self.files, self.target, part_size=3)
        self.assertEqual(len(lock["parts"]["weights.safetensors"]), 3)
        self.assertTrue(all(path.is_file() for path in self.target.iterdir()))
        client = r.Assets(lock, directory=self.target)
        for name, expected in self.sample.items():
            dest = self.root / name
            client.restore(name, dest, **self.files[name])
            self.assertEqual(dest.read_bytes(), expected)

    def test_corrupted_or_missing_part_never_installs(self):
        import release_assets as r
        lock = r.pack_model(self.source, self.files, self.target, part_size=3)
        part = self.target / lock["parts"]["weights.safetensors"][1]
        part.write_bytes(b"xyz")
        dest = self.root / "restored"
        client = r.Assets(lock, directory=self.target)
        for _ in range(2):
            with self.assertRaises(r.AssetError):
                client.restore("weights.safetensors", dest, **self.files["weights.safetensors"])
            self.assertFalse(dest.exists())
            if part.exists():
                part.unlink()

    def test_pack_rejects_modified_input(self):
        import release_assets as r
        (self.source/"config.json").write_bytes(b"oops")
        with self.assertRaises(r.AssetError):
            r.pack_model(self.source, self.files, self.target, part_size=3)

    def test_wrong_or_unsafe_assets_fail_closed(self):
        import release_assets as r
        lock = r.pack_model(self.source, self.files, self.target, part_size=3)
        client = r.Assets(lock, directory=self.target)
        with self.assertRaises(r.AssetError):
            client.asset("../escape")
        for name in ("config.json","weights.safetensors"):
            with self.assertRaises(r.AssetError):
                client.restore(name, self.root/name, size=self.files[name]["size"], sha256="0"*64)
            self.assertFalse((self.root/name).exists())

    def test_no_external_installer_download(self):
        for name in ("install.py", "release_assets.py"):
            code = (Path(__file__).resolve().parents[1] / name).read_text()
            self.assertFalse(any(domain in code for domain in ("huggingface.co", "github.com/jundot/")))

    def test_release_matches_all_pinned_weights_and_both_installers(self):
        import install as m
        import release_assets as r
        lock = json.loads((m.HERE / "release-lock.json").read_text())
        self.assertEqual((lock["repo"], lock["tag"]), (r.REPO, r.TAG))
        names = [r.SUPPORT]
        for name, spec in m.MANIFEST["files"].items():
            if name.endswith(".safetensors"):
                parts = lock["parts"][name]
                self.assertEqual(sum(lock["assets"][p]["size"] for p in parts), spec["size"])
                names.extend(parts)
        for label, size, sha in m.IMAGES.values():
            name = f"oMLX-{m.VERSION}-{label}.dmg"
            names.append(name)
            self.assertEqual(lock["assets"][name], {"size": size, "sha256": sha})
        self.assertCountEqual(names, lock["assets"])
        self.assertTrue(all(0 < s["size"] < 2**31 for s in lock["assets"].values()))

    def test_download_resumes_completed_parts_and_never_caches_bad_bytes(self):
        import release_assets as r
        lock = r.pack_model(self.source, self.files, self.target, part_size=3)
        cache = self.root / "cache"
        cache.mkdir()
        client = r.Assets(lock, cache=cache)
        name = "weights.safetensors"
        first, second, third = lock["parts"][name]
        dest = self.root / "weights"
        def download(filename, path):
            path.write_bytes((self.target / filename).read_bytes())
            if filename == second and not retry:
                path.write_bytes(b"xyz")
        retry = False
        with mock.patch.object(client, "download", side_effect=download) as get:
            with self.assertRaises(r.AssetError):
                client.restore(name, dest, **self.files[name])
            self.assertFalse(dest.exists())
            self.assertTrue((cache / first).exists())
            self.assertFalse((cache / second).exists())
            retry = True
            client.restore(name, dest, **self.files[name])
            self.assertEqual([c.args[0] for c in get.call_args_list], [first, second, second, third])
        self.assertEqual(dest.read_bytes(), self.sample[name])
        self.assertEqual(list(cache.iterdir()), [])

    def test_missing_offline_file_does_not_trigger_network(self):
        import release_assets as r
        lock = r.pack_model(self.source, self.files, self.target, part_size=3)
        client = r.Assets(lock, directory=self.target)
        (self.target / r.SUPPORT).unlink()
        with mock.patch.object(client, "download", side_effect=AssertionError):
            with self.assertRaises(r.AssetError):
                client.asset(r.SUPPORT)

    def test_public_release_uses_only_anonymous_https_even_if_gh_installed(self):
        import release_assets as r
        lock = r.pack_model(self.source, self.files, self.target, part_size=3)
        client = r.Assets(lock, cache=self.root)
        def curl(args, **kwargs):
            expected = f"https://github.com/{r.REPO}/releases/download/{r.TAG}/{r.SUPPORT}"
            self.assertEqual(args[:2], ["/usr/bin/curl", "-q"])
            self.assertEqual(args[-1], expected)
            for option in ("--proto", "--proto-redir"):
                self.assertEqual(args[args.index(option) + 1], "=https")
            self.assertIn("--location", args)
            self.assertIn("--fail", args)
            self.assertNotIn("--header", args)
            self.assertNotIn("input", kwargs)
            self.assertNotIn("placeholder", str(args))
            Path(args[args.index("--output") + 1]).write_bytes((self.target / r.SUPPORT).read_bytes())
            return mock.Mock(returncode=0)
        with mock.patch.dict(os.environ, {"GH_TOKEN": "placeholder", "GITHUB_TOKEN": "placeholder"}), \
                mock.patch.object(r.shutil, "which", return_value="/ignored/gh"), \
                mock.patch.object(r.subprocess, "run", side_effect=curl) as calls:
            client.asset(r.SUPPORT)
            client.asset(r.SUPPORT)
            calls.assert_called_once()

    def test_transfer_failure_requires_no_login_and_leaves_no_partial_asset(self):
        import release_assets as r
        lock = r.pack_model(self.source, self.files, self.target, part_size=3)
        cache = self.root / "empty"
        cache.mkdir()
        client = r.Assets(lock, cache=cache)
        with mock.patch.dict(os.environ, {}, clear=True), \
                mock.patch.object(r.shutil, "which", return_value=None), \
                mock.patch.object(r.subprocess, "run", return_value=mock.Mock(returncode=22)) as calls:
            with self.assertRaisesRegex(r.AssetError, "QWEN_ASSET_DIR"):
                client.asset(r.SUPPORT)
            calls.assert_called_once()
        self.assertEqual(list(cache.iterdir()), [])

    def test_normal_rerun_does_not_download_or_overwrite_changed_installed_model(self):
        import install as m
        import release_assets as r
        lock = r.pack_model(self.source, self.files, self.target, part_size=3)
        client = r.Assets(lock, directory=self.target)
        base = self.root / "profile"
        base.mkdir()
        with mock.patch.dict(m.MANIFEST, {"files": self.files}):
            m.prepare_model(base, client)
            with mock.patch.object(client, "asset", side_effect=AssertionError):
                m.prepare_model(base, client)
                installed = base / "models" / m.MODEL / "weights.safetensors"
                installed.write_bytes(b"truncated")
                with self.assertRaises(r.AssetError):
                    m.prepare_model(base, client)
                self.assertEqual(installed.read_bytes(), b"truncated")
