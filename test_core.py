import contextlib
import io
import json
import os
import tempfile
import unittest
from unittest.mock import Mock, patch

import core
from bladesky import main
from core import Changes, Gate, frame, pack


class Tests(unittest.TestCase):
    def test_changes(self):
        changes = Changes()
        self.assertEqual([changes.changed(x) for x in (b"a", b"a", b"b", b"a")],
                         [True, False, True, True])

    def test_overlay_does_not_trigger_upload(self):
        from PIL import Image
        image = Image.new("RGB", (1600, 800), "white")
        mask = (0, 0, 300, 300)
        original, size = frame(image.copy(), mask)
        self.assertEqual(size, (960, 480))
        image.paste("red", (10, 10, 40, 40))
        self.assertEqual(original, frame(image.copy(), mask)[0])
        image.paste("red", (500, 500, 600, 600))
        self.assertNotEqual(original, frame(image, mask)[0])

    def test_pack(self):
        result = pack("Atlas", "Offline first", "Use Tk\n\n Keep MIT")
        self.assertIn("# Atlas", result)
        self.assertIn("Offline first", result)
        self.assertIn("## Architecture summary", result)
        self.assertIn("## Decision log\n- Use Tk\n- Keep MIT", result)
        self.assertIn("reason", pack("", "", ""))

    def test_approval(self):
        gate, run = Gate(), Mock()
        for action in (["click", 5, 7], ["key", "tab"], ["type", "Hello"]):
            old = gate.offer(action, (10, 10), (20, 20))
            ticket = gate.offer(action, (10, 10), (20, 20))
            gate.approve(old, run)
            gate.approve(None, run)
            run.assert_not_called()
            gate.approve(ticket, run)
            gate.approve(ticket, run)
            run.assert_called_once_with(("click", 10, 14) if action[0] == "click" else tuple(action))
            run.reset_mock()
            ticket = gate.offer(action, (10, 10), (20, 20))
            gate.clear()
            gate.approve(ticket, run)
            run.assert_not_called()

    def test_invalid(self):
        gate = Gate()
        for action in (["type", "a\nb"], ["key", "ctrl+a"], ["click", -1, 0],
                       ["click", True, 2], ["click", 10, 0], [["key", "tab"]],
                       ["run", "cmd"], ["type", "a", "b"], None):
            self.assertIsNone(gate.offer(action, (10, 10), (20, 20)))

    def test_check_config_does_not_print_api_key(self):
        secret = "test-key-not-for-output"
        with tempfile.TemporaryDirectory() as directory:
            config_dir = os.path.join(directory, ".bladesky")
            os.mkdir(config_dir)
            with open(os.path.join(config_dir, "config.json"), "w", encoding="utf8") as config:
                json.dump({"endpoint": "https://example.org/v1/chat/completions",
                           "model": "vision-model", "api_key": secret}, config)
            output = io.StringIO()
            with patch.object(core, "HOME", core.Path(config_dir)), \
                    patch.dict(os.environ, {}, clear=True), \
                    contextlib.redirect_stdout(output):
                result = main(["--check-config"])
        self.assertEqual(result, 0)
        self.assertIn("Endpoint: configured", output.getvalue())
        self.assertIn("Model: configured", output.getvalue())
        self.assertIn("API key: configured", output.getvalue())
        self.assertNotIn(secret, output.getvalue())

    def test_check_config_reports_invalid_settings_without_key(self):
        with tempfile.TemporaryDirectory() as directory:
            config_dir = os.path.join(directory, ".bladesky")
            os.mkdir(config_dir)
            with open(os.path.join(config_dir, "config.json"), "w", encoding="utf8") as config:
                json.dump({"endpoint": "http://example.org", "model": "vision-model",
                           "api_key": "must-not-be-printed"}, config)
            output = io.StringIO()
            with patch.object(core, "HOME", core.Path(config_dir)), \
                    patch.dict(os.environ, {}, clear=True), \
                    contextlib.redirect_stdout(output):
                result = main(["--check-config"])
        self.assertEqual(result, 1)
        self.assertIn("Configuration invalid", output.getvalue())
        self.assertNotIn("must-not-be-printed", output.getvalue())
