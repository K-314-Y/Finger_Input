import sys
import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock, patch

from core.hand_state import FingerState, HandState
from core.input_controller import InputController, Recorder
from core.mock_data import MockFrames
from core.windows import windows_input
from examples import keyboard_example, mouse_example


class TestCore(unittest.TestCase):
    def setUp(self):
        self.frames = MockFrames()
        self.left = HandState("left", FingerState(True, False, None), palm_position=(0, 0))
        self.right = HandState("right")
        self.log = Recorder()
        self.io = InputController(self.log)
        self.both = dict(left=self.left, right=self.right)

    def activate(self, mode):
        self.io.set_mode(mode)
        self.assertFalse(self.io.update(self.frames.next(**self.both)))
        self.assertTrue(self.io.update(self.frames.next(**self.both)))

    def test_tracking(self):
        first = self.frames.next(**self.both)
        self.assertEqual(first.right.fingers, FingerState())
        f = first.left.fingers
        self.assertIs(f.thumb, True)
        self.assertIs(f.index, False)
        self.assertIsNone(f.middle)
        self.assertIsNone(first.left.landmarks)
        self.assertIsNone(first.left.movement_delta)
        second = self.frames.next(left=HandState("left", palm_position=(0.5, 0.25)))
        self.assertEqual(second.left.movement_delta, (0.5, 0.25))
        self.assertGreater(second.timestamp_ms, first.timestamp_ms)
        self.assertIsNone(second.right)
        third = self.frames.next(left=HandState("left", movement_delta=(-0.1, 0)),
                                 right=self.right)
        self.assertTrue(third.right.tracking_reset)
        self.assertIsNone(third.right.movement_delta)
        self.assertEqual(third.left.movement_delta, (-0.1, 0))

    def test_standby(self):
        for _ in range(2):
            self.io.update(self.frames.next(**self.both))
        self.assertFalse(self.io.key_tap("x"))
        self.assertFalse(self.io.mouse_click("left"))
        self.assertEqual(self.log.events, [])

    def test_hold_and_combo(self):
        self.activate("keyboard")
        self.io.key_press("ctrl")
        self.io.key_press("ctrl")
        self.io.key_combo(["ctrl", "shift", "a"])
        self.io.key_tap("space")
        self.io.key_release("ctrl")
        self.io.release_all()
        self.assertEqual(self.log.events, [
            ("key_press", "ctrl"), ("key_press", "shift"), ("key_press", "a"),
            ("key_release", "a"), ("key_release", "shift"),
            ("key_press", "space"), ("key_release", "space"), ("key_release", "ctrl")])

    def test_mode_and_mouse(self):
        self.activate("keyboard")
        self.io.key_press("a")
        self.io.set_mode("mouse")
        self.assertFalse(self.io.key_press("b"))
        self.io.mouse_move(3, -2)
        self.io.mouse_move_to(10, 20)
        self.io.mouse_scroll(0, 1)
        self.io.mouse_click("right")
        self.io.mouse_press("left")
        self.io.mouse_release("left")
        self.assertEqual(self.log.events, [
            ("key_press", "a"), ("key_release", "a"), ("mouse_move", 3, -2),
            ("mouse_move_to", 10, 20), ("mouse_scroll", 0, 1),
            ("mouse_press", "right"), ("mouse_release", "right"),
            ("mouse_press", "left"), ("mouse_release", "left")])

    def test_loss_and_disconnect(self):
        self.activate("mouse")
        self.io.mouse_press("left")
        self.assertFalse(self.io.update(self.frames.next(right=self.right)))
        self.assertEqual(self.log.events[-1], ("mouse_release", "left"))
        self.assertFalse(self.io.mouse_move(1, 1))
        self.assertFalse(self.io.update(self.frames.next(**self.both)))
        self.assertTrue(self.io.update(self.frames.next(**self.both)))
        self.io.mouse_press("right")
        self.assertFalse(self.io.update(self.frames.next(**self.both), camera_connected=False))
        self.assertEqual(self.log.events[-1], ("mouse_release", "right"))

    def test_replay_after_disconnect(self):
        self.activate("mouse")
        old = self.frames.previous
        self.io.mouse_press("left")
        cutoff = self.frames.next(**self.both)
        self.assertFalse(self.io.update(cutoff, camera_connected=False))
        for frame, connected in [(old, None), (old, True), (cutoff, True)]:
            self.assertFalse(self.io.update(frame, camera_connected=connected))
            self.assertIs(self.io.state.camera_connected, False)
            self.assertFalse(self.io.mouse_move(1, 2))
        self.assertEqual(self.log.events, [("mouse_press", "left"), ("mouse_release", "left")])
        pending = self.frames.next(**self.both)
        self.assertFalse(self.io.update(pending))
        self.assertFalse(self.io.update(pending, camera_connected=True))
        self.assertTrue(self.io.update(self.frames.next(**self.both), camera_connected=True))
        self.assertTrue(self.io.mouse_move(1, 2))

    def test_duplicate_releases_and_blocks(self):
        self.activate("keyboard")
        self.io.key_press("ctrl")
        self.io.key_press("a")
        for _ in range(2):
            self.assertFalse(self.io.update(self.frames.previous))
            self.assertFalse(self.io.key_tap("x"))
        self.assertEqual(self.log.events[2:], [("key_release", "a"), ("key_release", "ctrl")])
        self.assertTrue(self.io.update(self.frames.next(**self.both)))

    def test_both_counters_must_advance(self):
        self.activate("keyboard")
        last = self.frames.previous
        for frame_id, timestamp in [(0, 33), (1, 99), (0, 99), (2, 66), (2, 33)]:
            with self.subTest(frame_id=frame_id, timestamp=timestamp):
                frame = replace(last, frame_id=frame_id, timestamp_ms=timestamp)
                self.assertFalse(self.io.update(frame))
                self.assertFalse(self.io.key_press("x"))
        self.assertTrue(self.io.update(self.frames.next(**self.both)))

    def test_duplicate_disconnect_and_mode_switch(self):
        self.activate("keyboard")
        frame = self.frames.previous
        self.assertFalse(self.io.update(frame, camera_connected=False))
        self.io.set_mode("mouse")
        self.assertFalse(self.io.update(frame, camera_connected=True))
        self.assertFalse(self.io.update(self.frames.next(**self.both)))
        self.assertFalse(self.io.mouse_click("left"))

    def test_live_capture_age_and_queued_frame(self):
        now = 1000
        io = InputController(self.log, clock_ms=lambda: now)
        io.set_mode("keyboard")
        self.frames.next(**self.both)
        frame = self.frames.next(**self.both)
        self.assertFalse(io.update(frame, camera_connected=True))
        live = replace(frame, frame_id=2, timestamp_ms=950)
        self.assertTrue(io.update(live, camera_connected=True))
        io.key_press("shift")
        self.assertFalse(io.update(live, camera_connected=False))
        now = 1010
        queued = replace(frame, frame_id=3, timestamp_ms=990)
        self.assertFalse(io.update(queued, camera_connected=True))
        self.assertIs(io.state.camera_connected, False)
        self.assertFalse(io.key_tap("x"))
        current = replace(frame, frame_id=4, timestamp_ms=1005)
        self.assertTrue(io.update(current, camera_connected=True))
        io.key_press("ctrl")
        now = 1600
        self.assertFalse(io.update(replace(frame, frame_id=5, timestamp_ms=1099)))
        self.assertEqual(self.log.events[-1], ("key_release", "ctrl"))

    def test_exception_exit(self):
        with self.assertRaises(RuntimeError), self.io:
            self.activate("mouse")
            self.io.mouse_press("left")
            raise RuntimeError()
        self.assertEqual(self.log.events[-1], ("mouse_release", "left"))
        self.assertFalse(self.io.set_mode("keyboard"))

    def test_release_failure(self):
        self.activate("keyboard")
        self.io.key_press("ctrl")
        self.io.key_press("x")
        with patch.object(self.log, "send", side_effect=[OSError(), None]) as send:
            with self.assertRaises(ExceptionGroup):
                self.io.release_all()
            self.assertEqual(send.call_count, 2)
        self.assertTrue(self.io.state.emergency_stopped)
        self.io.release_all()
        self.assertEqual(self.log.events[-1], ("key_release", "x"))

    def test_windows_f12_with_fake_devices(self):
        class Listener:
            def __init__(self, on_press):
                self.callback = on_press

            def __enter__(self):
                nonlocal listener
                listener = self

            def __exit__(self, *exc):
                pass

        listener = None
        keyboard = Mock(Listener=Listener)
        mouse = Mock(Button={"left": "L"})
        fake = SimpleNamespace(keyboard=keyboard, mouse=mouse)
        with patch.dict(sys.modules, pynput=fake), patch.object(sys, "platform", "win32"):
            with windows_input() as self.io:
                self.activate("keyboard")
                self.io.key_press("a")
                self.io.set_mode("mouse")
                keyboard.Controller.return_value.release.assert_called_once_with("a")
                self.io.mouse_press("left")
                listener.callback(keyboard.Key.f12)
                mouse.Controller.return_value.release.assert_called_once_with("L")
                self.assertTrue(self.io.state.emergency_stopped)
                self.assertFalse(self.io.set_mode("keyboard"))
                self.assertFalse(self.io.update(self.frames.next(**self.both)))
                self.assertFalse(self.io.key_press("x"))

    def test_examples(self):
        with patch("builtins.print"):
            self.assertEqual(keyboard_example.run()[-1], ("key_release", "shift"))
            self.assertEqual(mouse_example.run()[0], ("mouse_move", 10, -10))
