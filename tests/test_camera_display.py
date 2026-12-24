from importlib.util import find_spec
import unittest

from core.hand_state import FingerState, HandFrame, HandState


@unittest.skipUnless(all(find_spec(name) for name in ("cv2", "mediapipe", "PIL")),
                     "Camera dependencies are optional")
class CameraDisplayTests(unittest.TestCase):
    def test_only_bent_fingertips_have_red_rings(self):
        import numpy as np
        from examples.camera_preview import BENT, render

        points = tuple((i / 24, 0.5, 0) for i in range(21))
        hand = HandState("left", FingerState(False, True, None, False, True),
                         landmarks=points, palm_position=(0.1, 0.1))
        image = np.zeros((480, 600, 3), dtype=np.uint8)
        canvas = render(image, HandFrame(0, 0, left=hand))
        marked = [tuple(canvas[230, x]) == BENT[::-1] for x in range(100, 501, 100)]
        self.assertEqual(marked, [True, False, False, True, False])

    def test_missing_uncertain_open_and_closed_displays_differ(self):
        from examples.camera_preview import finger_panel

        cases = [None, FingerState(), FingerState(*([True] * 5)), FingerState(*([False] * 5))]
        self.assertEqual(len({finger_panel(case).tobytes() for case in cases}), 4)
