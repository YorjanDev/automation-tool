"""Captura de pantalla con backend auto-detectado: mss (X11) → grim (Wayland).

En sesiones X11/XWayland puro, ``mss`` funciona directamente. En Wayland
(p. ej. niri + xwayland-satellite) el root window de X no permite
``XGetImage`` (BadMatch), por lo que se usa ``grim`` en formato PPM
(sin disco, decode en memoria).
"""

from __future__ import annotations

import logging
import shutil
import subprocess
from typing import Dict, Optional

import cv2
import mss
import numpy as np

logger = logging.getLogger(__name__)


class ScreenCapture:
    """Capturador de pantalla reutilizable con backend auto-detectado.

    Parameters
    ----------
    monitor_index:
        Indice del monitor a usar como monitor por defecto (1 = primario).
    backend:
        ``"auto"`` (default), ``"mss"`` o ``"grim"``. En auto se intenta mss
        primero y si falla se usa grim (requiere ``grim`` en PATH).
    """

    def __init__(self, monitor_index: int = 1, backend: str = "auto"):
        self.monitor_index = monitor_index
        # mss siempre se crea para enumerar monitores (Xinerama funciona
        # aunque el grab falle en Wayland).
        self._sct = mss.mss()
        self._backend = backend if backend != "auto" else self._detect_backend()

        if self._backend == "grim" and not shutil.which("grim"):
            raise RuntimeError("grim no encontrado en PATH (instalar grim para Wayland)")

        logger.info("Backend de captura: %s", self._backend)

    def _detect_backend(self) -> str:
        """Intenta mss; si falla, usa grim si esta disponible."""
        try:
            self._sct.grab({"left": 0, "top": 0, "width": 1, "height": 1})
            return "mss"
        except Exception:
            pass
        if shutil.which("grim"):
            return "grim"
        raise RuntimeError(
            "No hay backend de captura disponible: mss falla y grim no esta en PATH."
        )

    # ------------------------------------------------------------------ #
    # Propiedades
    # ------------------------------------------------------------------ #
    @property
    def monitors(self) -> list:
        return self._sct.monitors

    def full_monitor(self) -> Dict[str, int]:
        """Dict mss del monitor por defecto (o el primario si el indice no existe)."""
        monitors = self._sct.monitors
        if 0 <= self.monitor_index < len(monitors):
            return dict(monitors[self.monitor_index])
        return dict(monitors[1] if len(monitors) > 1 else monitors[0])

    def _monitor_containing(self, x: int, y: int) -> Dict[str, int]:
        """Devuelve el monitor que contiene el punto (x, y), o el default."""
        for mon in self._sct.monitors[1:]:  # saltar indice 0 (virtual)
            if (
                mon["left"] <= x < mon["left"] + mon["width"]
                and mon["top"] <= y < mon["top"] + mon["height"]
            ):
                return dict(mon)
        return self.full_monitor()

    # ------------------------------------------------------------------ #
    # Captura
    # ------------------------------------------------------------------ #
    def grab(self, region: Optional[Dict[str, int]] = None) -> np.ndarray:
        """Captura una region (o el monitor por defecto) y la devuelve en BGR."""
        region = dict(region) if region else self.full_monitor()
        if self._backend == "mss":
            shot = self._sct.grab(region)
            frame = np.asarray(shot)  # BGRA
            return cv2.cvtColor(frame, cv2.COLOR_BGRA2BGR)
        return self._grab_grim(region)

    def _grab_grim(self, region: Dict[str, int]) -> np.ndarray:
        """Captura via grim -t ppm a stdout, decode en memoria (sin disco)."""
        args = [
            "grim",
            "-t", "ppm",
            "-g", f"{region['left']},{region['top']} {region['width']}x{region['height']}",
            "-",
        ]
        result = subprocess.run(args, capture_output=True, check=True)
        data = result.stdout

        # Parsear cabecera PPM P6: "P6\n<w> <h>\n255\n" + datos RGB
        if data[:2] != b"P6":
            raise RuntimeError(f"grim devolvio formato inesperado: {data[:10]!r}")
        idx = 2
        fields: list[int] = []
        while len(fields) < 3:
            while data[idx] in b" \t\r\n":
                idx += 1
            s = idx
            while data[idx] not in b" \t\r\n":
                idx += 1
            fields.append(int(data[s:idx]))
        idx += 1  # salto un \n tras el "255"
        w, h, _ = fields
        need = w * h * 3
        arr = np.frombuffer(data, np.uint8, count=need, offset=idx).reshape(h, w, 3)
        # PPM es RGB -> necesitamos BGR para OpenCV
        return cv2.cvtColor(arr, cv2.COLOR_RGB2BGR)

    def grab_gray(self, region: Optional[Dict[str, int]] = None) -> np.ndarray:
        """Como :meth:`grab` pero en escala de grises (mas barato para template matching)."""
        return cv2.cvtColor(self.grab(region), cv2.COLOR_BGR2GRAY)

    def grab_around(
        self, x: int, y: int, size: int = 40
    ) -> tuple[np.ndarray, Dict[str, int]]:
        """Captura un cuadrado ``size x size`` centrado en ``(x, y)``.

        El recorte se limita al monitor que contiene el punto (no al monitor
        por defecto), evitando templates de 1x1 px en monitores secundarios
        y recortes aplanados en bordes.
        """
        monitor = self._monitor_containing(x, y)
        half = size // 2
        left = max(monitor["left"], x - half)
        top = max(monitor["top"], y - half)
        right = min(monitor["left"] + monitor["width"], left + size)
        bottom = min(monitor["top"] + monitor["height"], top + size)
        width = max(1, right - left)
        height = max(1, bottom - top)
        region = {"left": left, "top": top, "width": width, "height": height}
        return self.grab(region), region

    def close(self) -> None:
        try:
            self._sct.close()
        except Exception:  # pragma: no cover - defensivo
            logger.exception("Error cerrando mss")