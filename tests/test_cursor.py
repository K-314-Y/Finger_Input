import unittest

from core.hand_state import HandState
from core.input_controller import InputController, Recorder
from core.mock_data import MockFrames
from mouse.cursor import Cursor


class CursorTests(unittest.TestCase):
    def setUp(self):
        self.now = 0.0
        self.log = Recorder()
        self.io = self.enterContext(InputController(self.log))
        self.io.set_mode("mouse")
        self.frames = MockFrames()
        hand = HandState("right")
        self.io.update(self.frames.next(right=hand))
        self.io.update(self.frames.next(right=hand))
        self.cursor = Cursor(self.io, clock=lambda: self.now)

    def test_fixed_rate_and_total_distance(self):
        for hz in (10, 15, 30, 60, 120, 240):
            with self.subTest(hz=hz):
                self.log.events.clear()
                self.cursor.cancel()
                for i in range(241):
                    self.now = i / 240
                    if i and i % 4 == 0:
                        self.cursor.tick()
                    if i < 240 and i % (240 // hz) == 0:
                        self.cursor.move(600 / hz, -300 / hz, 1000 / hz)
                self.assertEqual(self.log.events, [("mouse_move", 10, -5)] * 60)

    def test_stops_at_target_and_preserves_fractional_pixels(self):
        for i in range(4):
            self.now = i / 120
            self.cursor.move(0.25, -0.25, 1000 / 120)
        for i in range(2, 40):
            self.now = i / 60
            self.cursor.tick()
        self.assertEqual(self.log.events, [("mouse_move", 1, -1)])

    def test_cancel_and_emergency_stop(self):
        self.cursor.move(60, 0, 100)
        self.now = 1 / 60
        self.cursor.tick()
        self.cursor.cancel()
        self.now = 2 / 60
        self.cursor.tick()
        self.cursor.move(60, 0, 100)
        self.io.emergency_stop()
        self.now = 3 / 60
        self.cursor.tick()
        self.assertEqual(self.log.events, [("mouse_move", 10, 0)])

    def test_drop_completes_pending_motion_before_release(self):
        from core.hand_state import FingerContacts, FingerState
        from mouse.handler import handle_mouse

        peace = HandState("right", FingerState(None, True, True, False, False))
        pinch = HandState("right", finger_contacts=FingerContacts(True, False),
                          movement_delta=(0.05, 0))
        release = HandState("right", finger_contacts=FingerContacts(False, False))
        for hand in (peace, pinch, HandState("right", finger_contacts=pinch.finger_contacts), pinch, release):
            frame = self.frames.next(right=hand, step_ms=50)
            self.assertTrue(self.io.update(frame))
            handle_mouse(frame, self.io, cursor=self.cursor, acceleration=0)
            self.now += 1 / 60
            self.cursor.tick()
        self.assertEqual(self.log.events, [
            ("mouse_press", "left"), ("mouse_move", 32, 0),
            ("mouse_move", 64, 0), ("mouse_release", "left")])

    def test_reverse_and_cancel_stale_motion(self):
        self.cursor.move(60, 0, 100)
        self.now = 0.05
        self.cursor.tick()
        self.cursor.move(-60, 0, 50)
        self.now = 0.1
        self.cursor.tick()
        self.cursor.move(100, 0, 50)
        self.now = 1.0
        self.cursor.tick()
        self.assertEqual(self.log.events, [("mouse_move", 30, 0), ("mouse_move", -30, 0)])
