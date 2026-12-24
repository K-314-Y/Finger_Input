"""Opt-in Windows session. No hooks are installed on import."""
from contextlib import contextmanager
import sys
from time import monotonic_ns

from .input_controller import InputController


class _Windows:
    def __init__(self, keyboard, mouse):
        self.keys = keyboard.Key
        self.buttons = mouse.Button
        self.keyboard = keyboard.Controller()
        self.mouse = mouse.Controller()

    def send(self, action, *args):
        if action == "mouse_move":
            self.mouse.move(*args)
        elif action == "mouse_move_to":
            self.mouse.position = args
        elif action == "mouse_scroll":
            self.mouse.scroll(*args)
        else:
            device, operation = action.split("_")
            value, = args
            if device == "key":
                key = value if len(value) == 1 else self.keys[value]
                getattr(self.keyboard, operation)(key)
            else:
                getattr(self.mouse, operation)(self.buttons[value])


@contextmanager
def windows_input():
    if sys.platform != "win32":
        raise OSError("Windows required")
    from pynput import keyboard, mouse

    backend = _Windows(keyboard, mouse)
    controller = InputController(backend, clock_ms=lambda: monotonic_ns() // 1_000_000)

    def on_press(key):
        if key == keyboard.Key.f12:
            controller.emergency_stop()
            return False

    class StopOnExit(keyboard.Listener):
        def run(self):
            try:
                super().run()
            finally:
                if controller.state.running:
                    controller.emergency_stop()

    with StopOnExit(on_press=on_press), controller:
        yield controller
