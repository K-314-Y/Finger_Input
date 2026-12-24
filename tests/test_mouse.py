import unittest
from functools import partial

from core.hand_state import FingerContacts, FingerState, HandState
from mouse.handler import display_frame, pause_mouse
from core.mock_data import MockFrames
from examples.camera_trial import CameraTrial, load_handler


PEACE = FingerState(index=True, middle=True, ring=False, pinky=False)


class MouseGestures(unittest.TestCase):
    def setUp(self):
        self.frames = MockFrames()
        handler = partial(load_handler("mouse.handler:handle_mouse"), acceleration=0)
        self.trial = CameraTrial("mouse", handler,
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
        self.contact(False, False)
        self.assertEqual(self.trial.log.events, [
            ("mouse_press", "left"), ("mouse_release", "left"),
            ("mouse_press", "right"), ("mouse_release", "right")])

    def test_scroll_opposes_vertical_hand_motion_and_ignores_horizontal(self):
        self.contact(True, True)
        self.contact(True, True, (0, 0.2))
        self.contact(True, True, (0.2, 0))
        self.contact(True, True, (0, -0.01))
        self.contact(True, True, (0, -0.015))
        self.contact(True, True, (0, 0.05))
        self.contact(True, False, (0, 0.1))
        self.contact(False, False)
        self.assertEqual(self.trial.log.events, [
            ("mouse_scroll", 0, -1), ("mouse_scroll", 0, 2)])

    def test_staggered_contacts_prefer_scroll_and_clear_remainder(self):
        for left in (True, False):
            self.pose(True, True)
            self.pose(True, True)
            self.contact(left, not left)
            self.contact(True, True)
            self.contact(True, True, (0, 0.02))
            self.contact(True, None)
            self.contact(True, True)
            self.contact(True, True, (0, 0.01))
            self.contact(True, True, (0, 0.02))
            self.contact(False, True)
            self.contact(False, False)
            self.trial.update(self.frames.next())
        self.assertEqual(self.trial.log.events, [("mouse_scroll", 0, 1)] * 2)

    def test_scroll_releases_active_drag_first(self):
        self.pose(True, True)
        self.pose(True, True)
        self.contact(True, False)
        self.contact(True, False, (0.05, 0), step_ms=65)
        self.contact(True, True)
        self.contact(True, True, (0, -0.05))
        self.assertEqual(self.trial.log.events, [
            ("mouse_press", "left"), ("mouse_move", 96, 0),
            ("mouse_release", "left"), ("mouse_scroll", 0, -2)])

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
        self.contact(True, False, step_ms=65)
        pause_mouse(self.trial.io)
        self.pose(True, True)
        self.contact(True, False)
        self.contact(True, False, step_ms=65)
        self.contact(None, False)
        self.pose(True, True)
        self.contact(True, False)
        self.contact(True, False, step_ms=65)
        self.trial.update(self.frames.next())
        self.assertEqual(self.trial.log.events, [
            ("mouse_press", "left"), ("mouse_release", "left")] * 3)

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

    def test_unknown_inherits_last_known_pose_while_tracking(self):
        self.pose(None, None)
        self.pose(None, None)
        self.pose(True, True)
        self.pose(None, None, step_ms=100)
        self.pose(True, None, step_ms=50)
        self.pose(None, True, step_ms=400)
        self.pose(None, None, step_ms=400)
        self.assertEqual(self.trial.log.events, [("mouse_move", 192, 108)] * 4)

    def test_independent_fingers_and_latest_bent_state(self):
        self.pose(None, None)
        self.point(0.1, 0.5, FingerState(thumb=False, index=True, ring=False))
        self.point(0.2, 0.5, FingerState(middle=True, pinky=False))
        self.point(0.3, 0.5, FingerState())
        frame = self.frames.previous
        self.assertEqual(display_frame(self.trial.io, frame).right.fingers,
                         FingerState(False, True, True, False, False))
        self.assertEqual(frame.right.fingers, FingerState())
        self.pose(False, True)
        self.pose(None, None)
        self.assertEqual(self.trial.log.events, [("mouse_move", 192, 0)])

    def test_unknown_after_pause_or_loss_does_not_resume_motion(self):
        self.pose(True, True)
        self.pose(True, True)
        pause_mouse(self.trial.io)
        self.pose(None, None)
        self.pose(None, None)
        self.pose(True, True)
        self.trial.update(self.frames.next())
        for _ in range(3):
            self.pose(None, None)
        self.assertEqual(self.trial.log.events, [])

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
        self.point(0.5, 0.51)
        self.assertEqual(self.trial.log.events, [("mouse_move", 0, 11)])

    def test_micro_motion_accumulates_but_oscillation_cancels(self):
        self.point(0.5, 0.5)
        self.point(0.5, 0.5)
        for _ in range(10):
            self.point(0.5004, 0.5)
            self.point(0.5, 0.5)
        self.assertEqual(self.trial.log.events, [])
        for i in range(1, 21):
            self.point(0.5 + i * 0.0002, 0.5)
        self.assertEqual(sum(e[1] for e in self.trial.log.events), 6)

    def test_stabilization_strength(self):
        for strength, expected in [(0, 4), (0.4, 2), (1, 0)]:
            with self.subTest(strength=strength):
                pause_mouse(self.trial.io)
                self.trial.log.events.clear()
                self.trial.handler = partial(self.trial.handler, stabilization=strength)
                self.point(0.5, 0.5)
                self.point(0.5, 0.5)
                self.point(0.502, 0.5)
                self.assertEqual(sum(e[1] for e in self.trial.log.events), expected)

    def test_speed_based_acceleration(self):
        self.trial.handler = partial(self.trial.handler, acceleration=0.5, stabilization=0)
        self.pose(True, True)
        self.pose(True, True)
        for dt, dx in [(400, 0.05), (33, 0.05), (16, -0.025), (16, -0.025)]:
            hand = HandState("right", PEACE, movement_delta=(dx, 0))
            self.trial.update(self.frames.next(right=hand, step_ms=dt))
        self.assertEqual(self.trial.log.events, [
            ("mouse_move", 96, 0), ("mouse_move", 144, 0),
            ("mouse_move", -72, 0), ("mouse_move", -72, 0)])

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
