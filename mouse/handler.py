"""Right-hand peace movement and thumb contact clicks."""
from dataclasses import dataclass
from math import hypot, isfinite
from weakref import WeakKeyDictionary

from core.hand_state import HandFrame
from core.input_controller import InputController


GAIN_X = 1920
GAIN_Y = 1080
DEAD_ZONE = 0.001
MOVE_GRACE_MS = 150
TRANSITION_MS = 500
MAX_INTERVAL_MS = 100
MAX_LEAD_PX = 12


@dataclass
class _Motion:
    frame_id: int
    timestamp_ms: int
    peace_ms: int
    moving: bool = True
    velocity: tuple[float, float] = (0, 0)
    prediction: tuple[int, int] = (0, 0)
    sent: tuple[int, int] = (0, 0)
    dragging: bool = False
    distance: tuple[float, float] = (0, 0)


_states = WeakKeyDictionary()


def pause_mouse(io):
    state = _states.pop(io, None)
    if state and state.dragging:
        io.mouse_release("left")


def handle_mouse(frame: HandFrame, io: InputController, *, sensitivity: float = 1.0) -> str:
    """Called once per accepted frame, after the caller's io.update()."""
    previous = _states.get(io)
    hand = frame.right
    if hand is None or hand.tracking_reset:
        pause_mouse(io)
        return "WAIT"

    now = frame.timestamp_ms
    if previous and (frame.frame_id != previous.frame_id + 1
                     or not 0 < now - previous.timestamp_ms <= TRANSITION_MS
                     or (not previous.dragging and now - previous.peace_ms > TRANSITION_MS)):
        pause_mouse(io)
        previous = None
    _states.pop(io, None)

    contacts = hand.finger_contacts
    left, right = contacts.thumb_index, contacts.thumb_middle
    if previous and previous.dragging:
        if left is not True or right is not False:
            io.mouse_release("left")
            return "DROP" if previous.moving else "LEFT CLICK"
        state = _Motion(frame.frame_id, now, now, moving=previous.moving, dragging=True)
        _states[io] = state
        delta = hand.movement_delta
        if delta is None or not all(map(isfinite, delta)):
            return "HOLD"
        if not previous.moving:
            # Ignore small pinch jitter until the hand deliberately moves.
            x, y = previous.distance
            state.distance = delta = (x + delta[0], y + delta[1])
            if hypot(*delta) < 0.008:
                return "HOLD"
            state.moving = True
        _move(delta, io, sensitivity, previous, state)
        return "DRAG"
    if left is True or right is True:
        # Consume the pose even for ambiguous contacts. Require a new peace pose.
        if previous and left is True and right is False:
            if io.mouse_press("left"):
                _states[io] = _Motion(frame.frame_id, now, now, moving=False, dragging=True)
                return "HOLD"
            return "WAIT"
        if previous and right is True and left is False:
            io.mouse_click("right")
            return "RIGHT CLICK"
        return "WAIT"

    f = hand.fingers
    if f.ring is True or f.pinky is True:
        return "WAIT"
    confirmed = (f.index is True and f.middle is True
                 and f.ring is False and f.pinky is False)
    if not confirmed and not previous:
        return "WAIT"
    state = _Motion(frame.frame_id, now, now if confirmed else previous.peace_ms)
    _states[io] = state
    if (f.index is False or f.middle is False or now - state.peace_ms > MOVE_GRACE_MS
            or (not confirmed and not previous.moving)):
        # Fingers may bend before they touch. Stop motion but allow the pinch.
        state.moving = False
        return "WAIT"
    if previous and previous.moving and hand.movement_delta is not None:
        _move(hand.movement_delta, io, sensitivity, previous, state)
    return "MOVE"


def _move(delta, io, sensitivity, previous, state):
    dx, dy = delta
    if not (isfinite(dx) and isfinite(dy)):
        return
    px = round(dx * GAIN_X * sensitivity) if abs(dx) > DEAD_ZONE else 0
    py = round(dy * GAIN_Y * sensitivity) if abs(dy) > DEAD_ZONE else 0

    # Subtract the intermediate step already sent, including on a stop or reversal.
    mx, my = px - previous.sent[0], py - previous.sent[1]
    if mx or my:
        io.mouse_move(mx, my)

    dt = state.timestamp_ms - previous.timestamp_ms
    if dt > MAX_INTERVAL_MS:
        return
    vx, vy = state.velocity = (px / dt, py / dt)
    old_x, old_y = previous.velocity
    if vx * old_x + vy * old_y <= 0:
        return
    # Only predict sustained motion. Limit the lead to half a frame, 16 ms and 12 px.
    horizon = min(dt / 2, 16, MAX_LEAD_PX / hypot(vx, vy))
    state.prediction = (round(vx * horizon), round(vy * horizon))


def interpolate_mouse(io: InputController, frame_id: int, now_ms: int) -> None:
    """Send at most one intermediate step after rendering, before the next capture."""
    state = _states.get(io)
    if (not state or state.frame_id != frame_id or state.sent != (0, 0)
            or not 0 <= now_ms - state.timestamp_ms <= MAX_INTERVAL_MS):
        return
    if state.prediction != (0, 0) and io.mouse_move(*state.prediction):
        state.sent = state.prediction
