"""Raw macro recording: evdev events -> macro steps (no hardware)."""

from gk65.macro_protocol import encode_macro
from gk65.macro_recorder import EVDEV_TO_VK, MacroRecorder, evdev_to_vk
from gk65.model.macro import DelayStep, KeyStep

# evdev codes used below
KEY_A = 30
KEY_C = 46
KEY_V = 47
KEY_B = 48
KEY_LEFTCTRL = 29
KEY_RIGHTCTRL = 97
KEY_LEFTSHIFT = 42
KEY_LEFTMETA = 125
KEY_F1 = 59
KEY_MEDIA_PLAY = 164
KEY_MOUSE_LEFT = 272

PRESS = 1
RELEASE = 0
REPEAT = 2


def _type(recorder: MacroRecorder, code: int, start: float, hold: float = 0.08):
    """Press and release one key; return all steps produced."""
    steps = recorder.feed(code, PRESS, now=start)
    steps += recorder.feed(code, RELEASE, now=start + hold)
    return steps


def test_evdev_to_vk_common_keys():
    assert evdev_to_vk(KEY_A) == ord("A")
    assert evdev_to_vk(2) == ord("1")
    assert evdev_to_vk(KEY_F1) == 0x70
    assert evdev_to_vk(28) == 0x0D  # Enter
    assert evdev_to_vk(57) == 0x20  # Space
    assert evdev_to_vk(KEY_MEDIA_PLAY) is None
    assert EVDEV_TO_VK[103] == 0x26  # Up arrow


def test_plain_press_produces_key_step_with_hold():
    recorder = MacroRecorder(record_hold=True)
    recorder.start()
    steps = _type(recorder, KEY_A, 10.0, hold=0.12)
    assert len(steps) == 1
    step = steps[0]
    assert isinstance(step, KeyStep)
    assert step.keycode == ord("A")
    assert step.hold_ms == 120
    assert step.modifiers == ()
    assert step.label == "Key: A · hold 120 ms"


def test_quick_hold_is_default():
    # Default: every recorded key gets the uniform quick hold,
    # however long the physical press actually was.
    recorder = MacroRecorder()
    assert not recorder.record_hold
    recorder.start()
    steps = _type(recorder, KEY_A, 0.0, hold=0.9)
    assert steps[0].hold_ms == 10
    assert steps[0].label == "Key: A · hold 10 ms"
    # Opting into real holds preserves the duration.
    recorder = MacroRecorder(record_hold=True)
    recorder.start()
    steps = _type(recorder, KEY_A, 0.0, hold=0.9)
    assert steps[0].hold_ms == 900


def test_modifier_combo_ctrl_c():
    recorder = MacroRecorder(record_hold=True)
    recorder.start()
    assert recorder.feed(KEY_LEFTCTRL, PRESS, now=0.0) == []
    steps = _type(recorder, KEY_C, 0.05)
    recorder.feed(KEY_LEFTCTRL, RELEASE, now=0.2)
    assert len(steps) == 1
    assert steps[0].label == "Key: Ctrl+C · hold 80 ms"
    assert steps[0].modifiers == (0x11,)


def test_shift_ctrl_combo_and_right_variants():
    recorder = MacroRecorder(record_hold=True)
    recorder.start()
    recorder.feed(KEY_RIGHTCTRL, PRESS, now=0.0)
    recorder.feed(KEY_LEFTSHIFT, PRESS, now=0.01)
    steps = _type(recorder, KEY_A, 0.02)
    assert steps[0].modifiers == (0x11, 0x10)
    assert steps[0].label == "Key: Ctrl+Shift+A · hold 80 ms"


def test_long_gap_becomes_delay_step():
    recorder = MacroRecorder(record_hold=True)
    recorder.start()
    _type(recorder, KEY_A, 0.0)  # released at 0.08
    # 500 ms pause, then B: press returns the delay step.
    steps = recorder.feed(KEY_B, PRESS, now=0.58)
    assert steps == [DelayStep(500)]
    steps = recorder.feed(KEY_B, RELEASE, now=0.66)
    assert steps[0].keycode == ord("B")


def test_short_gap_no_delay_and_no_leading_delay():
    recorder = MacroRecorder(record_hold=True)
    recorder.start()
    # Long wait before the very first key: no leading delay baked in.
    steps = recorder.feed(KEY_A, PRESS, now=100.0)
    assert steps == []
    recorder.feed(KEY_A, RELEASE, now=100.08)
    # 100 ms gap (< 150 ms threshold): no delay step.
    steps = recorder.feed(KEY_B, PRESS, now=100.18)
    assert steps == []


def test_autorepeat_ignored():
    recorder = MacroRecorder(record_hold=True)
    recorder.start()
    recorder.feed(KEY_A, PRESS, now=0.0)
    assert recorder.feed(KEY_A, REPEAT, now=0.03) == []
    assert len(recorder.feed(KEY_A, RELEASE, now=0.09)) == 1


def test_unknown_and_mouse_codes_ignored():
    recorder = MacroRecorder(record_hold=True)
    recorder.start()
    assert recorder.feed(KEY_MEDIA_PLAY, PRESS, now=0.0) == []
    assert recorder.feed(KEY_MOUSE_LEFT, PRESS, now=0.01) == []
    assert recorder.feed(KEY_MEDIA_PLAY, RELEASE, now=0.02) == []


def test_release_without_recording_press_ignored():
    recorder = MacroRecorder(record_hold=True)
    recorder.start()
    assert recorder.feed(KEY_A, RELEASE, now=0.0) == []


def test_stop_discards_held_keys_and_inactive_feed():
    recorder = MacroRecorder(record_hold=True)
    assert recorder.feed(KEY_A, PRESS, now=0.0) == []  # not started
    recorder.start()
    recorder.feed(KEY_A, PRESS, now=0.0)
    recorder.stop()
    assert recorder.feed(KEY_A, RELEASE, now=0.1) == []
    assert not recorder.is_recording


def test_overlap_no_delay_while_key_held():
    recorder = MacroRecorder(record_hold=True)
    recorder.start()
    _type(recorder, KEY_A, 0.0)  # released 0.08
    recorder.feed(KEY_B, PRESS, now=0.7)  # delay step here
    # C pressed while B still held: no extra delay despite the gap.
    assert recorder.feed(KEY_C, PRESS, now=1.5) == []
    recorder.feed(KEY_C, RELEASE, now=1.56)
    steps = recorder.feed(KEY_B, RELEASE, now=1.6)
    assert isinstance(steps[0], KeyStep) and steps[0].keycode == ord("B")


def test_recorded_steps_encode_as_combo():
    recorder = MacroRecorder(record_hold=True)
    recorder.start()
    recorder.feed(KEY_LEFTCTRL, PRESS, now=0.0)
    steps = _type(recorder, KEY_C, 0.02, hold=0.05)
    recorder.feed(KEY_LEFTCTRL, RELEASE, now=0.1)
    steps += _type(recorder, KEY_V, 0.2)  # V without Ctrl (released)
    payload = encode_macro({"steps": [s.to_dict() for s in steps]})
    # Ctrl+C: down E0, down C(06), 50 ms hold, up C, up E0 — then V
    # (0x19) plain with its 80 ms hold.
    assert payload[31:] == bytes(
        [0x02, 0xE0, 0x02, 0x06, 0x01, 0x00, 0x32, 0x03, 0x06, 0x03, 0xE0,
         0x02, 0x19, 0x01, 0x00, 0x50, 0x03, 0x19]
    )
