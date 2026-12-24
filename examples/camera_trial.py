"""Shared, offline-testable logic for the two camera development commands."""
from importlib import import_module
from time import monotonic_ns

from core.input_controller import InputController, Recorder
from core.recognition import FINGERS


def load_handler(spec):
    module, separator, name = spec.partition(":")
    if not separator or not module or not name:
        raise ValueError("Expected --handler module:function")
    handler = getattr(import_module(module), name)
    if not callable(handler):
        raise ValueError("Handler must be callable")
    return handler


def describe(mode, hand):
    if hand is None:
        return "-"
    if mode == "keyboard":
        symbols = {True: "1", False: "0", None: "?"}
        return "".join(symbols[getattr(hand.fingers, name)] for name in FINGERS)
    if hand.movement_delta is None:
        return "n/a"
    dx, dy = hand.movement_delta
    return f"{dx:+.3f},{dy:+.3f}"


class CameraTrial:
    def __init__(self, mode, handler=None, *, clock_ms=lambda: monotonic_ns() // 1_000_000):
        self.log = Recorder()
        self.io = InputController(self.log, clock_ms=clock_ms)
        self.io.set_mode(mode)
        self.mode = mode
        self.handler = handler
        self.ready = False

    def update(self, frame):
        self.ready = self.io.update(frame, camera_connected=True)
        if self.ready and self.handler is not None:
            self.handler(frame, self.io)
        # Bound memory even if a handler records a move on every frame.
        del self.log.events[:-20]
        label = "T I M R P" if self.mode == "keyboard" else "dx,dy"
        values = "   ".join(f"{side}: {describe(self.mode, hand)}"
                            for side, hand in (("L", frame.left), ("R", frame.right)))
        state = "READY" if self.ready else "WAIT"
        last = str(self.log.events[-1]) if self.log.events else "-"
        return (f"{self.mode.upper()} / {state}   {label}   {values}",
                f"T: test   Last recorded: {last}")

    def probe(self):
        if self.ready:
            if self.mode == "keyboard":
                self.io.key_tap("a")
            else:
                self.io.mouse_move(10, -10)
