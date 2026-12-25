"""Switchable left-hand romaji and two-hand alphabet keyboards."""
from __future__ import annotations

from collections import deque
from math import hypot, isfinite

from core.hand_state import HandFrame, HandState
from core.input_controller import InputController
from core.recognition import FINGERS

# Left-hand layout uses index, middle and pinky only.
OPEN, FIST, POINT = "111", "000", "100"
SHAPES = ("100", "110", "011", "101", "001", "010")
ROWS = {
    "home": tuple("aiuone"),
    "short": tuple("ksthmy"),
    "long": ("space", "backspace", "r", "w", "g", "d"),
    "point": tuple("bzpf"),
}
SHORT_MS, LONG_MS, PAUSE_MS = 250, 800, 1600
PoseCode = tuple[str, str]
KEY_CODES = {
    (row, shape): key
    for row, keys in ROWS.items()
    for shape, key in zip(SHAPES, keys)
}

# Original two-hand layout. Left chooses the row, right chooses the column.
TWO_HAND_SHAPES = ("00001", "00011", "00010", "00110", "00100", "01100")
TWO_HAND_CODES = {
    (left, right): key
    for left, keys in zip(TWO_HAND_SHAPES, ("abcdef", "lkjihg", "mnopqr", "xwvuts", "yz", ""))
    for right, key in zip(TWO_HAND_SHAPES, keys)
}


def full_bits(hand: HandState | None) -> str:
    """Preserve unknowns so only the pointing start pose can ignore a thumb."""
    if hand is None:
        return ""
    symbols = {True: "1", False: "0", None: "?"}
    return "".join(symbols[getattr(hand.fingers, name)] for name in FINGERS)


def hand_bits(hand: HandState | None) -> str | None:
    if hand is None:
        return None
    fingers = hand.fingers
    values = (fingers.index, fingers.middle, fingers.pinky)
    if None in values:
        return None
    return "".join("1" if value else "0" for value in values)


class FistEnter:
    """Detect a downward stroke followed by a stop, in units of palm length."""

    WINDOW_MS = 240
    MAX_GAP_MS = 120
    TRAVEL = 0.8
    STOP_SPEED = 0.9  # palm lengths per second

    def __init__(self):
        self.steps = deque()
        self.previous_ms = None
        self.locked = False

    def update(self, frame: HandFrame, left: str | None) -> bool:
        hand = frame.right
        right = hand_bits(hand)
        if right == OPEN:
            self.locked = False
        if (self.locked or left != OPEN or right != FIST or hand is None
                or hand.landmarks is None or hand.movement_delta is None):
            self.steps.clear()
            self.previous_ms = None
            return False

        # Scale by wrist-to-middle-MCP distance in the same coordinates as delta.
        wrist, base = hand.landmarks[0], hand.landmarks[9]
        size = hypot(base[0] - wrist[0], base[1] - wrist[1])
        now, previous = frame.timestamp_ms, self.previous_ms
        self.previous_ms = now
        if (previous is None or not 0 < now - previous <= self.MAX_GAP_MS
                or not isfinite(size) or size <= 1e-6):
            self.steps.clear()
            return False

        dx, dy = (delta / size for delta in hand.movement_delta)
        while self.steps and now - self.steps[0][0] > self.WINDOW_MS:
            self.steps.popleft()
        if hypot(dx, dy) <= self.STOP_SPEED * (now - previous) / 1000:
            # A single jump can be a tracking glitch. Require two downward samples.
            if len(self.steps) >= 2 and sum(step for _, step in self.steps) >= self.TRAVEL:
                self.locked = True
                self.steps.clear()
                return True
        elif dy > abs(dx):
            self.steps.append((previous, dy))
        else:
            self.steps.clear()
        return False


