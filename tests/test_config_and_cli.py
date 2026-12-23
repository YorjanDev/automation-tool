import argparse
import json

import pytest

from main import _apply_config_defaults, _load_config, _parse_roi, _validate_args, build_parser


def test_parse_roi_valid():
    assert _parse_roi("10, 20, 300, 200") == {
        "left": 10,
        "top": 20,
        "width": 300,
        "height": 200,
    }


@pytest.mark.parametrize("raw", ["10,20,300", "10,20,0,100", "10,20,100,-5", "a,b,c,d"])
def test_parse_roi_invalid(raw):
    with pytest.raises(argparse.ArgumentTypeError):
        _parse_roi(raw)


def test_load_config_missing_returns_empty(tmp_path):
    assert _load_config(str(tmp_path / "missing.json")) == {}


def test_load_config_invalid_json_raises(tmp_path):
    cfg = tmp_path / "bad.json"
    cfg.write_text("{not valid", encoding="utf-8")
    with pytest.raises(ValueError):
        _load_config(str(cfg))


def test_apply_config_defaults_cli_precedence(tmp_path):
    cfg_file = tmp_path / "config.json"
    cfg_file.write_text(
        json.dumps({"threshold": 0.9, "interval": 0.25, "monitor": 2}),
        encoding="utf-8",
    )
    parser = build_parser()
    args = parser.parse_args(["--mode", "run", "--threshold", "0.75", "--config", str(cfg_file)])
    cfg = _load_config(args.config)
    args = _apply_config_defaults(args, cfg)
    _validate_args(args)

    assert args.threshold == 0.75
    assert args.interval == 0.25
    assert args.monitor == 2


@pytest.mark.parametrize(
    "overrides",
    [
        {"threshold": 0.0},
        {"threshold": 1.1},
        {"interval": 0.0},
        {"template_size": 0},
        {"monitor": -1},
        {"max_iterations": 0},
        {"max_duration": -1.0},
        {"roi": {"left": 0, "top": 0, "width": 0, "height": 10}},
    ],
)
def test_validate_args_rejects_invalid_values(overrides):
    parser = build_parser()
    args = parser.parse_args(["--mode", "run"])
    args = _apply_config_defaults(args, {})
    for k, v in overrides.items():
        setattr(args, k, v)
    with pytest.raises(ValueError):
        _validate_args(args)
