from core.hand_state import HandState
from core.input_controller import InputController, Recorder
from core.mock_data import MockFrames


def run():
    frames = MockFrames()
    log = Recorder()
    with InputController(log) as io:
        io.set_mode("mouse")
        for point in [(0.5, 0.5), (0.6, 0.4), None, (0.2, 0.3)]:
            hand = HandState("right", palm_position=point) if point else None
            frame = frames.next(right=hand)
            if io.update(frame):
                print(frame.right.movement_delta)
                # Fixed API demonstration, independent of camera coordinates.
                io.mouse_move(10, -10)
                io.mouse_click("left")
    return log.events


if __name__ == "__main__":
    print(run())
