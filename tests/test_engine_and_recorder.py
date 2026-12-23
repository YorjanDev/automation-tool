from types import SimpleNamespace

import cv2
import numpy as np
import pytest

from core.engine import AutomationEngine
from profiles.game_profile import GameProfile
from recorder.demo_recorder import DemoRecorder


class FakeCapture:
    def __init__(self, frame):
        self.frame = frame
        self.closed = False

    def grab_gray(self, region=None):
        return self.frame

    def close(self):
        self.closed = True


class FakeController:
    def __init__(self):
        self.calls = []

    def move_to(self, x, y):
        self.calls.append(("move_to", x, y))

    def click(self, button="left", count=1):
        self.calls.append(("click", button, count))

    def press(self, key):
        self.calls.append(("press", key))

    def press_chord(self, mods, base):
        self.calls.append(("press_chord", list(mods), base))


def test_engine_validation():
    profile = GameProfile("unused.json")
    cap = FakeCapture(np.zeros((10, 10), dtype=np.uint8))
    ctrl = FakeController()
    with pytest.raises(ValueError):
        AutomationEngine(profile, capture=cap, controller=ctrl, threshold=1.5)
    with pytest.raises(ValueError):
        AutomationEngine(profile, capture=cap, controller=ctrl, interval=0)
    with pytest.raises(ValueError):
        AutomationEngine(profile, capture=cap, controller=ctrl, max_iterations=0)


def test_engine_matches_template_and_respects_max_iterations(tmp_path):
    tpl = np.zeros((20, 20), dtype=np.uint8)
    tpl[5:15, 5:15] = 255
    tpl_path = tmp_path / "tpl.png"
    cv2.imwrite(str(tpl_path), tpl)

    frame = np.zeros((60, 60), dtype=np.uint8)
    frame[10:30, 15:35] = tpl

    profile = GameProfile(str(tmp_path / "actions.json"), name="default")
    profile.roi = {"left": 100, "top": 200, "width": 60, "height": 60}
    action = GameProfile.new_action(
        template_path=str(tpl_path),
        action_type="click_left",
        offset={"x": 3, "y": 4},
        threshold=0.9,
        cooldown=0.0,
        profile="default",
    )
    profile.add_action(action)

    cap = FakeCapture(frame)
    ctrl = FakeController()
    engine = AutomationEngine(
        profile=profile,
        capture=cap,
        controller=ctrl,
        interval=0.01,
        base_dir=str(tmp_path),
        max_iterations=1,
    )
    engine._active = True
    engine._loop()

    assert ("move_to", 118, 214) in ctrl.calls
    assert ("click", "left", 1) in ctrl.calls


def test_engine_execute_keypress_chord():
    profile = GameProfile("unused.json")
    cap = FakeCapture(np.zeros((10, 10), dtype=np.uint8))
    ctrl = FakeController()
    engine = AutomationEngine(profile, capture=cap, controller=ctrl)

    engine._execute(SimpleNamespace(id="1", action_type="keypress", key="ctrl+shift+1"), 0, 0)
    engine._execute(SimpleNamespace(id="2", action_type="keypress", key="space"), 0, 0)

    assert ctrl.calls == [
        ("press_chord", ["ctrl", "shift"], "1"),
        ("press", "space"),
    ]


def test_recorder_derive_base_key():
    assert DemoRecorder._derive_base_key(SimpleNamespace(char="A"), "A", {"shift"}) == "a"
    assert DemoRecorder._derive_base_key(SimpleNamespace(char="@"), "@", {"shift"}) == "2"
    assert DemoRecorder._derive_base_key(SimpleNamespace(char="a"), "a", {"ctrl"}) == "a"
