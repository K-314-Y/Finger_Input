"""Mouse sensitivity controls drawn in the camera preview's side panel."""
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

from mouse.cursor import Cursor
from mouse.handler import (DEFAULT_ACCELERATION, DEFAULT_STABILIZATION,
                           display_frame, handle_mouse, pause_mouse)

PREFERENCE = Path(__file__).resolve().parents[1] / ".mouse-sensitivity"
DEFAULTS = (1.0, 1.0, DEFAULT_ACCELERATION, DEFAULT_STABILIZATION)
RANGES = ((0.1, 10.0), (0.1, 10.0), (0.0, 1.0), (0.0, 1.0))
TRACK = (32, 235, 332, 265)
OPEN = (202, 5, 352, 39)
TABS = ((20, 102, 178, 141), (186, 102, 344, 141),
        (20, 147, 178, 186), (186, 147, 344, 186))
MINUS = (24, 195, 76, 232)
PLUS = (288, 195, 340, 232)
RESET = (93, 302, 271, 340)
CANCEL = (22, 386, 158, 432)
SAVE = (170, 386, 342, 432)


def read_speeds(path):
    # Previous versions stored one or two sensitivity values.
    speeds = list(DEFAULTS)
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeError):
        return speeds
    for i, line in enumerate(lines[:len(DEFAULTS)]):
        try:
            value = float(line)
        except ValueError:
            continue
        if RANGES[i][0] <= value <= RANGES[i][1]:
            speeds[i] = value
    return speeds


def inside(box, x, y):
    left, top, right, bottom = box
    return left <= x <= right and top <= y <= bottom


class MouseSettings:
    def __init__(self, speed=None, path=PREFERENCE):
        self.path = path
        self.speed, self.scroll_speed, self.acceleration, self.stabilization = read_speeds(path)
        if speed is not None:
            self.speed = speed
        self.tab = 0
        self.editing = False
        self.dragging = False
        self.error = False
        self.offset = 0
        self.cursor = None

    @contextmanager
    def session(self, io):
        with Cursor(io) as cursor:
            self.cursor = cursor
            try:
                yield
            finally:
                self.pause()
                self.cursor = None

    def pause(self):
        if self.cursor:
            with self.cursor.lock:
                self.cursor.cancel()
                pause_mouse(self.cursor.io)

    def preview(self, frame):
        return display_frame(self.cursor.io, frame)

    def handle(self, frame, io):
        status = handle_mouse(frame, io, sensitivity=self.speed,
                              scroll_sensitivity=self.scroll_speed, cursor=self.cursor,
                              acceleration=self.acceleration, stabilization=self.stabilization)
        if self.cursor and status not in ("MOVE", "DRAG"):
            self.cursor.cancel()
        return status

    def open(self):
        self.pause()
        self.tab = 0
        self.drafts = [self.speed, self.scroll_speed, self.acceleration, self.stabilization]
        self.editing = True
        self.dragging = self.error = False

    def save(self):
        try:
            self.path.write_text("\n".join(map(str, self.drafts)), encoding="utf-8")
        except OSError:
            self.error = True
            return
        self.speed, self.scroll_speed, self.acceleration, self.stabilization = self.drafts
        self.editing = False

    @property
    def draft(self):
        return self.drafts[self.tab]

    def adjust(self, value):
        low, high = RANGES[self.tab]
        self.drafts[self.tab] = max(low, min(high, round(value, 1)))

    def key(self, key):
        if not self.editing:
            if key not in (ord("s"), ord("S")):
                return False
            self.open()
        elif key == 27:
            self.editing = False
        elif key == 9:
            self.dragging = False
            self.tab = (self.tab + 1) % len(TABS)
        elif key in (10, 13):
            self.save()
        elif key in (ord("+"), ord("="), ord("-")):
            self.adjust(self.draft + (-0.1 if key == ord("-") else 0.1))
        elif key in (ord("r"), ord("R")):
            self.adjust(DEFAULTS[self.tab])
        else:
            return False
        return True

    def mouse(self, event, x, y, flags, param):
        x -= self.offset
        if event == cv2.EVENT_LBUTTONUP:
            self.dragging = False
        if event == cv2.EVENT_LBUTTONDOWN:
            if not self.editing:
                if inside(OPEN, x, y):
                    self.open()
                return
            self.dragging = inside(TRACK, x, y)
            for i, box in enumerate(TABS):
                if inside(box, x, y):
                    self.tab = i
                    return
            if inside(MINUS, x, y):
                self.adjust(self.draft - 0.1)
            elif inside(PLUS, x, y):
                self.adjust(self.draft + 0.1)
            elif inside(RESET, x, y):
                self.adjust(DEFAULTS[self.tab])
            elif inside(CANCEL, x, y):
                self.editing = False
            elif inside(SAVE, x, y):
                self.save()
        if self.editing and self.dragging:
            low, high = RANGES[self.tab]
            self.adjust(low + (high - low) * (x - TRACK[0]) / (TRACK[2] - TRACK[0]))

    def draw(self, canvas, font, small, jp):
        self.offset = canvas.shape[1] - 364
        value = self.draft if self.editing else self.speed
        panel = _panel(self.editing, value, self.tab, self.error, font, small, jp)
        if self.editing:
            canvas[len(panel):540, self.offset:] = (32, 26, 21)
        canvas[:len(panel), self.offset:] = panel


