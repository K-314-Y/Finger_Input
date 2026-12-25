"""Keyboard-only feedback below the shared camera and hand diagnostics."""
from functools import lru_cache

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from core.keyboard import (
    FIST, KEY_CODES, LONG_MS, OPEN, PAUSE_MS, ROWS, SHAPES, SHORT_MS,
    TWO_HAND_CODES, TWO_HAND_SHAPES, full_bits, hand_bits,
)
from .camera_preview import FONT, JP, PANEL_WIDTH, SMALL, _font
from .camera_trial import describe


GREEN = "#72e3c2"
AMBER = "#ffcb70"
MUTED = "#afbed0"
BACKGROUND = "#151a20"
LARGE = _font(44) or ImageFont.load_default(44)
HISTORY = _font(25) or ImageFont.load_default(25)
HEIGHT = 158
ROW_LABELS = {
    "home": "基本" if JP else "Base",
    "short": "左グー短" if JP else "L Short",
    "long": "左グー長" if JP else "L Long",
    "point": "右 人" if JP else "R Index",
}
SHORT = {"space": "SP", "backspace": "BS", "enter": "Ent"}


@lru_cache(maxsize=96)
def layout(hands, row, shape):
    """Render the active decoder's assignments, including unused cells."""
    panel = Image.new("RGB", (PANEL_WIDTH, HEIGHT), BACKGROUND)
    draw = ImageDraw.Draw(panel)
    if hands == 2:
        rows = columns = TWO_HAND_SHAPES
        codes = TWO_HAND_CODES
        fingers = "親人中薬小" if JP else "TIMRP"
        title = "左↓ 右→" if JP else "L / R"
        top, step = 32, 21
    else:
        rows, columns = ROWS, SHAPES
        codes = KEY_CODES
        fingers = "人中小" if JP else "IMP"
        title = "左の指 →" if JP else "Left >"
        top, step = 40, 25
    draw.text((12, 13), title, font=SMALL, anchor="lm", fill=MUTED)
    for j, bits in enumerate(columns):
        x = 100 + j * 48
        names = "".join(name for name, bit in zip(fingers, bits) if bit == "1")
        draw.text((x, 13), names, font=SMALL, anchor="mm", fill=AMBER if shape == bits else MUTED)
        if hands == 2:
            draw.text((24, top + j * step), names, font=SMALL, anchor="lm",
                      fill=AMBER if row == bits else MUTED)
    for i, name in enumerate(rows):
        y = top + i * step
        if hands == 1:
            draw.text((12, y), ROW_LABELS[name], font=SMALL, anchor="lm",
                      fill=AMBER if row == name else MUTED)
        for j, bits in enumerate(columns):
            x = 100 + j * 48
            key = codes.get((name, bits), "-")
            selected = row == name and shape == bits and key != "-"
            bg = "#304153" if row == name or shape == bits else "#222c37"
            half = step // 2 - 1
            draw.rounded_rectangle((x-22, y-half, x+22, y+half), radius=4,
                                   fill=AMBER if selected else bg)
            draw.text((x, y-1), SHORT.get(key, key), font=SMALL, anchor="mm",
                      fill=BACKGROUND if selected else "white")
    if hands == 1:
        hint = ("左パー ＋ 右グーを振り下ろして止める → Enter" if JP
                else "Left open + right fist down and stop = Enter")
        draw.text((12, 142), hint, font=SMALL, anchor="lm", fill=GREEN)
    return panel


def status_text(frame, decoder, row, shape):
    if decoder.hands == 2 and (frame.left is None or frame.right is None):
        return "待機   両手を映してください" if JP else "Standby   Show both hands"
    if frame.left is None:
        return "待機   左手を映してください" if JP else "Standby   Show left hand"
    if decoder.last_frame_id != frame.frame_id:
        return "待機   追跡の再開を待っています" if JP else "Standby   Waiting for tracking"
    if not decoder.armed:
        seconds = decoder.arm_ms / 1000
        if decoder.hands == 2:
            return (f"両手で人差し指を立てるか、両手パーで {seconds:g} 秒" if JP
                    else f"Point or open both hands for {seconds:g} s")
        return (f"待機   左手を開いて {seconds:g} 秒で開始" if JP
                else f"Standby   Open left hand for {seconds:g} s")
    if decoder.hands == 2:
        if decoder.fist_since_ms is not None:
            return "グーを保持して待機へ" if JP else "Hold fist for standby"
        if decoder.confirmed_code == (row, shape):
            return "確定済み   別の文字を選択" if JP else "Confirmed   Choose another letter"
        if decoder.candidate_code is not None:
            return f"{decoder.debounce_ms} ms 保持で確定" if JP else f"Hold for {decoder.debounce_ms} ms"
        if row in TWO_HAND_SHAPES and shape in TWO_HAND_SHAPES:
            return "未割り当て" if JP else "Unassigned"
        return "左手で行、右手で列を選択" if JP else "Left selects row, right selects column"
    if decoder.fist_since_ms is not None:
        elapsed = frame.timestamp_ms - decoder.fist_since_ms
        if elapsed < SHORT_MS:
            return "左グーを保持して行を選択" if JP else "Hold left fist to select a row"
        if elapsed < LONG_MS:
            return "短の行   形を変えて入力 / 続けて長の行" if JP else "Short row   Hold for long row"
        return "長の行   形を変えて入力 / 続けて待機" if JP else "Long row   Hold for standby"
    if hand_bits(frame.right) == FIST:
        if decoder.enter.locked:
            return "Enter 確定済み   右手を開く" if JP else "Enter sent   Open right hand"
        return "左パーのまま右グーを下げて止める" if JP else "Left open   Drop right fist and stop"
    if row is None:
        return "右手を開くか、人差し指を立てる" if JP else "Open right hand or point"
    if shape == OPEN:
        if decoder.row != "home":
            return "左パーを保持して基本に戻る" if JP else "Hold left open to cancel"
        if decoder.confirmed_shape is not None:
            return "左パーを保持して連打を許可" if JP else "Hold open to repeat"
        return "左グー  0.25秒で短 / 0.8秒で長" if JP else "Left fist   Short 0.25 s / Long 0.8 s"
    if shape is None:
        return "左手の人・中・小指を確認" if JP else "Check left index, middle and pinky"
    if shape == decoder.confirmed_shape:
        return "確定済み   連打は一度左手を開く" if JP else "Confirmed   Open left to repeat"
    if decoder.candidate_code is not None:
        return f"{decoder.debounce_ms} ms 保持で確定" if JP else f"Hold for {decoder.debounce_ms} ms"
    return "未割り当て" if JP else "Unassigned"


