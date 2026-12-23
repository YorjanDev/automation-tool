from types import SimpleNamespace

import numpy as np

from core.capture import ScreenCapture


def _make_stub_capture():
    cap = ScreenCapture.__new__(ScreenCapture)
    cap.monitor_index = 1
    cap._backend = "grim"
    cap._sct = SimpleNamespace(
        monitors=[
            {"left": 0, "top": 0, "width": 3840, "height": 1080},
            {"left": 0, "top": 0, "width": 1920, "height": 1080},
            {"left": 1920, "top": 0, "width": 1920, "height": 1080},
        ]
    )
    return cap


def test_monitor_containing_and_full_monitor():
    cap = _make_stub_capture()
    assert cap.full_monitor()["left"] == 0
    assert cap._monitor_containing(2000, 100)["left"] == 1920

    cap.monitor_index = -1
    assert cap.full_monitor()["left"] == 0


def test_grab_grim_parses_ppm_p6(monkeypatch):
    cap = _make_stub_capture()
    # 2x1 RGB image: pixel (255, 0, 0) and (0, 255, 0)
    ppm = b"P6\n2 1\n255\n\xff\x00\x00\x00\xff\x00"
    monkeypatch.setattr(
        "core.capture.subprocess.run",
        lambda *args, **kwargs: SimpleNamespace(stdout=ppm),
    )

    bgr = cap._grab_grim({"left": 0, "top": 0, "width": 2, "height": 1})
    assert bgr.shape == (1, 2, 3)
    assert np.array_equal(bgr[0, 0], np.array([0, 0, 255], dtype=np.uint8))
    assert np.array_equal(bgr[0, 1], np.array([0, 255, 0], dtype=np.uint8))
