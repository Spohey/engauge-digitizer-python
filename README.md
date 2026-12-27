# Engauge Digitizer Clone

A pure-Python desktop graph and plot digitizer built with **PyQt6** and **OpenCV**, designed around a layered **MVC + Command Pattern** architecture. It extracts numerical `(X, Y)` data from plot images using 3-point affine axis calibration, manual point placement, and HSV-based automatic curve tracing.

## Features

- **3-Point Axis Calibration (`P1`, `P2`, `P3`):** Computes an affine pixel-to-data transformation matrix supporting rotated or skewed scanned plots, with both **Linear** and **Log10** axis scales, singularity/non-positive validation, and support for dot/comma decimals (`2.5`, `2,5`) and scientific notation (`1e-8`, `1,5e+3`).
- **Image Rotation & 4-Point Perspective Deskew:** Rotate images 90° clockwise or counter-clockwise and rectify tilted or skewed plot photos via 4-point perspective transform (`Tools` menu), with non-destructive `Reset Image Transform` and a confirmation guard when existing annotations are present.
- **Manual & Auto-Trace Extraction:** Add curve points manually or sample a target curve color in HSV space (including circular red hue wrap-around, achromatic curve support, morphological noise filtering, and optional axis/grid line suppression).
- **Drag & Drop & Clipboard Image Paste (`Ctrl+V`):** Drop supported image files (`.png`, `.jpg`, `.jpeg`, `.webp`, `.bmp`, `.tif`, `.tiff`) onto the window/canvas or paste screenshots directly from the clipboard with `Ctrl+V` (without interfering with text inputs).
- **Interactive Canvas, Cursor Magnifier & Right-Click Delete:** Smooth zoom/pan, crosshair reticle, pixel-crisp `4x` cursor magnifier (loupe) in digitizing/deskew modes, draggable data points and `P1`/`P2`/`P3` markers in `Select/Pan` mode, and right-click context menu deletion (`Delete Point` / `Noktayı Sil`) on any curve point.
- **Points Table & `Sort by X`:** Live scrollable table displaying calibrated data coordinates (or pixel coordinates before calibration) for the active curve, with undoable `Sort by X` and `Delete Point` actions.
- **Keyboard Shortcuts & Pixel-Level Nudging:** Nudge selected data or calibration points by `1 px` (`Arrow` keys) or `5 px` (`Shift + Arrow`), delete with `Delete`/`Backspace`, and return to `Select/Pan` with `Esc`.
- **Full Undo / Redo (Command Pattern):** Reversible command history (`Ctrl+Z` / `Ctrl+Y`) covering point edits, bulk auto-trace additions, sorting, curve management, and calibration changes.
- **Project Persistence (`Save` / `Open Project`):** JSON project serialization with schema validation, unsaved-changes confirmation guards, and graceful handling of missing or moved image paths.
- **Light / Dark Theme & EN / TR Localization:** Instant live theme switching (Dark Slate / Light) and dictionary-based English/Turkish UI switching (no Qt Linguist `.ts`/`.qm` pipeline required), persisted via `QSettings`.
- **Multi-Format Data Export:** Export digitized curves to **CSV**, **JSON**, and multi-sheet **Excel (`.xlsx`)** workbooks.

## Keyboard Shortcuts

| Shortcut | Action |
| --- | --- |
| `Ctrl+N` | New Project |
| `Ctrl+O` | Open Image |
| `Ctrl+Shift+O` | Open Project |
| `Ctrl+S` | Save Project |
| `Ctrl+Shift+S` | Save Project As |
| `Ctrl+E` | Export as CSV |
| `Ctrl+Q` | Exit |
| `Ctrl+Z` | Undo |
| `Ctrl+Y` / `Ctrl+Shift+Z` | Redo |
| `Ctrl+V` | Paste image from clipboard |
| `1` | Select/Pan Mode |
| `2` | Calibrate Axes Mode |
| `3` | Add Point Mode |
| `4` | Auto-Trace Mode |
| `Arrow Keys` | Nudge selected point or `P1`/`P2`/`P3` marker by `1 px` |
| `Shift + Arrow Keys` | Nudge selected point or `P1`/`P2`/`P3` marker by `5 px` |
| `Delete` / `Backspace` | Delete selected curve point |
| `Esc` | Return to `Select/Pan` mode and clear selection |
| `Ctrl++` / `Ctrl+=` | Zoom In |
| `Ctrl+-` | Zoom Out |
| `Ctrl+0` | Zoom to Fit |
| `M` | Toggle Cursor Magnifier |
| `F1` | Usage Guide |

> **Mouse Controls:** Scroll wheel zooms toward the cursor; middle mouse button pans in any mode; right-clicking a curve point opens the `Delete Point` context menu.

## Project Structure

```text
.
├── config.py                         # App constants, palettes, defaults, shortcuts
├── main.py                           # Application entry point
├── requirements.txt                  # Python dependencies
├── controllers/
│   ├── __init__.py
│   └── app_controller.py             # MVC controller bridging UI and core/services
├── core/
│   ├── __init__.py
│   ├── commands.py                   # Command Pattern & CommandManager (Undo/Redo)
│   ├── exceptions.py                 # Custom exception hierarchy
│   ├── image_processing.py           # Unicode-safe OpenCV I/O, HSV masking, auto-trace
│   ├── math_engine.py                # 3-point affine & linear/log10 coordinate engine
│   └── models.py                     # UI-independent serializable dataclasses & enums
├── services/
│   ├── __init__.py
│   ├── export_service.py             # CSV, Excel (XLSX), and JSON export
│   ├── logger.py                     # Standard-library rotating file & console logger
│   └── project_service.py            # Project JSON persistence & schema validation
├── ui/
│   ├── __init__.py
│   ├── canvas.py                     # QGraphicsView canvas, markers, loupe, drag & drop
│   ├── formatting.py                 # Numeric and HSV formatting helpers
│   ├── i18n.py                       # Lightweight EN / TR dictionary translation module
│   ├── icons.py                      # Runtime QPainter vector icons
│   ├── main_window.py                # MainWindow, menus, toolbar, dock, status bar
│   ├── styles.py                     # Dark & Light QSS stylesheets and QSettings theme state
│   ├── dialogs/
│   │   ├── __init__.py
│   │   └── calibration_dialog.py     # P1/P2/P3 coordinate input dialog
│   └── widgets/
│       ├── __init__.py
│       ├── auto_trace_panel.py       # HSV color picker & tolerance controls
│       ├── calibration_panel.py      # Axes calibration status & scale selectors
│       ├── collapsible_section.py    # Collapsible side-panel section container
│       ├── curve_panel.py            # Curve list, visibility toggles, CRUD controls
│       └── data_table.py             # Active curve Points table, Sort by X, Delete Point
└── tests/
    ├── __init__.py
    ├── test_commands_and_services.py # Model, CommandManager, Project & Export tests
    ├── test_image_processing.py      # Unicode I/O, HSV wrap-around, auto-trace tests
    └── test_math_engine.py           # Linear, rotated, semi-log, log-log & error tests
```

## Installation & Running

### 1. Create and Activate a Virtual Environment

**Windows (PowerShell):**
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

**macOS / Linux:**
```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 2. Install Dependencies

```bash
pip install -r requirements.txt
```

### 3. Run the Application

```bash
python main.py
```

You can also open a plot image directly from the command line:

```bash
python main.py path/to/plot.png
```

### 4. Run the Test Suite

```bash
pytest -v
```
