import unittest
from types import SimpleNamespace

from core.hand_state import FingerContacts, HandState
from core.mock_data import MockFrames
from core.recognition import CONTACT_TIPS, HandTracker, finger_contacts


def points(index_gap=0.1, scale=1):
    coords = [(scale, 0, 0)] * 21
    coords[3] = coords[4] = coords[5] = (0, 0, 0)
    coords[8] = (index_gap * scale, 0, 0)
    return coords


def detection(*hands):
    world = [[SimpleNamespace(x=x, y=y, z=z) for x, y, z in points(gap)]
             for side, gap in hands]
    labels = [[SimpleNamespace(category_name=side, score=.95)] for side, gap in hands]
    return SimpleNamespace(handedness=labels, hand_landmarks=world, hand_world_landmarks=world)


class Contacts(unittest.TestCase):
    def test_each_pair_and_scale(self):
        for pair, tip in CONTACT_TIPS.items():
            for scale in (.05, .1):
                coords = points(.6, scale)
                coords[tip] = (.2 * scale, 0, 0)
                actual = finger_contacts(coords)
                for name in CONTACT_TIPS:
                    self.assertIs(getattr(actual, name), name == pair)

    def test_missing_and_invalid(self):
        self.assertEqual(finger_contacts([]), FingerContacts())
        self.assertEqual(finger_contacts(points(scale=0)), FingerContacts())
        self.assertIsNone(finger_contacts(points(float("nan"))).thumb_index)

    def test_independent_hands_and_reset(self):
        tracker = HandTracker()
        tracker.convert(detection(("Left", .2), ("Right", .5)), 10)
        mid = detection(("Right", .40), ("Left", .40))
        frame = tracker.convert(mid, 40)
        self.assertIs(frame.left.finger_contacts.thumb_index, True)
        self.assertIs(frame.right.finger_contacts.thumb_index, False)
        tracker.convert(detection(), 80)
        self.assertIsNone(tracker.convert(mid, 100).left.finger_contacts.thumb_index)
        tracker.convert(detection(("Left", .1)), 130)
        self.assertIsNone(tracker.convert(mid, 700).left.finger_contacts.thumb_index)

    def test_thresholds_and_simultaneous_contacts(self):
        coords = points(.35)
        coords[12] = (0, .2, 0)
        on = finger_contacts(coords)
        self.assertTrue(on.thumb_index and on.thumb_middle)
        self.assertFalse(finger_contacts(points(.44), on).thumb_index)

    def test_depth_noise_and_overlap(self):
        coords = points()
        coords[8] = (.24, 0, .30)
        self.assertTrue(finger_contacts(coords).thumb_index)
        coords[8] = (0, 0, .8)
        self.assertFalse(finger_contacts(coords).thumb_index)

    def test_pad_contact_and_distance_output(self):
        coords = points(.40)
        coords[7] = (.20, 0, 0)
        self.assertTrue(finger_contacts(coords).thumb_index)
        frame = HandTracker().convert(detection(("Right", .33)), 10)
        self.assertAlmostEqual(frame.right.contact_distances["thumb_index"], .33)
        self.assertTrue(frame.right.finger_contacts.thumb_index)

    def test_mock(self):
        hand = HandState("right", finger_contacts=FingerContacts(thumb_ring=True))
        frame = MockFrames().next(right=hand)
        self.assertTrue(frame.right.finger_contacts.thumb_ring)
        self.assertIsNone(frame.right.finger_contacts.thumb_middle)
