from dataclasses import replace
from functools import wraps
from threading import RLock

from .hand_state import HandFrame, Mode, SystemState

MAX_FRAME_AGE_MS = 500


class Recorder:
    def __init__(self):
        self.events = []

    def send(self, action, *args):
        self.events.append((action, *args))


def _guard(mode):
    def decorate(method):
        @wraps(method)
        def run(self, *args, **kwargs):
            with self._lock:
                if self.state.mode != mode or not self._hands or not self.state.running:
                    return False
                try:
                    method(self, *args, **kwargs)
                except BaseException:
                    self.emergency_stop()
                    raise
                return True
        return run
    return decorate


class InputController:
    """Single owner of mode, frame safety checks and held inputs."""

    def __init__(self, backend=None, *, clock_ms=None):
        self._backend = backend if backend is not None else Recorder()
        self._state = SystemState()
        self._lock = RLock()
        self._held = {}
        self._hands = set()
        self._last_frame_id = -1
        self._last_timestamp_ms = -1
        self._clock_ms = clock_ms
        self._disconnect_ms = -1
        self._live_camera = False

    @property
    def state(self) -> SystemState:
        return self._state

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        with self._lock:
            self._state = replace(self.state, running=False, mode="standby")
            self.release_all()

    def emergency_stop(self):
        with self._lock:
            self._state = replace(self.state, running=False, mode="standby",
                                  emergency_stopped=True)
            self.release_all()

    def set_mode(self, mode: Mode) -> bool:
        with self._lock:
            if mode not in ("standby", "keyboard", "mouse"):
                raise ValueError(mode)
            if not self.state.running:
                return False
            if mode != self.state.mode:
                self.release_all()
                self._state = replace(self.state, mode=mode)
            return True

    def update(self, frame: HandFrame, *, camera_connected: bool | None = None) -> bool:
        with self._lock:
            # A disconnect is authoritative even if it reuses the last frame.
            if camera_connected is not None:
                self._live_camera = True
            if camera_connected is False:
                if self.state.camera_connected is not False:
                    self._state = replace(self.state, camera_connected=False)
                if self._clock_ms is not None:
                    self._disconnect_ms = self._clock_ms()

            fresh = (frame.frame_id > self._last_frame_id and
                     frame.timestamp_ms > self._last_timestamp_ms)
            # Only live camera sessions share the capture clock. MockFrames
            # uses simulated time, including in the manual Windows smoke test.
            if self._clock_ms is not None and self._live_camera and camera_connected is not False:
                age_ms = self._clock_ms() - frame.timestamp_ms
                fresh = (fresh and frame.timestamp_ms > self._disconnect_ms
                         and 0 <= age_ms <= MAX_FRAME_AGE_MS)
            if fresh:
                # Consume even frames that cannot authorize input (loss, reset,
                # standby, or waiting for an explicit reconnect).
                self._last_frame_id = frame.frame_id
                self._last_timestamp_ms = frame.timestamp_ms
                if camera_connected is True and self.state.camera_connected is not True:
                    self._state = replace(self.state, camera_connected=True)

            hands = {side for side in ("left", "right") if getattr(frame, side)}
            reset = any(getattr(frame, side).tracking_reset for side in hands)
            if (not fresh or self.state.camera_connected is False
                    or not hands or self._hands - hands or reset):
                self._hands.clear()
                self.release_all()
                return False
            self._hands = hands
            return self.state.running and self.state.mode != "standby"

    def _press(self, device, value):
        if device == "key":
            if value not in {"ctrl", "shift", "alt", "enter", "space", "backspace",
                             "tab", "esc", "left", "right", "up", "down", "delete"} and not (
                len(value) == 1 and value.isascii() and value.isalnum() and value == value.lower()
            ):
                raise ValueError("Unsupported key")
        elif value not in {"left", "middle", "right"}:
            raise ValueError("Unsupported mouse button")
        token = (device, value)
        if token not in self._held:
            self._held[token] = None
            self._backend.send(device + "_press", value)

    def _release(self, device, value):
        token = (device, value)
        if token in self._held:
            self._backend.send(device + "_release", value)
            del self._held[token]

    def release_all(self):
        with self._lock:
            errors = []
            for token in reversed(list(self._held)):
                try:
                    self._release(*token)
                except Exception as error:
                    errors.append(error)
            if errors:
                self._state = replace(self.state, running=False, mode="standby",
                                      emergency_stopped=True)
                raise ExceptionGroup("Input release failed", errors)

    def _pulse(self, device, values):
        added = []
        for value in values:
            if (device, value) not in self._held:
                self._press(device, value)
                added.append(value)
        for value in reversed(added):
            self._release(device, value)

    @_guard("keyboard")
    def key_press(self, key: str):
        self._press("key", key)

    @_guard("keyboard")
    def key_release(self, key: str):
        self._release("key", key)

    @_guard("keyboard")
    def key_tap(self, key: str):
        self._pulse("key", [key])

    @_guard("keyboard")
    def key_combo(self, keys: list[str]):
        if isinstance(keys, str) or not keys:
            raise ValueError("Expected a non-empty list of keys")
        self._pulse("key", keys)

    @_guard("mouse")
    def mouse_move(self, dx: int, dy: int):
        self._backend.send("mouse_move", dx, dy)

    @_guard("mouse")
    def mouse_move_to(self, x: int, y: int):
        self._backend.send("mouse_move_to", x, y)

    @_guard("mouse")
    def mouse_press(self, button: str):
        self._press("mouse", button)

    @_guard("mouse")
    def mouse_release(self, button: str):
        self._release("mouse", button)

    @_guard("mouse")
    def mouse_click(self, button: str):
        self._pulse("mouse", [button])

    @_guard("mouse")
    def mouse_scroll(self, dx: int, dy: int):
        self._backend.send("mouse_scroll", dx, dy)
