import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("voice_preferences", Path(__file__).resolve().parents[1] / "voice/voice_settings.py")
settings = importlib.util.module_from_spec(spec)
spec.loader.exec_module(settings)


class VoiceProviderPreferences(unittest.TestCase):
    def test_gemini_key_is_private_and_updates_without_restart(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(settings.pathlib.Path, 'home', return_value=Path(tmp)):
            with patch.dict(settings.os.environ, {'GEMINI_API_KEY': 'old-process-value'}, clear=False):
                settings.save_api_key('OPENAI_API_KEY', 'openai-test')
                settings.save_api_key('GEMINI_API_KEY', 'new-gemini-test')
                self.assertEqual(settings.api_key('GEMINI_API_KEY'), 'new-gemini-test')
                self.assertEqual(settings.api_key('OPENAI_API_KEY'), 'openai-test')
                self.assertEqual((Path(tmp) / '.config/quasar-companion/env').stat().st_mode & 0o777, 0o600)
                with self.assertRaises(ValueError):
                    settings.save_api_key('GEMINI_API_KEY', 'invalid\nkey')

    def test_custom_connection_validation_and_key_isolation(self):
        old = settings.CUSTOM_FILE
        with tempfile.TemporaryDirectory() as tmp:
            settings.CUSTOM_FILE = Path(tmp) / "custom.json"
            try:
                cfg = {"url": "wss://example.com/v1/realtime", "model": "m", "voice": "v", "key": "secret"}
                settings.save_custom(cfg)
                self.assertEqual(settings.CUSTOM_FILE.stat().st_mode & 0o777, 0o600)
                settings.save_custom(cfg | {"key": ""})
                self.assertEqual(settings.custom_config()["key"], "secret")
                settings.save_custom(cfg | {"url": "ws://localhost:1234/realtime", "key": ""})
                self.assertEqual(settings.custom_config()["key"], "")
                for bad in ("ws://example.com/realtime", "wss://example.com/?key=secret", "wss://u:p@example.com"):
                    with self.assertRaises(ValueError): settings.save_custom(cfg | {"url": bad})
            finally:
                settings.CUSTOM_FILE = old

    def test_provider_and_voice_remain_independent(self):
        old = settings.STATE_FILE
        with tempfile.TemporaryDirectory() as tmp:
            settings.STATE_FILE = Path(tmp) / "voices.json"
            try:
                self.assertEqual(settings.provider_for("codex"), "openai")
                self.assertEqual(settings.provider_for("hermes"), "gemini")
                settings.save_voice("Aoede", "hermes")
                settings.save_provider("hermes", "openai")
                self.assertEqual(settings.read_voice("hermes"), "marin")
                settings.save_voice("sage", "hermes")
                settings.save_provider("hermes", "gemini")
                self.assertEqual(settings.read_voice("hermes"), "Aoede")
                settings.save_provider("hermes", "openai")
                self.assertEqual(settings.read_voice("hermes"), "sage")
                self.assertEqual(settings.provider_for("codex"), "openai")
            finally:
                settings.STATE_FILE = old


if __name__ == "__main__":
    unittest.main()
