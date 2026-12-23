"""Grabacion por demostracion humana: accion del usuario <-> template visual.

Soporta combos de teclas (p. ej. ``ctrl+1``, ``shift+2``) rastreando el
estado de modificadores en vivo. F1/F10 detienen la grabacion.
"""

from __future__ import annotations

import logging
import os
import time
import uuid
from threading import Lock
from typing import Optional, Set

import cv2
import numpy as np
from pynput import keyboard, mouse

from core.capture import ScreenCapture
from profiles.game_profile import (
    GameProfile,
    MODIFIER_CANONICAL,
    MODIFIER_KEYS,
    MOST_USED_KEYS,
)

logger = logging.getLogger(__name__)

# Mapa inverso de Shift para derivar la tecla base desde el resultado.
# (us-intl / altgr-intl: Shift+2 = @, Shift+- = _, etc.)
_SHIFT_REVERSE: dict = {
    "!": "1", "@": "2", "#": "3", "$": "4", "%": "5",
    "^": "6", "&": "7", "*": "8", "(": "9", ")": "0",
    "_": "-", "+": "=", "{": "[", "}": "]", "|": "\\",
    ":": ";", '"': "'", "<": ",", ">": ".", "?": "/",
    "~": "`",
}


class DemoRecorder:
    """Escucha clics y pulsaciones y crea templates + entradas en el perfil."""

    def __init__(
        self,
        capture: ScreenCapture,
        profile: GameProfile,
        templates_dir: str,
        template_size: int = 40,
        record_all_keys: bool = False,
        watched_keys: Optional[Set[str]] = None,
        min_interval: float = 0.25,
    ) -> None:
        self.capture = capture
        self.profile = profile
        self.templates_dir = os.path.abspath(templates_dir)
        self.template_size = template_size
        self.record_all_keys = record_all_keys
        if watched_keys is None:
            watched = MOST_USED_KEYS if not record_all_keys else None
        else:
            watched = watched_keys
        self.watched_keys: Optional[Set[str]] = {str(k).lower() for k in watched} if watched is not None else None
        self.min_interval = min_interval

        self._lock = Lock()
        self._running = False
        self._last_record = 0.0
        self._mouse_listener: Optional[mouse.Listener] = None
        self._key_listener: Optional[keyboard.Listener] = None
        # Modificadores actualmente mantenidos (shift, ctrl, alt, alt_gr).
        self._held_modifiers: Set[str] = set()

    # ------------------------------------------------------------------ #
    def start(self) -> None:
        if self._running:
            return
        os.makedirs(self.templates_dir, exist_ok=True)
        self._running = True
        self._held_modifiers.clear()
        self._mouse_listener = mouse.Listener(on_click=self._on_click)
        self._key_listener = keyboard.Listener(
            on_press=self._on_press,
            on_release=self._on_release,
        )
        self._mouse_listener.start()
        self._key_listener.start()
        logger.info("DemoRecorder iniciado. Clickea o pulsa teclas para grabar.")
        print("[i] F1/F10 detienen la grabacion.")

    def stop(self) -> None:
        if not self._running:
            return
        self._running = False
        for listener in (self._mouse_listener, self._key_listener):
            if listener is not None:
                try:
                    listener.stop()
                except Exception:
                    logger.exception("Error deteniendo listener")
        for listener in (self._mouse_listener, self._key_listener):
            if listener is not None:
                listener.join(timeout=2.0)
        logger.info("DemoRecorder detenido.")

    def is_running(self) -> bool:
        return self._running

    # ------------------------------------------------------------------ #
    # Callbacks de teclado
    # ------------------------------------------------------------------ #
    def _on_press(self, key) -> None:
        if not self._running:
            return
        key_name = self._key_name(key)
        if key_name is None:
            return

        # F1/F10 detienen la grabacion.
        if key_name in ("f1", "f10"):
            self._running = False
            print(f"[!] Grabacion detenida por {key_name.upper()}.")
            return

        # F2-F12 no se graban (F1/F10 ya tratados arriba).
        if key_name.startswith("f") and len(key_name) > 1 and key_name[1:].isdigit():
            return

        # Modificadores: solo rastrear, no grabar sueltos.
        if key_name in MODIFIER_KEYS:
            canonical = MODIFIER_CANONICAL.get(key_name, key_name)
            self._held_modifiers.add(canonical)
            return

        # Tecla regular: derivar tecla base y construir combo.
        modifiers = set(self._held_modifiers)  # snapshot
        base_key = self._derive_base_key(key, key_name, modifiers)

        # Gate whitelist: tecla base O resultado en la lista.
        if not self.record_all_keys and self.watched_keys is not None:
            base_lower = base_key.lower()
            result_lower = key_name.lower()
            if base_lower not in self.watched_keys and result_lower not in self.watched_keys:
                return

        # Construir string de combo.
        if modifiers:
            mod_str = "+".join(sorted(modifiers))
            stored_key = f"{mod_str}+{base_key}"
        else:
            stored_key = base_key

        mouse_pos = mouse.Controller().position
        x, y = int(mouse_pos[0]), int(mouse_pos[1])
        self._record(x, y, "keypress", stored_key)

    def _on_release(self, key) -> None:
        key_name = self._key_name(key)
        if key_name and key_name in MODIFIER_KEYS:
            canonical = MODIFIER_CANONICAL.get(key_name, key_name)
            self._held_modifiers.discard(canonical)

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    @staticmethod
    def _key_name(key) -> Optional[str]:
        if hasattr(key, "char") and key.char:
            return key.char
        name = getattr(key, "name", None)
        if name:
            return str(name)
        return None

    @staticmethod
    def _derive_base_key(key, key_name: str, modifiers: Set[str]) -> str:
        """Derive the base (unshifted) key from the pressed key.

        - Sin Shift: el char ya es la tecla base.
        - Con Shift: invertir (mayuscula->minuscula, simbolo->tecla fisica).
        - Ctrl/Alt no cambian el keysym, el char ya es la base.
        """
        if "shift" not in modifiers:
            return key_name
        if hasattr(key, "char") and key.char:
            char = key.char
            if char.isupper():
                return char.lower()
            if char in _SHIFT_REVERSE:
                return _SHIFT_REVERSE[char]
            return char
        return key_name

    # ------------------------------------------------------------------ #
    # Grabacion
    # ------------------------------------------------------------------ #
    def _on_click(self, x, y, button, pressed) -> None:
        if not (self._running and pressed):
            return
        btn_name = getattr(button, "name", None) or str(button)
        if btn_name in ("left", "Button.left"):
            action_type = "click_left"
        elif btn_name in ("right", "Button.right"):
            action_type = "click_right"
        else:
            return
        self._record(int(x), int(y), action_type, None)

    def _record(self, x: int, y: int, action_type: str, key: Optional[str]) -> None:
        with self._lock:
            now = time.time()
            if now - self._last_record < self.min_interval:
                return
            self._last_record = now

        frame, region = self.capture.grab_around(x, y, self.template_size)
        if frame is None or frame.size == 0:
            return

        filename = f"{uuid.uuid4().hex}.png"
        out_path = os.path.join(self.templates_dir, filename)
        cv2.imwrite(out_path, frame)

        rel_path = os.path.join("templates", filename).replace(os.sep, "/")
        # Offset real: posicion del clic dentro del recorte (no asume centro).
        offset = {"x": int(x - region["left"]), "y": int(y - region["top"])}
        action = GameProfile.new_action(
            template_path=rel_path,
            action_type=action_type,
            key=key,
            offset=offset,
            threshold=self.profile.default_threshold,
            cooldown=self.profile.default_cooldown,
            profile=self.profile.name,
        )
        with self._lock:
            self.profile.add_action(action)
            self.profile.save()

        print(f"[+] Grabado {action_type}{' ' + key if key else ''} -> {rel_path}")