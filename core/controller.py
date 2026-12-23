"""Control de entrada (raton y teclado) mediante ``pynput``."""

from __future__ import annotations

import logging
from typing import Optional, Union

from pynput import keyboard, mouse

logger = logging.getLogger(__name__)


KeyLike = Union[str, keyboard.Key]


class InputController:
    """Envoltorio seguro y simple sobre los controladores de pynput."""

    def __init__(self) -> None:
        self.mouse = mouse.Controller()
        self.keyboard = keyboard.Controller()

    # ---------------- Raton ---------------- #
    def move_to(self, x: int, y: int) -> None:
        self.mouse.position = (int(x), int(y))

    def move(self, dx: int, dy: int) -> None:
        self.mouse.move(int(dx), int(dy))

    def click(self, button: str = "left", count: int = 1) -> None:
        btn = {"left": mouse.Button.left, "right": mouse.Button.right,
               "middle": mouse.Button.middle}.get(button, mouse.Button.left)
        self.mouse.click(btn, count)

    # ---------------- Teclado ---------------- #
    def press(self, key: KeyLike) -> None:
        k = self._to_key(key)
        self.keyboard.press(k)
        self.keyboard.release(k)

    def key_down(self, key: KeyLike) -> None:
        self.keyboard.press(self._to_key(key))

    def key_up(self, key: KeyLike) -> None:
        self.keyboard.release(self._to_key(key))

    def press_chord(self, modifiers: list[str], key: KeyLike) -> None:
        """Pulsa una combinacion: mantener mods, pulsar tecla, soltar mods."""
        for mod in modifiers:
            self.key_down(mod)
        self.press(key)
        for mod in reversed(modifiers):
            self.key_up(mod)

    def type_text(self, text: str) -> None:
        self.keyboard.type(text)

    # ---------------- Interno ---------------- #
    @staticmethod
    def _to_key(key: KeyLike):
        if isinstance(key, str):
            if len(key) == 1:
                return key
            # Permite pasar nombres como "enter", "space" (no garantizado en todas las libs)
            try:
                return getattr(keyboard.Key, key.lower())
            except AttributeError:
                return key
        return key