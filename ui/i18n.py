"""Lightweight English / Turkish (EN / TR) translation module with QSettings persistence."""

from __future__ import annotations

from enum import Enum

from PyQt6.QtCore import QSettings


class Language(str, Enum):
    """Supported UI languages."""

    EN = "en"
    TR = "tr"


_SETTINGS_ORG = "EngaugeDigitizer"
_SETTINGS_APP = "EngaugeDigitizerClone"
_SETTINGS_LANGUAGE_KEY = "ui/language"

_TRANSLATIONS: dict[Language, dict[str, str]] = {
    Language.EN: {
        # Menus
        "menu.file": "&File",
        "menu.edit": "&Edit",
        "menu.view": "&View",
        "menu.tools": "&Tools",
        "menu.export": "E&xport",
        "menu.help": "&Help",
        "menu.language": "Language",
        # File actions
        "action.new_project": "New Project",
        "action.open_image": "Open Image",
        "action.open_image.tip": "Open a plot image",
        "action.open_project": "Open Project...",
        "action.save_project": "Save Project",
        "action.save_project.tip": "Save the project",
        "action.save_project_as": "Save Project As...",
        "action.exit": "Exit",
        # Edit actions
        "action.undo": "Undo",
        "action.redo": "Redo",
        "action.undo_desc": "Undo {desc}",
        "action.redo_desc": "Redo {desc}",
        "action.delete_point": "Delete Selected Point",
        "action.paste_image": "Paste Image",
        "action.paste_image.tip": "Paste an image from the clipboard",
        # View actions
        "action.zoom_in": "Zoom In",
        "action.zoom_out": "Zoom Out",
        "action.zoom_fit": "Zoom to Fit",
        "action.show_magnifier": "Show Magnifier",
        "action.show_magnifier.tip": "Show zoomed cursor magnifier in digitizing modes",
        "action.dark_mode": "Dark Mode",
        "action.dark_mode.tip": "Toggle between Dark and Light themes",
        "action.switch_light": "Switch to Light Mode",
        "action.switch_dark": "Switch to Dark Mode",
        "action.toolbar": "Toolbar",
        "action.side_panel": "Side Panel",
        "action.language.en": "English (EN)",
        "action.language.tr": "Türkçe (TR)",
        "action.lang_button.tip": "Switch language (EN / TR)",
        # Mode & tool actions
        "mode.select_pan": "Select/Pan",
        "mode.calibrate_axes": "Calibrate Axes",
        "mode.add_point": "Add Point",
        "mode.auto_trace": "Auto-Trace",
        "mode.perspective_deskew": "Perspective Deskew",
        "action.clear_calibration": "Clear Calibration",
        "action.rotate_cw": "Rotate 90\u00b0 CW",
        "action.rotate_ccw": "Rotate 90\u00b0 CCW",
        "action.deskew": "4-Point Perspective Deskew",
        "action.deskew.tip": "Click 4 corners on the plot to rectify perspective",
        "action.reset_transform": "Reset Image Transform",
        # Export actions
        "action.export": "Export",
        "action.export_csv": "Export as CSV...",
        "action.export_xlsx": "Export as Excel (XLSX)...",
        "action.export_json": "Export as JSON...",
        # Help actions
        "action.usage_guide": "Usage Guide",
        "action.about": "About",
        # Side panel sections
        "section.curves": "Curves",
        "section.auto_trace": "Auto-Trace Settings",
        "section.calibration": "Calibration Status",
        "section.points": "Points",
        "section.collapse": "Collapse",
        "section.expand": "Expand",
        # Curve panel
        "curves.add": "Add",
        "curves.rename": "Rename",
        "curves.delete": "Delete",
        "curves.pts": "{count} pts",
        "curves.hide": "Hide curve",
        "curves.show": "Show curve",
        # Auto-trace panel
        "trace.pick_color": "Pick Color",
        "trace.pick_color.tip": "Click on the target curve in the image to sample its color",
        "trace.hue_tol": "Hue Tolerance",
        "trace.sat_tol": "Sat Tolerance",
        "trace.val_tol": "Val Tolerance",
        "trace.sample_step": "Sample Step (px)",
        "trace.suppress_grid": "Suppress Grid/Axes",
        "trace.run": "Run Auto-Trace",
        "trace.run.tip_pick": "Pick a curve color first",
        "trace.run.tip_ready": "Trace the picked curve color into the active curve",
        # Calibration panel
        "cal.axes_state": "Axes State",
        "cal.calibrated": "\u2713 Calibrated",
        "cal.not_calibrated": "Not Calibrated",
        "cal.ref_points": "Reference Points",
        "cal.x_scale": "X Scale",
        "cal.y_scale": "Y Scale",
        "scale.linear": "Linear",
        "scale.log10": "Log10",
        # Points table
        "points.sort_x": "Sort by X",
        "points.sort_x.tip": "Sort active curve points by ascending X coordinate (Undoable)",
        "points.delete": "Delete Point",
        "points.delete_context": "Delete Point",
        "points.delete.tip": "Delete the selected point (Undoable)",
        "points.count_one": "1 point",
        "points.count_many": "{count} points",
        "points.no_curve": "No active curve",
        # Canvas overlays
        "canvas.empty_hint": "Open or drop an image to start digitizing\n(File \u2192 Open Image or Ctrl+O)",
        "canvas.drop_hint": "Drop image to open",
        # Status bar
        "status.mode": "Mode: {mode}",
        "status.cursor": "Cursor: {x}, {y} px",
        "status.cursor_empty": "Cursor: {placeholder}",
        "status.data": "Data: x = {x}, y = {y}",
        "status.data_empty": "Data: {placeholder}",
        "status.zoom": "Zoom: {pct}%",
        "status.active_curve": "Active Curve: {count} pts",
        "status.active_curve_empty": "Active Curve: {placeholder}",
        "status.select_point_to_delete": "Select a point on the canvas or in the Points table to delete it.",
        "status.theme_dark": "Switched to Dark Mode.",
        "status.theme_light": "Switched to Light Mode.",
        "status.lang_changed": "Language switched to English.",
        "status.clipboard_empty": "No image found in clipboard.",
        "status.clipboard_pasted": "Image pasted from clipboard. Click P1, P2, P3 to calibrate the axes.",
        "status.deskew_prompt": "Click 4 corners of the plot to apply perspective deskew (Esc to cancel).",
        "dialog.transform_warn.title": "Transform Image",
        "dialog.transform_warn.body": (
            "Transforming or resetting the image will clear existing calibration "
            "and digitized points so coordinates stay aligned.\n\nContinue?"
        ),
        # Dialogs
        "dialog.cal.title": "Calibration Point",
        "dialog.cal.pixel_pos": "Pixel position: ({x}, {y})",
        "dialog.cal.replace": "{id} (replace)",
        "dialog.cal.ref_point": "Reference point",
        "dialog.cal.data_x": "Data X ({scale})",
        "dialog.cal.data_y": "Data Y ({scale})",
        "dialog.cal.placeholder_log": "> 0",
        "dialog.cal.placeholder_lin": "e.g. 0",
        "dialog.cal.hint": (
            "Tip: P1 = origin, P2 = a point on the X axis, P3 = a point on the Y axis.\n"
            "The three points must not lie on a straight line."
        ),
        "dialog.cal.err_number": "Data {axis} must be a number.",
        "dialog.cal.err_finite": "Data {axis} must be a finite number.",
        "dialog.cal.err_log": "Data {axis} must be greater than 0 on a Log10 axis.",
        "dialog.rename.title": "Rename Curve",
        "dialog.rename.prompt": "Curve name:",
        "dialog.delete_curve.title": "Delete Curve",
        "dialog.delete_curve.body": (
            "Delete curve '{name}' and its {count} point(s)?\n"
            "You can undo this action."
        ),
        "dialog.unsaved.title": "Unsaved Changes",
        "dialog.unsaved.body": "The current project has unsaved changes. Save them first?",
        "dialog.open_image.title": "Open Image",
        "dialog.open_project.title": "Open Project",
        "dialog.save_project.title": "Save Project As",
        "dialog.export.title": "Export Data",
        "dialog.guide.title": "Usage Guide",
        "dialog.guide.body": (
            "1. File \u2192 Open Image (or drag & drop) to load a plot (PNG, JPG, BMP, TIFF, WebP).\n"
            "2. Calibrate Axes (2): click three reference points and enter their data values.\n"
            "    P1 = origin, P2 = a point on the X axis, P3 = a point on the Y axis.\n"
            "3. Add Point (3): click on the curve to digitize points into the active curve.\n"
            "4. Auto-Trace (4): click the curve to pick its color, then 'Run Auto-Trace'.\n"
            "5. Select/Pan (1): drag points or P1/P2/P3 markers, or nudge with Arrow / Shift+Arrow.\n"
            "    Press Delete/Backspace to remove the selected point, or Esc to cancel.\n"
            "6. Export your data as CSV, Excel, or JSON.\n\n"
            "Mouse wheel zooms; middle mouse button pans in any mode."
        ),
        "dialog.about.title": "About",
        "dialog.about.body": (
            "<b>{title}</b><br>"
            "A pure-Python plot digitizer built with PyQt6, OpenCV, NumPy, and pandas.<br><br>"
            "Extract numeric data from images of graphs via 3-point axis calibration, "
            "manual point picking, and HSV-based auto-tracing."
        ),
    },
    Language.TR: {
        # Menus
        "menu.file": "&Dosya",
        "menu.edit": "D&üzen",
        "menu.view": "&Görünüm",
        "menu.tools": "&Araçlar",
        "menu.export": "D&ışa Aktar",
        "menu.help": "&Yardım",
        "menu.language": "Dil",
        # File actions
        "action.new_project": "Yeni Proje",
        "action.open_image": "Görsel Aç",
        "action.open_image.tip": "Grafik görseli aç",
        "action.open_project": "Proje Aç...",
        "action.save_project": "Projeyi Kaydet",
        "action.save_project.tip": "Projeyi kaydet",
        "action.save_project_as": "Farklı Kaydet...",
        "action.exit": "Çıkış",
        # Edit actions
        "action.undo": "Geri Al",
        "action.redo": "Yinele",
        "action.undo_desc": "Geri Al: {desc}",
        "action.redo_desc": "Yinele: {desc}",
        "action.delete_point": "Seçili Noktayı Sil",
        "action.paste_image": "Görsel Yapıştır",
        "action.paste_image.tip": "Panodan görsel yapıştır",
        # View actions
        "action.zoom_in": "Yakınlaştır",
        "action.zoom_out": "Uzaklaştır",
        "action.zoom_fit": "Ekrana Sığdır",
        "action.show_magnifier": "Büyüteci Göster",
        "action.show_magnifier.tip": "Sayılaştırma modlarında imleç büyütecini göster",
        "action.dark_mode": "Koyu Tema",
        "action.dark_mode.tip": "Koyu ve Açık tema arasında geçiş yap",
        "action.switch_light": "Açık Temaya Geç",
        "action.switch_dark": "Koyu Temaya Geç",
        "action.toolbar": "Araç Çubuğu",
        "action.side_panel": "Yan Panel",
        "action.language.en": "English (EN)",
        "action.language.tr": "Türkçe (TR)",
        "action.lang_button.tip": "Dil değiştir (EN / TR)",
        # Mode & tool actions
        "mode.select_pan": "Seç/Kaydır",
        "mode.calibrate_axes": "Eksen Kalibre Et",
        "mode.add_point": "Nokta Ekle",
        "mode.auto_trace": "Otomatik İzle",
        "mode.perspective_deskew": "Perspektif Düzeltme",
        "action.clear_calibration": "Kalibrasyonu Temizle",
        "action.rotate_cw": "90\u00b0 Saat Yönünde Döndür",
        "action.rotate_ccw": "90\u00b0 Saat Yönü Tersine Döndür",
        "action.deskew": "4 Nokta Perspektif Düzeltme",
        "action.deskew.tip": "Perspektifi düzeltmek için grafik üzerinde 4 köşe seçin",
        "action.reset_transform": "Görsel Dönüşümünü Sıfırla",
        # Export actions
        "action.export": "Dışa Aktar",
        "action.export_csv": "CSV Olarak Dışa Aktar...",
        "action.export_xlsx": "Excel (XLSX) Olarak Dışa Aktar...",
        "action.export_json": "JSON Olarak Dışa Aktar...",
        # Help actions
        "action.usage_guide": "Kullanım Kılavuzu",
        "action.about": "Hakkında",
        # Side panel sections
        "section.curves": "Eğriler",
        "section.auto_trace": "Otomatik İzleme",
        "section.calibration": "Kalibrasyon Durumu",
        "section.points": "Noktalar",
        "section.collapse": "Daralt",
        "section.expand": "Genişlet",
        # Curve panel
        "curves.add": "Ekle",
        "curves.rename": "Ad Değiştir",
        "curves.delete": "Sil",
        "curves.pts": "{count} nkt",
        "curves.hide": "Eğriyi gizle",
        "curves.show": "Eğriyi göster",
        # Auto-trace panel
        "trace.pick_color": "Renk Seç",
        "trace.pick_color.tip": "Rengini örneklemek için görseldeki hedef eğriye tıklayın",
        "trace.hue_tol": "Ton Toleransı",
        "trace.sat_tol": "Doygunluk Toleransı",
        "trace.val_tol": "Parlaklık Toleransı",
        "trace.sample_step": "Örnekleme Adımı (px)",
        "trace.suppress_grid": "Izgara/Eksen Bastır",
        "trace.run": "Otomatik İzle",
        "trace.run.tip_pick": "Önce bir eğri rengi seçin",
        "trace.run.tip_ready": "Seçilen renkteki eğriyi aktif eğriye aktar",
        # Calibration panel
        "cal.axes_state": "Eksen Durumu",
        "cal.calibrated": "\u2713 Kalibre Edildi",
        "cal.not_calibrated": "Kalibre Edilmedi",
        "cal.ref_points": "Referans Noktaları",
        "cal.x_scale": "X Ölçeği",
        "cal.y_scale": "Y Ölçeği",
        "scale.linear": "Lineer",
        "scale.log10": "Log10",
        # Points table
        "points.sort_x": "X'e Göre Sırala",
        "points.sort_x.tip": "Aktif eğri noktalarını X değerine göre artan sırala (Geri alınabilir)",
        "points.delete": "Nokta Sil",
        "points.delete_context": "Noktayı Sil",
        "points.delete.tip": "Seçili noktayı sil (Geri alınabilir)",
        "points.count_one": "1 nokta",
        "points.count_many": "{count} nokta",
        "points.no_curve": "Aktif eğri yok",
        # Canvas overlays
        "canvas.empty_hint": "Başlamak için görsel açın veya sürükleyip bırakın\n(Dosya \u2192 Görsel Aç veya Ctrl+O)",
        "canvas.drop_hint": "Açmak için görseli bırakın",
        # Status bar
        "status.mode": "Mod: {mode}",
        "status.cursor": "İmleç: {x}, {y} px",
        "status.cursor_empty": "İmleç: {placeholder}",
        "status.data": "Veri: x = {x}, y = {y}",
        "status.data_empty": "Veri: {placeholder}",
        "status.zoom": "Yakınlaştırma: %{pct}",
        "status.active_curve": "Aktif Eğri: {count} nkt",
        "status.active_curve_empty": "Aktif Eğri: {placeholder}",
        "status.select_point_to_delete": "Silmek için canvas veya Noktalar tablosundan bir nokta seçin.",
        "status.theme_dark": "Koyu Tema etkinleştirildi.",
        "status.theme_light": "Açık Tema etkinleştirildi.",
        "status.lang_changed": "Dil Türkçe olarak değiştirildi.",
        "status.clipboard_empty": "Panoda görsel bulunamadı.",
        "status.clipboard_pasted": "Görsel panodan yapıştırıldı. Eksenleri kalibre etmek için P1, P2, P3 noktalarına tıklayın.",
        "status.deskew_prompt": "Perspektif düzeltmek için grafiğin 4 köşesine tıklayın (İptal için Esc).",
        "dialog.transform_warn.title": "Görseli Dönüştür",
        "dialog.transform_warn.body": (
            "Görseli döndürmek, perspektif düzeltmek veya sıfırlamak mevcut kalibrasyon "
            "ve veri noktalarını temizleyecektir.\n\nDevam edilsin mi?"
        ),
        # Dialogs
        "dialog.cal.title": "Kalibrasyon Noktası",
        "dialog.cal.pixel_pos": "Piksel konumu: ({x}, {y})",
        "dialog.cal.replace": "{id} (değiştir)",
        "dialog.cal.ref_point": "Referans noktası",
        "dialog.cal.data_x": "Veri X ({scale})",
        "dialog.cal.data_y": "Veri Y ({scale})",
        "dialog.cal.placeholder_log": "> 0",
        "dialog.cal.placeholder_lin": "ör. 0",
        "dialog.cal.hint": (
            "İpucu: P1 = orijin, P2 = X ekseni üzerinde bir nokta, P3 = Y ekseni üzerinde bir nokta.\n"
            "Üç nokta aynı doğru üzerinde olmamalıdır."
        ),
        "dialog.cal.err_number": "Veri {axis} sayısal bir değer olmalıdır.",
        "dialog.cal.err_finite": "Veri {axis} sonlu bir sayı olmalıdır.",
        "dialog.cal.err_log": "Log10 ekseninde Veri {axis} değeri 0'dan büyük olmalıdır.",
        "dialog.rename.title": "Eğriyi Yeniden Adlandır",
        "dialog.rename.prompt": "Eğri adı:",
        "dialog.delete_curve.title": "Eğriyi Sil",
        "dialog.delete_curve.body": (
            "'{name}' eğrisi ve içindeki {count} nokta silinsin mi?\n"
            "Bu işlem geri alınabilir."
        ),
        "dialog.unsaved.title": "Kaydedilmemiş Değişiklikler",
        "dialog.unsaved.body": "Mevcut projede kaydedilmemiş değişiklikler var. Önce kaydedilsin mi?",
        "dialog.open_image.title": "Görsel Aç",
        "dialog.open_project.title": "Proje Aç",
        "dialog.save_project.title": "Projeyi Farklı Kaydet",
        "dialog.export.title": "Veriyi Dışa Aktar",
        "dialog.guide.title": "Kullanım Kılavuzu",
        "dialog.guide.body": (
            "1. Dosya \u2192 Görsel Aç (veya sürükle-bırak) ile grafik yükleyin (PNG, JPG, BMP, TIFF, WebP).\n"
            "2. Eksen Kalibre Et (2): üç referans noktasına tıklayıp veri değerlerini girin.\n"
            "    P1 = orijin, P2 = X ekseni noktası, P3 = Y ekseni noktası.\n"
            "3. Nokta Ekle (3): aktif eğriye nokta eklemek için eğri üzerine tıklayın.\n"
            "4. Otomatik İzle (4): eğri rengini seçmek için tıklayın, ardından 'Otomatik İzle'ye basın.\n"
            "5. Seç/Kaydır (1): noktaları veya P1/P2/P3 işaretçilerini sürükleyin ya da ok / Shift+ok ile kaydırın.\n"
            "    Seçili noktayı silmek için Delete/Backspace, iptal için Esc kullanın.\n"
            "6. Verilerinizi CSV, Excel veya JSON olarak dışa aktarın.\n\n"
            "Fare tekerleği yakınlaştırır; orta fare tuşu her modda kaydırır."
        ),
        "dialog.about.title": "Hakkında",
        "dialog.about.body": (
            "<b>{title}</b><br>"
            "PyQt6, OpenCV, NumPy ve pandas ile geliştirilmiş saf Python grafik sayısallaştırıcı.<br><br>"
            "3 noktalı eksen kalibrasyonu, manuel nokta seçimi ve HSV tabanlı otomatik izleme ile "
            "grafik görsellerinden sayısal veri çıkarın."
        ),
    },
}

