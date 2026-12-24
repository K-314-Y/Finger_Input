import unittest
from unittest.mock import Mock

from core.hand_state import FingerState, HandState
from core.mock_data import MockFrames
from examples.camera_trial import CameraTrial, load_handler


class CameraTrials(unittest.TestCase):
    def setUp(self):
        self.frames = MockFrames()
        self.hand = HandState("left", FingerState(True, False), palm_position=(0.5, 0.5))

    def test_keyboard_probe_and_loss(self):
        trial = CameraTrial("keyboard", clock_ms=lambda: 100)
        with trial.io:
            trial.update(self.frames.next(left=self.hand))
            trial.probe()
            self.assertEqual(trial.log.events, [])
            line, _ = trial.update(self.frames.next(left=self.hand))
            self.assertIn("L: 10???", line)
            trial.probe()
            self.assertEqual(trial.log.events, [("key_press", "a"), ("key_release", "a")])
            self.assertFalse(trial.io.mouse_click("left"))
            trial.io.key_press("ctrl")
            trial.update(self.frames.next())
            trial.probe()
            self.assertEqual(trial.log.events[-1], ("key_release", "ctrl"))

    def test_mouse_handler_and_probe(self):
        callback = Mock(side_effect=lambda frame, io: io.mouse_press("left"))
        trial = CameraTrial("mouse", callback, clock_ms=lambda: 100)
        with trial.io:
            trial.update(self.frames.next(left=self.hand))
            callback.assert_not_called()
            frame = self.frames.next(left=HandState("left", palm_position=(0.75, 0.25)))
            line, _ = trial.update(frame)
            callback.assert_called_once_with(frame, trial.io)
            self.assertIn("+0.250,-0.250", line)
            self.assertFalse(trial.io.key_tap("x"))
            trial.probe()
        self.assertEqual(trial.log.events, [("mouse_press", "left"), ("mouse_move", 10, -10),
                                           ("mouse_release", "left")])

    def test_stale_and_duplicate_frames(self):
        callback = Mock()
        trial = CameraTrial("mouse", callback, clock_ms=lambda: 1000)
        with trial.io:
            trial.update(self.frames.next(left=self.hand))
            trial.update(self.frames.next(left=self.hand))
            callback.assert_not_called()
            frame = self.frames.next(left=self.hand, step_ms=900)
            trial.update(frame)
            trial.update(frame)
            callback.assert_called_once_with(frame, trial.io)
            self.assertFalse(trial.ready)

    def test_custom_handler_lookup(self):
        self.assertIs(load_handler("examples.camera_trial:load_handler"), load_handler)
        with self.assertRaises(ValueError):
            load_handler("no_function")
