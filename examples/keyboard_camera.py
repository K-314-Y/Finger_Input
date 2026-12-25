"""Keyboard preview. Press 1 for left-hand romaji or 2 for the two-hand alphabet."""
import argparse

import cv2

from core.keyboard import KeyboardDecoder
from core.recognition import HandTracker
from . import camera_preview
from .camera_trial import CameraTrial, load_handler
from .keyboard_display import KeyboardDisplay
from .latest_frame import LatestFrame


def preview(args, io, *, trial=None):
    tracker = HandTracker()
    decoder = KeyboardDecoder(hands=args.hands)
    display = KeyboardDisplay(live=trial is None)
    count = 0
    with camera_preview.detector(args.device) as model:
        camera = cv2.VideoCapture(args.camera, cv2.CAP_DSHOW)
        try:
            if not camera.isOpened():
                camera.open(args.camera)
            if not camera.isOpened():
                raise RuntimeError("Cannot open camera. Check permissions or use --camera 1.")
            camera_preview._configure_capture(camera)
        except BaseException:
            camera.release()
            raise

        with LatestFrame(camera) as stream:
            while io.state.running:
                timestamp, image = stream.take()
                if timestamp <= tracker.previous.timestamp_ms:
                    continue
                if image.shape[1] > 960:
                    image = cv2.resize(image, (960, round(960 * image.shape[0] / image.shape[1])))
                image = cv2.flip(image, 1)
                frame = camera_preview.detect(model, tracker, image, timestamp)
                count += 1
                if trial is not None:
                    trial.update(frame)
                    ready = trial.ready
                else:
                    ready = io.update(frame, camera_connected=True)
                if ready:
                    confirmed = decoder.process(frame, io)
                    if confirmed is not None:
                        display.confirm(confirmed)
                        print(f"[KEY CONFIRMED] {confirmed}", flush=True)
                else:
                    decoder.reset()

                canvas = camera_preview.render(image, frame)
                cv2.imshow(camera_preview.TITLE, display.render(canvas, frame, decoder))
                key = cv2.waitKey(1) & 255
                if key in (27, ord("q"), ord("Q")) or (args.frames and count >= args.frames):
                    break
                if cv2.getWindowProperty(camera_preview.TITLE, cv2.WND_PROP_VISIBLE) < 1:
                    break
                if key in (ord("1"), ord("2")):
                    decoder.set_hands(int(chr(key)))
                if trial is not None and ready and key in (ord("t"), ord("T")):
                    trial.probe()
                    display.confirm("a", probe=True)
                    print("Recent recorded actions:", trial.log.events[-3:])
    print(f"Frames processed: {count}, dropped: {stream.dropped}")


def main(*, live=False):
    parser = argparse.ArgumentParser(description="Live Windows keyboard input" if live else __doc__)
    parser.add_argument("--camera", type=int, default=0)
    parser.add_argument("--frames", type=int, default=0, help="Stop after N frames (0: unlimited)")
    parser.add_argument("--device", choices=("auto", "cpu", "gpu"), default="auto")
    parser.add_argument("--hands", type=int, choices=(1, 2), default=1,
                        help="Initial layout: 1 left-hand romaji (default), 2 two-hand alphabet")
    if not live:
        parser.add_argument("--handler", help="Trusted local module:function accepting (frame, io)")
    args = parser.parse_args()

    try:
        if live:
            from core.windows import windows_input

            print("This mode sends letters, Space, Backspace and Enter to the focused application.")
            print("Focus an empty text document after the preview appears. F12 stops input.")
            input("Press Enter to start live keyboard input (Ctrl+C to cancel): ")
            with windows_input() as io:
                io.set_mode("keyboard")
                preview(args, io)
        elif args.handler in (None, "examples.keyboard_input:handle"):
            trial = CameraTrial("keyboard")
            with trial.io:
                preview(args, trial.io, trial=trial)
            print("Recent recorded actions:", trial.log.events)
        else:
            trial = CameraTrial("keyboard", load_handler(args.handler))
            with trial.io:
                camera_preview.run(args.camera, args.frames, trial, device=args.device)
            print("Recent recorded actions:", trial.log.events)
    except (RuntimeError, OSError, cv2.error) as error:
        raise SystemExit(str(error)) from error
    finally:
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
