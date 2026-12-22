import ipaddress
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock


class LANTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "settings.json"
        self.auth = {"api_key": "admin-sample", "skip_api_key_verification": False,
                     "allow_unauthenticated_inference": False,
                     "sub_keys": [{"key": "example-" + "a" * 64}]}
        self.settings = {"server": {"host": "127.0.0.1", "port": 8000}, "auth": self.auth}
        self.settings_to_file()

    def settings_to_file(self):
        self.path.write_text(json.dumps(self.settings))
        self.path.chmod(0o600)

    def test_use_only_a_private_interface_and_its_subnet(self):
        import lan
        addr = lan.interface("192.168.12.15/24")
        self.assertEqual(str(addr.ip), "192.168.12.15")
        self.assertTrue(lan.allowed_client(addr, "192.168.12.60"))
        for other in ("127.0.0.1", "192.168.13.12", "8.8.8.8", "::1", "invalid"):
            self.assertFalse(lan.allowed_client(addr, other))
        for bad in ("0.0.0.0/0", "127.0.0.1/8", "169.254.1.1/16", "8.8.8.8/24",
                    "192.168.0.1/8", "192.168.0.255/24", "172.32.0.1/16", "::1"):
            with self.assertRaises(ValueError):
                lan.interface(bad)
        self.assertEqual(lan.interface("10.4.5.6/16").ip, ipaddress.ip_address("10.4.5.6"))

    def test_user_only_auth_and_live_revocation(self):
        import lan
        token = self.auth["sub_keys"][0]["key"]
        self.assertTrue(lan.authorized(self.path, "Bearer " + token))
        for value in ("", "Bearer admin-sample", "Basic " + token, "Bearer invalid"):
            self.assertFalse(lan.authorized(self.path, value))
        self.auth["sub_keys"] = []
        self.settings_to_file()
        self.assertFalse(lan.authorized(self.path, "Bearer " + token))

    def test_auth_fails_closed(self):
        import lan
        header = "Bearer " + self.auth["sub_keys"][0]["key"]
        self.path.chmod(0o644)
        self.assertFalse(lan.authorized(self.path, header))
        self.auth["skip_api_key_verification"] = True
        self.settings_to_file()
        self.assertFalse(lan.authorized(self.path, header))
        self.auth["skip_api_key_verification"] = False
        self.settings["server"]["host"] = "0.0.0.0"
        self.settings_to_file()
        self.assertFalse(lan.authorized(self.path, header))
        self.path.write_text("broken")
        self.assertFalse(lan.authorized(self.path, header))

    def test_only_explicit_inference_routes_are_public_on_lan(self):
        import lan
        self.assertEqual(lan.ROUTES, {("GET", "/v1/models"), ("POST", "/v1/chat/completions")})

    def test_http_endpoint_matches_owned_private_listener(self):
        import lan
        with mock.patch.object(lan, "job", return_value='"PID" = 42;'), \
                mock.patch.object(lan, "command", return_value=mock.Mock(stdout="p42\nf4\nn192.168.1.2:8001\n")):
            self.assertEqual(lan.listening(), "http://192.168.1.2:8001/v1")

    def test_no_resume_on_a_different_network(self):
        import lan
        path = Path(self.temp.name) / "enabled"
        path.write_text("192.168.1.22/24")
        with mock.patch.object(lan, "PREF", path), mock.patch.object(lan, "stop") as stop, \
                mock.patch.object(lan, "active_interface", return_value=lan.interface("192.168.2.22/24")):
            with self.assertRaises(ValueError):
                lan.manage("resume")
            stop.assert_called_once()

    def test_chat_supports_tools_and_inline_screenshots(self):
        import lan
        data = {"model": lan.MODEL, "tools": [], "stream": True, "reasoning_effort": "high",
                "messages": [{"role": "user", "content": "test"}]}
        self.assertTrue(lan.valid_chat(data))
        data["messages"][0]["content"] = [{"type":"image_url","image_url":{"url":"data:image/png;base64,YQ=="}}]
        self.assertTrue(lan.valid_chat(data))
        for url in ("file:///test", "https://example.org/test.png", "/tmp/test"):
            data["messages"][0]["content"][0]["image_url"]["url"] = url
            self.assertFalse(lan.valid_chat(data))
        data["messages"][0]["content"] = [{"type":"file","file":{"name":"file.pdf"}}]
        self.assertFalse(lan.valid_chat(data))
        for bad in ([], {}, {"model":"other","messages":[{"role":"user","content":"test"}]}):
            self.assertFalse(lan.valid_chat(bad))
