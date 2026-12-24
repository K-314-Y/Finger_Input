"""Mouse sensitivity controls drawn in the camera preview's side panel."""
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

from mouse.handler import handle_mouse

PREFERENCE = Path(__file__).resolve().parents[1] / ".mouse-sensitivity"
MIN_SPEED, MAX_SPEED = 0.1, 10.0
TRACK = (32, 228, 332, 260)
OPEN = (202, 5, 352, 39)
MINUS = (24, 166, 76, 210)
PLUS = (288, 166, 340, 210)
RESET = (93, 302, 271, 340)
CANCEL = (22, 386, 158, 432)
SAVE = (170, 386, 342, 432)


def read_speed(path):
    try:
        value = float(path.read_text(encoding="utf-8"))
        if MIN_SPEED <= value <= MAX_SPEED:
            return value
    except (OSError, ValueError):
        pass
    return 1.0


def inside(box, x, y):
    left, top, right, bottom = box
    return left <= x <= right and top <= y <= bottom


class MouseSettings:
    def __init__(self, speed=None, path=PREFERENCE):
        self.path = path
        self.speed = read_speed(path) if speed is None else speed
        self.editing = False
        self.dragging = False
        self.error = False
        self.offset = 0

    def handle(self, frame, io):
        return handle_mouse(frame, io, sensitivity=self.speed)

    def open(self):
        self.draft = self.speed
        self.editing = True
        self.dragging = self.error = False

    def save(self):
        try:
            self.path.write_text(str(self.draft), encoding="utf-8")
        except OSError:
            self.error = True
            return
        self.speed = self.draft
        self.editing = False

    def adjust(self, value):
        self.draft = max(MIN_SPEED, min(MAX_SPEED, round(value, 1)))

    def key(self, key):
        if not self.editing:
            if key not in (ord("s"), ord("S")):
                return False
            self.open()
        elif key == 27:
            self.editing = False
        elif key in (10, 13):
            self.save()
        elif key in (ord("+"), ord("="), ord("-")):
            self.adjust(self.draft + (-0.1 if key == ord("-") else 0.1))
        elif key in (ord("r"), ord("R")):
            self.adjust(1.0)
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
            if inside(MINUS, x, y):
                self.adjust(self.draft - 0.1)
            elif inside(PLUS, x, y):
                self.adjust(self.draft + 0.1)
            elif inside(RESET, x, y):
                self.adjust(1.0)
            elif inside(CANCEL, x, y):
                self.editing = False
            elif inside(SAVE, x, y):
                self.save()
        if self.editing and self.dragging:
            self.adjust(MIN_SPEED + (MAX_SPEED - MIN_SPEED) * (x - TRACK[0]) / (TRACK[2] - TRACK[0]))

    def draw(self, canvas, font, small, jp):
        self.offset = canvas.shape[1] - 364
        value = self.draft if self.editing else self.speed
        panel = _panel(self.editing, value, self.error, font, small, jp)
        if self.editing:
            canvas[len(panel):540, self.offset:] = (32, 26, 21)
        canvas[:len(panel), self.offset:] = panel


@lru_cache(maxsize=4)
def _panel(editing, value, error, font, small, jp):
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
        label(182, 132, "カーソル感度" if jp else "Cursor sensitivity", font)
        button(MINUS, "-")
        button(PLUS, "+")
        label(182, 188, f"{value:g}x", font, mint)
        x = round(32 + 300 * (value - MIN_SPEED) / (MAX_SPEED - MIN_SPEED))
        draw.line((32, 244, 332, 244), fill="#475866", width=6)
        draw.line((32, 244, x, 244), fill=mint, width=6)
        draw.ellipse((x-9, 235, x+9, 253), fill=mint)
        label(62, 273, "0.1x", small, muted)
        label(302, 273, "10x", small, muted)
        button(RESET, "標準に戻す [R]" if jp else "Reset [R]")
        if error:
            label(182, 370, "保存できませんでした" if jp else "Save failed", small, "#ff9797")
        button(CANCEL, "キャンセル [Esc]" if jp else "Cancel [Esc]")
        button(SAVE, "保存 [Enter]" if jp else "Save [Enter]", True)
    return cv2.cvtColor(np.asarray(image), cv2.COLOR_RGB2BGR)
