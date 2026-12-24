from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from core.hand_state import FingerContacts, FingerState, HandState
from core.input_controller import InputController, Recorder
from core.mock_data import MockFrames


@unittest.skipUnless(all(find_spec(name) for name in ("cv2", "mediapipe", "PIL")),
                     "Camera dependencies are optional")
class SettingsTests(unittest.TestCase):
    def setUp(self):
        from examples.mouse_settings import MouseSettings

        self.path = Path(self.enterContext(TemporaryDirectory())) / "speed"
        self.settings = MouseSettings(path=self.path)

    def test_slider_save_restore_and_cancel(self):
        import cv2
        from examples.mouse_settings import MouseSettings

        s = self.settings
        s.offset = 640
        s.mouse(cv2.EVENT_LBUTTONDOWN, 910, 20, 0, None)
        self.assertTrue(s.editing)
        s.mouse(cv2.EVENT_LBUTTONDOWN, 672, 244, 0, None)
        self.assertEqual(s.draft, 0.1)
        s.mouse(cv2.EVENT_MOUSEMOVE, 980, 244, cv2.EVENT_FLAG_LBUTTON, None)
        s.mouse(cv2.EVENT_LBUTTONUP, 980, 244, 0, None)
        self.assertEqual(s.draft, 10)
        s.key(ord("r"))
        s.key(ord("+"))
        s.mouse(cv2.EVENT_LBUTTONDOWN, 900, 410, 0, None)
        self.assertFalse(s.editing)
        self.assertEqual(MouseSettings(path=self.path).speed, 1.1)
        self.assertEqual(MouseSettings(3, self.path).speed, 3)
        s.key(ord("s"))
        s.key(ord("-"))
        s.key(27)
        self.assertEqual(s.speed, 1.1)
        self.assertEqual(MouseSettings(path=self.path).speed, 1.1)

    def test_scroll_tab_preserves_legacy_cursor_speed(self):
        import cv2
        from examples.mouse_settings import MouseSettings

        self.path.write_text("1.7")
        s = MouseSettings(path=self.path)
        s.open()
        s.mouse(cv2.EVENT_LBUTTONDOWN, 260, 125, 0, None)
        self.assertEqual(s.draft, 1.0)
        s.key(ord("+"))
        s.key(9)
        s.key(9)
        s.key(9)
        self.assertEqual(s.draft, 1.7)
        s.key(13)
        restored = MouseSettings(path=self.path)
        self.assertEqual((restored.speed, restored.scroll_speed), (1.7, 1.1))
        restored.open()
        restored.key(9)
        restored.key(ord("r"))
        self.assertEqual(restored.draft, 1.0)
        restored.key(27)
        self.assertEqual(restored.scroll_speed, 1.1)

    def test_motion_settings_save_reset_and_cancel(self):
        import cv2
        from examples.mouse_settings import MouseSettings

        self.path.write_text("1.7\n2.3")
        s = MouseSettings(path=self.path)
        s.open()
        s.mouse(cv2.EVENT_LBUTTONDOWN, 100, 165, 0, None)
        self.assertEqual(s.draft, 0.5)
        s.key(ord("+"))
        s.mouse(cv2.EVENT_LBUTTONDOWN, 250, 165, 0, None)
        self.assertEqual(s.draft, 0.4)
        s.mouse(cv2.EVENT_LBUTTONDOWN, 32, 250, 0, None)
        s.save()
        restored = MouseSettings(path=self.path)
        self.assertEqual((restored.speed, restored.scroll_speed), (1.7, 2.3))
        self.assertEqual((restored.acceleration, restored.stabilization), (0.6, 0))
        restored.open()
        restored.key(9)
        restored.key(9)
        restored.key(ord("r"))
        self.assertEqual(restored.draft, 0.5)
        restored.key(27)
        self.assertEqual(restored.acceleration, 0.6)

    def test_scroll_speed_applied_in_preview(self):
        pinch = HandState("right", finger_contacts=FingerContacts(True, True),
                          movement_delta=(0, -0.025))
        keys = [ord("s"), 9] + [ord("+")] * 10 + [13, -1, -1, ord("q")]
        events = self.run_preview([pinch] * len(keys), keys)
        self.assertEqual(self.settings.speed, 1.0)
        # Three frames after saving: enter scroll mode, then two moves.
        self.assertEqual(events, [("mouse_scroll", 0, -2)] * 2)

    def test_invalid_preference_and_write_error(self):
        from examples.mouse_settings import MouseSettings

        self.path.write_text("nan")
        self.assertEqual(MouseSettings(path=self.path).speed, 1)
        s = MouseSettings(path=self.path.parent)
        s.open()
        s.key(ord("+"))
        s.save()
        self.assertTrue(s.error and s.editing)
        self.assertEqual(s.speed, 1)

    def run_preview(self, hands, keys):
        import numpy as np
        from examples import camera_preview as preview

        frames = MockFrames()
        log = Recorder()
        samples = iter(hands)
        def advance(key):
            cursor = self.settings.cursor
            cursor.clock = lambda: cursor.end
            cursor.tick()
            return key

        with (InputController(log, clock_ms=lambda: frames.previous.timestamp_ms) as io,
              patch("mouse.cursor.Cursor._run"),
              patch.object(preview, "detector"), patch.object(preview, "cv2") as cv,
              patch.object(preview, "LatestFrame") as stream,
              patch.object(preview, "detect", side_effect=lambda *args: frames.next(right=next(samples))),
              patch.object(preview, "render", return_value=np.zeros((502, 1004, 3), dtype=np.uint8))):
            io.set_mode("mouse")
            cv.VideoCapture.return_value.get.return_value = 640
            stream.return_value.__enter__.return_value.take.return_value = 33, np.zeros((480, 640, 3))
            cv.flip.side_effect = lambda image, axis: image
            cv.getWindowProperty.return_value = 1
            cv.waitKey.side_effect = (advance(key) for key in keys)
            preview.run(0, len(keys), live_mouse=io, settings=self.settings)
            cv.setMouseCallback.assert_called_once()
            return list(log.events)

    def test_paused_input_and_resuming_with_new_speed(self):
        self.settings.acceleration = 0
        hand = HandState("right", FingerState(None, True, True, False, False),
                         movement_delta=(0.1, 0))
        events = self.run_preview([hand] * 7, [-1, -1, ord("s"), ord("+"), 13, -1, ord("q")])
        self.assertEqual(events, [("mouse_move", 192, 0), ("mouse_move", 211, 0)])

    def test_opening_settings_drops_drag_and_requires_new_peace(self):
        peace = HandState("right", FingerState(None, True, True, False, False))
        pinch = HandState("right", finger_contacts=FingerContacts(True, False),
                          movement_delta=(0.05, 0))
        hold = HandState("right", finger_contacts=pinch.finger_contacts)
        events = self.run_preview([peace, peace, hold, hold] + [pinch] * 4,
                                  [-1, -1, -1, -1, ord("s"), 27, -1, ord("q")])
        self.assertEqual(events, [("mouse_press", "left"), ("mouse_move", 144, 0),
                                  ("mouse_release", "left")])