_active_language: Language = Language.EN


def current_language() -> Language:
    """Return the currently active UI Language."""
    return _active_language


def set_language(language: Language) -> None:
    """Set the active UI language."""
    global _active_language
    _active_language = language


def load_saved_language(settings: QSettings | None = None) -> Language:
    """Load the persisted language preference from QSettings (defaults to EN)."""
    store = settings if settings is not None else QSettings(_SETTINGS_ORG, _SETTINGS_APP)
    raw = str(store.value(_SETTINGS_LANGUAGE_KEY, Language.EN.value)).lower()
    try:
        return Language(raw)
    except ValueError:
        return Language.EN


def save_language(language: Language, settings: QSettings | None = None) -> None:
    """Persist the chosen language preference in QSettings."""
    store = settings if settings is not None else QSettings(_SETTINGS_ORG, _SETTINGS_APP)
    store.setValue(_SETTINGS_LANGUAGE_KEY, language.value)
    store.sync()


def tr(key: str, **kwargs: object) -> str:
    """Look up a translated string for ``key`` in the active language."""
    table = _TRANSLATIONS.get(_active_language, _TRANSLATIONS[Language.EN])
    text = table.get(key) or _TRANSLATIONS[Language.EN].get(key, key)
    if kwargs:
        return text.format(**kwargs)
    return text
