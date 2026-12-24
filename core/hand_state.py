from dataclasses import dataclass, field
from typing import Literal

Side = Literal["left", "right"]
Mode = Literal["standby", "keyboard", "mouse"]
Point = tuple[float, float]


@dataclass(frozen=True)
class FingerState:
    thumb: bool | None = None
    index: bool | None = None
    middle: bool | None = None
    ring: bool | None = None
    pinky: bool | None = None


@dataclass(frozen=True)
class HandState:
    handedness: Side
    fingers: FingerState = field(default_factory=FingerState)
    landmarks: tuple[tuple[float, float, float], ...] | None = None
    finger_angles: dict[str, tuple[float, ...]] | None = None
    palm_position: Point | None = None
    movement_delta: Point | None = None
    is_stable: bool | None = None
    stable_duration_ms: int | None = None
    tracking_reset: bool | None = None

    def __post_init__(self):
        if self.landmarks is not None and len(self.landmarks) != 21:
            raise ValueError("Expected 21 landmarks")


@dataclass(frozen=True)
class HandFrame:
    frame_id: int
    timestamp_ms: int
    left: HandState | None = None
    right: HandState | None = None


@dataclass(frozen=True)
class SystemState:
    mode: Mode = "standby"
    running: bool = True
    emergency_stopped: bool = False
    camera_connected: bool | None = None