class KeyboardDecoder:
    """Use one instance per keyboard session, fed only READY frames."""

    def __init__(self, *, hands: int = 1, debounce_ms: int = 250, arm_ms: int = 500):
        if debounce_ms < 0 or arm_ms < 0:
            raise ValueError("debounce_ms and arm_ms must be non-negative")
        self.debounce_ms = debounce_ms
        self.arm_ms = arm_ms
        self.set_hands(hands)

    def set_hands(self, hands: int) -> None:
        """Changing layouts always requires a fresh start gesture."""
        if hands not in (1, 2):
            raise ValueError("hands must be 1 or 2")
        if hands != getattr(self, "hands", None):
            self.hands = hands
            self.reset()

    @property
    def candidate_key(self) -> str | None:
        codes = TWO_HAND_CODES if self.hands == 2 else KEY_CODES
        return codes.get(self.candidate_code)

    def reset(self) -> None:
        """Disarm and clear temporal state after tracking loss or frame gaps."""
        self.armed = False
        self.start_pose: str | None = None
        self.start_since_ms: int | None = None
        self.fist_since_ms: int | None = None
        self.open_since_ms: int | None = None
        self.row = "home"
        self.enter = FistEnter()
        self.confirmed_shape: str | None = None
        self.confirmed_code: PoseCode | None = None
        self.last_frame_id: int | None = None
        self._clear_candidate()

    def _clear_candidate(self) -> None:
        self.candidate_code: PoseCode | None = None
        self.candidate_since_ms: int | None = None

    def active_row(self, frame: HandFrame) -> str | None:
        if self.fist_since_ms is not None or frame.right is None:
            return self.row
        right = hand_bits(frame.right)
        if right == OPEN:
            return self.row
        if right == POINT:
            return "point"
        # A fist reserves the right hand for Enter. Unknown poses inhibit typing.
        return None

    def _hold_fist(self, now: int) -> None:
        if self.fist_since_ms is None:
            self.fist_since_ms = now
        held = now - self.fist_since_ms
        if held >= PAUSE_MS:
            self.reset()
        elif held >= SHORT_MS:
            self.row = "long" if held >= LONG_MS else "short"
            self.confirmed_shape = None

    def _try_arm(self, pose: str | None, now: int) -> None:
        if pose != self.start_pose:
            self.start_pose = pose
            self.start_since_ms = now if pose is not None else None
        if self.start_since_ms is not None and now - self.start_since_ms >= self.arm_ms:
            self.armed = True
            self.start_pose = None
            self.start_since_ms = None

    def _two_hand(self, frame: HandFrame, io: InputController) -> str | None:
        left, right = full_bits(frame.left), full_bits(frame.right)
        now = frame.timestamp_ms
        if not self.armed:
            pose = None
            if left == right == "11111":
                pose = "open"
            elif left[1:] == right[1:] == "1000":
                pose = "point"
            self._try_arm(pose, now)
            return None

        if "00000" in (left, right):
            self._clear_candidate()
            if self.fist_since_ms is None:
                self.fist_since_ms = now
            if now - self.fist_since_ms >= self.debounce_ms:
                self.reset()
            return None
        self.fist_since_ms = None
        code = left, right
        if code == self.confirmed_code or code not in TWO_HAND_CODES:
            self._clear_candidate()
            return None
        return self._confirm(code, now, io)

    def process(self, frame: HandFrame, io: InputController) -> str | None:
        """Consume one READY frame and return a key only when emitted."""
        if (frame.left is None or frame.left.tracking_reset
                or (self.hands == 2 and frame.right is None)
                or (frame.right is not None and frame.right.tracking_reset)):
            self.reset()
            return None

        # The shared camera trial skips callbacks on tracking loss or reset.
        if self.last_frame_id is not None and frame.frame_id != self.last_frame_id + 1:
            self.reset()
        self.last_frame_id = frame.frame_id
        if self.hands == 2:
            return self._two_hand(frame, io)
        now = frame.timestamp_ms
        shape = hand_bits(frame.left)

        if not self.armed:
            self._try_arm("open" if shape == OPEN else None, now)
            return None

        if self.enter.update(frame, shape):
            self._clear_candidate()
            self.row = "home"
            self.confirmed_shape = None
            return "enter" if io.key_tap("enter") else None

        if shape != OPEN:
            self.open_since_ms = None
        if shape != FIST:
            self.fist_since_ms = None
        if shape == FIST:
            self._clear_candidate()
            self._hold_fist(now)
            return None
        if shape == OPEN:
            self._clear_candidate()
            if self.open_since_ms is None:
                self.open_since_ms = now
            if now - self.open_since_ms >= self.debounce_ms:
                self.row = "home"
                self.confirmed_shape = None
            return None

        row = self.active_row(frame)
        # Consuming a prefix or releasing a modifier must not type a second key.
        if row is None or shape is None or shape == self.confirmed_shape:
            self._clear_candidate()
            return None
        code = row, shape
        if code not in KEY_CODES:
            self._clear_candidate()
            return None
        return self._confirm(code, now, io)

    def _confirm(self, code: PoseCode, now: int, io: InputController) -> str | None:
        if code != self.candidate_code or self.candidate_since_ms is None:
            self.candidate_code = code
            self.candidate_since_ms = now
        if now - self.candidate_since_ms < self.debounce_ms:
            return None

        key = self.candidate_key
        if key is None or not io.key_tap(key):
            return None
        if self.hands == 2:
            self.confirmed_code = code
        else:
            self.confirmed_shape = code[1]
            self.row = "home"
        self._clear_candidate()
        return key
