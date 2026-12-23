from dataclasses import replace

from .hand_state import HandFrame, HandState


class MockFrames:
    """Deterministic simulated time, with independent tracking per hand."""

    def __init__(self):
        self.previous = HandFrame(-1, 0)

    def next(self, *, left: HandState | None = None, right: HandState | None = None,
             step_ms: int = 33) -> HandFrame:
        if step_ms <= 0:
            raise ValueError("step_ms must be positive")
        prev = self.previous

        def track(side, hand):
            if hand is None:
                return None
            if hand.handedness != side:
                raise ValueError("Wrong hand slot")
            old = getattr(prev, side)
            reset = old is None or bool(hand.tracking_reset)
            delta = None if reset else hand.movement_delta
            if not reset and delta is None and old.palm_position and hand.palm_position:
                x, y = hand.palm_position
                ox, oy = old.palm_position
                delta = (x - ox, y - oy)
            return replace(hand, tracking_reset=reset, movement_delta=delta)

        self.previous = HandFrame(prev.frame_id + 1, prev.timestamp_ms + step_ms,
                                  track("left", left), track("right", right))
        return self.previous
