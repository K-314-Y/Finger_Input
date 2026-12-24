import unittest
from functools import partial

from core.hand_state import FingerContacts, FingerState, HandState
from mouse.handler import interpolate_mouse, pause_mouse
from core.mock_data import MockFrames
from examples.camera_trial import CameraTrial, load_handler


PEACE = FingerState(index=True, middle=True, ring=False, pinky=False)


class MouseGestures(unittest.TestCase):
    def setUp(self):
        self.frames = MockFrames()
        self.trial = CameraTrial("mouse", load_handler("mouse.handler:handle_mouse"),
                                 clock_ms=lambda: self.frames.previous.timestamp_ms)
        self.enterContext(self.trial.io)

    def point(self, x, y, fingers=PEACE):
        self.trial.update(self.frames.next(right=HandState("right", fingers, palm_position=(x, y))))

    def pose(self, index, middle, step_ms=33):
        fingers = FingerState(index=index, middle=middle, ring=False, pinky=False)
        hand = HandState("right", fingers, movement_delta=(0.1, 0.1))
        self.trial.update(self.frames.next(right=hand, step_ms=step_ms))

    def contact(self, index, middle, delta=(0, 0), step_ms=33):
        hand = HandState("right", movement_delta=delta,
                         finger_contacts=FingerContacts(index, middle))
        self.trial.update(self.frames.next(right=hand, step_ms=step_ms))

    def test_single_clicks_only_from_peace(self):
        self.contact(True, False)
        self.contact(True, False)
        self.pose(True, True)
        self.pose(False, True)
        self.assertEqual(self.trial.log.events, [])
        self.contact(True, False)
        self.contact(True, False, (0.001, 0))
        self.contact(False, False)
        self.pose(True, True)
        self.pose(True, False)
        self.contact(False, True)
        self.contact(False, True)
        self.assertEqual(self.trial.log.events, [
            ("mouse_press", "left"), ("mouse_release", "left"),
            ("mouse_press", "right"), ("mouse_release", "right")])

    def test_ambiguous_contacts_and_timeout(self):
        self.pose(True, True)
        self.pose(True, True)
        self.contact(True, True)
        self.contact(True, False)
        self.pose(True, True)
        self.contact(None, True)
        self.pose(True, True)
        self.contact(False, True, step_ms=501)
        self.assertEqual(self.trial.log.events, [])

    def test_drag_and_drop(self):
        self.pose(True, True)
        self.pose(True, True)
        self.contact(True, False, (0.1, 0))
        self.contact(True, False, (0.003, 0))
        self.contact(True, False, (0.047, -0.05))
        self.contact(True, False, (0.05, 0))
        self.contact(False, False, (0.1, 0))
        self.contact(False, False)
        self.assertEqual(self.trial.log.events, [
            ("mouse_press", "left"), ("mouse_move", 96, -54),
            ("mouse_move", 96, 0), ("mouse_release", "left")])

    def test_drag_released_on_pause_uncertainty_and_loss(self):
        self.pose(True, True)
        self.pose(True, True)
        self.contact(True, False)
        pause_mouse(self.trial.io)
        self.pose(True, True)
        self.contact(True, False)
        self.contact(None, False)
        self.pose(True, True)
        self.contact(True, False)
        self.trial.update(self.frames.next())
        self.assertEqual(self.trial.log.events, [
            ("mouse_press", "left"), ("mouse_release", "left")] * 3)

    def test_prediction_corrected_on_next_frame(self):
        for x in (0.1, 0.2, 0.25, 0.3):
            self.point(x, 0.5)
        frame = self.frames.previous
        for _ in range(2):
            interpolate_mouse(self.trial.io, frame.frame_id, frame.timestamp_ms + 10)
        self.point(0.35, 0.5)
        self.assertEqual(self.trial.log.events, [
            ("mouse_move", 96, 0), ("mouse_move", 96, 0),
            ("mouse_move", 12, 0), ("mouse_move", 84, 0)])

    def test_no_prediction_after_loss_or_stale_frame(self):
        for x in (0.1, 0.2, 0.25, 0.3):
            self.point(x, 0.5)
        frame = self.frames.previous
        interpolate_mouse(self.trial.io, frame.frame_id, frame.timestamp_ms + 101)
        lost = self.frames.next()
        self.trial.update(lost)
        interpolate_mouse(self.trial.io, lost.frame_id, lost.timestamp_ms)
        self.assertEqual(self.trial.log.events, [("mouse_move", 96, 0)] * 2)

    def test_disarm_on_loss_timeout_or_other_pose(self):
        self.pose(True, True)
        self.pose(True, True)
        self.trial.update(self.frames.next())
        self.pose(True, False)
        self.pose(True, False)
        self.pose(True, True)
        self.pose(True, None)
        self.pose(True, False, step_ms=180)
        self.pose(True, True)
        self.point(0.2, 0.2, FingerState(True, True, True, True, True))
        self.pose(False, True)
        self.pose(True, True)
        self.pose(False, False)
        self.pose(False, True)
        self.assertEqual(self.trial.log.events, [("mouse_move", 192, 108)])

    def test_unknown_grace_expires_from_last_confirmed_peace(self):
        self.pose(None, None)
        self.pose(None, None)
        self.pose(True, True)
        self.pose(None, None, step_ms=100)
        self.pose(True, None, step_ms=50)
        self.pose(None, True, step_ms=1)
        self.assertEqual(self.trial.log.events, [("mouse_move", 192, 108)] * 2)

    def test_unknown_outer_fingers_allow_motion_but_not_clicks(self):
        self.point(0.1, 0.5)
        self.point(0.2, 0.5)
        self.point(0.3, 0.5, FingerState(index=True, middle=True))
        self.point(0.4, 0.5, FingerState())
        self.point(0.5, 0.5)
        self.point(0.6, 0.5, FingerState(index=False, middle=True))
        self.assertEqual(self.trial.log.events, [("mouse_move", 192, 0)] * 3)

    def test_relative_motion_in_both_directions(self):
        self.point(0.1, 0.1, FingerState())
        self.point(0.5, 0.5)
        self.point(0.6, 0.45)
        self.point(0.5, 0.5)
        self.assertEqual(self.trial.log.events, [
            ("mouse_move", 192, -54), ("mouse_move", -192, 54)])

    def test_sensitivity_scales_both_axes_only(self):
        handler = self.trial.handler
        self.point(0.5, 0.5)
        self.point(0.5, 0.5)
        self.trial.handler = partial(handler, sensitivity=0.5)
        self.point(0.6, 0.4)
        self.trial.handler = partial(handler, sensitivity=1.5)
        self.point(0.5, 0.5)
        self.point(0.5009, 0.4991)
        self.contact(True, False)
        self.contact(False, False)
        self.assertEqual(self.trial.log.events, [
            ("mouse_move", 96, -54), ("mouse_move", -288, 162),
            ("mouse_press", "left"), ("mouse_release", "left")])

    def test_stationary_and_axis_noise(self):
        self.point(0.5, 0.5)
        self.point(0.5, 0.5)
        self.point(0.5, 0.5)
        self.point(0.5009, 0.4991)
        self.point(0.5018, 0.5091)
        self.assertEqual(self.trial.log.events, [("mouse_move", 0, 11)])

    def test_loss_and_reacquisition(self):
        self.point(0.1, 0.1)
        self.trial.update(self.frames.next())
        self.point(0.9, 0.9)
        self.point(0.9, 0.9)
        self.point(0.85, 0.9)
        self.assertEqual(self.trial.log.events, [("mouse_move", -96, 0)])

    def test_left_only_and_missing_or_invalid_delta(self):
        for x in (0.1, 0.8):
            self.trial.update(self.frames.next(left=HandState("left", palm_position=(x, 0.5))))
        for delta in (None, None, None, (float("nan"), 0.1), (0.1, float("inf"))):
            self.trial.update(self.frames.next(right=HandState("right", PEACE, movement_delta=delta)))
        self.assertEqual(self.trial.log.events, [])