@lru_cache(maxsize=4)
def _panel(editing, value, tab, error, font, small, jp):
    image = Image.new("RGB", (364, 450 if editing else 62), "#151a20")
    draw = ImageDraw.Draw(image)
    mint, white, muted = "#72e3c2", "#f4f7fb", "#afbfce"

    def label(x, y, text, face=small, color=white):
        draw.text((x, y), text, font=face, fill=color, anchor="mm")

    def button(box, text, primary=False):
        draw.rounded_rectangle(box, radius=9, fill=mint if primary else "#2a3948")
        label((box[0]+box[2])//2, (box[1]+box[3])//2, text, small, "#102522" if primary else white)

    if not editing:
        label(84, 22, "曲がっている指" if jp else "Bent fingers", font)
        button(OPEN, ("設定" if jp else "Settings") + f" [S]   {value:g}x", True)
        label(182, 52, "Q / Esc   終了" if jp else "Q / Esc   Exit", small, muted)
    else:
        label(182, 34, "マウス設定" if jp else "Mouse settings", font)
        label(182, 68, "ジェスチャー操作を一時停止中" if jp else "Gestures paused", small, mint)
        draw.rounded_rectangle((12, 98, 351, 354), radius=16, fill="#1d2833")
        names = (("カーソル感度", "スクロール感度", "マウス加速", "手ブレ補正") if jp else
                 ("Cursor speed", "Scroll speed", "Acceleration", "Stabilization"))
        for i, box in enumerate(TABS):
            button(box, names[i], tab == i)
        button(MINUS, "-")
        button(PLUS, "+")
        low, high = RANGES[tab]
        label(182, 214, f"{value:g}x" if tab < 2 else f"{value:.0%}", font, mint)
        x = round(32 + 300 * (value - low) / (high - low))
        draw.line((32, 250, 332, 250), fill="#475866", width=6)
        draw.line((32, 250, x, 250), fill=mint, width=6)
        draw.ellipse((x-9, 241, x+9, 259), fill=mint)
        label(62, 277, "0.1x" if tab < 2 else "OFF", small, muted)
        label(302, 277, "10x" if tab < 2 else "100%", small, muted)
        button(RESET, "標準に戻す [R]" if jp else "Reset [R]")
        if error:
            label(182, 370, "保存できませんでした" if jp else "Save failed", small, "#ff9797")
        button(CANCEL, "キャンセル [Esc]" if jp else "Cancel [Esc]")
        button(SAVE, "保存 [Enter]" if jp else "Save [Enter]", True)
    return cv2.cvtColor(np.asarray(image), cv2.COLOR_RGB2BGR)
