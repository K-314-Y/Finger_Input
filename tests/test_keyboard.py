import unittest
from importlib.util import find_spec
from itertools import product
from string import ascii_lowercase

from core.hand_state import FingerState, HandState
from core.input_controller import InputController, Recorder
from core.keyboard import KEY_CODES, KeyboardDecoder, hand_bits
from core.mock_data import MockFrames
from examples.camera_trial import CameraTrial, load_handler


# Thumb and ring are deliberately unknown throughout the layout tests.
OPEN, FIST = "?11?1", "?00?0"
I, IM, MP, IP, P, M = SHAPES = ("?10?0", "?11?0", "?01?1", "?10?1", "?00?1", "?01?0")
DUAL = ("00001", "00011", "00010", "00110", "00100", "01100")
PALM = "11111"


def hand(side, bits, y=None, *, reset=False, size=None, x=0.5):
    if bits is None:
        return None
    values = {"0": False, "1": True, "?": None}
    fingers = FingerState(*(values[bit] for bit in bits))
    position = (x, y) if y is not None else None
    points = None
    if size is not None:
        points = [(x, y, 0)] * 21
        points[9] = (x, y - size, 0)
    return HandState(side, fingers, palm_position=position, tracking_reset=reset,
                     landmarks=tuple(points) if points else None)


