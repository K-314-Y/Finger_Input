"""Local camera preview with optional recorder-only development modes."""
import argparse
import hashlib
from pathlib import Path
from time import monotonic_ns
from urllib.request import urlopen

import cv2
import mediapipe as mp

from core.recognition import FINGERS, HandTracker
from .camera_trial import CameraTrial, load_handler

MODEL = Path(__file__).resolve().parents[1] / ".models" / "hand_landmarker.task"
URL = ("https://storage.googleapis.com/mediapipe-models/hand_landmarker/"
       "hand_landmarker/float16/1/hand_landmarker.task")
SHA256 = "fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1"
TITLE = "Finger Input | Camera preview"
VISION = mp.tasks.vision


def detector():
    if MODEL.exists():
        data = MODEL.read_bytes()
    else:
        print("Downloading Google Hand Landmarker model...", flush=True)
        with urlopen(URL, timeout=30) as response:
            data = response.read()
    if hashlib.sha256(data).hexdigest() != SHA256:
        raise RuntimeError(f"Model checksum mismatch. Check {MODEL}")
    if not MODEL.exists():
        MODEL.parent.mkdir(exist_ok=True)
        MODEL.write_bytes(data)
    options = VISION.HandLandmarkerOptions(
        base_options=mp.tasks.BaseOptions(model_asset_buffer=data),
        running_mode=VISION.RunningMode.VIDEO, num_hands=2)
    return VISION.HandLandmarker.create_from_options(options)


def detect(model, tracker, image, timestamp):
    rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
    source = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
    return tracker.convert(model.detect_for_video(source, timestamp), timestamp)


def render(image, frame, footer=()):
    height, width = image.shape[:2]
    bottom = max(450, height)
    canvas = cv2.copyMakeBorder(image, 0, bottom - height + 26 * len(footer), 0, 270,
                                cv2.BORDER_CONSTANT, value=(32, 26, 21))

    def text(msg, x, y, color=(235, 235, 235), size=0.52):
        cv2.putText(canvas, msg, (x, y), cv2.FONT_HERSHEY_SIMPLEX,
                    size, color, 1, cv2.LINE_AA)

    x = width + 18
    text("HAND TRACKING", x, 30, size=0.65)
    text("Preview only   /   Q or Esc to exit", x, 54, size=0.42)
    for side, color, top in [("left", (203, 230, 68), 92), ("right", (80, 175, 255), 270)]:
        hand = getattr(frame, side)
        text(side.upper(), x, top, color, 0.62)
        if hand is None:
            text("No hand", x + 110, top)
            continue
        points = [(round(px * width), round(py * height)) for px, py, _ in hand.landmarks]
        for edge in VISION.HandLandmarksConnections.HAND_CONNECTIONS:
            cv2.line(canvas, points[edge.start], points[edge.end], color, 2, cv2.LINE_AA)
        for pt in points:
            cv2.circle(canvas, pt, 4, (25, 25, 25), -1, cv2.LINE_AA)
            cv2.circle(canvas, pt, 3, color, -1, cv2.LINE_AA)
        px, py = hand.palm_position
        text(side.upper(), int(px * width), int(py * height), color)
        text(f"{px:.2f}, {py:.2f}", x + 110, top, color)
        for i, name in enumerate(FINGERS, 1):
            value = getattr(hand.fingers, name)
            text(name.capitalize(), x, top + 26 * i)
            text({True: "Straight", False: "Bent", None: "?"}[value],
                 x + 110, top + 26 * i, color)
    for row, line in enumerate(footer):
        text(line, 14, bottom + 18 + 26 * row, size=0.47)
    return canvas


def run(index, limit, trial=None):
    tracker = HandTracker()
    count = seen = both = 0
    with detector() as model:
        camera = cv2.VideoCapture(index, cv2.CAP_DSHOW)
        try:
            if not camera.isOpened():
                camera.open(index)
            if not camera.isOpened():
                raise RuntimeError("Cannot open camera. Check Windows permissions or --camera 1.")
            while True:
                ok, image = camera.read()
                timestamp = monotonic_ns() // 1_000_000
                if not ok or image is None:
                    raise RuntimeError("Camera disconnected or frame unavailable.")
                if timestamp <= tracker.previous.timestamp_ms:
                    continue
                image = cv2.flip(image, 1)
                if image.shape[1] > 960:
                    image = cv2.resize(image, (960, round(960 * image.shape[0] / image.shape[1])))
                frame = detect(model, tracker, image, timestamp)
                count += 1
                seen += bool(frame.left or frame.right)
                both += bool(frame.left and frame.right)
                footer = trial.update(frame) if trial else ()
                cv2.imshow(TITLE, render(image, frame, footer))
                key = cv2.waitKey(1) & 255
                if trial and key in (ord("t"), ord("T")):
                    trial.probe()
                    print("Recent recorded actions:", trial.log.events[-3:])
                if key in (27, ord("q"), ord("Q")) or (limit and count >= limit):
                    break
                if cv2.getWindowProperty(TITLE, cv2.WND_PROP_VISIBLE) < 1:
                    break
        finally:
            camera.release()
            cv2.destroyAllWindows()
            print(f"Frames: {count}, with hands: {seen}, both sides: {both}")


def main(mode=None):
    parser = argparse.ArgumentParser(description=__doc__)
    if mode:
        parser.add_argument("--handler", help="Trusted local module:function accepting (frame, io)")
    parser.add_argument("--camera", type=int, default=0)
    parser.add_argument("--frames", type=int, default=0, help="Stop after N frames (0: unlimited)")
    args = parser.parse_args()
    try:
        if mode is None:
            run(args.camera, args.frames)
            return
        handler = load_handler(args.handler) if args.handler else None
        trial = CameraTrial(mode, handler)
        with trial.io:
            run(args.camera, args.frames, trial)
        print("Recent recorded actions:", trial.log.events)
    except (RuntimeError, OSError, cv2.error) as error:
        raise SystemExit(str(error)) from error


if __name__ == "__main__":
    main()
