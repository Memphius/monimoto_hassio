"""Static translation and entity identifier checks; no Home Assistant runtime needed."""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "custom_components/monimoto"
LANGUAGES = ("en", "nl", "de", "fr", "es")


def leaves(obj, prefix=()):
    for key, value in obj.items():
        path = (*prefix, key)
        if isinstance(value, dict):
            yield from leaves(value, path)
        else:
            yield path, value


class TranslationTests(unittest.TestCase):
    def setUp(self):
        self.source = json.loads((ROOT / "strings.json").read_text())

    def test_equal_keys_and_placeholders(self):
        expected = dict(leaves(self.source))
        for lang in LANGUAGES:
            with self.subTest(lang=lang):
                actual = dict(leaves(json.loads((ROOT / "translations" / f"{lang}.json").read_text())))
                self.assertEqual(expected.keys(), actual.keys())
                for key, value in expected.items():
                    self.assertIsInstance(actual[key], str)
                    self.assertTrue(actual[key].strip())
                    self.assertEqual(set(re.findall(r"\{\w+\}", value)),
                                     set(re.findall(r"\{\w+\}", actual[key])))

    def test_english_matches_source(self):
        self.assertEqual(self.source, json.loads((ROOT / "translations/en.json").read_text()))

    def test_entity_keys_match_descriptions(self):
        for domain, entries in self.source["entity"].items():
            text = (ROOT / f"{domain}.py").read_text()
            keys = set(re.findall(r'(?:_attr_)?translation_key\s*=\s*"([^"]+)"', text))
            self.assertEqual(keys, set(entries), domain)
            if domain in ("sensor", "binary_sensor", "button"):
                self.assertEqual(keys, set(re.findall(r'key="([^"]+)"', text)), domain)
            for entry in entries.values():
                self.assertIn("name", entry)

    def test_tracking_option_keys_unchanged(self):
        self.assertEqual(set(self.source["entity"]["select"]["tracking_mode"]["state"]), {"on", "off"})
        self.assertIn('_attr_options = ["off", "on"]', (ROOT / "select.py").read_text())
