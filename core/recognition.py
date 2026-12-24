"""Convert mirrored MediaPipe detections to the shared interface."""
from math import acos, degrees, dist

from .hand_state import FingerState, HandFrame, HandState

FINGERS = ("thumb", "index", "middle", "ring", "pinky")


def _angle(a, b, c):
    ab, bc = dist(a, b), dist(b, c)
    if min(ab, bc) < 1e-6:
        return None
    cosine = (ab**2 + bc**2 - dist(a, c)**2) / (2 * ab * bc)
    return degrees(acos(max(-1, min(1, cosine))))


def finger_shape(world):
    """Use metric 3D coordinates so image aspect ratio does not bias angles."""
    if len(world) != 21:
        return FingerState(), None
    states, angles = {}, {}
    for name, start in zip(FINGERS, range(1, 21, 4)):
        a, b, c, d = world[start:start + 4]
        near, far = _angle(a, b, c), _angle(b, c, d)
        if near is None or far is None:
            continue
        angles[name] = (near, far)
        if min(near, far) >= 145:
            states[name] = True
        elif min(near, far) <= 130:
            states[name] = False
    return FingerState(**states), angles or None


def _xyz(points):
    return tuple((p.x, p.y, p.z) for p in points)


class HandTracker:
    def __init__(self):
        self.previous = HandFrame(-1, -1)

    def convert(self, result, timestamp_ms: int, *, mirrored: bool = False) -> HandFrame:
        """Correct labels for mirrored inference without reflecting coordinates again."""
        prev = self.previous
        if timestamp_ms <= prev.timestamp_ms:
            raise ValueError("Capture timestamps must increase")
        # Keep the strongest candidate if both detections claim the same side.
        best = {}
        for i, (labels, points) in enumerate(zip(result.handedness, result.hand_landmarks)):
            if not labels or len(points) != 21:
                continue
            side = (labels[0].category_name or "").lower()
            score = labels[0].score
            if side not in ("left", "right") or score < 0.6:
                continue
            if mirrored:
                side = "right" if side == "left" else "left"
            if side not in best or score > best[side][0]:
                best[side] = score, i, _xyz(points)

        hands = {}
        for side, (_, i, points) in best.items():
            world = result.hand_world_landmarks
            fingers, angles = finger_shape(_xyz(world[i]) if i < len(world) else ())
            palm = tuple(sum(points[j][axis] for j in (0, 5, 9, 13, 17)) / 5
                         for axis in (0, 1))
            old = getattr(prev, side)
            reset = old is None or timestamp_ms - prev.timestamp_ms > 500
            delta = None if reset else (palm[0] - old.palm_position[0],
                                        palm[1] - old.palm_position[1])
            hands[side] = HandState(side, fingers=fingers, landmarks=points,
                                    finger_angles=angles, palm_position=palm,
                                    movement_delta=delta, tracking_reset=reset)
        self.previous = HandFrame(prev.frame_id + 1, timestamp_ms, **hands)
        return self.previous
