"""Recorder demo: python -m examples.keyboard_camera --handler examples.keyboard_input:handle"""
from weakref import WeakKeyDictionary

from core.hand_state import HandFrame
from core.input_controller import InputController
from core.keyboard import KeyboardDecoder

_decoders: WeakKeyDictionary[InputController, KeyboardDecoder] = WeakKeyDictionary()


def handle(frame: HandFrame, io: InputController) -> str | None:
    """The caller owns io.update(). Keep each session's arming and timing separate."""
    decoder = _decoders.get(io)
    if decoder is None:
        decoder = _decoders[io] = KeyboardDecoder()
    return decoder.process(frame, io)
