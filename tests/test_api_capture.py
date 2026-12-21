import os
import struct
import unittest
import zlib

from bladesky.api import APIError, _completion_url, request_plan
from bladesky.capture import ScreenCaptureError, _bgra_to_png, capture_screenshot
from bladesky.config import Config
from bladesky.input_win32 import InputExecutionError, Win32InputExecutor


class APIRequestTests(unittest.TestCase):
    def test_completion_url_handles_root_version_and_full_endpoint(self):
        self.assertEqual(
            _completion_url("https://example.test"),
            "https://example.test/v1/chat/completions",
        )
        self.assertEqual(
            _completion_url("https://example.test/custom/v1/"),
            "https://example.test/custom/v1/chat/completions",
        )
        self.assertEqual(
            _completion_url("https://example.test/v1/chat/completions"),
            "https://example.test/v1/chat/completions",
        )

    def test_missing_api_key_fails_before_network_access(self):
        with self.assertRaisesRegex(APIError, "No API key"):
            request_plan(Config(model="vision"), "task", b"image", 1, 1)


class ScreenshotTests(unittest.TestCase):
    def test_png_encoder_writes_valid_rgb_scanline(self):
        png = _bgra_to_png(bytes((3, 2, 1, 255)), 1, 1)
        self.assertEqual(png[:8], b"\x89PNG\r\n\x1a\n")
        self.assertEqual(struct.unpack(">2I", png[16:24]), (1, 1))
        data_start = 8 + 25 + 8
        data_length = struct.unpack(">I", png[33:37])[0]
        raw = zlib.decompress(png[data_start : data_start + data_length])
        self.assertEqual(raw, b"\x00\x01\x02\x03")

    @unittest.skipIf(os.name == "nt", "Windows capture is exercised on target OS")
    def test_non_windows_capture_and_input_fail_gracefully(self):
        with self.assertRaisesRegex(ScreenCaptureError, "only on Windows"):
            capture_screenshot()
        with self.assertRaisesRegex(InputExecutionError, "only on Windows"):
            Win32InputExecutor(1, 1)


if __name__ == "__main__":
    unittest.main()
