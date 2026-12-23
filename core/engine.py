"""Motor de ejecucion condicional: template matching + acciones automatizadas."""

from __future__ import annotations

import logging
import os
import threading
import time
from typing import Dict, Optional

import cv2
import numpy as np
from pynput import keyboard as kb

from core.capture import ScreenCapture
from core.controller import InputController
from profiles.game_profile import GameProfile

logger = logging.getLogger(__name__)

# Teclas de kill-switch: ambas alternan el estado activo del bot.
KILL_SWITCH_KEYS = {kb.Key.f1, kb.Key.f10}


class AutomationEngine:
    """Bucle de vision + ejecucion en hilo separado, con kill-switch F1/F10."""

    def __init__(
        self,
        profile: GameProfile,
        capture: Optional[ScreenCapture] = None,
        controller: Optional[InputController] = None,
        threshold: float = 0.85,
        interval: float = 0.1,
        base_dir: Optional[str] = None,
        max_iterations: Optional[int] = None,
        max_duration: Optional[float] = None,
    ) -> None:
        if not (0.0 < threshold <= 1.0):
            raise ValueError("threshold debe estar en (0.0, 1.0]")
        if interval <= 0:
            raise ValueError("interval debe ser > 0")
        if max_iterations is not None and max_iterations <= 0:
            raise ValueError("max_iterations debe ser > 0")
        if max_duration is not None and max_duration <= 0:
            raise ValueError("max_duration debe ser > 0")

        self.profile = profile
        self.capture = capture or ScreenCapture()
        self.controller = controller or InputController()
        self.threshold = threshold
        self.interval = interval
        self.base_dir = base_dir or os.getcwd()
        self.max_iterations = max_iterations
        self.max_duration = max_duration

        self._active = False
        self._active_lock = threading.Lock()
        self._stop = threading.Event()
        self._worker: Optional[threading.Thread] = None
        self._listener: Optional[kb.Listener] = None
        self._last_triggered: Dict[str, float] = {}
        self._template_cache: Dict[str, np.ndarray] = {}
        self._cache_mtime: Dict[str, float] = {}
        self._warned_templates: set = set()

    # ------------------------------------------------------------------ #
    # Ciclo de vida
    # ------------------------------------------------------------------ #
    def start(self) -> None:
        if self._worker is not None and self._worker.is_alive():
            return
        self._stop.clear()
        self._last_triggered.clear()
        self._active = False
        self._listener = kb.Listener(on_press=self._on_key_press)
        self._listener.daemon = True
        self._listener.start()
        self._worker = threading.Thread(target=self._loop, name="AutomationEngine", daemon=True)
        self._worker.start()
        logger.info("Engine iniciado. F1/F10 = toggle bot | Ctrl+C = salir.")

    def stop(self) -> None:
        self._stop.set()
        self._active = False
        if self._listener is not None:
            try:
                self._listener.stop()
            except Exception:
                logger.exception("Error deteniendo listener de teclado")
            self._listener.join(timeout=2.0)
            self._listener = None
        if self._worker is not None:
            self._worker.join(timeout=5.0)
            self._worker = None
        try:
            self.capture.close()
        except Exception:
            logger.exception("Error cerrando captura")

    def toggle(self) -> None:
        with self._active_lock:
            self._active = not self._active
        state = "ACTIVO" if self._active else "PAUSADO"
        logger.info("Bot %s", state)
        print(f"[engine] Bot {state}")

    def is_active(self) -> bool:
        with self._active_lock:
            return self._active

    def _on_key_press(self, key) -> None:
        if key in KILL_SWITCH_KEYS:
            self.toggle()

    # ------------------------------------------------------------------ #
    # Bucle principal
    # ------------------------------------------------------------------ #
    def _loop(self) -> None:
        iterations = 0
        start_time = time.monotonic()
        while not self._stop.is_set():
            if self.max_duration is not None and (time.monotonic() - start_time) >= self.max_duration:
                logger.info("Limite de duracion alcanzado (%.2fs); deteniendo engine.", self.max_duration)
                self._stop.set()
                break

            if not self.is_active():
                time.sleep(0.05)
                continue

            if self.max_iterations is not None and iterations >= self.max_iterations:
                logger.info("Limite de iteraciones alcanzado (%d); deteniendo engine.", self.max_iterations)
                self._stop.set()
                break
            iterations += 1

            frame_gray = self._capture_frame()
            if frame_gray is None:
                time.sleep(self.interval)
                continue

            roi = self.profile.roi
            offset_x = roi.get("left", 0) if roi else 0
            offset_y = roi.get("top", 0) if roi else 0

            now = time.time()
            for action in self.profile.actions_for(self.profile.name):
                if self._stop.is_set():
                    break

                tpl = self._load_template(action.template)
                if tpl is None:
                    continue

                # Template no puede ser mayor que el frame.
                if tpl.shape[0] > frame_gray.shape[0] or tpl.shape[1] > frame_gray.shape[1]:
                    if action.id not in self._warned_templates:
                        self._warned_templates.add(action.id)
                        logger.warning(
                            "Template %s (%dx%d) es mayor que el frame (%dx%d) - ignorado",
                            action.template, tpl.shape[1], tpl.shape[0],
                            frame_gray.shape[1], frame_gray.shape[0],
                        )
                    continue

                try:
                    result = cv2.matchTemplate(frame_gray, tpl, cv2.TM_CCOEFF_NORMED)
                except cv2.error:
                    logger.exception("matchTemplate fallo para %s", action.template)
                    continue

                _min_val, max_val, _min_loc, max_loc = cv2.minMaxLoc(result)
                eff_threshold = action.threshold if action.threshold is not None else self.threshold
                if max_val < eff_threshold:
                    continue

                cooldown = action.cooldown if action.cooldown is not None else 1.0
                last = self._last_triggered.get(action.id, 0.0)
                if now - last < cooldown:
                    continue

                click_x = int(max_loc[0] + (action.offset or {}).get("x", 0) + offset_x)
                click_y = int(max_loc[1] + (action.offset or {}).get("y", 0) + offset_y)
                self._execute(action, click_x, click_y)
                self._last_triggered[action.id] = time.time()

            time.sleep(self.interval)

    def _capture_frame(self) -> Optional[np.ndarray]:
        try:
            if self.profile.roi:
                return self.capture.grab_gray(self.profile.roi)
            return self.capture.grab_gray()
        except Exception:
            logger.exception("Error capturando pantalla")
            return None

    def _load_template(self, rel_path: str) -> Optional[np.ndarray]:
        abs_path = rel_path if os.path.isabs(rel_path) else os.path.join(self.base_dir, rel_path)
        if not os.path.exists(abs_path):
            logger.warning("Template no encontrado: %s", abs_path)
            return None
        mtime = os.path.getmtime(abs_path)
        cached = self._template_cache.get(rel_path)
        if cached is not None and self._cache_mtime.get(rel_path) == mtime:
            return cached
        try:
            img = cv2.imread(abs_path, cv2.IMREAD_GRAYSCALE)
        except Exception:
            logger.exception("Error leyendo template %s", abs_path)
            return None
        if img is None:
            logger.warning("cv2 no pudo decodificar template: %s", abs_path)
            return None
        self._template_cache[rel_path] = img
        self._cache_mtime[rel_path] = mtime
        return img

    def _execute(self, action, x: int, y: int) -> None:
        try:
            if action.action_type in ("click_left", "click"):
                self.controller.move_to(x, y)
                self.controller.click("left", 1)
            elif action.action_type == "click_right":
                self.controller.move_to(x, y)
                self.controller.click("right", 1)
            elif action.action_type == "keypress":
                key = action.key
                if key:
                    # Parsear combo: rpartition("+") soporta base con "+" o "-"
                    mods_str, _, base = key.rpartition("+")
                    if mods_str:
                        mods = mods_str.split("+")
                        self.controller.press_chord(mods, base)
                    else:
                        self.controller.press(key)
            else:
                logger.warning("Tipo de accion desconocido: %s", action.action_type)
            logger.debug("Ejecutada %s @ (%d,%d)", action.action_type, x, y)
        except Exception:
            logger.exception("Fallo ejecutando accion %s", action.id)