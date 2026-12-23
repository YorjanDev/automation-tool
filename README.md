# Automation Framework

Framework modular en Python para automatización de escritorio en Linux basada en visión por computador (*template matching* con OpenCV) y aprendizaje por demostración humana (`record` / `run`).

## Stack

- **Python** 3.10–3.14
- **mss** (`10.0.0`): captura de pantalla en X11/XWayland y enumeración de monitores.
- **grim** *(opcional, binario del sistema)*: backend alternativo de captura en Wayland (formato PPM en memoria).
- **opencv-python** (`4.10.0.84`) + **numpy** (`2.0.2`): comparación visual (`cv2.matchTemplate` con `TM_CCOEFF_NORMED`).
- **pynput** (`1.7.7`): listeners globales de teclado/ratón e inyección de entrada.
- **pytest**: pruebas unitarias deterministas (sin servidor gráfico).

## Instalación (Ubuntu Linux)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install -r requirements-dev.txt  # para ejecutar pytest
cp config.example.json config.json
```

Si usas **Wayland**, instala `grim`:

```bash
sudo apt update && sudo apt install -y grim
```

## Uso

### 1. Grabar demostración (`--mode record`)

Captura recortes PNG alrededor del cursor al hacer clic o pulsar teclas permitidas y los guarda en `templates/` junto con `actions_log.json`:

```bash
python main.py --mode record --template-size 40
```

- Detener grabación: **F1**, **F10** o **Ctrl+C**.
- Opciones útiles: `--roi 1280,0,1920,1080`, `--monitor 2`, `--capture grim`, `--record-all-keys`.

### 2. Ejecutar automatización (`--mode run`)

Carga `config.json` (si existe, o `--config ruta.json`) y ejecuta acciones cuando la similitud supera `--threshold`:

```bash
python main.py --mode run --threshold 0.85 --interval 0.1
```

- **Kill-switch**: **F1** o **F10** alternan entre **ACTIVO** y **PAUSADO**; **Ctrl+C** detiene el proceso.
- **Límites de seguridad**: usa `--max-iterations N` o `--max-duration SEGUNDOS` para acotar ejecuciones.

## Advertencia: X11 vs Wayland

- **X11**: `mss` y `pynput` funcionan de forma nativa.
- **Wayland**:
  - `mss` suele fallar con `BadMatch` al capturar el root window; el framework cambia automáticamente a `grim` (o puedes forzar `--capture grim`).
  - `pynput` depende de las extensiones X11 `RECORD` y `XTEST` (vía XWayland). En sesiones Wayland puras, la captura global de teclas/ratón y la inyección de eventos **solo funcionan sobre ventanas XWayland**, no sobre ventanas nativas Wayland.

## Alcance y limitaciones

- La detección usa *template matching* exacto en escala de grises (`TM_CCOEFF_NORMED`): es sensible a cambios de resolución, escala, tema o transparencia.
- No incluye OCR, detección semántica ni soporte para Windows/macOS probado en este repositorio.

## Pruebas (`pytest`)

```bash
python -m pytest -v
```

Las pruebas unitarias cubren lógica pura y determinista (parseo/validación de configuración y ROI, persistencia atómica de `GameProfile`, matching sintético con `AutomationEngine` mockeado, parseo PPM de `grim` y utilidades de `DemoRecorder`).

**Fuera de cobertura en CI:** la captura real de pantalla (`mss` / `grim`) y los listeners/inyección reales de `pynput` quedan sin cobertura automatizada porque requieren un servidor gráfico activo (`DISPLAY` / `WAYLAND_DISPLAY`).

## Licencia

[MIT](LICENSE) — YorjanDev
