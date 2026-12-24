"""Local camera preview. Mouse input is recorded unless --live is selected."""
import argparse
import hashlib
from functools import lru_cache
from pathlib import Path
from time import perf_counter
from contextlib import nullcontext
from urllib.request import urlopen

import cv2
import mediapipe as mp
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from core.recognition import CONTACT_LIMITS, CONTACT_TIPS, FINGERS, HandTracker
from .camera_trial import CameraTrial, load_handler
from .latest_frame import LatestFrame

MODEL = Path(__file__).resolve().parents[1] / ".models" / "hand_landmarker.task"
URL = ("https://storage.googleapis.com/mediapipe-models/hand_landmarker/"
       "hand_landmarker/float16/1/hand_landmarker.task")
SHA256 = "fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1"
TITLE = "Finger Input | Camera preview"
VISION = mp.tasks.vision
PANEL_WIDTH = 364
BENT = (255, 111, 113)  # RGB


def _font(size):
    for name in ("meiryob.ttc", "YuGothB.ttc", "msgothic.ttc"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return None


FONT = _font(19)
SMALL = _font(14)
JP = FONT is not None and SMALL is not None
if not JP:
    FONT, SMALL = ImageFont.load_default(17), ImageFont.load_default(14)


def _header():
    header = Image.new("RGB", (PANEL_WIDTH, 40), (21, 26, 32))
    ImageDraw.Draw(header).text((18, 6), "曲がっている指" if JP else "BENT FINGERS",
                                font=FONT, fill="white")
    return cv2.cvtColor(np.asarray(header), cv2.COLOR_RGB2BGR)


HEADER = _header()


@lru_cache(maxsize=128)
def finger_panel(fingers, contacts=None):
    """Cache the state display separately from the continuously moving palm."""
    panel = Image.new("RGB", (PANEL_WIDTH, 158), (21, 26, 32))
    draw = ImageDraw.Draw(panel)
    if fingers is None:
        draw.text((18, 10), "手を検出していません" if JP else "No hand",
                  font=FONT, fill="#9ba9b8")
    else:
        names = ("親指", "人差し指", "中指", "薬指", "小指") if JP else FINGERS
        states = [getattr(fingers, name) for name in FINGERS]
        bent = [name for name, state in zip(names, states) if state is False]
        if bent:
            summary = ("・" if JP else ", ").join(bent)
        elif None in states:
            summary = "判定保留" if JP else "Uncertain"
        else:
            summary = "なし" if JP else "None"
        draw.text((18, 3), summary, font=FONT, fill=BENT if bent else "#becbd7")
        labels = ({False: "曲げ", True: "伸び", None: "不明"} if JP
                  else {False: "Bent", True: "Open", None: "?"})
        for i, (name, state) in enumerate(zip(names, states)):
            x = 50 + 66 * i
            color = {False: BENT, True: "#72e3c2", None: "#abb6c4"}[state]
            bg = "#512c35" if state is False else "#222e3a"
            draw.rounded_rectangle((x-31, 42, x+31, 108), radius=7, fill=bg)
            draw.text((x, 61), name, anchor="mm", font=SMALL, fill="#eef2f6")
            draw.text((x, 87), labels[state],
                      anchor="mm", font=SMALL, fill=color)
        if contacts is not None:
            draw.text((12, 133), "親指と" if JP else "Thumb", font=SMALL,
                      anchor="lm", fill="white")
            for i, pair in enumerate(CONTACT_TIPS, 1):
                state = getattr(contacts, pair)
                label = {True: "接触", False: "離れ", None: "不明"} if JP else {
                    True: "Touch", False: "Apart", None: "?"}
                x = 50 + 66 * i
                if state is True:
                    draw.rounded_rectangle((x-31, 117, x+31, 149), radius=6, fill="#ffda61")
                draw.text((x, 133), label[state], font=SMALL, anchor="mm",
                          fill="#151a20" if state is True else "#abb6c4")
    return cv2.cvtColor(np.asarray(panel), cv2.COLOR_RGB2BGR)


def detector(device="auto"):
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
    def create(name):
        base = mp.tasks.BaseOptions(model_asset_buffer=data,
                                    delegate=mp.tasks.BaseOptions.Delegate[name])
        options = VISION.HandLandmarkerOptions(
            base_options=base, running_mode=VISION.RunningMode.VIDEO, num_hands=2)
        model = VISION.HandLandmarker.create_from_options(options)
        print("MediaPipe delegate:", name)
        return model

    if device != "auto":
        return create(device.upper())
    try:
        return create("GPU")
    except (ValueError, RuntimeError, OSError):
        print("GPU initialization failed. Using CPU.")
        return create("CPU")


def detect(model, tracker, image, timestamp):
    rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
    source = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
    return tracker.convert(model.detect_for_video(source, timestamp), timestamp, mirrored=True)


def render(image, frame, footer=()):
    height, width = image.shape[:2]
    bottom = max(540, height)
    canvas = cv2.copyMakeBorder(image, 0, bottom - height + 26 * len(footer), 0, PANEL_WIDTH,
                                cv2.BORDER_CONSTANT, value=(32, 26, 21))

    def text(msg, x, y, color=(235, 235, 235), size=0.52):
        cv2.putText(canvas, msg, (x, y), cv2.FONT_HERSHEY_SIMPLEX,
                    size, color, 1, cv2.LINE_AA)

    x = width + 18
    canvas[:40, width:] = HEADER
    text("Preview only   /   Q or Esc to exit", x, 54, size=0.42)
    for side, color, top in [("left", (203, 230, 68), 82), ("right", (80, 175, 255), 316)]:
        hand = getattr(frame, side)
        panel = finger_panel(hand.fingers, hand.finger_contacts) if hand else finger_panel(None)
        canvas[top+5:top+5+len(panel), width:] = panel
        text(side.upper(), x, top, color, 0.62)
        if hand is None:
            continue
        points = [(round(px * width), round(py * height)) for px, py, _ in hand.landmarks]
        for edge in VISION.HandLandmarksConnections.HAND_CONNECTIONS:
            cv2.line(canvas, points[edge.start], points[edge.end], color, 2, cv2.LINE_AA)
        for pt in points:
            cv2.circle(canvas, pt, 4, (25, 25, 25), -1, cv2.LINE_AA)
            cv2.circle(canvas, pt, 3, color, -1, cv2.LINE_AA)
        px, py = hand.palm_position
        text(side.upper(), int(px * width), int(py * height), color)
        text(f"{px:.2f}, {py:.2f}", x + 204, top, color)
        for i, name in enumerate(FINGERS, 1):
            if getattr(hand.fingers, name) is False:
                tip = points[4 * i]
                cv2.circle(canvas, tip, 10, (20, 20, 20), 5, cv2.LINE_AA)
                cv2.circle(canvas, tip, 10, BENT[::-1], 3, cv2.LINE_AA)
        text("Dist", x, top + 178, size=0.42)
        text("On/Off", x, top + 198, size=0.39)
        for i, (pair, tip) in enumerate(CONTACT_TIPS.items(), 1):
            ratio = (hand.contact_distances or {}).get(pair)
            on, off = CONTACT_LIMITS[pair]
            col = width + 50 + 66 * i
            text("--" if ratio is None else f"{ratio:.3f}", col-21, top+178, size=0.42)
            text(f"{on:.2f}/{off:.2f}", col-29, top+198, (165, 155, 145), 0.34)
            if getattr(hand.finger_contacts, pair) is True:
                cv2.line(canvas, points[4], points[tip], (97, 218, 255), 3, cv2.LINE_AA)
                for pt in (points[4], points[tip]):
                    cv2.circle(canvas, pt, 6, (97, 218, 255), -1, cv2.LINE_AA)
    for row, line in enumerate(footer):
        text(line, 14, bottom + 18 + 26 * row, size=0.47)
    return canvas


def _configure_capture(camera):
    width, height = cv2.CAP_PROP_FRAME_WIDTH, cv2.CAP_PROP_FRAME_HEIGHT
    original = (camera.get(width), camera.get(height))
    if original[0] <= 1280 or original[1] < 720:
        return
    camera.set(width, 1280)
    camera.set(height, 720)
    # Some drivers silently select a nearby mode with a different aspect ratio.
    if (camera.get(width), camera.get(height)) != (1280, 720):
        camera.set(width, original[0])
        camera.set(height, original[1])


def run(index, limit, trial=None, *, device="auto", live_mouse=None, settings=None):
    tracker = HandTracker()
    with detector(device) as model:
        camera = cv2.VideoCapture(index, cv2.CAP_DSHOW)
        try:
            if not camera.isOpened():
                camera.open(index)
            if not camera.isOpened():
                raise RuntimeError("Cannot open camera. Check Windows permissions or --camera 1.")
            _configure_capture(camera)
        except BaseException:
            camera.release()
            raise
        session = settings.session(live_mouse or trial.io) if settings else nullcontext()
        with LatestFrame(camera) as stream, session:
            _preview(stream, model, tracker, limit, trial, live_mouse, settings)


def _preview(stream, model, tracker, limit, trial, live_mouse, settings):
    lock = settings.cursor.lock if settings else nullcontext()
    count = seen = both = 0
    total = 0
    start = None
    try:
        while True:
            timestamp, image = stream.take()
            if start is None:
                start = perf_counter()
            if timestamp <= tracker.previous.timestamp_ms:
                continue
            if image.shape[1] > 960:
                image = cv2.resize(image, (960, round(960 * image.shape[0] / image.shape[1])))
            image = cv2.flip(image, 1)
            before = perf_counter()
            frame = detect(model, tracker, image, timestamp)
            total += perf_counter() - before
            count += 1
            seen += bool(frame.left or frame.right)
            both += bool(frame.left and frame.right)
            if live_mouse is not None and not live_mouse.state.running:
                break
            with lock:
                ready = False
                if settings and settings.editing:
                    footer = ("PAUSED / Mouse settings", "Tab: Switch   +/-: Adjust   R: Reset   Enter: Save   Esc: Cancel")
                elif live_mouse is not None:
                    ready = live_mouse.update(frame, camera_connected=True)
                    status = settings.handle(frame, live_mouse) if ready else "WAIT"
                    footer = (f"LIVE MOUSE / {status} / Cursor {settings.speed:g}x / Scroll {settings.scroll_speed:g}x / F12: stop",
                              "Peace: move / Index: left or drag / Middle: right / Both: scroll")
                else:
                    footer = trial.update(frame) if trial else ()
                    ready = trial.ready if trial else False
                if settings and not ready and not settings.editing:
                    settings.pause()
            canvas = render(image, settings.preview(frame) if settings else frame, footer)
            if settings:
                settings.draw(canvas, FONT, SMALL, JP)
            cv2.imshow(TITLE, canvas)
            if settings and count == 1:
                cv2.setMouseCallback(TITLE, settings.mouse)
            key = cv2.waitKey(1) & 255
            if settings and settings.key(key):
                key = -1
            if trial and not (settings and settings.editing) and key in (ord("t"), ord("T")):
                trial.probe()
                print("Recent recorded actions:", trial.log.events[-3:])
            if key in (27, ord("q"), ord("Q")) or (limit and count >= limit):
                break
            if cv2.getWindowProperty(TITLE, cv2.WND_PROP_VISIBLE) < 1:
                break
    finally:
        if settings:
            settings.pause()
        cv2.destroyAllWindows()
        if count:
            print(f"FPS: {count / (perf_counter()-start):.1f}, "
                  f"detect: {1000*total/count:.1f} ms, dropped: {stream.dropped}")
        print(f"Frames: {count}, with hands: {seen}, both sides: {both}")


def main(mode=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--device", choices=("auto", "cpu", "gpu"), default="auto")
    if mode:
        options = parser.add_mutually_exclusive_group()
        options.add_argument("--handler", help="Trusted local module:function accepting (frame, io)")
        if mode == "mouse":
            parser.add_argument("--sensitivity", type=float,
                                help="Override saved cursor speed (0.1 to 10, default 1)")
            options.add_argument("--live", action="store_true",
                                 help="Move and click the Windows mouse with right-hand gestures (F12 stops)")
    parser.add_argument("--camera", type=int, default=0)
    parser.add_argument("--frames", type=int, default=0, help="Stop after N frames (0: unlimited)")
    args = parser.parse_args()
    if mode == "mouse" and args.sensitivity is not None:
        if not 0.1 <= args.sensitivity <= 10:
            parser.error("--sensitivity must be between 0.1 and 10")
        if args.handler not in (None, "mouse.handler:handle_mouse"):
            parser.error("--sensitivity requires the built-in mouse handler")
    try:
        if mode is None:
            run(args.camera, args.frames, device=args.device)
            return
        settings = None
        if mode == "mouse" and args.handler in (None, "mouse.handler:handle_mouse"):
            from .mouse_settings import MouseSettings

            settings = MouseSettings(args.sensitivity)
        if mode == "mouse" and args.live:
            from core.windows import windows_input

            with windows_input() as io:
                io.set_mode("mouse")
                run(args.camera, args.frames, live_mouse=io, settings=settings, device=args.device)
            return
        if settings:
            handler = settings.handle
        else:
            handler = load_handler(args.handler) if args.handler else None
        trial = CameraTrial(mode, handler)
        with trial.io:
            run(args.camera, args.frames, trial, settings=settings, device=args.device)
        print("Recent recorded actions:", trial.log.events)
    except (RuntimeError, OSError, cv2.error) as error:
        raise SystemExit(str(error)) from error


if __name__ == "__main__":
    main()
