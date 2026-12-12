import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import remap
import profiles


class Tests(unittest.TestCase):
    def test_portable(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "work.json"
            mapping = {"1,278,1": "KEY_RIGHTALT + KEY_TAB", "1,277,1": "BTN_LEFT"}
            profiles.export(path, "仕事", mapping)
            self.assertEqual(profiles.unpack(remap.read(path, {}), "x"), ("仕事", mapping))
            self.assertEqual(profiles.unique("仕事", {"仕事": mapping}), "仕事 (2)")
            self.assertEqual(profiles.unpack({"mapping": mapping}, "旧形式"), ("旧形式", mapping))

    def test_invalid_profile(self):
        for data in [None, {}, {"version": 2, "mapping": {}}, {"mapping": []},
                     {"mapping": {"1,277,1": ["KEY_A"]}}, {"mapping": {"other": "KEY_A"}},
                     {"mapping": {"1,277,1": "KEY_FAKE"}}, {"mapping": {"1,272,1": "disable"}}]:
            with self.assertRaises(ValueError):
                profiles.unpack(data, "bad")

    def test_shortcut_order(self):
        self.assertEqual(remap.ordered("KEY_TAB + KEY_LEFTALT"), "KEY_LEFTALT + KEY_TAB")
        self.assertEqual(remap.ordered("KEY_B + KEY_A"), "KEY_B + KEY_A")

    def test_persistence(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            config = root / "config.json"
            original = {"autoload": {"Other": "Gaming"}, "custom": 1}
            remap.write(config, original)
            mapping = {"1,277,1": "KEY_LEFTCTRL + KEY_C", "2,6,-1": "KEY_PAGEUP"}
            remap.save(mapping, root)
            self.assertEqual(remap.load(root), mapping)
            self.assertEqual(remap.read(config, {})["autoload"][remap.DEVICE], remap.PRESET)
            remap.save({}, root)
            self.assertEqual(remap.read(config, {}), original)
            self.assertEqual(remap.load(root), {})

    def test_conflict(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            remap.write(root / "config.json", {"autoload": {remap.DEVICE: "Other"}})
            with self.assertRaises(ValueError):
                remap.save({}, root)

    def test_left_click(self):
        with self.assertRaises(ValueError):
            remap.validate({"1,272,1": "disable"})
        remap.validate({"1,272,1": "BTN_RIGHT", "1,273,1": "BTN_LEFT"})

    @patch("remap.verify_saved")
    @patch("remap.connected", return_value=True)
    @patch("remap.enabled", return_value=True)
    @patch("remap.subprocess.run", return_value=Mock(returncode=0))
    @patch("pydbus.SystemBus")
    def test_apply(self, bus, *_):
        daemon = bus.return_value.get.return_value
        daemon.get_state.return_value = 4
        self.assertIn("適用済み", remap.apply({"1,277,1": "KEY_A"}))
        daemon.start_injecting.assert_called_once_with(remap.DEVICE, remap.PRESET, timeout=6)
        remap.apply({})
        daemon.stop_injecting.assert_called_once_with(remap.DEVICE, timeout=4)


if __name__ == "__main__":
    unittest.main()
