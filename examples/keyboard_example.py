from core.hand_state import FingerState, HandState
from core.input_controller import InputController, Recorder
from core.mock_data import MockFrames


def run():
    frames = MockFrames()
    log = Recorder()
    left = HandState("left", FingerState(index=True, middle=False))
    right = HandState("right", FingerState(pinky=None))
    with InputController(log) as io:
        io.set_mode("keyboard")
        for _ in range(2):
            frame = frames.next(left=left, right=right)
            if io.update(frame):
                print(frame.left.fingers, frame.right.fingers)
                # Fixed API demonstration, independent of finger values.
                io.key_combo(["shift", "a"])
    return log.events


if __name__ == "__main__":
    print(run())