class KeyboardDisplay:
    def __init__(self, *, live):
        self.live = live
        self.history = []
        self.probe = False

    def confirm(self, key, *, probe=False):
        self.history = (self.history + [key])[-16:]
        self.probe = probe

    def render(self, canvas, frame, decoder):
        width = canvas.shape[1] - PANEL_WIDTH
        panel = Image.new("RGB", (max(width, 560), HEIGHT), BACKGROUND)
        draw = ImageDraw.Draw(panel)
        last = self.history[-1] if self.history else "-"
        candidate = decoder.candidate_key or "-"
        label = "直前の確定" if JP else "Confirmed"
        if self.probe:
            label = "テスト" if JP else "Test"
        for x, title, value, color in (
            (14, label, last, GREEN),
            (144, "候補" if JP else "Candidate", candidate, AMBER),
        ):
            draw.rounded_rectangle((x, 10, x+120, 105), radius=10, fill="#222e3a")
            draw.text((x+60, 28), title, font=SMALL, fill=color, anchor="mm")
            draw.text((x+60, 65), SHORT.get(value, value), font=LARGE, fill=color, anchor="mm")

        started = decoder.candidate_since_ms if decoder.armed else decoder.start_since_ms
        duration = decoder.debounce_ms if decoder.armed else decoder.arm_ms
        if decoder.fist_since_ms is not None:
            started = decoder.fist_since_ms
            duration = PAUSE_MS if decoder.hands == 1 else decoder.debounce_ms
        if decoder.open_since_ms is not None and (
                decoder.confirmed_shape is not None or decoder.row != "home"):
            started = decoder.open_since_ms
        if started is not None:
            progress = min(1, (frame.timestamp_ms - started) / max(1, duration))
            draw.line((154, 98, 154 + round(100 * progress), 98), fill=AMBER, width=4)

        mode = ("実入力" if JP else "LIVE") if self.live else ("記録のみ" if JP else "RECORDER")
        title = ("片手" if decoder.hands == 1 else "両手") if JP else (
            "One hand" if decoder.hands == 1 else "Two hands")
        draw.text((282, 25), f"{title}   /   {mode}", font=SMALL, anchor="lm",
                  fill="#ff8181" if self.live else GREEN)
        draw.text((panel.width-14, 25), "1 片手   2 両手" if JP else "1 One   2 Two",
                  font=SMALL, anchor="rm", fill=MUTED)
        recent = [f"[{SHORT[key]}]" if key in SHORT else key for key in self.history]
        while draw.textlength("".join(recent), font=HISTORY) > panel.width - 296:
            recent.pop(0)
        draw.text((282, 57), "".join(recent) or "-", font=HISTORY, anchor="lm", fill="white")
        bits = f"L  {describe('keyboard', frame.left)}       R  {describe('keyboard', frame.right)}"
        draw.text((282, 91), bits, font=FONT, anchor="lm", fill=MUTED)
        if decoder.hands == 2:
            row, shape = full_bits(frame.left), full_bits(frame.right)
        else:
            row, shape = decoder.active_row(frame), hand_bits(frame.left)
        status = status_text(frame, decoder, row, shape)
        draw.text((14, 131), status, font=SMALL, anchor="lm", fill="white" if decoder.armed else AMBER)
        hint = "F12  STOP" if self.live else ("T  テスト" if JP else "T  Test")
        if decoder.armed and decoder.hands == 2:
            hint = ("片方グーで待機    " if JP else "Fist to pause   ") + hint
        elif decoder.armed:
            hint = ("左グー1.6秒で待機    " if JP else "L fist 1.6 s pause   ") + hint
        draw.text((panel.width-15, 131), hint, font=SMALL, anchor="rm", fill=MUTED)

        strip = cv2.cvtColor(np.asarray(panel), cv2.COLOR_RGB2BGR)
        if width < panel.width:
            strip = cv2.resize(strip, (width, HEIGHT), interpolation=cv2.INTER_AREA)
        if decoder.hands == 2:
            row = row if row in TWO_HAND_SHAPES else None
            shape = shape if shape in TWO_HAND_SHAPES else None
        grid = layout(decoder.hands, row, shape) if decoder.armed else layout(decoder.hands, None, None)
        chart = cv2.cvtColor(np.asarray(grid), cv2.COLOR_RGB2BGR)
        if self.live:
            # The shared preview otherwise labels the live session "Preview only".
            canvas[40:62, width:] = (32, 26, 21)
            cv2.putText(canvas, "LIVE   /   F12 stop   /   Q or Esc to exit", (width+18, 54),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.42, (129, 129, 255), 1, cv2.LINE_AA)
        return cv2.vconcat([canvas, cv2.hconcat([strip, chart])])
