import json
import os
import tempfile
import unittest

from bladesky.config import Config, config_directory, load_config, save_config


class ConfigTests(unittest.TestCase):
    def test_config_location_is_outside_repository_and_platform_appropriate(self):
        directory = config_directory()
        self.assertNotIn(os.getcwd(), directory)
        if os.name == "nt":
            self.assertTrue(directory.endswith("BladeSky"))
        else:
            self.assertTrue(directory.endswith(os.path.join(".config", "bladesky")))

    def test_round_trip_config_and_permissions(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "nested", "config.json")
            config = Config(
                base_url="https://example.test/v1/",
                model="vision-model",
                api_key="local-secret",
            )
            saved_path = save_config(config, path)
            loaded = load_config(path)
            self.assertEqual(saved_path, path)
            self.assertEqual(loaded.base_url, "https://example.test/v1")
            self.assertEqual(loaded.model, "vision-model")
            self.assertEqual(loaded.api_key, "local-secret")
            if os.name != "nt":
                self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)

    def test_missing_file_uses_defaults_and_invalid_config_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            missing = os.path.join(directory, "missing.json")
            self.assertEqual(load_config(missing), Config())
            invalid = os.path.join(directory, "invalid.json")
            with open(invalid, "w", encoding="utf-8") as config_file:
                json.dump({"unexpected": "field"}, config_file)
            with self.assertRaises(ValueError):
                load_config(invalid)

    def test_save_requires_model_key_and_valid_url(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "config.json")
            for config in (
                Config(),
                Config(base_url="file:///tmp", model="model", api_key="key"),
                Config(base_url="https://example.test", model="", api_key="key"),
            ):
                with self.assertRaises(ValueError):
                    save_config(config, path)


if __name__ == "__main__":
    unittest.main()