class TestKeyboardDecoder(unittest.TestCase):
    def setUp(self):
        self.frames = MockFrames()
        self.log = Recorder()
        self.io = self.enterContext(InputController(self.log))
        self.io.set_mode("keyboard")
        self.decoder = KeyboardDecoder()

    def feed(self, left=OPEN, right=None, step_ms=33, *, y=None, reset=False,
             right_y=None, size=None, right_x=0.5):
        frame = self.frames.next(left=hand("left", left, y, reset=reset),
                                 right=hand("right", right, right_y, size=size, x=right_x),
                                 step_ms=step_ms)
        if self.io.update(frame):
            return self.decoder.process(frame, self.io)
        self.decoder.reset()
        return None

    def arm(self, right=None):
        self.feed(FIST, right)
        self.feed(OPEN, right)
        self.feed(OPEN, right, 499)
        self.assertFalse(self.decoder.armed)
        self.feed(OPEN, right, 1)
        self.assertTrue(self.decoder.armed)

    def tap(self, left, right=None, *, y=None):
        self.assertIsNone(self.feed(left, right, y=y))
        self.assertIsNone(self.feed(left, right, 249, y=y))
        return self.feed(left, right, 1, y=y)

    def assert_taps(self, keys):
        self.assertEqual(self.log.events, [
            (action, key) for key in keys for action in ("key_press", "key_release")
        ])

    def prefix(self, ms):
        self.feed(FIST)
        self.feed(FIST, step_ms=ms)

    def arm_two(self):
        self.decoder.set_hands(2)
        self.feed("00000", "00000")
        self.feed(PALM, PALM)
        self.feed(PALM, PALM, 499)
        self.assertFalse(self.decoder.armed)
        self.feed(PALM, PALM, 1)
        self.assertTrue(self.decoder.armed)

    def test_two_hand_original_alphabet_and_unused_cells(self):
        self.arm_two()
        for index, letter in enumerate(ascii_lowercase):
            row, offset = divmod(index, 6)
            column = 5 - offset if row % 2 else offset
            with self.subTest(letter=letter):
                self.assertEqual(self.tap(DUAL[row], DUAL[column]), letter)
        for left, columns in [(DUAL[4], DUAL[2:]), (DUAL[5], DUAL)]:
            for right in columns:
                self.assertIsNone(self.tap(left, right))
        self.assert_taps(ascii_lowercase)

    def test_two_hand_start_needs_both_hands_and_one_continuous_pose(self):
        self.decoder = KeyboardDecoder(hands=2)
        self.feed(PALM)
        self.feed(PALM, step_ms=500)
        self.feed(PALM, step_ms=500)
        self.assertFalse(self.decoder.armed)
        self.feed(PALM, PALM)
        self.feed(PALM, PALM)
        self.feed("01000", "?1000", 500)
        self.feed("11000", "01000", 499)
        self.assertFalse(self.decoder.armed)
        self.feed("?1000", "11000", 1)
        self.assertTrue(self.decoder.armed)
        self.tap("?0001", "00001")
        self.tap("00001", "000?1")
        self.assert_taps("")
        self.tap("00001", "00001")
        self.feed("00001", None)
        self.assertFalse(self.decoder.armed)
        self.assertEqual(self.decoder.hands, 2)
        self.assert_taps("a")

    def test_two_hand_repeat_lock_and_either_fist_pauses(self):
        for left, right in [("00000", DUAL[0]), (DUAL[0], "00000")]:
            self.arm_two()
            self.tap(DUAL[0], DUAL[0])
            self.tap(PALM, PALM)
            self.tap(DUAL[0], DUAL[0])
            self.feed(left, right)
            self.feed(left, right, 249)
            self.assertTrue(self.decoder.armed)
            self.feed(left, right, 1)
            self.assertFalse(self.decoder.armed)
        self.assert_taps("aa")

    def test_switch_clears_pending_input_both_directions(self):
        self.arm(OPEN)
        self.feed(I, OPEN)
        self.assertEqual(self.decoder.candidate_key, "a")
        self.decoder.set_hands(2)
        self.assertFalse(self.decoder.armed)
        self.assertIsNone(self.decoder.candidate_key)
        self.tap(DUAL[0], DUAL[0])
        self.arm_two()
        self.feed(DUAL[4], DUAL[1])
        self.assertEqual(self.decoder.candidate_key, "z")
        self.decoder.set_hands(2)
        self.assertTrue(self.decoder.armed)
        self.decoder.set_hands(1)
        self.assertFalse(self.decoder.armed)
        self.assertIsNone(self.decoder.candidate_key)
        self.tap(I, OPEN)
        self.assert_taps("")
        self.arm(OPEN)
        self.tap(I, OPEN)
        self.assert_taps("a")
        with self.assertRaises(ValueError):
            self.decoder.set_hands(3)
        self.assertEqual(self.decoder.hands, 1)

    def test_switch_discards_prefix_and_enter_motion(self):
        self.arm()
        self.prefix(800)
        self.decoder.set_hands(2)
        self.decoder.set_hands(1)
        self.assertEqual(self.decoder.row, "home")
        self.arm(OPEN)
        self.stroke([(0, 0), (0, 0), (0, 0.5), (0, 1)])
        self.decoder.set_hands(2)
        self.arm_two()
        self.down(left=PALM, right="00000")
        self.decoder.set_hands(1)
        self.assertFalse(self.decoder.enter.steps)
        self.assert_taps("")

    def test_all_keys_and_excluded_letters(self):
        expected = []
        self.arm()
        for ms, keys in [
            (0, "aiuone"),
            (250, "ksthmy"),
            (800, ("space", "backspace", "r", "w", "g", "d")),
        ]:
            for left, key in zip(SHAPES, keys, strict=True):
                with self.subTest(left=left, ms=ms):
                    if ms:
                        self.prefix(ms)
                    self.assertEqual(self.tap(left), key)
                    self.assertEqual(self.decoder.row, "home")
                    expected.append(key)
        self.arm(I)
        for left, key in zip(SHAPES, ("b", "z", "p", "f", None, None), strict=True):
            self.assertEqual(self.tap(left, I), key)
            if key:
                expected.append(key)
        self.assertEqual(len(KEY_CODES), 22)
        self.assertCountEqual(expected, [*set(ascii_lowercase).difference("qxljcv"),
                                         "space", "backspace"])
        self.assert_taps(expected)

    def test_romaji_and_editing_without_position_or_right_hand(self):
        self.arm()
        self.prefix(250)
        self.tap(I)
        self.tap(I)  # No automatic 'a' after consuming the prefix.
        self.feed()
        self.feed(step_ms=250)
        self.tap(I)
        self.tap(P)
        self.tap(I)
        self.prefix(800)
        self.tap(I)
        self.prefix(800)
        self.tap(IM)
        self.assert_taps([*"kana", "space", "backspace"])

    def test_za_and_releasing_modifier_does_not_type_i(self):
        self.arm(I)
        self.tap(IM, I)
        self.tap(IM, OPEN)
        self.tap(I, OPEN)
        self.assert_taps("za")

    def test_arming_requires_continuous_left_open(self):
        self.feed()
        for invalid in (I, FIST, "??1?1", "?1??1", "?11??"):
            self.feed()
            self.feed(invalid, step_ms=500)
            self.feed(invalid, step_ms=500)
            self.assertFalse(self.decoder.armed)
        self.feed("01101")
        self.feed("11111", step_ms=499)
        self.assertFalse(self.decoder.armed)
        self.feed(step_ms=1)
        self.assertTrue(self.decoder.armed)
        self.feed(step_ms=300)
        self.assert_taps("")

    def test_thumb_and_ring_changes_do_not_affect_either_hand(self):
        self.arm(I)
        self.feed(I, I)
        for lt, lr, rt, rr in product("01?", repeat=4):
            self.feed(f"{lt}10{lr}0", f"{rt}10{rr}0", 10)
            self.assertEqual(self.decoder.active_row(self.frames.previous), "point")
        self.assert_taps("b")
        self.feed("10010", I)
        self.feed("00000", I, 1600)
        self.assertFalse(self.decoder.armed)

    def test_unknown_required_fingers_or_invalid_modifier_cancel_timing(self):
        self.arm(I)
        for invalid in ("??0?0", "?1??0", "?10??"):
            for left, right in [(invalid, I), (I, invalid), (I, IP), (I, MP)]:
                self.feed(I, I)
                self.feed(left, right, 250)
                self.feed(left, right, 300)
                self.assertIsNone(self.decoder.candidate_code)
        self.assert_taps("")
        self.assertEqual(self.tap(I, right=I), "b")

    def test_unknown_fingers_are_not_inferred_from_angles(self):
        self.arm()
        unknown = HandState("left", FingerState(False, False, False, False, None),
                            finger_angles={"pinky": (140.0, 142.0)}, palm_position=(0.5, 0.5))
        self.assertIsNone(hand_bits(unknown))
        for _ in range(3):
            frame = self.frames.next(left=unknown, step_ms=250)
            self.assertTrue(self.io.update(frame))
            self.assertIsNone(self.decoder.process(frame, self.io))
        self.assert_taps("")

    def test_height_is_irrelevant_even_during_a_hold(self):
        self.arm()
        self.feed(I, y=0.9)
        self.feed(I, step_ms=150, y=0.1)
        self.assertEqual(self.feed(I, step_ms=100), "a")
        self.tap(I, y=0.8)
        self.prefix(799)
        self.tap(IM, y=0.02)
        self.assert_taps("as")

    def test_cancel_and_replace_prefix(self):
        self.arm()
        self.prefix(799)
        self.feed()
        self.feed(step_ms=250)
        self.tap(I)
        self.prefix(1599)
        self.tap(IP)
        self.prefix(249)
        self.tap(IM)
        self.assert_taps("awi")

    def stroke(self, positions, *, size=0.12, step=40, left=OPEN, right=FIST):
        for x, y in positions:
            self.feed(left, right, step, right_x=0.5 + x*size, right_y=0.3 + y*size, size=size)

    def down(self, **kwargs):
        self.stroke([(0, 0), (0, 0), (0, 0.5), (0, 1), (0, 1)], **kwargs)

    def test_enter_requires_a_stop_and_right_open_before_repeating(self):
        self.arm(OPEN)
        self.stroke([(0, 0), (0, 0), (0, 0.5), (0, 1)])
        self.assert_taps("")
        self.stroke([(0, 1)] * 6)
        self.down()
        self.feed(OPEN, "?0??0")
        self.down()
        self.assert_taps(["enter"])
        self.feed(OPEN, OPEN)
        self.down()
        self.assert_taps(["enter", "enter"])

    def test_enter_scales_to_hand_size_and_ignores_thumb_and_ring(self):
        self.arm(OPEN)
        for size in (0.04, 0.12, 0.3):
            self.feed(OPEN, OPEN)
            self.down(size=size, right="10010")
        self.assert_taps(["enter"] * 3)

    def test_enter_rejects_slow_small_horizontal_upward_or_single_jump(self):
        self.arm(OPEN)
        self.down(step=100)
        for x, y in [(0, 0), (0, 0.4), (1, 0.5), (0, -1)]:
            self.stroke([(0, 0)] * 8 + [(x/2, y/2), (x, y), (x, y)])
        self.stroke([(0, 0)] * 8 + [(0, 1), (0, 1)])
        self.down(size=0)
        self.down(left=I)
        self.down(right=OPEN)
        self.down(right="?0??0")
        self.assert_taps("")

    def test_enter_cancels_pending_key_and_interruptions_clear_motion(self):
        self.arm(OPEN)
        self.feed(I, OPEN)
        self.stroke([(0, 0), (0, 0), (0, 0.5)])
        self.feed(OPEN, "?0??0")
        self.stroke([(0, 1), (0, 1)])
        self.assert_taps("")
        self.down()
        self.assert_taps(["enter"])
        self.feed(OPEN, OPEN)
        self.stroke([(0, 0), (0, 0), (0, 0.5), (0, 1)])
        self.feed(OPEN, None)
        self.stroke([(0, 1)] * 5)
        self.assertFalse(self.decoder.armed)
        self.assert_taps(["enter"])

    def test_repeat_only_after_stable_open_or_another_key(self):
        self.arm()
        self.tap(P)
        for transient in (P, "?00??", OPEN, FIST, I):
            self.feed(transient)
            self.feed(transient, step_ms=249)
            self.tap(P)
        self.assert_taps("n")
        self.feed()
        self.feed(step_ms=250)
        self.tap(P)
        self.tap(I)
        self.tap(P)
        self.assert_taps("nnan")

    def test_left_fist_pauses_until_rearmed(self):
        self.arm()
        self.feed(I)
        self.feed(FIST, step_ms=250)
        self.assertIsNone(self.decoder.candidate_code)
        self.feed(FIST, step_ms=1599)
        self.assertTrue(self.decoder.armed)
        self.feed(FIST, step_ms=1)
        self.assertFalse(self.decoder.armed)
        self.tap(I)
        self.assert_taps("")
        self.arm()
        self.tap(I)
        self.assert_taps("a")

    def test_tracking_changes_disarm_and_clear_pending_input(self):
        self.arm()
        for left, right, reset in [(I, I, False), (None, I, False), (I, None, False),
                                   (I, None, True), (None, None, False)]:
            self.feed(I, right=I if self.frames.previous.right else None)
            self.feed(left, right, step_ms=250, reset=reset)
            self.assertFalse(self.decoder.armed)
            self.assertIsNone(self.decoder.candidate_code)
            self.tap(I, right=right)
            self.assert_taps("")
            self.arm(right)

    def test_right_hand_alone_cannot_arm_or_type(self):
        for right in (OPEN, OPEN, I, I):
            self.feed(None, right, 500)
        self.assertFalse(self.decoder.armed)
        self.assert_taps("")

    def test_recorder_handler_rearms_after_skipped_tracking_frames(self):
        handler = load_handler("examples.keyboard_input:handle")
        trial = CameraTrial("keyboard", handler, clock_ms=lambda: self.frames.previous.timestamp_ms)

        def show(left, step_ms=33):
            trial.update(self.frames.next(left=hand("left", left), step_ms=step_ms))

        with trial.io:
            show(OPEN)
            show(OPEN)
            show(OPEN, 500)
            show(I)
            show(I, 250)
            show(IM)
            show(None)
            show(IM)
            show(IM, 300)
            show(IM, 300)
            self.assertEqual(trial.log.events, [("key_press", "a"), ("key_release", "a")])
            show(OPEN)
            show(OPEN, 500)
            show(IM)
            show(IM, 250)
            self.assertEqual(trial.log.events[2:], [("key_press", "i"), ("key_release", "i")])

    def test_emergency_stop_prevents_confirmation(self):
        self.arm()
        self.feed(I)
        self.io.emergency_stop()
        self.feed(I, step_ms=250)
        self.assertFalse(self.io.state.running)
        self.assert_taps("")

    def test_invalid_timing_values(self):
        with self.assertRaises(ValueError):
            KeyboardDecoder(debounce_ms=-1)
        with self.assertRaises(ValueError):
            KeyboardDecoder(arm_ms=-1)

    @unittest.skipUnless(all(find_spec(name) for name in ("cv2", "mediapipe", "PIL")),
                         "Camera dependencies are optional")
    def test_preview_keys_switch_between_layouts_on_recorder(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        import numpy as np
        from examples import keyboard_camera as camera
        from examples.keyboard_display import PANEL_WIDTH

        frames = MockFrames()
        sequence = [
            (PALM, PALM, 33), (PALM, PALM, 33), (PALM, PALM, 500),
            (DUAL[0], DUAL[5], 33), (DUAL[0], DUAL[5], 250),
            (PALM, PALM, 33), (PALM, PALM, 500), (I, PALM, 33), (I, PALM, 250),
        ]
        data = [frames.next(left=hand("left", left), right=hand("right", right), step_ms=ms)
                for left, right, ms in sequence]
        clock = iter(frame.timestamp_ms for frame in data)
        trial = CameraTrial("keyboard", clock_ms=clock.__next__)
        image = np.zeros((360, 640, 3), dtype=np.uint8)
        canvas = np.zeros((540, 640 + PANEL_WIDTH, 3), dtype=np.uint8)
        args = SimpleNamespace(camera=0, hands=1, device="cpu", frames=len(data))
        with (trial.io, patch.object(camera, "camera_preview") as preview,
              patch.object(camera, "LatestFrame") as stream,
              patch.object(camera, "cv2") as cv):
            stream.return_value.__enter__.return_value.take.side_effect = [
                (frame.timestamp_ms, image) for frame in data]
            preview.detect.side_effect = data
            preview.render.return_value = canvas
            cv.flip.return_value = image
            cv.getWindowProperty.return_value = 1
            cv.waitKey.side_effect = [ord("2"), -1, -1, -1, ord("1"), -1, -1, -1, -1]
            camera.preview(args, trial.io, trial=trial)
        self.assertEqual(trial.log.events, [
            ("key_press", "f"), ("key_release", "f"), ("key_press", "a"), ("key_release", "a")
        ])

    @unittest.skipUnless(all(find_spec(name) for name in ("cv2", "mediapipe", "PIL")),
                         "Camera dependencies are optional")
    def test_preview_leaves_camera_clear_and_keeps_whole_key_names(self):
        import numpy as np
        from examples.keyboard_display import HEIGHT, PANEL_WIDTH, KeyboardDisplay

        self.arm()
        display = KeyboardDisplay(live=False)
        for shape in (I, IM):
            self.prefix(800)
            display.confirm(self.tap(shape))
        display.confirm("enter")
        self.assertEqual(display.history, ["space", "backspace", "enter"])
        canvas = np.zeros((540, 640 + PANEL_WIDTH, 3), dtype=np.uint8)
        result = display.render(canvas, self.frames.previous, self.decoder)
        self.assertEqual(result.shape, (540 + HEIGHT, 640 + PANEL_WIDTH, 3))
        self.assertFalse(result[:540, :640].any())


if __name__ == "__main__":
    unittest.main()
