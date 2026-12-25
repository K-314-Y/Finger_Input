"""Opt-in Windows keyboard input. F12 stops the live session."""
from .keyboard_camera import main as camera_main


def main():
    camera_main(live=True)


if __name__ == "__main__":
    main()
