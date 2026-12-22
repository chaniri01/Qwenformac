import json
import os
from pathlib import Path
import tempfile
import unittest

class InstallerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name) / ".omlx"

    def test_start_is_executable(self):
        self.assertTrue(os.access(Path(__file__).resolve().parents[1] / "start", os.X_OK))

    def test_new_install_has_separate_private_keys_and_guard(self):
        import install as m
        m.prepare_profile(self.base)
        path = self.base / "settings.json"
        cfg = json.loads(path.read_text())
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(cfg["server"], {"host":"127.0.0.1", "port":8000})
        self.assertFalse(cfg["auth"]["allow_unauthenticated_inference"])
        self.assertFalse(cfg["auth"]["skip_api_key_verification"])
        self.assertEqual(cfg["scheduler"]["max_concurrent_requests"], 1)
        self.assertEqual(cfg["memory"]["memory_guard_custom_ceiling_gb"], 40)
        self.assertEqual(cfg["ui"]["language"], "ko")
        auth = cfg["auth"]
        self.assertGreaterEqual(len(auth["api_key"]), 64)
        self.assertNotEqual(auth["api_key"],auth["sub_keys"][0]["key"])
        self.assertEqual(auth["sub_keys"][0]["name"],"IngenuityPrint-local")
        self.assertEqual(json.loads((self.base/"model_settings.json").read_text())["models"]["Qwen4-35B-A3B-oQ4e-mtp"]["max_context_window"],131072)

    def test_rerun_does_not_resurrect_revoked_key_or_reset_tuning(self):
        import install as m
        m.prepare_profile(self.base)
        p = self.base / "settings.json"
        before = json.loads(p.read_text())
        before["auth"]["sub_keys"] = []
        before["scheduler"]["max_concurrent_requests"] = 2
        p.write_text(json.dumps(before))
        other = self.base / "model_settings.json"
        model = json.loads(other.read_text())
        model["models"][m.MODEL]["enable_thinking"] = True
        other.write_text(json.dumps(model))
        m.prepare_profile(self.base)
        self.assertTrue(json.loads(p.read_text()) == before)
        self.assertEqual(json.loads(other.read_text()), model)

    def test_foreign_or_unsafe_profile_stays_intact(self):
        import install as m
        m.prepare_profile(self.base)
        p = self.base / "settings.json"
        original = p.read_bytes()
        p.chmod(0o644)
        with self.assertRaises(m.SetupError): m.prepare_profile(self.base)
        self.assertTrue(p.read_bytes() == original)
        p.chmod(0o600)
        p.write_text('{}')
        with self.assertRaises(m.SetupError): m.prepare_profile(self.base)
        self.assertEqual(p.read_text(),'{}')

    def test_pinned_files_reject_corruption_and_preserve_completed_downloads(self):
        import install as m
        self.base.mkdir()
        p = self.base / "item"
        p.write_bytes(b"abc")
        digest = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
        m.fetch("https://example.invalid",p,3,digest)
        p.write_bytes(b"bad")
        with self.assertRaises(m.SetupError): m.fetch("https://example.invalid",p,3,digest)
        self.assertEqual(p.read_bytes(),b"bad")

    def test_demo_refuses_unknown_functions_and_unlisted_targets(self):
        from examples.tools import simulate
        for name, args in [("shell",{}),("tap",{"node_id":999}),("tap",{"node_id":True}),("tap",{"node_id":42,"url":"unexpected"})]:
            with self.assertRaises(ValueError): simulate(name,args)
        self.assertEqual(simulate("tap",{"node_id":42})["label"],"인쇄")

if __name__ == "__main__":
    unittest.main()
