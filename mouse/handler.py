"""Right-hand peace gesture for cursor movement and single clicks."""
from math import isfinite
from weakref import WeakKeyDictionary

from core.hand_state import HandFrame
from core.input_controller import InputController


# Pixels per full camera width/height. Tune independently for the display.
GAIN_X = 1920
GAIN_Y = 1080
DEAD_ZONE = 0.001
MOVE_GRACE_MS = 150
TRANSITION_MS = 200

# Per controller: last processed frame ID and timestamp of the last peace pose.
_armed = WeakKeyDictionary()


def handle_mouse(frame: HandFrame, io: InputController, *, sensitivity: float = 1.0) -> str:
    """Called once per accepted frame, after the caller's io.update()."""
    hand = frame.right
    previous = _armed.pop(io, None)
    if hand is None or hand.tracking_reset:
        return "WAIT"

    fingers = hand.fingers
    if fingers.ring is True or fingers.pinky is True:
        return "WAIT"

    armed = (previous is not None and frame.frame_id == previous[0] + 1
             and 0 < frame.timestamp_ms - previous[1] <= TRANSITION_MS)
    index, middle = fingers.index, fingers.middle
    if index is not False and middle is not False:
        confirmed = (index is True and middle is True
                     and fingers.ring is False and fingers.pinky is False)
        if not confirmed and not armed:
            return "WAIT"
        # Unknown readings must never renew the grace period.
        last_peace = frame.timestamp_ms if confirmed else previous[1]
        _armed[io] = (frame.frame_id, last_peace)
        if frame.timestamp_ms - last_peace > MOVE_GRACE_MS:
            return "WAIT"
        # Discard movement made while entering the pose or returning from a click.
        if armed and hand.movement_delta is not None:
            _move(hand.movement_delta, io, sensitivity)
        return "MOVE"
    if not armed or fingers.ring is None or fingers.pinky is None:
        return "WAIT"
    if index is False and middle is True:
        io.mouse_click("left")
        return "LEFT CLICK"
    if middle is False and index is True:
        io.mouse_click("right")
        return "RIGHT CLICK"
    return "WAIT"


def _move(delta, io, sensitivity):
    dx, dy = delta
    if not (isfinite(dx) and isfinite(dy)):
        return
    px = round(dx * GAIN_X * sensitivity) if abs(dx) > DEAD_ZONE else 0
    py = round(dy * GAIN_Y * sensitivity) if abs(dy) > DEAD_ZONE else 0
    if px or py:
        io.mouse_move(px, py)
