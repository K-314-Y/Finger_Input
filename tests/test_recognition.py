import unittest
from types import SimpleNamespace

from core.recognition import HandTracker, finger_shape


def result(*hands):
    labels, points = [], []
    for side, x, score in hands:
        labels.append([SimpleNamespace(category_name=side, score=score)])
        points.append([SimpleNamespace(x=x, y=0.5, z=0)] * 21)
    return SimpleNamespace(handedness=labels, hand_landmarks=points, hand_world_landmarks=[])


class RecognitionTests(unittest.TestCase):
    def test_consistent_motion_catches_up_without_overshoot(self):
        tracker = HandTracker()
        for i in range(12):
            x = .3 + .003 * i
            hand = tracker.convert(result(("Right", x, .9)), i * 33).right
            self.assertLessEqual(hand.palm_position[0], x + 1e-12)
            if i >= 3:
                self.assertLess(x - hand.palm_position[0], .0003)
        stopped = tracker.convert(result(("Right", x, .9)), 396).right
        self.assertLessEqual(stopped.palm_position[0], x + 1e-12)
        self.assertLess(abs(stopped.movement_delta[0]), .0003)

    def test_reverse_noise_does_not_accelerate(self):
        from core.recognition import _smooth_palm
        args = ((.5, .5), (.497, .5), 33)
        self.assertEqual(_smooth_palm(*args), _smooth_palm(*args, (.003, 0)))
        self.assertEqual(_smooth_palm(*args), _smooth_palm(*args, (0, .003)))

    def test_palm_jitter_and_independent_motion(self):
        tracker = HandTracker()
        tracker.convert(result(("Left", .25, .9), ("Right", .75, .9)), 0)
        for i in range(1, 31):
            raw = .25 + (-1)**i * .002
            frame = tracker.convert(result(("Left", raw, .9), ("Right", .75, .9)), 33*i)
            self.assertLess(abs(frame.left.palm_position[0] - .25), .001)
            self.assertEqual(frame.left.landmarks[0][0], raw)
            self.assertEqual(frame.right.movement_delta, (0, 0))

    def test_slow_motion_tracks_and_fast_motion_has_no_lag(self):
        tracker = HandTracker()
        tracker.convert(result(("Right", .3, .9)), 0)
        total = 0
        for i in range(1, 61):
            x = .3 + i * .001
            hand = tracker.convert(result(("Right", x, .9)), 33*i).right
            self.assertGreater(hand.movement_delta[0], 0)
            self.assertLess(abs(hand.palm_position[0] - x), .002)
            total += hand.movement_delta[0]
        self.assertAlmostEqual(total, hand.palm_position[0] - .3)
        fast = tracker.convert(result(("Right", .45, .9)), 2013).right
        self.assertAlmostEqual(fast.palm_position[0], .45)

    def test_elapsed_time_and_reset(self):
        def step(ms):
            tracker = HandTracker()
            tracker.convert(result(("Right", .5, .9)), 0)
            return tracker.convert(result(("Right", .504, .9)), ms).right

        self.assertLess(step(16).palm_position[0], step(66).palm_position[0])
        self.assertIsNone(step(501).movement_delta)
        tracker = HandTracker()
        tracker.convert(result(("Right", .5, .9)), 0)
        tracker.convert(result(), 33)
        hand = tracker.convert(result(("Right", .504, .9)), 66).right
        self.assertAlmostEqual(hand.palm_position[0], .504)
        self.assertIsNone(hand.movement_delta)

    def test_mirror_corrects_labels_without_reversing_motion(self):
        tracker = HandTracker()
        first = tracker.convert(result(("Left", .75, .9)), 10, mirrored=True)
        self.assertIsNone(first.left)
        self.assertEqual(first.right.handedness, "right")
        self.assertEqual(first.right.palm_position, (.75, .5))
        second = tracker.convert(result(("Left", .875, .9)), 30, mirrored=True)
        self.assertEqual(second.right.movement_delta, (.125, 0))

    def test_mirror_preserves_crossed_hands(self):
        frame = HandTracker().convert(result(("Right", .75, .9), ("Left", .25, .9)),
                                      10, mirrored=True)
        self.assertEqual(frame.left.handedness, "left")
        self.assertEqual(frame.left.palm_position, (.75, .5))
        self.assertEqual(frame.right.palm_position, (.25, .5))

    def test_sides_motion_and_missing_world(self):
        tracker = HandTracker()
        first = tracker.convert(result(("Left", 0.25, .9), ("Right", .75, .9)), 10)
        self.assertTrue(first.left.tracking_reset)
        self.assertIsNone(first.left.movement_delta)
        self.assertIsNone(first.left.fingers.index)
        self.assertEqual(len(first.right.landmarks), 21)
        second = tracker.convert(result(("Right", .5, .9), ("Left", .5, .9)), 20)
        self.assertEqual(second.right.movement_delta, (-.25, 0))
        self.assertEqual(second.left.movement_delta, (.25, 0))

    def test_loss_and_gap(self):
        tracker = HandTracker()
        detected = result(("Right", .25, .9))
        tracker.convert(detected, 1)
        self.assertIsNone(tracker.convert(result(), 2).right)
        self.assertIsNone(tracker.convert(detected, 3).right.movement_delta)
        self.assertTrue(tracker.convert(detected, 600).right.tracking_reset)
        with self.assertRaises(ValueError):
            tracker.convert(detected, 600)

    def test_uncertain_and_duplicate_labels(self):
        frame = HandTracker().convert(result(("Left", .1, .5), ("Right", .2, .7),
                                              ("Right", .75, .95)), 1)
        self.assertIsNone(frame.left)
        self.assertEqual(frame.right.palm_position, (.75, .5))

    def test_joint_angles(self):
        points = [(0, 0, 0)] * 21
        points[1:5] = [(0, 0, 0), (1, 0, 0), (2, 0, 0), (3, 0, 0)]
        points[5:9] = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (1, 2, 0)]
        fingers, angles = finger_shape(points)
        self.assertTrue(fingers.thumb)
        self.assertFalse(fingers.index)
        self.assertIsNone(fingers.middle)
        self.assertAlmostEqual(angles["index"][0], 90)
