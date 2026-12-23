# AGENTS.md

Framework modular de automatizacion de escritorio basado en vision por computador
(template matching) + aprendizaje por demostracion humana. Linux X11/Wayland.

## Requisitos del entorno

- Python **3.10–3.14** (probado en 3.14.4 con ruedas del sistema).
- **X11 puro**: `mss` funciona directamente.
- **Wayland** (p. ej. niri + xwayland-satellite): `mss` falla con `BadMatch`
  en el root window de Xwayland → se usa **`grim`** (formato PPM, sin disco).
  Instalar `grim` para capturar en Wayland.
- `pynput` necesita X11 (XWayland sirve) para listeners (`RECORD`) e
  inyección (`XTEST`). En Wayland puro la inyección solo llega a ventanas X.
- No se usa Pillow (`ImageGrab`).

## Setup

```bash
cd automation_framework
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Dependencias exactas

Ver `requirements.txt`: `mss==10.0.0`, `opencv-python==4.10.0.84`,
`numpy==2.0.2`, `pynput==1.7.7`.

## Comandos

- Grabar demostracion: `python main.py --mode record`
  - Variantes: `--record-all-keys`, `--template-size 60`, `--monitor 2`,
    `--capture grim`, `--roi 1280,0,1920,1080`.
  - Detener: **F1** o **F10** (o Ctrl+C).
- Ejecutar bot: `python main.py --mode run`
  - Variantes: `--threshold 0.9`, `--interval 0.05`, `--profile default`,
    `--capture grim`, `--monitor 2`.
- Smoke de importacion: `python -c "import core.capture, core.controller, core.engine, profiles.game_profile, recorder.demo_recorder"`.
- Detener emergencia: teclas **F1** o **F10** (toggle en run) / Ctrl+C (salida).

## Estructura

- `core/capture.py`  -> `ScreenCapture` (auto-detecta mss o grim, BGR, gris, ROI, clamping).
- `core/controller.py` -> `InputController` (pynput mouse/keyboard, `press_chord` para combos).
- `core/engine.py`    -> `AutomationEngine` (hilo worker, kill-switch, matchTemplate, cooldowns).
- `recorder/demo_recorder.py` -> `DemoRecorder` (listeners, combos con modificadores, templates UUID, actions_log.json).
- `profiles/game_profile.py` -> `GameProfile` + `Action` + `MOST_USED_KEYS` + `MODIFIER_KEYS`.
- `templates/` almacena los recortes PNG; `actions_log.json` la base de datos.

## Teclas grabadas (MOST_USED_KEYS)

- Letras `a-z`, digitos `0-9`.
- `space`, `enter`, `tab`, `backspace`, `esc`, flechas.
- Modificadores: `shift`, `ctrl`, `alt`, `alt_gr` (solo en combos, no sueltos).
- Simbolos: `_`, `"`, `(`, `)` (requieren Shift u otra combinacion).
- **NO se graban**: `f1`–`f12`, `home`, `end`, `pageup`, `pagedown`,
  `delete`, `insert`, `print_screen`, `pause`, `scroll_lock`,
  y los simbolos `,` `.` `/` `;` `'` `\` `[` `]` `-` `=`.

## Combos de teclas

- El grabador rastrea modificadores en vivo (`XQueryPointer` via pynput).
- Se guarda el acorde: `"shift+2"`, `"ctrl+1"`, `"alt_gr+q"`, `"ctrl+shift+1"`.
- Gate whitelist: tecla base **o** resultado en `MOST_USED_KEYS`.
- Replay: `InputController.press_chord()` (mods abajo → tecla → mods arriba).
- F1–F12 nunca se graban (F1/F10 solo sirven para detener).

## Gotchas

- Coordenadas de clic = top-left del match + offset (posicion real del clic
  dentro del recorte, no asume centro).
- Si el template es mayor que el frame/ROI se ignora con warning (una vez).
- Ficheros de template faltantes se saltan con warning.
- Escritura del JSON es atomica (temp + os.replace); apta para hilos con Lock en recorder.
- `grab_around` recorta contra el monitor que contiene el punto (no el default),
  evitando templates de 1x1 px en monitores secundarios.
- En Wayland, `grim` captura la region indicada; usar `--roi` o `--monitor`
  para apuntar a la ventana del juego (rendimiento: ROI 600x400 ~12ms,
  monitor 1920x1080 ~26ms, pantalla completa ~48ms).