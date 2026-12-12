"""Exercise Input Remapper 1.4 without grabbing or emitting real input."""
import asyncio
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from evdev import InputEvent, ecodes
from inputremapper.mapping import Mapping
from inputremapper.injection.context import Context
from inputremapper.injection.consumers.keycode_mapper import KeycodeMapper
from inputremapper.injection.global_uinputs import DEFAULT_UINPUTS, global_uinputs

import remap

PROFILE = {"1,277,1": "BTN_LEFT", "1,278,1": "KEY_LEFTALT + KEY_TAB",
           "1,279,1": "KEY_PLAYPAUSE"}


class InjectionTests(unittest.IsolatedAsyncioTestCase):
    def test_upgrade(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            remap.write(remap.preset_path(root), {"mapping": PROFILE})
            self.assertEqual(remap.load(root), PROFILE)
            with self.assertRaises(ValueError):
                remap.verify_saved(PROFILE, root)
            remap.save(remap.load(root), root)
            remap.verify_saved(PROFILE, root)
            self.assertEqual(remap.load(root), PROFILE)

    async def test_fn_outputs(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            remap.save(PROFILE, root)
            preset = Mapping()
            preset.load(str(remap.preset_path(root)))
            with patch("inputremapper.system_mapping.is_service", return_value=True):
                context = Context(preset)
        source = Mock()
        source.capabilities.return_value = {1: list(range(272, 280)), 2: [0, 1, 6, 8]}
        consumer = KeycodeMapper(context, source, Mock())
        outputs = []

        def capture(event, target):
            outputs.append((target, event))

        with patch.object(global_uinputs, "write", side_effect=capture):
            for code in (277, 278, 279):
                for value in (1, 0):
                    event = InputEvent(0, 0, 1, code, value)
                    self.assertTrue(consumer.is_handled(event))
                    await consumer.notify(event)
                    if code == 278:
                        await asyncio.sleep(.65 if value else .1)
                        if value:
                            # Before releasing Fn2, only Alt should still be down.
                            self.assertEqual(outputs[2:], [
                                ("keyboard", (1, ecodes.KEY_LEFTALT, 1)),
                                ("keyboard", (1, ecodes.KEY_TAB, 1)),
                                ("keyboard", (1, ecodes.KEY_TAB, 0)),
                            ])

        self.assertEqual(outputs, [
            ("mouse", (1, ecodes.BTN_LEFT, 1)), ("mouse", (1, ecodes.BTN_LEFT, 0)),
            ("keyboard", (1, ecodes.KEY_LEFTALT, 1)), ("keyboard", (1, ecodes.KEY_TAB, 1)),
            ("keyboard", (1, ecodes.KEY_TAB, 0)), ("keyboard", (1, ecodes.KEY_LEFTALT, 0)),
            ("keyboard", (1, ecodes.KEY_PLAYPAUSE, 1)), ("keyboard", (1, ecodes.KEY_PLAYPAUSE, 0)),
        ])
        for target, (kind, code, _) in outputs:
            self.assertIn(code, DEFAULT_UINPUTS[target][kind])
