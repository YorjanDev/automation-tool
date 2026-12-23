"""Modelo de perfil de acciones aprendidas y persistencia en JSON."""

from __future__ import annotations

import json
import logging
import os
import tempfile
import time
import uuid
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


@dataclass
class Action:
    """Una accion individual aprendida durante la demostracion."""

    id: str
    template: str
    action_type: str
    key: Optional[str] = None
    offset: Dict[str, int] = field(default_factory=lambda: {"x": 0, "y": 0})
    threshold: float = 0.85
    cooldown: float = 1.0
    created_at: float = field(default_factory=time.time)
    profile: str = "default"


# Teclas que el grabador reconoce como modificadores (no se graban solas).
MODIFIER_KEYS: set = {"shift_l", "shift_r", "ctrl_l", "ctrl_r", "alt_l", "alt_r", "alt_gr"}

# Mapa de nombre pynput -> nombre canonico de modificador.
MODIFIER_CANONICAL: dict = {
    "shift_l": "shift", "shift_r": "shift",
    "ctrl_l": "ctrl", "ctrl_r": "ctrl",
    "alt_l": "alt", "alt_r": "alt",
    "alt_gr": "alt_gr",
}

# Teclas "mas usadas" para el modo grabacion.
# F1-F12, home/end/pageup/pagedown/delete/insert, print_screen/pause/scroll_lock
# y los simbolos , . / ; ' \ [ ] - = NO se graban (F1/F10 solo sirven para detener).
MOST_USED_KEYS: set = set()
MOST_USED_KEYS.update(chr(c) for c in range(ord("a"), ord("z") + 1))
MOST_USED_KEYS.update(str(d) for d in range(10))
MOST_USED_KEYS.update(
    [
        "space",
        "enter",
        "tab",
        "backspace",
        "esc",
        "shift",
        "ctrl",
        "alt",
        "alt_gr",
        "up",
        "down",
        "left",
        "right",
    ]
)
# Simbolos que si se mantienen (requieren Shift u otra combinacion).
MOST_USED_KEYS.update(["_", '"', "(", ")"])


class GameProfile:
    """Contenedor de acciones + ROI opcional, con persistencia atomica."""

    def __init__(self, path: str, name: str = "default") -> None:
        self.path = path
        self.name = name
        self.actions: List[Action] = []
        self.roi: Optional[Dict[str, int]] = None
        self.default_threshold: float = 0.85
        self.default_cooldown: float = 1.0

    # ------------------------------------------------------------------ #
    def load(self) -> None:
        if not os.path.exists(self.path):
            self.actions = []
            return
        try:
            with open(self.path, "r", encoding="utf-8") as fh:
                raw = json.load(fh)
        except (json.JSONDecodeError, OSError) as exc:
            logger.warning("No se pudo leer %s (%s); se inicia vacio", self.path, exc)
            self.actions = []
            return
        self.actions = []
        for entry in raw if isinstance(raw, list) else []:
            try:
                self.actions.append(Action(**entry))
            except TypeError as exc:
                logger.warning("Entrada invalida en %s: %s (%s)", self.path, entry, exc)

    def save(self) -> None:
        """Escritura atomica: temp + os.replace."""
        data = [asdict(a) for a in self.actions]
        directory = os.path.dirname(os.path.abspath(self.path)) or "."
        fd, tmp = tempfile.mkstemp(dir=directory, prefix=".actions_", suffix=".json")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(data, fh, indent=2, ensure_ascii=False)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp, self.path)
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)

    # ------------------------------------------------------------------ #
    def add_action(self, action: Action) -> None:
        self.actions.append(action)

    def remove_action(self, action_id: str) -> bool:
        before = len(self.actions)
        self.actions = [a for a in self.actions if a.id != action_id]
        return len(self.actions) < before

    def actions_for(self, profile_name: Optional[str] = None) -> List[Action]:
        if profile_name is None:
            return list(self.actions)
        return [a for a in self.actions if a.profile == profile_name]

    @staticmethod
    def new_action(
        template_path: str,
        action_type: str,
        key: Optional[str] = None,
        offset: Optional[Dict[str, int]] = None,
        threshold: float = 0.85,
        cooldown: float = 1.0,
        profile: str = "default",
    ) -> Action:
        return Action(
            id=uuid.uuid4().hex,
            template=template_path,
            action_type=action_type,
            key=key,
            offset=offset or {"x": 0, "y": 0},
            threshold=threshold,
            cooldown=cooldown,
            profile=profile,
        )

    def to_dict_list(self) -> List[Dict[str, Any]]:
        return [asdict(a) for a in self.actions]