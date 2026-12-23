"""Punto de entrada del framework de automatizacion de escritorio."""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import time
from typing import Any, Dict, Optional

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from core.capture import ScreenCapture
from core.controller import InputController
from core.engine import AutomationEngine
from profiles.game_profile import GameProfile
from recorder.demo_recorder import DemoRecorder


def _parse_roi(value: str) -> Optional[Dict[str, int]]:
    if not value:
        return None
    parts = [p.strip() for p in value.split(",")]
    if len(parts) != 4:
        raise argparse.ArgumentTypeError("ROI debe ser 'left,top,width,height'")
    try:
        left, top, width, height = (int(p) for p in parts)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(str(exc))
    if width <= 0 or height <= 0:
        raise argparse.ArgumentTypeError("ROI width y height deben ser > 0")
    return {"left": left, "top": top, "width": width, "height": height}


def _load_config(path: Optional[str]) -> Dict[str, Any]:
    if not path or not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (json.JSONDecodeError, OSError) as exc:
        raise ValueError(f"No se pudo leer configuracion {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"Configuracion invalida en {path}: se esperaba un objeto JSON")
    return data


def _validate_args(args: argparse.Namespace) -> None:
    if not (0.0 < args.threshold <= 1.0):
        raise ValueError("--threshold debe estar en (0.0, 1.0]")
    if args.interval <= 0:
        raise ValueError("--interval debe ser > 0")
    if args.template_size <= 0:
        raise ValueError("--template-size debe ser > 0")
    if args.monitor < 0:
        raise ValueError("--monitor debe ser >= 0")
    if args.max_iterations is not None and args.max_iterations <= 0:
        raise ValueError("--max-iterations debe ser > 0")
    if args.max_duration is not None and args.max_duration <= 0:
        raise ValueError("--max-duration debe ser > 0")
    if args.roi is not None:
        if (
            not isinstance(args.roi, dict)
            or args.roi.get("width", 0) <= 0
            or args.roi.get("height", 0) <= 0
        ):
            raise ValueError("roi debe tener width > 0 y height > 0")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Framework modular de automatizacion de escritorio (vision por computador)"
    )
    parser.add_argument(
        "--mode",
        required=True,
        choices=("record", "run"),
        help="Modo de operacion: grabacion por demostracion o ejecucion.",
    )
    parser.add_argument("--profile", default=None, help="Nombre del perfil a usar/filtrar.")
    parser.add_argument("--threshold", type=float, default=None, help="Umbral de matchTemplate (0..1].")
    parser.add_argument("--interval", type=float, default=None, help="Intervalo del bucle (s).")
    parser.add_argument("--roi", type=_parse_roi, default=None, help="ROI 'left,top,width,height'.")
    parser.add_argument("--template-size", type=int, default=None, help="Tamano del template grabado (px).")
    parser.add_argument("--record-all-keys", action="store_true", help="Graba cualquier tecla (no solo las mas usadas).")
    parser.add_argument("--actions", default=os.path.join(BASE_DIR, "actions_log.json"), help="Ruta al JSON de acciones.")
    parser.add_argument("--verbose", action="store_true", help="Logs en nivel DEBUG.")
    parser.add_argument(
        "--capture",
        choices=("auto", "mss", "grim"),
        default=None,
        help="Backend de captura: auto (default), mss (X11) o grim (Wayland).",
    )
    parser.add_argument(
        "--config",
        default=os.path.join(BASE_DIR, "config.json"),
        help="Ruta a JSON de configuracion opcional (por defecto config.json si existe).",
    )
    parser.add_argument(
        "--monitor",
        type=int,
        default=None,
        help="Indice del monitor (1 = primario, ver lista mss).",
    )
    parser.add_argument(
        "--max-iterations",
        type=int,
        default=None,
        help="Limite maximo de iteraciones en modo run.",
    )
    parser.add_argument(
        "--max-duration",
        type=float,
        default=None,
        help="Limite maximo de duracion en segundos en modo run.",
    )
    return parser


def _apply_config_defaults(args: argparse.Namespace, cfg: Dict[str, Any]) -> argparse.Namespace:
    defaults = {
        "profile": "default",
        "threshold": 0.85,
        "interval": 0.1,
        "roi": None,
        "template_size": 40,
        "capture": "auto",
        "monitor": 1,
        "max_iterations": None,
        "max_duration": None,
    }
    for key, fallback in defaults.items():
        if getattr(args, key, None) is None:
            setattr(args, key, cfg.get(key, fallback))
    return args


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    cfg = _load_config(args.config)
    args = _apply_config_defaults(args, cfg)
    _validate_args(args)

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    templates_dir = os.path.join(BASE_DIR, "templates")
    os.makedirs(templates_dir, exist_ok=True)

    profile = GameProfile(path=args.actions, name=args.profile)
    profile.load()
    if args.roi is not None:
        profile.roi = args.roi

    capture = ScreenCapture(monitor_index=args.monitor, backend=args.capture)
    controller = InputController()

    if args.mode == "record":
        recorder = DemoRecorder(
            capture=capture,
            profile=profile,
            templates_dir=templates_dir,
            template_size=args.template_size,
            record_all_keys=args.record_all_keys,
        )
        recorder.start()
        print("Modo GRABACION activo. Interactua con la app para capturar acciones.")
        print("Presiona F1/F10 o Ctrl+C para detener y guardar.")
        try:
            while recorder.is_running():
                time.sleep(0.5)
        except KeyboardInterrupt:
            print("\nDeteniendo grabacion...")
        finally:
            recorder.stop()
            capture.close()
        return

    # Modo run
    engine = AutomationEngine(
        profile=profile,
        capture=capture,
        controller=controller,
        threshold=args.threshold,
        interval=args.interval,
        base_dir=BASE_DIR,
        max_iterations=args.max_iterations,
        max_duration=args.max_duration,
    )

    engine.start()
    print("Modo EJECUCION activo.")
    print("  F1  = activar / pausar bot")
    print("  F10 = activar / pausar bot")
    print("  Ctrl+C = salir")
    try:
        while not engine._stop.is_set():
            time.sleep(0.5)
    except KeyboardInterrupt:
        print("\nDeteniendo...")
    finally:
        engine.stop()


if __name__ == "__main__":
    main()