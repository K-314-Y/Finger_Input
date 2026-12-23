"""Explicit manual smoke test only. Run in a disposable terminal."""
import time

from core.hand_state import HandState
from core.mock_data import MockFrames
from core.windows import windows_input


def main():
    if input("Send one x and move 10 pixels in this terminal? Type SEND: ") != "SEND":
        return
    frames = MockFrames()
    hand = HandState("right")
    with windows_input() as io:
        io.set_mode("keyboard")
        io.update(frames.next(right=hand))
        if io.update(frames.next(right=hand)):
            print("Expected one x, then a 10 px cursor move. Press F12 within 10 s.")
            io.key_tap("x")
            io.set_mode("mouse")
            io.mouse_move(10, 0)
            deadline = time.monotonic() + 10
            while io.state.running and time.monotonic() < deadline:
                time.sleep(0.05)
            if io.state.emergency_stopped:
                print("Stopped. Mode change accepted:", io.set_mode("keyboard"))
            else:
                print("F12 not confirmed. Closing.")
    input("Clear the pending x with Backspace, then press Enter to exit.")


if __name__ == "__main__":
    main()
