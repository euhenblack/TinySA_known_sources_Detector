"""SpectrumQC PyQt5 Desktop Application for tinySA / tinySA Ultra."""
from __future__ import annotations

import base64
from datetime import datetime
import json
from pathlib import Path
import platform
import sys
import threading
import time
import traceback
from typing import Any, Callable, Dict, List, Optional, Tuple

from PyQt5.QtCore import QByteArray, QObject, QPoint, QRect, QRectF, QSize, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import (
    QBrush,
    QColor,
    QFont,
    QFontDatabase,
    QFontMetrics,
    QKeySequence,
    QPainter,
    QPainterPath,
    QPen,
)
from PyQt5.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QShortcut,
    QSizePolicy,
    QSpinBox,
    QSplitter,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from config_models import (
    AppConfig,
    AsyncCsvConfig,
    BandProfile,
    QcLimits,
    load_config,
    save_config,
    validate_band_profile,
    validate_csv_config,
)
from csv_writer import AsyncCsvWriter
from exporters import export_anomalies_csv, export_anomalies_excel, export_anomalies_pdf
from help_dialog import HelpDialog
from scanner_worker import BaseNoiseCalibrationWorker, TinySAScannerWorker, find_tinysa_port
from translations import SUPPORTED_LANGUAGES, format_alerts, tr

CONFIG_PATH = Path("spectrum_qc_config.json")
UI_STATE_PATH = Path("spectrum_qc_ui_state.json")
ERROR_LOG_PATH = Path("spectrum_qc_errors.log")

DARK_QSS = """
QMainWindow, QWidget, QDialog { background-color: #07090E; color: #F1F5F9; font-family: 'IBM Plex Sans', 'Segoe UI', 'Ubuntu', 'DejaVu Sans', 'Helvetica Neue', sans-serif; font-size: 13px; }
QTabWidget::pane { border: 1px solid #1E293B; background: #0B0E17; }
QTabBar::tab { background: #0F141D; color: #94A3B8; padding: 8px 18px; border: 1px solid #1E293B; }
QTabBar::tab:selected { background: #162032; color: #06B6D4; border-bottom: 2px solid #06B6D4; }
QTableWidget { background: #0B0E17; gridline-color: #1E293B; border: 1px solid #1E293B; }
QListWidget { background: #07090E; border: 1px solid #1E293B; outline: none; }
QListWidget::item { border-bottom: 1px solid #1E293B; padding: 0px; }
QListWidget::item:hover { background: #0F172A; }
QListWidget::item:selected { background: #162032; border-left: 2px solid #06B6D4; }
QHeaderView::section { background: #111827; color: #94A3B8; padding: 6px; border: 1px solid #1E293B; font-weight: 600; }
QLineEdit, QComboBox, QSpinBox { background: #111827; border: 1px solid #334155; padding: 5px 8px; border-radius: 4px; color: #F8FAFC; }
QPlainTextEdit { background: #070A12; border: 1px solid #334155; border-radius: 4px; color: #E2E8F0; padding: 6px; }
QPushButton { background: #1E293B; border: 1px solid #334155; padding: 6px 14px; border-radius: 4px; color: #F8FAFC; font-weight: 600; }
QPushButton:hover { background: #334155; }
QPushButton:disabled { background: #0F172A; color: #475569; border-color: #1E293B; }
QPushButton#PrimaryBtn { background: #06B6D4; color: #041016; border: none; }
QPushButton#PrimaryBtn:hover { background: #22D3EE; }
QPushButton#HelpBtn { background: #0E2A35; color: #67E8F9; border: 1px solid #0E7490; }
QPushButton#HelpBtn:hover { background: #154052; border-color: #22D3EE; }
QPushButton#ZoomBtn { background: #111827; border: 1px solid #334155; padding: 3px 10px; font-size: 12px; }
QPushButton#ZoomBtn:hover { background: #1E293B; border-color: #06B6D4; }
QPushButton#ResetZoomBtn { background: #2B2110; color: #FCD34D; border: 1px solid #B45309; padding: 3px 10px; font-size: 12px; }
QPushButton#ResetZoomBtn:hover { background: #3B2D14; border-color: #F59E0B; }
QPushButton#ResetZoomBtn:disabled { background: #0F172A; color: #475569; border-color: #1E293B; }
QPushButton#LinkBtn { background: transparent; border: none; color: #22D3EE; padding: 2px 6px; font-size: 12px; }
QPushButton#LinkBtn:hover { color: #67E8F9; text-decoration: underline; }
QGroupBox { border: 1px solid #1E293B; margin-top: 12px; padding-top: 10px; font-weight: 600; color: #CBD5E1; }
QSplitter::handle { background-color: #1E293B; }
QSplitter::handle:horizontal { width: 6px; margin: 2px 1px; border-radius: 2px; }
QSplitter::handle:vertical { height: 6px; margin: 1px 2px; border-radius: 2px; }
QSplitter::handle:hover { background-color: #06B6D4; }
QToolTip { background-color: #0F172A; color: #F1F5F9; border: 1px solid #06B6D4; padding: 6px 8px; border-radius: 4px; font-size: 12px; }
"""


def _sys_font(size_pt: float, weight: int = QFont.Normal, mono: bool = False) -> QFont:
    """Return a cross-platform system UI or monospace font using float point sizes safely."""
    font = QFontDatabase.systemFont(QFontDatabase.FixedFont if mono else QFontDatabase.GeneralFont)
    font.setPointSizeF(float(size_pt))
    font.setWeight(weight)
    return font


class ErrorReportDialog(QDialog):
    """Modal error dialog that displays exception details without crashing the application."""

    def __init__(
        self,
        exc_type_name: str,
        exc_msg: str,
        tb_text: str,
        context: str = "",
        lang: str = "uk",
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._lang = lang if lang in ("uk", "en") else "uk"
        self._full_report = tb_text
        self.setWindowTitle(tr(self._lang, "err_dlg_title"))
        self.resize(680, 440)
        self.setModal(True)

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(10)

        header = QLabel(tr(self._lang, "err_dlg_header"))
        header.setWordWrap(True)
        header.setStyleSheet("font-size: 14px; font-weight: 700; color: #FCA5A5;")
        root.addWidget(header)

        if context:
            ctx_lbl = QLabel(tr(self._lang, "err_dlg_context", context=context))
            ctx_lbl.setWordWrap(True)
            ctx_lbl.setStyleSheet("font-size: 12px; color: #CBD5E1;")
            root.addWidget(ctx_lbl)

        summary = QLabel(f"{exc_type_name}: {exc_msg}" if exc_msg else exc_type_name)
        summary.setWordWrap(True)
        summary.setTextInteractionFlags(Qt.TextSelectableByMouse)
        summary.setStyleSheet(
            "background: #230F15; border: 1px solid #991B1B; border-radius: 4px; "
            "padding: 8px 10px; color: #FECACA; font-weight: 600;"
        )
        root.addWidget(summary)

        self.details_edit = QPlainTextEdit()
        self.details_edit.setReadOnly(True)
        self.details_edit.setPlainText(tb_text)
        self.details_edit.setFont(_sys_font(9.0, mono=True))
        root.addWidget(self.details_edit, 1)

        log_note = QLabel(tr(self._lang, "err_dlg_log_note", path=str(ERROR_LOG_PATH.resolve())))
        log_note.setWordWrap(True)
        log_note.setStyleSheet("font-size: 11px; color: #94A3B8;")
        root.addWidget(log_note)

        btn_row = QHBoxLayout()
        self.copy_btn = QPushButton(tr(self._lang, "err_dlg_copy"))
        self.copy_btn.clicked.connect(self._copy_details)
        continue_btn = QPushButton(tr(self._lang, "err_dlg_continue"))
        continue_btn.setObjectName("PrimaryBtn")
        continue_btn.clicked.connect(self.accept)
        btn_row.addWidget(self.copy_btn)
        btn_row.addStretch(1)
        btn_row.addWidget(continue_btn)
        root.addLayout(btn_row)

    def _copy_details(self) -> None:
        cb = QApplication.clipboard()
        if cb is not None:
            cb.setText(self._full_report)
            self.copy_btn.setText(tr(self._lang, "err_dlg_copied"))


class _ErrorBridge(QObject):
    """Marshals exceptions from any thread safely onto the Qt GUI thread."""

    error_raised = pyqtSignal(str, str, str, str)

    def __init__(self, lang_getter: Callable[[], str]) -> None:
        super().__init__()
        self._lang_getter = lang_getter
        self.error_raised.connect(self._show_dialog)

    def _show_dialog(self, exc_type_name: str, exc_msg: str, tb_text: str, context: str) -> None:
        _display_error_dialog(exc_type_name, exc_msg, tb_text, context, self._lang_getter())


_error_lock = threading.Lock()
_error_dialog_open = False
_recent_error_times: Dict[str, float] = {}
_error_bridge: Optional[_ErrorBridge] = None
_lang_getter: Callable[[], str] = lambda: "uk"


def _append_error_log(report_text: str) -> None:
    try:
        with ERROR_LOG_PATH.open("a", encoding="utf-8") as fh:
            fh.write(report_text)
            if not report_text.endswith("\n"):
                fh.write("\n")
            fh.write("-" * 72 + "\n")
    except Exception:
        pass


def _display_error_dialog(
    exc_type_name: str,
    exc_msg: str,
    tb_text: str,
    context: str,
    lang: str,
    parent: Optional[QWidget] = None,
) -> None:
    global _error_dialog_open
    with _error_lock:
        if _error_dialog_open:
            return
        _error_dialog_open = True
    try:
        active_parent = parent if parent is not None else QApplication.activeWindow()
        dlg = ErrorReportDialog(exc_type_name, exc_msg, tb_text, context=context, lang=lang, parent=active_parent)
        dlg.exec_()
    except Exception:
        try:
            QMessageBox.critical(None, tr(lang, "err_dlg_title"), f"{exc_type_name}: {exc_msg}")
        except Exception:
            pass
    finally:
        with _error_lock:
            _error_dialog_open = False


def report_exception(
    exc_type: Any,
    exc_value: Any,
    exc_tb: Any,
    context: str = "",
    parent: Optional[QWidget] = None,
) -> None:
    """Log any Python exception to file + stderr and present an error dialog instead of crashing."""
    if exc_type is None or issubclass(exc_type, KeyboardInterrupt):
        return

    exc_type_name = getattr(exc_type, "__name__", str(exc_type))
    exc_msg = str(exc_value) if exc_value is not None else ""
    tb_lines = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    header = (
        f"[{timestamp}] {exc_type_name}: {exc_msg}\n"
        f"Context: {context or 'N/A'}\n"
        f"System: {platform.system()} {platform.release()} | Python {platform.python_version()}\n"
    )
    full_report = f"{header}{tb_lines}"

    try:
        sys.stderr.write(full_report + "\n")
    except Exception:
        pass
    _append_error_log(full_report)

    # Deduplicate rapid repeats of the same exception (e.g. inside paintEvent) for 3 seconds
    fingerprint = f"{exc_type_name}|{exc_msg}|{tb_lines.splitlines()[-2] if len(tb_lines.splitlines()) >= 2 else ''}"
    now = time.monotonic()
    with _error_lock:
        last_ts = _recent_error_times.get(fingerprint, 0.0)
        if now - last_ts < 3.0:
            return
        _recent_error_times[fingerprint] = now

    app = QApplication.instance()
    if app is None:
        return

    lang = _lang_getter()
    ctx_display = context or tr(lang, "err_unhandled_ctx")
    if _error_bridge is not None and threading.current_thread() is not threading.main_thread():
        _error_bridge.error_raised.emit(exc_type_name, exc_msg, full_report, ctx_display)
        return

    _display_error_dialog(exc_type_name, exc_msg, full_report, ctx_display, lang, parent=parent)


class SafeApplication(QApplication):
    """QApplication subclass that intercepts exceptions during Qt event dispatch so the app never aborts."""

    def notify(self, receiver, event) -> bool:  # type: ignore[override]
        try:
            return super().notify(receiver, event)
        except Exception:
            report_exception(*sys.exc_info(), context=tr(_lang_getter(), "err_unhandled_ctx"))
            return False


def install_global_exception_handlers(app: SafeApplication, lang_getter: Callable[[], str]) -> None:
    """Install sys.excepthook, threading.excepthook, and GUI-thread bridge."""
    global _error_bridge, _lang_getter
    _lang_getter = lang_getter
    _error_bridge = _ErrorBridge(lang_getter)
    _error_bridge.moveToThread(app.thread())

    def _sys_hook(exc_type, exc_value, exc_tb) -> None:
        report_exception(exc_type, exc_value, exc_tb, context=tr(_lang_getter(), "err_unhandled_ctx"))

    sys.excepthook = _sys_hook

    if hasattr(threading, "excepthook"):
        def _thread_hook(args) -> None:
            t_name = getattr(args.thread, "name", "worker") if args.thread else "worker"
            report_exception(
                args.exc_type,
                args.exc_value,
                args.exc_traceback,
                context=tr(_lang_getter(), "err_thread_ctx", name=t_name),
            )

        threading.excepthook = _thread_hook



class ToggleSwitch(QWidget):
    """Compact pill-style ON/OFF switch matching the SpectrumQC web interface."""

    toggled = pyqtSignal(bool)

    def __init__(self, checked: bool = False, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._checked = checked
        self.setFixedSize(36, 20)
        self.setCursor(Qt.PointingHandCursor)

    def isChecked(self) -> bool:
        return self._checked

    def setChecked(self, checked: bool) -> None:
        if self._checked != checked:
            self._checked = checked
            self.update()

    def mousePressEvent(self, event) -> None:  # type: ignore[override]
        if event.button() == Qt.LeftButton:
            self._checked = not self._checked
            self.update()
            self.toggled.emit(self._checked)
            event.accept()
            return
        super().mousePressEvent(event)

    def paintEvent(self, event) -> None:  # type: ignore[override]
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        track_color = QColor("#0E3A4A") if self._checked else QColor("#0F172A")
        border_color = QColor("#06B6D4") if self._checked else QColor("#334155")
        thumb_color = QColor("#22D3EE") if self._checked else QColor("#64748B")

        p.setPen(QPen(border_color, 1.2))
        p.setBrush(QBrush(track_color))
        p.drawRoundedRect(1, 1, self.width() - 2, self.height() - 2, 9, 9)

        thumb_d = 12
        thumb_x = self.width() - thumb_d - 4 if self._checked else 4
        thumb_y = (self.height() - thumb_d) // 2
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(thumb_color))
        p.drawEllipse(thumb_x, thumb_y, thumb_d, thumb_d)


class BandRowWidget(QWidget):
    """Two-line Frequency Range list item with metadata, alert count, and ON/OFF toggle switch."""

    toggle_requested = pyqtSignal(str, bool)

    def __init__(self, profile: BandProfile, lang: str = "uk", parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.band_id = profile.id
        self._lang = lang
        self.setStyleSheet("background: transparent;")

        row = QHBoxLayout(self)
        row.setContentsMargins(10, 7, 10, 7)
        row.setSpacing(8)

        text_col = QVBoxLayout()
        text_col.setContentsMargins(0, 0, 0, 0)
        text_col.setSpacing(2)

        self.name_lbl = QLabel()
        self.meta_lbl = QLabel()
        self.meta_lbl.setStyleSheet("font-family: 'IBM Plex Mono', monospace; font-size: 11px; color: #64748B;")

        text_col.addWidget(self.name_lbl)
        text_col.addWidget(self.meta_lbl)
        row.addLayout(text_col, 1)

        self.switch = ToggleSwitch(profile.enabled, self)
        self.switch.toggled.connect(lambda state: self.toggle_requested.emit(self.band_id, state))
        row.addWidget(self.switch, 0, Qt.AlignVCenter)

        self.update_profile(profile, alert_count=0, lang=lang)

    def update_profile(self, profile: BandProfile, alert_count: int = 0, lang: Optional[str] = None) -> None:
        if lang is not None:
            self._lang = lang
        self.name_lbl.setText(profile.name)
        name_color = "#F1F5F9" if profile.enabled else "#64748B"
        self.name_lbl.setStyleSheet(f"font-size: 12px; font-weight: 600; color: {name_color};")

        meta = f"{profile.start_mhz:g}–{profile.stop_mhz:g} MHz · RBW {profile.rbw_khz:g}k"
        if alert_count > 0:
            alert_txt = format_alerts(self._lang, alert_count)
            self.meta_lbl.setText(f"{meta} · <span style='color:#F87171; font-weight:600;'>{alert_txt}</span>")
            self.meta_lbl.setTextFormat(Qt.RichText)
        else:
            self.meta_lbl.setText(meta)
            self.meta_lbl.setTextFormat(Qt.PlainText)

        self.switch.setChecked(profile.enabled)
        self.setToolTip(tr(self._lang, "tip_band_row", name=profile.name))
        self.switch.setToolTip(tr(self._lang, "tip_band_switch", name=profile.name))


class SpectrumCanvas(QWidget):
    """Interactive native QPainter RF spectrum viewer with X/Y axes, drag/wheel zoom, pan, crosshair, and Esc reset."""

    zoom_changed = pyqtSignal(bool, float, float, float)

    def __init__(self, lang: str = "uk") -> None:
        super().__init__()
        self.setMinimumHeight(160)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setCursor(Qt.CrossCursor)

        self._lang = lang
        self._trace: Optional[Dict[str, Any]] = None
        self._placeholder_text = tr(lang, "canvas_placeholder")
        self._band_id: str = ""
        self._default_range: Optional[Tuple[float, float]] = None

        self._full_min_mhz: Optional[float] = None
        self._full_max_mhz: Optional[float] = None
        self._view_min_mhz: Optional[float] = None
        self._view_max_mhz: Optional[float] = None
        self._zoom_active: bool = False

        self._dragging_zoom: bool = False
        self._drag_start_x: int = 0
        self._drag_curr_x: int = 0

        self._panning: bool = False
        self._pan_start_x: int = 0
        self._pan_orig_min: float = 0.0
        self._pan_orig_max: float = 0.0

        self._hover_pos: Optional[QPoint] = None

    def _plot_margins(self) -> Tuple[int, int, int, int]:
        return 66, 20, 30, 50

    def _plot_rect(self) -> QRect:
        ml, mr, mt, mb = self._plot_margins()
        return QRect(ml, mt, max(10, self.width() - ml - mr), max(10, self.height() - mt - mb))

    def _effective_bounds(self) -> Tuple[Optional[float], Optional[float], Optional[float], Optional[float]]:
        if self._full_min_mhz is not None and self._full_max_mhz is not None and self._full_max_mhz > self._full_min_mhz:
            vmin = self._view_min_mhz if self._view_min_mhz is not None else self._full_min_mhz
            vmax = self._view_max_mhz if self._view_max_mhz is not None else self._full_max_mhz
            return self._full_min_mhz, self._full_max_mhz, vmin, vmax
        if self._default_range is not None and self._default_range[1] > self._default_range[0]:
            f0, f1 = self._default_range
            return f0, f1, f0, f1
        return None, None, None, None

    def _emit_zoom_state(self) -> None:
        fmin, fmax, vmin, vmax = self._effective_bounds()
        if fmin is None or fmax is None or vmin is None or vmax is None or fmax <= fmin:
            self.zoom_changed.emit(False, 0.0, 0.0, 1.0)
            return
        full_span = max(1e-6, fmax - fmin)
        view_span = max(1e-6, vmax - vmin)
        factor = full_span / view_span
        is_zoomed = factor > 1.01
        self._zoom_active = is_zoomed
        self.zoom_changed.emit(is_zoomed, vmin, vmax, factor)

    def set_language(self, lang: str) -> None:
        self._lang = lang
        self.update()

    def set_trace(
        self,
        trace: Optional[Dict[str, Any]],
        placeholder: Optional[str] = None,
        default_range: Optional[Tuple[float, float]] = None,
        band_id: Optional[str] = None,
    ) -> None:
        new_band_id = (trace.get("band_id", "") if trace else (band_id or ""))
        band_changed = bool(new_band_id and new_band_id != self._band_id)
        if new_band_id:
            self._band_id = new_band_id
        if default_range is not None:
            self._default_range = default_range
        self._trace = trace
        if placeholder is not None:
            self._placeholder_text = placeholder

        if trace and trace.get("freqs_mhz"):
            freqs = trace["freqs_mhz"]
            f0, f1 = float(freqs[0]), float(freqs[-1])
            range_changed = (
                self._full_min_mhz is None
                or self._full_max_mhz is None
                or abs(self._full_min_mhz - f0) > 1e-3
                or abs(self._full_max_mhz - f1) > 1e-3
            )
            self._full_min_mhz = f0
            self._full_max_mhz = f1
            if band_changed or range_changed or not self._zoom_active:
                self._view_min_mhz = f0
                self._view_max_mhz = f1
                self._zoom_active = False
        elif band_changed or trace is None:
            self._full_min_mhz = None
            self._full_max_mhz = None
            self._view_min_mhz = None
            self._view_max_mhz = None
            self._zoom_active = False

        self._emit_zoom_state()
        self.update()

    def is_zoomed(self) -> bool:
        return self._zoom_active

    def current_view_range(self) -> Optional[Tuple[float, float]]:
        _, _, vmin, vmax = self._effective_bounds()
        if vmin is None or vmax is None or vmax <= vmin:
            return None
        return (vmin, vmax)

    def _apply_view_bounds(self, new_min: float, new_max: float) -> None:
        if self._full_min_mhz is None or self._full_max_mhz is None:
            return
        full_min, full_max = self._full_min_mhz, self._full_max_mhz
        full_span = full_max - full_min
        if full_span <= 0:
            return
        min_span = max(0.005, full_span * 0.002)
        lo, hi = min(new_min, new_max), max(new_min, new_max)
        span = hi - lo
        if span >= full_span * 0.995:
            self.reset_zoom()
            return
        if span < min_span:
            mid = (lo + hi) * 0.5
            lo = mid - min_span * 0.5
            hi = mid + min_span * 0.5
        if lo < full_min:
            shift = full_min - lo
            lo += shift
            hi = min(full_max, hi + shift)
        if hi > full_max:
            shift = hi - full_max
            hi -= shift
            lo = max(full_min, lo - shift)
        self._view_min_mhz = lo
        self._view_max_mhz = hi
        self._emit_zoom_state()
        self.update()

    def zoom_at(self, factor: float, anchor_frac: float = 0.5) -> None:
        fmin, fmax, vmin, vmax = self._effective_bounds()
        if fmin is None or fmax is None or vmin is None or vmax is None or self._trace is None:
            return
        anchor_frac = max(0.0, min(1.0, anchor_frac))
        cur_span = vmax - vmin
        anchor_freq = vmin + cur_span * anchor_frac
        new_span = cur_span * factor
        new_min = anchor_freq - new_span * anchor_frac
        new_max = new_min + new_span
        self._apply_view_bounds(new_min, new_max)

    def zoom_in(self) -> None:
        self.zoom_at(0.6, 0.5)

    def zoom_out(self) -> None:
        self.zoom_at(1.65, 0.5)

    def pan_by_fraction(self, frac: float) -> None:
        fmin, fmax, vmin, vmax = self._effective_bounds()
        if fmin is None or fmax is None or vmin is None or vmax is None or not self._zoom_active:
            return
        delta = (vmax - vmin) * frac
        self._apply_view_bounds(vmin + delta, vmax + delta)

    def reset_zoom(self) -> None:
        self._dragging_zoom = False
        self._panning = False
        if self._full_min_mhz is not None and self._full_max_mhz is not None:
            self._view_min_mhz = self._full_min_mhz
            self._view_max_mhz = self._full_max_mhz
        else:
            self._view_min_mhz = None
            self._view_max_mhz = None
        self._zoom_active = False
        self.setCursor(Qt.CrossCursor)
        self._emit_zoom_state()
        self.update()

    def _x_to_freq(self, x: int) -> Optional[float]:
        _, _, vmin, vmax = self._effective_bounds()
        if vmin is None or vmax is None or vmax <= vmin:
            return None
        rect = self._plot_rect()
        frac = max(0.0, min(1.0, (x - rect.left()) / max(1, rect.width())))
        return vmin + frac * (vmax - vmin)

    def _freq_to_x(self, freq: float, vmin: float, vmax: float, rect: QRect) -> float:
        return rect.left() + rect.width() * ((freq - vmin) / max(1e-9, vmax - vmin))

    def mousePressEvent(self, event) -> None:  # type: ignore[override]
        self.setFocus()
        rect = self._plot_rect()
        if self._trace is None or not rect.contains(event.pos()):
            super().mousePressEvent(event)
            return

        is_pan_trigger = (
            event.button() in (Qt.RightButton, Qt.MiddleButton)
            or (event.button() == Qt.LeftButton and bool(event.modifiers() & Qt.ShiftModifier))
        )
        if is_pan_trigger and self._zoom_active and self._view_min_mhz is not None and self._view_max_mhz is not None:
            self._panning = True
            self._pan_start_x = event.pos().x()
            self._pan_orig_min = self._view_min_mhz
            self._pan_orig_max = self._view_max_mhz
            self.setCursor(Qt.ClosedHandCursor)
            event.accept()
            return

        if event.button() == Qt.LeftButton:
            clamped_x = max(rect.left(), min(rect.right(), event.pos().x()))
            self._dragging_zoom = True
            self._drag_start_x = clamped_x
            self._drag_curr_x = clamped_x
            self.update()
            event.accept()
            return

        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # type: ignore[override]
        rect = self._plot_rect()
        self._hover_pos = event.pos()
        if self._panning and self._full_min_mhz is not None and self._full_max_mhz is not None:
            dx = event.pos().x() - self._pan_start_x
            span = self._pan_orig_max - self._pan_orig_min
            delta_mhz = -(dx / max(1, rect.width())) * span
            self._apply_view_bounds(self._pan_orig_min + delta_mhz, self._pan_orig_max + delta_mhz)
            event.accept()
            return

        if self._dragging_zoom:
            self._drag_curr_x = max(rect.left(), min(rect.right(), event.pos().x()))
            self.update()
            event.accept()
            return

        self.update()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # type: ignore[override]
        if self._panning:
            self._panning = False
            self.setCursor(Qt.CrossCursor)
            event.accept()
            return

        if self._dragging_zoom and event.button() == Qt.LeftButton:
            self._dragging_zoom = False
            if abs(self._drag_curr_x - self._drag_start_x) >= 8:
                f1 = self._x_to_freq(self._drag_start_x)
                f2 = self._x_to_freq(self._drag_curr_x)
                if f1 is not None and f2 is not None and abs(f2 - f1) > 1e-6:
                    self._apply_view_bounds(f1, f2)
            self.update()
            event.accept()
            return

        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:  # type: ignore[override]
        if event.button() == Qt.LeftButton and self._plot_rect().contains(event.pos()):
            self.reset_zoom()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def wheelEvent(self, event) -> None:  # type: ignore[override]
        if self._trace is None:
            super().wheelEvent(event)
            return
        rect = self._plot_rect()
        pos_x = event.pos().x()
        anchor_frac = max(0.0, min(1.0, (pos_x - rect.left()) / max(1, rect.width())))
        delta = event.angleDelta().y()
        if delta > 0:
            self.zoom_at(0.76, anchor_frac)
        elif delta < 0:
            self.zoom_at(1.32, anchor_frac)
        event.accept()

    def keyPressEvent(self, event) -> None:  # type: ignore[override]
        key = event.key()
        if key == Qt.Key_Escape:
            self.reset_zoom()
            event.accept()
            return
        if key in (Qt.Key_Plus, Qt.Key_Equal):
            self.zoom_in()
            event.accept()
            return
        if key == Qt.Key_Minus:
            self.zoom_out()
            event.accept()
            return
        if key == Qt.Key_Left:
            self.pan_by_fraction(-0.15)
            event.accept()
            return
        if key == Qt.Key_Right:
            self.pan_by_fraction(0.15)
            event.accept()
            return
        super().keyPressEvent(event)

    def leaveEvent(self, event) -> None:  # type: ignore[override]
        self._hover_pos = None
        self.update()
        super().leaveEvent(event)

    @staticmethod
    def _format_freq_tick(val: float, span: float) -> str:
        if span < 1.5:
            return f"{val:.3f}"
        if span < 20.0:
            return f"{val:.2f}"
        return f"{val:.1f}"

    def paintEvent(self, event) -> None:  # type: ignore[override]
        painter = QPainter(self)
        try:
            painter.setRenderHint(QPainter.Antialiasing, True)
            painter.fillRect(self.rect(), QColor("#0B0E17"))

            rect = self._plot_rect()
            ml, mr, mt, mb = self._plot_margins()
            plot_w, plot_h = rect.width(), rect.height()

            # Plot background + border
            painter.fillRect(rect, QColor("#070A12"))
            painter.setPen(QPen(QColor("#1E293B"), 1))
            painter.drawRect(rect)

            axis_font = _sys_font(8.0, mono=True)
            legend_font = _sys_font(8.0, QFont.DemiBold)

            # Horizontal grid + Y-axis labels
            painter.setFont(axis_font)
            for i in range(6):
                y = mt + int(plot_h * i / 5)
                painter.setPen(QPen(QColor("#172033"), 1))
                painter.drawLine(ml, y, ml + plot_w, y)
                dbm_val = -20 - i * 20
                painter.setPen(QColor("#64748B"))
                painter.drawText(QRect(16, y - 7, ml - 22, 14), Qt.AlignRight | Qt.AlignVCenter, f"{dbm_val}")

            # Vertical Y-axis legend ("Power (dBm)")
            painter.save()
            painter.setFont(legend_font)
            painter.setPen(QColor("#94A3B8"))
            painter.translate(12, mt + plot_h / 2)
            painter.rotate(-90)
            painter.drawText(QRectF(-plot_h / 2, -8, plot_h, 16), Qt.AlignCenter, tr(self._lang, "canvas_y_legend"))
            painter.restore()

            # Vertical grid + X-axis tick values + X-axis legend ("Frequency (MHz)")
            fmin, fmax, vmin, vmax = self._effective_bounds()
            num_x_divs = max(4, min(8, plot_w // 105))
            painter.setFont(axis_font)
            if vmin is not None and vmax is not None and vmax > vmin:
                span = vmax - vmin
                for i in range(num_x_divs + 1):
                    frac = i / num_x_divs
                    x = ml + int(plot_w * frac)
                    painter.setPen(QPen(QColor("#172033"), 1))
                    painter.drawLine(x, mt, x, mt + plot_h)
                    painter.setPen(QPen(QColor("#334155"), 1))
                    painter.drawLine(x, mt + plot_h, x, mt + plot_h + 4)

                    tick_txt = self._format_freq_tick(vmin + span * frac, span)
                    painter.setPen(QColor("#94A3B8"))
                    align = Qt.AlignCenter
                    tx = x - 34
                    tw = 68
                    if i == 0:
                        align = Qt.AlignLeft | Qt.AlignVCenter
                        tx = x
                    elif i == num_x_divs:
                        align = Qt.AlignRight | Qt.AlignVCenter
                        tx = x - 68
                    painter.drawText(QRect(tx, mt + plot_h + 5, tw, 16), align, tick_txt)

            # X-axis legend centered beneath ticks
            painter.setFont(legend_font)
            painter.setPen(QColor("#CBD5E1"))
            painter.drawText(
                QRect(ml, mt + plot_h + 24, plot_w, 18),
                Qt.AlignCenter,
                tr(self._lang, "canvas_x_legend"),
            )

            if not self._trace or vmin is None or vmax is None or fmin is None or fmax is None:
                painter.setFont(_sys_font(10.0))
                painter.setPen(QColor("#94A3B8"))
                painter.drawText(rect, Qt.AlignCenter, self._placeholder_text)
                return

            freqs = self._trace["freqs_mhz"]
            power = self._trace["power_dbm"]
            qc_max = float(self._trace["qc_max_peak_dbm"])

            def map_y(dbm: float) -> float:
                clamped = max(-120.0, min(-20.0, dbm))
                norm = (clamped - (-120.0)) / 100.0
                return mt + plot_h * (1.0 - norm)

            # Clip trace, thresholds, markers, and selection inside plot_rect
            painter.save()
            painter.setClipRect(rect)

            # QC Max Peak Threshold Line (Red dashed)
            qc_y = map_y(qc_max)
            painter.setPen(QPen(QColor("#EF4444"), 1.2, Qt.DashLine))
            painter.drawLine(ml, int(qc_y), ml + plot_w, int(qc_y))
            painter.setFont(axis_font)
            painter.drawText(ml + 6, max(mt + 12, int(qc_y) - 5), tr(self._lang, "canvas_qc_max", val=qc_max))

            # Noise Floor line (Emerald dotted)
            nf = self._trace.get("noise_floor_dbm")
            if nf is not None:
                nf_y = map_y(float(nf))
                painter.setPen(QPen(QColor("#34D399"), 1.2, Qt.DotLine))
                painter.drawLine(ml, int(nf_y), ml + plot_w, int(nf_y))
                painter.drawText(
                    ml + 6,
                    min(mt + plot_h - 6, int(nf_y) + 13),
                    tr(self._lang, "canvas_base_noise", val=float(nf)),
                )

            # Trace polyline mapped by true frequency in [vmin, vmax]
            n = len(power)
            if n > 1:
                path = QPainterPath()
                started = False
                for i in range(n):
                    f_val = float(freqs[i])
                    if f_val < vmin and i + 1 < n and float(freqs[i + 1]) < vmin:
                        continue
                    if f_val > vmax and i > 0 and float(freqs[i - 1]) > vmax:
                        break
                    px = self._freq_to_x(f_val, vmin, vmax, rect)
                    py = map_y(float(power[i]))
                    if not started:
                        path.moveTo(px, py)
                        started = True
                    else:
                        path.lineTo(px, py)
                painter.setPen(QPen(QColor("#06B6D4"), 1.6))
                painter.setBrush(Qt.NoBrush)
                painter.drawPath(path)

            # Highlight anomalies in red
            for hit in self._trace.get("hits", []):
                hf = float(hit["freq_mhz"])
                if hit["is_anomaly"] and vmin <= hf <= vmax:
                    ax = self._freq_to_x(hf, vmin, vmax, rect)
                    ay = map_y(float(hit["peak_dbm"]))
                    painter.setPen(QPen(QColor("#EF4444"), 2.0))
                    painter.setBrush(QBrush(QColor(239, 68, 68, 55)))
                    painter.drawEllipse(QRectF(ax - 5, ay - 5, 10, 10))

            # Drag-selection rubber band overlay
            if self._dragging_zoom and abs(self._drag_curr_x - self._drag_start_x) >= 3:
                sx1 = min(self._drag_start_x, self._drag_curr_x)
                sx2 = max(self._drag_start_x, self._drag_curr_x)
                sel_rect = QRect(sx1, mt, sx2 - sx1, plot_h)
                painter.fillRect(sel_rect, QColor(6, 182, 212, 48))
                painter.setPen(QPen(QColor("#22D3EE"), 1.3, Qt.DashLine))
                painter.drawRect(sel_rect)

                sf1 = self._x_to_freq(sx1)
                sf2 = self._x_to_freq(sx2)
                if sf1 is not None and sf2 is not None:
                    lbl = tr(self._lang, "canvas_drag_select", start=sf1, stop=sf2, span=abs(sf2 - sf1))
                    painter.setFont(axis_font)
                    fm = QFontMetrics(axis_font)
                    bw = fm.horizontalAdvance(lbl) + 14
                    bx = max(ml + 4, min(ml + plot_w - bw - 4, int((sx1 + sx2 - bw) / 2)))
                    by = mt + 8
                    painter.fillRect(QRect(bx, by, bw, 20), QColor(15, 23, 42, 230))
                    painter.setPen(QPen(QColor("#22D3EE"), 1))
                    painter.drawRect(QRect(bx, by, bw, 20))
                    painter.setPen(QColor("#E0F2FE"))
                    painter.drawText(QRect(bx, by, bw, 20), Qt.AlignCenter, lbl)

            # Hover crosshair + live frequency/power readout
            if self._hover_pos is not None and rect.contains(self._hover_pos) and not self._dragging_zoom:
                hx, hy = self._hover_pos.x(), self._hover_pos.y()
                painter.setPen(QPen(QColor(148, 163, 184, 120), 1, Qt.DotLine))
                painter.drawLine(hx, mt, hx, mt + plot_h)
                painter.drawLine(ml, hy, ml + plot_w, hy)

                hf = self._x_to_freq(hx)
                if hf is not None and n > 0:
                    # Locate nearest bin for accurate trace dBm readout
                    step_approx = (float(freqs[-1]) - float(freqs[0])) / max(1, n - 1)
                    idx = int(round((hf - float(freqs[0])) / step_approx)) if step_approx > 0 else 0
                    idx = max(0, min(n - 1, idx))
                    nearest_p = float(power[idx])
                    nearest_f = float(freqs[idx])
                    dot_y = map_y(nearest_p)
                    painter.setPen(QPen(QColor("#22D3EE"), 1.5))
                    painter.setBrush(QBrush(QColor("#06B6D4")))
                    painter.drawEllipse(QRectF(hx - 3.5, dot_y - 3.5, 7, 7))

                    probe_txt = tr(self._lang, "canvas_probe", freq=nearest_f, pwr=nearest_p)
                    painter.setFont(axis_font)
                    fm = QFontMetrics(axis_font)
                    pw_box = fm.horizontalAdvance(probe_txt) + 14
                    px_box = hx + 10 if (hx + 10 + pw_box < ml + plot_w) else max(ml + 4, hx - pw_box - 10)
                    py_box = max(mt + 6, min(mt + plot_h - 26, hy - 24))
                    painter.fillRect(QRect(px_box, py_box, pw_box, 20), QColor(15, 23, 42, 235))
                    painter.setPen(QPen(QColor("#334155"), 1))
                    painter.drawRect(QRect(px_box, py_box, pw_box, 20))
                    painter.setPen(QColor("#67E8F9"))
                    painter.drawText(QRect(px_box, py_box, pw_box, 20), Qt.AlignCenter, probe_txt)

            painter.restore()

            # Top header strip inside canvas (Band title left + zoom/interaction hint right)
            painter.setFont(_sys_font(9.0, QFont.DemiBold))
            painter.setPen(QColor("#E2E8F0"))
            title_str = f"{self._trace['band_name']}  ({vmin:.2f} – {vmax:.2f} MHz)"
            painter.drawText(QRect(ml, 4, plot_w // 2 + 40, 22), Qt.AlignVCenter | Qt.AlignLeft, title_str)

            full_span = max(1e-6, fmax - fmin)
            zoom_factor = full_span / max(1e-6, vmax - vmin)
            hint_str = (
                tr(self._lang, "canvas_zoom_hint", factor=zoom_factor)
                if self._zoom_active
                else tr(self._lang, "canvas_full_hint")
            )
            painter.setFont(_sys_font(8.0))
            painter.setPen(QColor("#FCD34D") if self._zoom_active else QColor("#64748B"))
            painter.drawText(QRect(ml, 4, plot_w, 22), Qt.AlignVCenter | Qt.AlignRight, hint_str)
        except Exception:
            report_exception(*sys.exc_info(), context=tr(self._lang, "err_paint_ctx"))
        finally:
            painter.end()


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        cfg_load_exc: Optional[Tuple[Any, Any, Any]] = None
        try:
            self._config = load_config(CONFIG_PATH)
        except Exception:
            cfg_load_exc = sys.exc_info()
            self._config = AppConfig()
        self._lang = self._config.language if self._config.language in ("uk", "en") else "uk"
        self.setWindowTitle(self._tr("window_title"))
        self.resize(1380, 860)

        self._session_id = datetime.now().strftime("S%H%M%S")
        self._csv_writer = AsyncCsvWriter(self._config.csv, self._session_id)
        self._worker: Optional[TinySAScannerWorker] = None
        self._cal_worker: Optional[BaseNoiseCalibrationWorker] = None
        self._all_signals: List[Dict[str, Any]] = []
        self._anomalies: List[Dict[str, Any]] = []
        self._traces_by_band: Dict[str, Dict[str, Any]] = {}
        self._band_row_widgets: Dict[str, BandRowWidget] = {}
        self._selected_band_id: str = next(
            (p.id for p in self._config.profiles if p.enabled),
            self._config.profiles[0].id if self._config.profiles else "",
        )

        self._build_ui()
        self._apply_translations()
        self._restore_ui_state()
        self._csv_status_timer = QTimer(self)
        self._csv_status_timer.timeout.connect(self._refresh_csv_status)
        self._csv_status_timer.start(800)

        if cfg_load_exc is not None:
            exc_info = cfg_load_exc
            QTimer.singleShot(
                0,
                lambda: report_exception(
                    *exc_info, context=self._tr("err_cfg_load_ctx"), parent=self
                ),
            )

    def current_language(self) -> str:
        return self._lang

    def _tr(self, key: str, **kwargs) -> str:
        return tr(self._lang, key, **kwargs)

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)

        # Top control bar
        top = QHBoxLayout()
        self.status_lbl = QLabel(self._tr("status_ready"))
        self.csv_status_lbl = QLabel(self._tr("csv_idle"))

        self.lang_lbl = QLabel(self._tr("lang_label"))
        self.lang_combo = QComboBox()
        for code, label in SUPPORTED_LANGUAGES:
            self.lang_combo.addItem(label, code)
        lang_idx = max(0, self.lang_combo.findData(self._lang))
        self.lang_combo.setCurrentIndex(lang_idx)
        self.lang_combo.currentIndexChanged.connect(self._on_language_changed)

        self.help_btn = QPushButton(self._tr("btn_help"))
        self.help_btn.setObjectName("HelpBtn")
        self.help_btn.clicked.connect(self._open_help_dialog)

        self.start_btn = QPushButton(self._tr("btn_start_scan"))
        self.start_btn.setObjectName("PrimaryBtn")
        self.start_btn.clicked.connect(self._toggle_scan)
        self.excel_btn = QPushButton(self._tr("btn_export_excel"))
        self.excel_btn.clicked.connect(self._export_excel)

        top.addWidget(self.status_lbl, 1)
        top.addWidget(self.csv_status_lbl)
        top.addWidget(self.lang_lbl)
        top.addWidget(self.lang_combo)
        top.addWidget(self.help_btn)
        top.addWidget(self.excel_btn)
        top.addWidget(self.start_btn)
        root.addLayout(top)

        # Tabs
        self.tabs = QTabWidget()
        root.addWidget(self.tabs, 1)

        self._build_live_tab()
        self._build_anomaly_tab()
        self._build_config_tab()

        # Global keyboard shortcuts: Esc resets spectrum zoom to default range, F1 opens Help
        self.esc_shortcut = QShortcut(QKeySequence(Qt.Key_Escape), self)
        self.esc_shortcut.activated.connect(self._reset_spectrum_zoom)
        self.help_shortcut = QShortcut(QKeySequence(Qt.Key_F1), self)
        self.help_shortcut.activated.connect(self._open_help_dialog)

    def _on_language_changed(self, _index: int) -> None:
        code = self.lang_combo.currentData()
        if code not in ("uk", "en") or code == self._lang:
            return
        self._lang = code
        self._config.language = code
        save_config(self._config, CONFIG_PATH)
        self._apply_translations()

    def _apply_translations(self) -> None:
        self.setWindowTitle(self._tr("window_title"))
        if not (self._worker and self._worker.isRunning()):
            self.status_lbl.setText(self._tr("status_ready"))
            self.start_btn.setText(self._tr("btn_start_scan"))
        else:
            self.start_btn.setText(self._tr("btn_stop_scan"))
        self.lang_lbl.setText(self._tr("lang_label"))
        self.help_btn.setText(self._tr("btn_help"))
        self.excel_btn.setText(self._tr("btn_export_excel"))
        self._refresh_csv_status()

        # Tab titles
        self.tabs.setTabText(0, self._tr("tab_live"))
        self.tabs.setTabText(1, self._tr("tab_anomalies", count=len(self._anomalies)))
        self.tabs.setTabText(2, self._tr("tab_config"))

        # Left rail
        self.csv_box.setTitle(self._tr("group_csv_autosave"))
        self.live_csv_enable_cb.setText(
            self._tr("csv_active") if self._config.csv.enabled else self._tr("csv_paused")
        )
        self.export_csv_btn.setText(self._tr("btn_export_csv"))

        self.band_panel.setTitle(self._tr("group_freq_ranges"))
        self.enable_all_btn.setText(self._tr("btn_all_on"))
        self.disable_all_btn.setText(self._tr("btn_all_off"))
        self.band_hint_lbl.setText(self._tr("band_hint"))
        self._update_band_count_label()
        for prof in self._config.profiles:
            widget = self._band_row_widgets.get(prof.id)
            if widget is not None:
                trace = self._traces_by_band.get(prof.id)
                alerts = sum(1 for h in trace.get("hits", []) if h.get("is_anomaly")) if trace else 0
                widget.update_profile(prof, alert_count=alerts, lang=self._lang)

        # Spectrum, Zoom Toolbar & Noise panel
        self.canvas.set_language(self._lang)
        self.zoom_in_btn.setText(self._tr("btn_zoom_in"))
        self.zoom_out_btn.setText(self._tr("btn_zoom_out"))
        self.apply_range_btn.setText(self._tr("btn_apply_zoom_range"))
        self.zoom_reset_btn.setText(self._tr("btn_zoom_reset"))
        self.noise_box.setTitle(self._tr("group_noise"))
        self.noise_mode_lbl.setText(self._tr("lbl_mode"))
        self.noise_pct_lbl.setText(self._tr("lbl_pctl"))
        self.cal_sweeps_lbl.setText(self._tr("lbl_sweeps"))
        self.noise_mode_combo.blockSignals(True)
        self.noise_mode_combo.setItemText(0, self._tr("mode_adaptive"))
        self.noise_mode_combo.setItemText(1, self._tr("mode_calibrated"))
        self.noise_mode_combo.setItemText(2, self._tr("mode_manual"))
        self.noise_mode_combo.blockSignals(False)
        if self.cal_btn.isEnabled():
            self.cal_btn.setText(self._tr("btn_measure_base"))
        else:
            self.cal_btn.setText(self._tr("btn_calibrating"))
        self._update_selected_spectrum()

        # Live filters & table headers
        self.search_input.setPlaceholderText(self._tr("search_live_placeholder"))
        self.band_filter.blockSignals(True)
        if self.band_filter.count() > 0:
            self.band_filter.setItemText(0, self._tr("filter_all_bands"))
        self.band_filter.blockSignals(False)
        self.status_filter.blockSignals(True)
        self.status_filter.setItemText(0, self._tr("filter_all_signals"))
        self.status_filter.setItemText(1, self._tr("filter_anomalies_only"))
        self.status_filter.setItemText(2, self._tr("filter_nominal_only"))
        self.status_filter.blockSignals(False)
        self.live_table.setHorizontalHeaderLabels(
            [
                self._tr("col_datetime"),
                self._tr("col_band"),
                self._tr("col_source"),
                self._tr("col_freq"),
                self._tr("col_bw"),
                self._tr("col_peak"),
                self._tr("col_snr"),
                self._tr("col_qc_status"),
                self._tr("col_detail"),
            ]
        )
        self._apply_live_filters()

        # Anomaly tab
        self.anom_search.setPlaceholderText(self._tr("search_anom_placeholder"))
        self.anom_btn_csv.setText(self._tr("btn_export_csv"))
        self.anom_btn_pdf.setText(self._tr("btn_export_pdf"))
        self.anom_btn_xlsx.setText(self._tr("btn_export_excel"))
        self.anom_btn_clear.setText(self._tr("btn_clear_log"))
        self.anom_table.setHorizontalHeaderLabels(
            [
                self._tr("col_datetime"),
                self._tr("col_severity"),
                self._tr("col_band"),
                self._tr("col_source"),
                self._tr("col_freq"),
                self._tr("col_bw"),
                self._tr("col_peak"),
                self._tr("col_snr"),
                self._tr("col_breach_reason"),
            ]
        )
        self._refresh_anomaly_table()

        # Config tab
        self.csv_group.setTitle(self._tr("group_csv_config"))
        self.csv_enable_cb.setText(self._tr("cb_auto_csv"))
        self.csv_browse_btn.setText(self._tr("btn_choose_folder"))
        self.csv_dir_lbl.setText(self._tr("lbl_target_dir"))
        self.csv_pattern_lbl.setText(self._tr("lbl_filename_pattern"))
        self.csv_flush_lbl.setText(self._tr("lbl_flush_interval"))
        self.csv_batch_lbl.setText(self._tr("lbl_batch_size"))
        self.qc_group.setTitle(self._tr("group_qc_config"))
        self.cfg_table.setHorizontalHeaderLabels(
            [
                self._tr("cfg_col_name"),
                self._tr("cfg_col_start"),
                self._tr("cfg_col_stop"),
                self._tr("cfg_col_pts"),
                self._tr("cfg_col_rbw"),
                self._tr("cfg_col_snr"),
                self._tr("cfg_col_min_dbm"),
                self._tr("cfg_col_max_dbm"),
                self._tr("cfg_col_min_bw"),
                self._tr("cfg_col_max_bw"),
                self._tr("cfg_col_max_snr"),
                self._tr("cfg_col_cat"),
            ]
        )
        self.save_cfg_btn.setText(self._tr("btn_apply_config"))
        self._apply_tooltips()

    def _apply_tooltips(self) -> None:
        """Applies detailed, localized tooltips to every control and configuration column header."""
        # Top control bar
        self.status_lbl.setToolTip(self._tr("tip_status_lbl"))
        self.csv_status_lbl.setToolTip(self._tr("tip_csv_status_lbl"))
        self.lang_lbl.setToolTip(self._tr("tip_lang_combo"))
        self.lang_combo.setToolTip(self._tr("tip_lang_combo"))
        self.help_btn.setToolTip(self._tr("tip_help_btn"))
        self.excel_btn.setToolTip(self._tr("tip_excel_btn"))
        self.start_btn.setToolTip(self._tr("tip_start_btn"))

        # Left rail: Async CSV Auto-Save
        self.live_csv_enable_cb.setToolTip(self._tr("tip_live_csv_cb"))
        self.live_csv_path_lbl.setToolTip(self._tr("tip_live_csv_path"))
        self.live_csv_browse_btn.setToolTip(self._tr("tip_live_csv_browse"))
        self.export_csv_btn.setToolTip(self._tr("tip_export_csv_btn"))

        # Left rail: Frequency Ranges
        self.enable_all_btn.setToolTip(self._tr("tip_band_all_on"))
        self.disable_all_btn.setToolTip(self._tr("tip_band_all_off"))
        self.band_list.setToolTip(self._tr("tip_band_list"))

        # Spectrum & Zoom Toolbar
        self.zoom_range_lbl.setToolTip(self._tr("tip_zoom_range_lbl"))
        self.zoom_out_btn.setToolTip(self._tr("tip_zoom_out"))
        self.zoom_in_btn.setToolTip(self._tr("tip_zoom_in"))
        self.apply_range_btn.setToolTip(self._tr("tip_apply_zoom_range"))
        self.zoom_reset_btn.setToolTip(self._tr("tip_zoom_reset"))
        self.canvas.setToolTip(self._tr("tip_canvas"))

        # Noise Floor & Base Calibration Panel
        self.noise_mode_lbl.setToolTip(self._tr("tip_noise_mode"))
        self.noise_mode_combo.setToolTip(self._tr("tip_noise_mode"))
        self.noise_pct_lbl.setToolTip(self._tr("tip_noise_pct"))
        self.noise_pct_spin.setToolTip(self._tr("tip_noise_pct"))
        self.cal_sweeps_lbl.setToolTip(self._tr("tip_cal_sweeps"))
        self.cal_sweeps_spin.setToolTip(self._tr("tip_cal_sweeps"))
        self.cal_btn.setToolTip(self._tr("tip_cal_btn"))
        self.noise_readout_lbl.setToolTip(self._tr("tip_noise_readout"))

        # Live filters & signals table
        self.search_input.setToolTip(self._tr("tip_search_live"))
        self.band_filter.setToolTip(self._tr("tip_band_filter"))
        self.status_filter.setToolTip(self._tr("tip_status_filter"))
        self.live_table.setToolTip(self._tr("tip_live_table"))
        h_handle = self.main_h_splitter.handle(1)
        if h_handle is not None:
            h_handle.setToolTip(self._tr("tip_h_splitter"))
        v_handle = self.right_v_splitter.handle(1)
        if v_handle is not None:
            v_handle.setToolTip(self._tr("tip_v_splitter"))

        # Anomaly Log tab
        self.anom_search.setToolTip(self._tr("tip_anom_search"))
        self.anom_btn_csv.setToolTip(self._tr("tip_anom_csv"))
        self.anom_btn_pdf.setToolTip(self._tr("tip_anom_pdf"))
        self.anom_btn_xlsx.setToolTip(self._tr("tip_anom_xlsx"))
        self.anom_btn_clear.setToolTip(self._tr("tip_anom_clear"))
        self.anom_table.setToolTip(self._tr("tip_anom_table"))

        # Band & QC Config tab
        self.csv_enable_cb.setToolTip(self._tr("tip_cfg_csv_cb"))
        self.csv_dir_edit.setToolTip(self._tr("tip_cfg_csv_dir"))
        self.csv_browse_btn.setToolTip(self._tr("tip_cfg_csv_browse"))
        self.csv_pattern_edit.setToolTip(self._tr("tip_cfg_csv_pattern"))
        self.csv_flush_spin.setToolTip(self._tr("tip_cfg_csv_flush"))
        self.csv_batch_spin.setToolTip(self._tr("tip_cfg_csv_batch"))
        self.cfg_table.setToolTip(self._tr("tip_cfg_table"))
        self.save_cfg_btn.setToolTip(self._tr("tip_cfg_apply"))

        cfg_hdr_tip_keys = [
            "tip_cfg_hdr_name",
            "tip_cfg_hdr_start",
            "tip_cfg_hdr_stop",
            "tip_cfg_hdr_pts",
            "tip_cfg_hdr_rbw",
            "tip_cfg_hdr_snr",
            "tip_cfg_hdr_min_dbm",
            "tip_cfg_hdr_max_dbm",
            "tip_cfg_hdr_min_bw",
            "tip_cfg_hdr_max_bw",
            "tip_cfg_hdr_max_snr",
            "tip_cfg_hdr_cat",
        ]
        for col_idx, key in enumerate(cfg_hdr_tip_keys):
            hdr_item = self.cfg_table.horizontalHeaderItem(col_idx)
            if hdr_item is not None:
                hdr_item.setToolTip(self._tr(key))

    def _open_help_dialog(self) -> None:
        try:
            dlg = HelpDialog(lang=self._lang, parent=self)
            dlg.exec_()
        except Exception:
            report_exception(*sys.exc_info(), context=self._tr("err_help_ctx"), parent=self)

    def _reset_spectrum_zoom(self) -> None:
        if hasattr(self, "canvas"):
            self.canvas.reset_zoom()

    def _on_spectrum_zoom_changed(self, is_zoomed: bool, vmin: float, vmax: float, factor: float) -> None:
        if not hasattr(self, "zoom_range_lbl"):
            return
        if vmax <= vmin:
            self.zoom_range_lbl.setText(self._tr("zoom_no_trace"))
            self.zoom_range_lbl.setStyleSheet("font-family: 'IBM Plex Mono', monospace; font-size: 11px; color: #64748B;")
        elif is_zoomed:
            self.zoom_range_lbl.setText(self._tr("zoom_range_active", start=vmin, stop=vmax, factor=factor))
            self.zoom_range_lbl.setStyleSheet("font-family: 'IBM Plex Mono', monospace; font-size: 11px; font-weight: 600; color: #22D3EE;")
        else:
            self.zoom_range_lbl.setText(self._tr("zoom_range_full", start=vmin, stop=vmax))
            self.zoom_range_lbl.setStyleSheet("font-family: 'IBM Plex Mono', monospace; font-size: 11px; color: #94A3B8;")
        self.zoom_reset_btn.setEnabled(is_zoomed)
        self.apply_range_btn.setEnabled(is_zoomed and bool(self._selected_band_id))

    def _apply_zoomed_range_to_band(self) -> None:
        rng = self.canvas.current_view_range()
        if rng is None or not self.canvas.is_zoomed():
            return
        new_start = round(rng[0], 3)
        new_stop = round(rng[1], 3)
        prof = next((p for p in self._config.profiles if p.id == self._selected_band_id), None)
        if prof is None:
            return

        candidate = BandProfile(
            id=prof.id,
            name=prof.name,
            enabled=prof.enabled,
            start_mhz=new_start,
            stop_mhz=new_stop,
            pts=prof.pts,
            rbw_khz=prof.rbw_khz,
            cat=prof.cat,
            snr_thresh_db=prof.snr_thresh_db,
            qc=prof.qc,
        )
        errs = validate_band_profile(candidate)
        if errs:
            QMessageBox.warning(
                self,
                self._tr("dlg_apply_range_title"),
                self._tr("dlg_apply_range_invalid", errs="\n".join(errs)),
            )
            return

        reply = QMessageBox.question(
            self,
            self._tr("dlg_apply_range_title"),
            self._tr(
                "dlg_apply_range_confirm",
                name=prof.name,
                start=new_start,
                stop=new_stop,
                old_start=prof.start_mhz,
                old_stop=prof.stop_mhz,
            ),
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.Yes,
        )
        if reply != QMessageBox.Yes:
            return

        prof.start_mhz = new_start
        prof.stop_mhz = new_stop
        self._traces_by_band.pop(prof.id, None)
        self._populate_config_table()
        self._populate_band_list()
        self.canvas.reset_zoom()
        self._update_selected_spectrum()
        if self._worker:
            self._worker.update_config(self._config)
        save_config(self._config, CONFIG_PATH)
        QMessageBox.information(
            self,
            self._tr("dlg_apply_range_title"),
            self._tr("dlg_apply_range_done", name=prof.name, start=new_start, stop=new_stop),
        )

    def _build_live_tab(self) -> None:
        tab = QWidget()
        layout = QHBoxLayout(tab)
        self.main_h_splitter = QSplitter(Qt.Horizontal)
        self.main_h_splitter.setHandleWidth(6)
        self.main_h_splitter.setChildrenCollapsible(False)

        # Left Rail: Async CSV Auto-Save + Frequency Ranges
        left_rail = QWidget()
        left_rail.setMinimumWidth(300)
        left_rail_lay = QVBoxLayout(left_rail)
        left_rail_lay.setContentsMargins(0, 0, 0, 0)

        self.csv_box = QGroupBox(self._tr("group_csv_autosave"))
        csv_box_lay = QVBoxLayout(self.csv_box)
        csv_top = QHBoxLayout()
        self.live_csv_enable_cb = QCheckBox(
            self._tr("csv_active") if self._config.csv.enabled else self._tr("csv_paused")
        )
        self.live_csv_enable_cb.setChecked(self._config.csv.enabled)
        self.live_csv_enable_cb.toggled.connect(self._toggle_live_autosave)
        csv_top.addWidget(self.live_csv_enable_cb)
        csv_top.addStretch(1)
        csv_box_lay.addLayout(csv_top)

        path_row = QHBoxLayout()
        self.live_csv_path_lbl = QLabel(f"{self._config.csv.directory_path}/{self._config.csv.filename_pattern}")
        self.live_csv_path_lbl.setWordWrap(False)
        self.live_csv_browse_btn = QPushButton("...")
        self.live_csv_browse_btn.setFixedWidth(34)
        self.live_csv_browse_btn.setToolTip(self._tr("csv_path_tooltip"))
        self.live_csv_browse_btn.clicked.connect(self._change_default_storage_path)
        path_row.addWidget(self.live_csv_path_lbl, 1)
        path_row.addWidget(self.live_csv_browse_btn)
        csv_box_lay.addLayout(path_row)

        self.export_csv_btn = QPushButton(self._tr("btn_export_csv"))
        self.export_csv_btn.clicked.connect(self._export_scanned_csv)
        csv_box_lay.addWidget(self.export_csv_btn)
        left_rail_lay.addWidget(self.csv_box)

        self.band_panel = QGroupBox(self._tr("group_freq_ranges"))
        band_layout = QVBoxLayout(self.band_panel)
        band_layout.setSpacing(6)

        header_row = QHBoxLayout()
        self.band_count_lbl = QLabel()
        self.band_count_lbl.setStyleSheet("font-family: 'IBM Plex Mono', monospace; font-size: 11px; color: #64748B;")
        self.enable_all_btn = QPushButton(self._tr("btn_all_on"))
        self.enable_all_btn.setObjectName("LinkBtn")
        self.disable_all_btn = QPushButton(self._tr("btn_all_off"))
        self.disable_all_btn.setObjectName("LinkBtn")
        self.disable_all_btn.setStyleSheet("color: #94A3B8;")
        self.enable_all_btn.clicked.connect(lambda: self._set_all_bands(True))
        self.disable_all_btn.clicked.connect(lambda: self._set_all_bands(False))
        header_row.addWidget(self.band_count_lbl, 1)
        header_row.addWidget(self.enable_all_btn)
        header_row.addWidget(QLabel("/"))
        header_row.addWidget(self.disable_all_btn)
        band_layout.addLayout(header_row)

        self.band_hint_lbl = QLabel(self._tr("band_hint"))
        self.band_hint_lbl.setStyleSheet("font-size: 10px; color: #64748B;")
        self.band_hint_lbl.setWordWrap(True)
        band_layout.addWidget(self.band_hint_lbl)

        self.band_list = QListWidget()
        self.band_list.setSelectionMode(QListWidget.SingleSelection)
        self.band_list.currentItemChanged.connect(self._on_band_item_selected)
        self.band_list.itemDoubleClicked.connect(self._on_band_item_double_clicked)
        band_layout.addWidget(self.band_list, 1)

        left_rail_lay.addWidget(self.band_panel, 1)
        self.main_h_splitter.addWidget(left_rail)

        # Right Monitor Pane: Vertical Splitter (Resizable Spectrum Pane <-> Noise Panel & Live Signal Log)
        self.right_v_splitter = QSplitter(Qt.Vertical)
        self.right_v_splitter.setHandleWidth(6)
        self.right_v_splitter.setChildrenCollapsible(False)

        # Top pane: Zoom Toolbar + Expanding Spectrum Canvas
        spectrum_pane = QWidget()
        spectrum_pane.setMinimumHeight(180)
        spectrum_lay = QVBoxLayout(spectrum_pane)
        spectrum_lay.setContentsMargins(0, 0, 0, 0)
        spectrum_lay.setSpacing(6)

        zoom_bar = QHBoxLayout()
        zoom_bar.setContentsMargins(0, 0, 0, 0)
        zoom_bar.setSpacing(6)
        self.zoom_range_lbl = QLabel(self._tr("zoom_no_trace"))
        self.zoom_range_lbl.setStyleSheet("font-family: 'IBM Plex Mono', monospace; font-size: 11px; color: #94A3B8;")
        self.zoom_out_btn = QPushButton(self._tr("btn_zoom_out"))
        self.zoom_out_btn.setObjectName("ZoomBtn")
        self.zoom_out_btn.setFixedWidth(32)
        self.zoom_in_btn = QPushButton(self._tr("btn_zoom_in"))
        self.zoom_in_btn.setObjectName("ZoomBtn")
        self.zoom_in_btn.setFixedWidth(32)
        self.apply_range_btn = QPushButton(self._tr("btn_apply_zoom_range"))
        self.apply_range_btn.setObjectName("ZoomBtn")
        self.apply_range_btn.setEnabled(False)
        self.zoom_reset_btn = QPushButton(self._tr("btn_zoom_reset"))
        self.zoom_reset_btn.setObjectName("ResetZoomBtn")
        self.zoom_reset_btn.setEnabled(False)

        zoom_bar.addWidget(self.zoom_range_lbl, 1)
        zoom_bar.addWidget(self.zoom_out_btn)
        zoom_bar.addWidget(self.zoom_in_btn)
        zoom_bar.addWidget(self.apply_range_btn)
        zoom_bar.addWidget(self.zoom_reset_btn)
        spectrum_lay.addLayout(zoom_bar)

        self.canvas = SpectrumCanvas(lang=self._lang)
        self.canvas.zoom_changed.connect(self._on_spectrum_zoom_changed)
        self.zoom_in_btn.clicked.connect(self.canvas.zoom_in)
        self.zoom_out_btn.clicked.connect(self.canvas.zoom_out)
        self.apply_range_btn.clicked.connect(self._apply_zoomed_range_to_band)
        self.zoom_reset_btn.clicked.connect(self.canvas.reset_zoom)
        spectrum_lay.addWidget(self.canvas, 1)
        self.right_v_splitter.addWidget(spectrum_pane)

        # Bottom pane: Noise Calibration Panel + Filterable Live Signal Log Table
        log_pane = QWidget()
        log_pane.setMinimumHeight(140)
        log_lay = QVBoxLayout(log_pane)
        log_lay.setContentsMargins(0, 4, 0, 0)
        log_lay.setSpacing(6)

        # Noise Floor & Real-Data Base Noise Calibration Panel
        self.noise_box = QGroupBox(self._tr("group_noise"))
        noise_lay = QHBoxLayout(self.noise_box)
        self.noise_mode_combo = QComboBox()
        self.noise_mode_combo.addItem(self._tr("mode_adaptive"), "adaptive")
        self.noise_mode_combo.addItem(self._tr("mode_calibrated"), "calibrated")
        self.noise_mode_combo.addItem(self._tr("mode_manual"), "manual")
        mode_idx = max(0, self.noise_mode_combo.findData(self._config.noise.mode))
        self.noise_mode_combo.setCurrentIndex(mode_idx)
        self.noise_mode_combo.currentIndexChanged.connect(self._on_noise_settings_changed)
        self.noise_pct_spin = QSpinBox()
        self.noise_pct_spin.setRange(10, 50)
        self.noise_pct_spin.setValue(self._config.noise.adaptive_percentile)
        self.noise_pct_spin.valueChanged.connect(self._on_noise_settings_changed)
        self.cal_sweeps_spin = QSpinBox()
        self.cal_sweeps_spin.setRange(1, 50)
        self.cal_sweeps_spin.setValue(self._config.noise.calibration_sweeps)
        self.cal_sweeps_spin.valueChanged.connect(self._on_noise_settings_changed)
        self.noise_readout_lbl = QLabel(self._tr("noise_uncalibrated_generic"))
        self.cal_btn = QPushButton(self._tr("btn_measure_base"))
        self.cal_btn.setObjectName("PrimaryBtn")
        self.cal_btn.clicked.connect(self._calibrate_base_noise)
        self.noise_mode_lbl = QLabel(self._tr("lbl_mode"))
        self.noise_pct_lbl = QLabel(self._tr("lbl_pctl"))
        self.cal_sweeps_lbl = QLabel(self._tr("lbl_sweeps"))
        noise_lay.addWidget(self.noise_mode_lbl)
        noise_lay.addWidget(self.noise_mode_combo)
        noise_lay.addWidget(self.noise_pct_lbl)
        noise_lay.addWidget(self.noise_pct_spin)
        noise_lay.addWidget(self.cal_sweeps_lbl)
        noise_lay.addWidget(self.cal_sweeps_spin)
        noise_lay.addWidget(self.cal_btn)
        noise_lay.addWidget(self.noise_readout_lbl, 1)
        log_lay.addWidget(self.noise_box)

        filter_bar = QHBoxLayout()
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText(self._tr("search_live_placeholder"))
        self.search_input.textChanged.connect(self._apply_live_filters)
        self.band_filter = QComboBox()
        self.band_filter.addItem(self._tr("filter_all_bands"), "__ALL__")
        for p in self._config.profiles:
            self.band_filter.addItem(p.name, p.name)
        self.band_filter.currentIndexChanged.connect(self._apply_live_filters)
        self.status_filter = QComboBox()
        self.status_filter.addItem(self._tr("filter_all_signals"), "all")
        self.status_filter.addItem(self._tr("filter_anomalies_only"), "anomalies")
        self.status_filter.addItem(self._tr("filter_nominal_only"), "nominal")
        self.status_filter.currentIndexChanged.connect(self._apply_live_filters)
        filter_bar.addWidget(self.search_input, 2)
        filter_bar.addWidget(self.band_filter, 1)
        filter_bar.addWidget(self.status_filter, 1)
        log_lay.addLayout(filter_bar)

        self.live_table = QTableWidget(0, 9)
        self.live_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.live_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.live_table.cellClicked.connect(self._on_live_table_row_clicked)
        log_lay.addWidget(self.live_table, 1)

        self.right_v_splitter.addWidget(log_pane)
        self.right_v_splitter.setStretchFactor(0, 2)
        self.right_v_splitter.setStretchFactor(1, 3)
        self.right_v_splitter.setSizes([320, 440])

        self.main_h_splitter.addWidget(self.right_v_splitter)
        self.main_h_splitter.setSizes([320, 1020])
        layout.addWidget(self.main_h_splitter)
        self._populate_band_list()
        self._update_selected_spectrum()
        self.tabs.addTab(tab, self._tr("tab_live"))

    def _build_anomaly_tab(self) -> None:
        tab = QWidget()
        lay = QVBoxLayout(tab)
        bar = QHBoxLayout()
        self.anom_search = QLineEdit()
        self.anom_search.setPlaceholderText(self._tr("search_anom_placeholder"))
        self.anom_search.textChanged.connect(self._refresh_anomaly_table)
        self.anom_btn_csv = QPushButton(self._tr("btn_export_csv"))
        self.anom_btn_pdf = QPushButton(self._tr("btn_export_pdf"))
        self.anom_btn_xlsx = QPushButton(self._tr("btn_export_excel"))
        self.anom_btn_clear = QPushButton(self._tr("btn_clear_log"))
        self.anom_btn_csv.clicked.connect(self._export_anomalies_csv)
        self.anom_btn_pdf.clicked.connect(self._export_anomalies_pdf)
        self.anom_btn_xlsx.clicked.connect(self._export_excel)
        self.anom_btn_clear.clicked.connect(self._clear_anomalies)
        bar.addWidget(self.anom_search, 1)
        bar.addWidget(self.anom_btn_csv)
        bar.addWidget(self.anom_btn_pdf)
        bar.addWidget(self.anom_btn_xlsx)
        bar.addWidget(self.anom_btn_clear)
        lay.addLayout(bar)

        self.anom_table = QTableWidget(0, 9)
        self.anom_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.anom_table.setEditTriggers(QTableWidget.NoEditTriggers)
        lay.addWidget(self.anom_table, 1)
        self.tabs.addTab(tab, self._tr("tab_anomalies", count=0))

    def _build_config_tab(self) -> None:
        tab = QWidget()
        lay = QVBoxLayout(tab)

        # Async CSV Storage Settings
        self.csv_group = QGroupBox(self._tr("group_csv_config"))
        csv_form = QFormLayout(self.csv_group)
        self.csv_enable_cb = QCheckBox(self._tr("cb_auto_csv"))
        self.csv_enable_cb.setChecked(self._config.csv.enabled)
        self.csv_dir_edit = QLineEdit(self._config.csv.directory_path)
        self.csv_pattern_edit = QLineEdit(self._config.csv.filename_pattern)
        self.csv_flush_spin = QSpinBox()
        self.csv_flush_spin.setRange(250, 60000)
        self.csv_flush_spin.setValue(self._config.csv.flush_interval_ms)
        self.csv_batch_spin = QSpinBox()
        self.csv_batch_spin.setRange(1, 500)
        self.csv_batch_spin.setValue(self._config.csv.batch_size)
        self.csv_browse_btn = QPushButton(self._tr("btn_choose_folder"))
        self.csv_browse_btn.clicked.connect(self._browse_csv_dir)
        dir_row = QHBoxLayout()
        dir_row.addWidget(self.csv_dir_edit, 1)
        dir_row.addWidget(self.csv_browse_btn)
        self.csv_dir_lbl = QLabel(self._tr("lbl_target_dir"))
        self.csv_pattern_lbl = QLabel(self._tr("lbl_filename_pattern"))
        self.csv_flush_lbl = QLabel(self._tr("lbl_flush_interval"))
        self.csv_batch_lbl = QLabel(self._tr("lbl_batch_size"))
        csv_form.addRow(self.csv_enable_cb)
        csv_form.addRow(self.csv_dir_lbl, dir_row)
        csv_form.addRow(self.csv_pattern_lbl, self.csv_pattern_edit)
        csv_form.addRow(self.csv_flush_lbl, self.csv_flush_spin)
        csv_form.addRow(self.csv_batch_lbl, self.csv_batch_spin)
        lay.addWidget(self.csv_group)

        # Editable Ranges & QC Table
        self.qc_group = QGroupBox(self._tr("group_qc_config"))
        qc_lay = QVBoxLayout(self.qc_group)
        self.cfg_table = QTableWidget(len(self._config.profiles), 12)
        self.cfg_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self._populate_config_table()
        qc_lay.addWidget(self.cfg_table, 1)

        self.save_cfg_btn = QPushButton(self._tr("btn_apply_config"))
        self.save_cfg_btn.setObjectName("PrimaryBtn")
        self.save_cfg_btn.clicked.connect(self._apply_config_changes)
        qc_lay.addWidget(self.save_cfg_btn)
        lay.addWidget(self.qc_group, 1)
        self.tabs.addTab(tab, self._tr("tab_config"))

    def _populate_config_table(self) -> None:
        self.cfg_table.setRowCount(len(self._config.profiles))
        for r, p in enumerate(self._config.profiles):
            vals = [
                p.name,
                str(p.start_mhz),
                str(p.stop_mhz),
                str(p.pts),
                str(p.rbw_khz),
                str(p.snr_thresh_db),
                str(p.qc.min_peak_dbm),
                str(p.qc.max_peak_dbm),
                str(p.qc.min_bw_khz),
                str(p.qc.max_bw_khz),
                str(p.qc.max_snr_db),
                p.cat,
            ]
            for c, v in enumerate(vals):
                self.cfg_table.setItem(r, c, QTableWidgetItem(v))

    def _apply_config_changes(self) -> None:
        new_csv = AsyncCsvConfig(
            enabled=self.csv_enable_cb.isChecked(),
            directory_path=self.csv_dir_edit.text().strip(),
            filename_pattern=self.csv_pattern_edit.text().strip(),
            flush_interval_ms=self.csv_flush_spin.value(),
            batch_size=self.csv_batch_spin.value(),
            max_rows_per_file=self._config.csv.max_rows_per_file,
        )
        csv_errs = validate_csv_config(new_csv)
        if csv_errs:
            QMessageBox.warning(self, self._tr("dlg_csv_err_title"), "\n".join(csv_errs))
            return

        updated_profiles: List[BandProfile] = []
        for r, orig in enumerate(self._config.profiles):
            try:
                p = BandProfile(
                    id=orig.id,
                    name=self.cfg_table.item(r, 0).text().strip(),
                    enabled=orig.enabled,
                    start_mhz=float(self.cfg_table.item(r, 1).text()),
                    stop_mhz=float(self.cfg_table.item(r, 2).text()),
                    pts=int(float(self.cfg_table.item(r, 3).text())),
                    rbw_khz=float(self.cfg_table.item(r, 4).text()),
                    snr_thresh_db=float(self.cfg_table.item(r, 5).text()),
                    cat=self.cfg_table.item(r, 11).text().strip() or orig.cat,
                    qc=QcLimits(
                        min_peak_dbm=float(self.cfg_table.item(r, 6).text()),
                        max_peak_dbm=float(self.cfg_table.item(r, 7).text()),
                        min_bw_khz=float(self.cfg_table.item(r, 8).text()),
                        max_bw_khz=float(self.cfg_table.item(r, 9).text()),
                        max_snr_db=float(self.cfg_table.item(r, 10).text()),
                    ),
                )
            except ValueError:
                QMessageBox.warning(
                    self,
                    self._tr("dlg_num_err_title"),
                    self._tr("dlg_num_err_msg", row=r + 1),
                )
                return

            errs = validate_band_profile(p)
            if errs:
                QMessageBox.warning(self, self._tr("dlg_qc_err_title", name=p.name), "\n".join(errs))
                return
            updated_profiles.append(p)

        self._config.csv = new_csv
        self._config.profiles = updated_profiles
        self._csv_writer.update_config(new_csv)
        self.live_csv_enable_cb.setChecked(new_csv.enabled)
        self.live_csv_enable_cb.setText(self._tr("csv_active") if new_csv.enabled else self._tr("csv_paused"))
        self.live_csv_path_lbl.setText(f"{new_csv.directory_path}/{new_csv.filename_pattern}")
        self._populate_band_list()
        if self._worker:
            self._worker.update_config(self._config)
        save_config(self._config, CONFIG_PATH)
        QMessageBox.information(self, self._tr("dlg_cfg_saved_title"), self._tr("dlg_cfg_saved_msg"))

    def _on_noise_settings_changed(self) -> None:
        mode = self.noise_mode_combo.currentData()
        if mode in ("adaptive", "calibrated", "manual"):
            self._config.noise.mode = mode
        self._config.noise.adaptive_percentile = self.noise_pct_spin.value()
        self._config.noise.calibration_sweeps = self.cal_sweeps_spin.value()
        if self._worker:
            self._worker.update_config(self._config)
        save_config(self._config, CONFIG_PATH)

    def _calibrate_base_noise(self) -> None:
        """Measures real-data base noise safely without conflicting over an already-open COM port."""
        prof = next((p for p in self._config.profiles if p.id == self._selected_band_id), None)
        if prof is None:
            enabled = [p for p in self._config.profiles if p.enabled]
            prof = enabled[0] if enabled else None
        if prof is None:
            QMessageBox.warning(self, self._tr("dlg_no_band_title"), self._tr("dlg_no_band_msg"))
            return

        if self._cal_worker and self._cal_worker.isRunning():
            return

        n_sweeps = self.cal_sweeps_spin.value()
        pct = self.noise_pct_spin.value()
        self.cal_btn.setEnabled(False)
        self.cal_btn.setText(self._tr("btn_calibrating"))
        self.noise_readout_lbl.setText(self._tr("noise_cal_progress", name=prof.name, done=0, total=n_sweeps))

        # If live scanner is already running, reuse its active serial port instead of reopening COM!
        if self._worker and self._worker.isRunning():
            self._worker.request_calibration(prof.id, n_sweeps, pct)
            return

        # Otherwise run calibration in a dedicated non-blocking QThread
        self._cal_worker = BaseNoiseCalibrationWorker(
            self._config, prof, n_sweeps, pct
        )
        self._cal_worker.trace_ready.connect(self._on_trace_ready)
        self._cal_worker.calibration_progress.connect(self._on_calibration_progress)
        self._cal_worker.calibration_finished.connect(self._on_calibration_finished)
        self._cal_worker.calibration_error.connect(self._on_calibration_error)
        self._cal_worker.start()

    def _on_calibration_progress(self, band_name: str, completed: int, total: int) -> None:
        self.noise_readout_lbl.setText(
            self._tr("noise_cal_progress", name=band_name, done=completed, total=total)
        )

    def _on_calibration_finished(
        self, band_id: str, band_name: str, mean_floor: float, std_floor: float, n_sweeps: int
    ) -> None:
        self.cal_btn.setEnabled(True)
        self.cal_btn.setText(self._tr("btn_measure_base"))
        self._config.noise.calibrated_baselines[band_id] = mean_floor
        self._config.noise.mode = "calibrated"
        idx = self.noise_mode_combo.findData("calibrated")
        if idx >= 0:
            self.noise_mode_combo.setCurrentIndex(idx)
        self.noise_readout_lbl.setText(
            self._tr("noise_base_done", name=band_name, mean=mean_floor, std=std_floor, n=n_sweeps)
        )
        if self._worker:
            self._worker.update_config(self._config)
        save_config(self._config, CONFIG_PATH)

    def _on_calibration_error(self, msg: str) -> None:
        self.cal_btn.setEnabled(True)
        self.cal_btn.setText(self._tr("btn_measure_base"))
        self.noise_readout_lbl.setText(self._tr("noise_cal_failed"))
        QMessageBox.critical(
            self,
            self._tr("dlg_cal_failed_title"),
            f"{msg}\n\n{self._tr('dlg_cal_failed_hint')}",
        )

    def _toggle_live_autosave(self, enabled: bool) -> None:
        self._config.csv.enabled = enabled
        self.live_csv_enable_cb.setText(self._tr("csv_active") if enabled else self._tr("csv_paused"))
        self.csv_enable_cb.setChecked(enabled)
        self._csv_writer.update_config(self._config.csv)
        save_config(self._config, CONFIG_PATH)

    def _change_default_storage_path(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, self._tr("dlg_select_dir"))
        if folder:
            self._config.csv.directory_path = folder
            self.csv_dir_edit.setText(folder)
            self.live_csv_path_lbl.setText(f"{folder}/{self._config.csv.filename_pattern}")
            self._csv_writer.update_config(self._config.csv)
            save_config(self._config, CONFIG_PATH)

    def _export_scanned_csv(self) -> None:
        try:
            path, _ = QFileDialog.getSaveFileName(
                self, self._tr("dlg_export_scanned_csv"), "tinysa_scanned_signals.csv", "CSV (*.csv)"
            )
            if path:
                export_anomalies_csv(self._all_signals, Path(path))
        except Exception:
            report_exception(*sys.exc_info(), context=self._tr("err_export_ctx"), parent=self)

    def _browse_csv_dir(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, self._tr("dlg_select_dir"))
        if folder:
            self.csv_dir_edit.setText(folder)

    def _populate_band_list(self) -> None:
        self.band_list.blockSignals(True)
        self.band_list.clear()
        self._band_row_widgets.clear()

        selected_row = 0
        for idx, prof in enumerate(self._config.profiles):
            item = QListWidgetItem(self.band_list)
            item.setData(Qt.UserRole, prof.id)
            item.setSizeHint(QSize(260, 48))

            trace = self._traces_by_band.get(prof.id)
            alerts = sum(1 for h in trace.get("hits", []) if h.get("is_anomaly")) if trace else 0
            widget = BandRowWidget(prof, lang=self._lang, parent=self.band_list)
            widget.update_profile(prof, alert_count=alerts, lang=self._lang)
            widget.toggle_requested.connect(self._toggle_band)
            self.band_list.setItemWidget(item, widget)
            self._band_row_widgets[prof.id] = widget

            if prof.id == self._selected_band_id:
                selected_row = idx

        self.band_list.blockSignals(False)
        if self.band_list.count() > 0:
            self.band_list.setCurrentRow(selected_row)
        self._update_band_count_label()

    def _update_band_count_label(self) -> None:
        enabled = sum(1 for p in self._config.profiles if p.enabled)
        self.band_count_lbl.setText(self._tr("band_count", enabled=enabled, total=len(self._config.profiles)))

    def _on_band_item_selected(
        self, current: Optional[QListWidgetItem], previous: Optional[QListWidgetItem]
    ) -> None:
        if current is None:
            return
        band_id = current.data(Qt.UserRole)
        if not band_id:
            return
        self._selected_band_id = band_id
        self._update_selected_spectrum()

    def _on_band_item_double_clicked(self, item: QListWidgetItem) -> None:
        band_id = item.data(Qt.UserRole)
        if not band_id:
            return
        for p in self._config.profiles:
            if p.id == band_id:
                self._toggle_band(band_id, not p.enabled)
                break

    def _on_live_table_row_clicked(self, row: int, _col: int) -> None:
        item = self.live_table.item(row, 1)
        if item is None:
            return
        band_name = item.text()
        for idx, prof in enumerate(self._config.profiles):
            if prof.name == band_name:
                self.band_list.setCurrentRow(idx)
                break

    def _update_selected_spectrum(self) -> None:
        prof = next((p for p in self._config.profiles if p.id == self._selected_band_id), None)
        trace = self._traces_by_band.get(self._selected_band_id)
        if hasattr(self, "canvas"):
            default_rng = (prof.start_mhz, prof.stop_mhz) if prof is not None else None
            b_id = prof.id if prof is not None else ""
            if trace is not None:
                self.canvas.set_trace(trace, default_range=default_rng, band_id=b_id)
            elif prof is not None:
                msg = (
                    self._tr("canvas_waiting", name=prof.name, start=prof.start_mhz, stop=prof.stop_mhz)
                    if prof.enabled
                    else self._tr("canvas_band_off", name=prof.name)
                )
                self.canvas.set_trace(None, placeholder=msg, default_range=default_rng, band_id=b_id)

        if prof is not None and hasattr(self, "noise_readout_lbl"):
            base_val = self._config.noise.calibrated_baselines.get(prof.id)
            if base_val is not None:
                self.noise_readout_lbl.setText(self._tr("noise_base_value", name=prof.name, val=base_val))
            else:
                self.noise_readout_lbl.setText(self._tr("noise_base_uncal", name=prof.name))

    def _on_trace_ready(self, trace: Dict[str, Any]) -> None:
        band_id = trace.get("band_id", "")
        if band_id:
            self._traces_by_band[band_id] = trace
            prof = next((p for p in self._config.profiles if p.id == band_id), None)
            widget = self._band_row_widgets.get(band_id)
            if prof is not None and widget is not None:
                alerts = sum(1 for h in trace.get("hits", []) if h.get("is_anomaly"))
                widget.update_profile(prof, alert_count=alerts, lang=self._lang)

        if not self._selected_band_id or band_id == self._selected_band_id:
            self.canvas.set_trace(trace)

    def _toggle_band(self, band_id: str, enabled: bool) -> None:
        for p in self._config.profiles:
            if p.id == band_id:
                p.enabled = enabled
                widget = self._band_row_widgets.get(band_id)
                if widget is not None:
                    trace = self._traces_by_band.get(band_id)
                    alerts = sum(1 for h in trace.get("hits", []) if h.get("is_anomaly")) if trace else 0
                    widget.update_profile(p, alert_count=alerts, lang=self._lang)
                break
        self._update_band_count_label()
        if band_id == self._selected_band_id:
            self._update_selected_spectrum()
        if self._worker:
            self._worker.update_config(self._config)
        save_config(self._config, CONFIG_PATH)

    def _set_all_bands(self, enabled: bool) -> None:
        for p in self._config.profiles:
            p.enabled = enabled
            widget = self._band_row_widgets.get(p.id)
            if widget is not None:
                trace = self._traces_by_band.get(p.id)
                alerts = sum(1 for h in trace.get("hits", []) if h.get("is_anomaly")) if trace else 0
                widget.update_profile(p, alert_count=alerts, lang=self._lang)
        self._update_band_count_label()
        self._update_selected_spectrum()
        if self._worker:
            self._worker.update_config(self._config)
        save_config(self._config, CONFIG_PATH)

    def _toggle_scan(self) -> None:
        if self._worker and self._worker.isRunning():
            self._worker.stop()
            self._worker.wait(3000)
            self._csv_writer.stop()
            self.cal_btn.setEnabled(True)
            self.cal_btn.setText(self._tr("btn_measure_base"))
            self.start_btn.setText(self._tr("btn_start_scan"))
            return

        if self._cal_worker and self._cal_worker.isRunning():
            self._cal_worker.stop()
            self._cal_worker.wait(3000)

        self._csv_writer.start()
        self._worker = TinySAScannerWorker(self._config)
        self._worker.signal_batch_ready.connect(self._on_signals_received)
        self._worker.trace_ready.connect(self._on_trace_ready)
        self._worker.status_changed.connect(self.status_lbl.setText)
        self._worker.error_occurred.connect(self._on_scanner_error)
        self._worker.calibration_progress.connect(self._on_calibration_progress)
        self._worker.calibration_finished.connect(self._on_calibration_finished)
        self._worker.calibration_error.connect(self._on_calibration_error)
        self._worker.start()
        self.start_btn.setText(self._tr("btn_stop_scan"))

    def _on_scanner_error(self, msg: str) -> None:
        self.start_btn.setText(self._tr("btn_start_scan"))
        self.cal_btn.setEnabled(True)
        self.cal_btn.setText(self._tr("btn_measure_base"))
        QMessageBox.critical(self, self._tr("dlg_scanner_err_title"), msg)

    def _on_signals_received(self, batch: List[Dict[str, Any]]) -> None:
        for sig in batch:
            self._all_signals.insert(0, sig)
            self._csv_writer.enqueue(sig)
            if sig["is_anomaly"]:
                self._anomalies.insert(0, sig)
        self._all_signals = self._all_signals[:500]
        self.tabs.setTabText(1, self._tr("tab_anomalies", count=len(self._anomalies)))
        self._apply_live_filters()
        self._refresh_anomaly_table()

    def _apply_live_filters(self) -> None:
        q = self.search_input.text().strip().lower()
        band_data = self.band_filter.currentData()
        status_data = self.status_filter.currentData()

        rows = []
        for s in self._all_signals:
            if band_data != "__ALL__" and s["band_name"] != band_data:
                continue
            if status_data == "anomalies" and not s["is_anomaly"]:
                continue
            if status_data == "nominal" and s["is_anomaly"]:
                continue
            hay = f"{s['band_name']} {s['source']} {s['freq_mhz']} {s['breach_reason']}".lower()
            if q and q not in hay:
                continue
            rows.append(s)

        self.live_table.setRowCount(len(rows))
        for r, s in enumerate(rows):
            vals = [
                s["timestamp"],
                s["band_name"],
                s["source"],
                f"{s['freq_mhz']:.3f}",
                f"{s['bw_khz']:.1f}",
                f"{s['peak_dbm']:.1f}",
                f"+{s['snr_db']:.1f}",
                self._tr("status_anomaly") if s["is_anomaly"] else self._tr("status_nominal"),
                s["breach_reason"] or self._tr("detail_within_qc"),
            ]
            for c, v in enumerate(vals):
                item = QTableWidgetItem(v)
                if s["is_anomaly"]:
                    item.setBackground(QColor(127, 29, 29, 175))
                    item.setForeground(QColor("#FECACA"))
                self.live_table.setItem(r, c, item)

    def _refresh_anomaly_table(self) -> None:
        q = self.anom_search.text().strip().lower()
        filtered = [
            a
            for a in self._anomalies
            if not q or q in f"{a['band_name']} {a['source']} {a['breach_reason']} {a['freq_mhz']}".lower()
        ]
        self.anom_table.setRowCount(len(filtered))
        for r, a in enumerate(filtered):
            sev_label = self._tr("sev_critical") if a["severity"] == "Critical" else self._tr("sev_high")
            vals = [
                a["timestamp"],
                sev_label,
                a["band_name"],
                a["source"],
                f"{a['freq_mhz']:.3f}",
                f"{a['bw_khz']:.1f}",
                f"{a['peak_dbm']:.1f}",
                f"+{a['snr_db']:.1f}",
                a["breach_reason"],
            ]
            for c, v in enumerate(vals):
                item = QTableWidgetItem(v)
                item.setBackground(QColor(127, 29, 29, 130))
                item.setForeground(QColor("#FEE2E2"))
                self.anom_table.setItem(r, c, item)

    def _refresh_csv_status(self) -> None:
        self.csv_status_lbl.setText(
            self._tr(
                "csv_stats",
                written=self._csv_writer.rows_written,
                queued=self._csv_writer.queued_count,
            )
        )

    def _clear_anomalies(self) -> None:
        self._anomalies.clear()
        self.tabs.setTabText(1, self._tr("tab_anomalies", count=0))
        self._refresh_anomaly_table()

    def _export_excel(self) -> None:
        try:
            path, _ = QFileDialog.getSaveFileName(
                self, self._tr("dlg_export_excel"), "tinysa_anomalies.xlsx", "Excel (*.xlsx)"
            )
            if path:
                export_anomalies_excel(self._anomalies, self._config, len(self._all_signals), Path(path))
                QMessageBox.information(
                    self,
                    self._tr("dlg_export_done_title"),
                    self._tr("dlg_export_done_msg", path=path),
                )
        except Exception:
            report_exception(*sys.exc_info(), context=self._tr("err_export_ctx"), parent=self)

    def _export_anomalies_csv(self) -> None:
        try:
            path, _ = QFileDialog.getSaveFileName(
                self, self._tr("dlg_export_anom_csv"), "tinysa_anomalies.csv", "CSV (*.csv)"
            )
            if path:
                export_anomalies_csv(self._anomalies, Path(path))
        except Exception:
            report_exception(*sys.exc_info(), context=self._tr("err_export_ctx"), parent=self)

    def _export_anomalies_pdf(self) -> None:
        try:
            path, _ = QFileDialog.getSaveFileName(
                self, self._tr("dlg_export_anom_pdf"), "tinysa_anomalies.pdf", "PDF (*.pdf)"
            )
            if path:
                export_anomalies_pdf(self._anomalies, len(self._all_signals), Path(path))
        except Exception:
            report_exception(*sys.exc_info(), context=self._tr("err_export_ctx"), parent=self)

    def _save_ui_state(self) -> None:
        """Persists window layout, selected band, active tab, filters, and scan state."""
        try:
            geom_b64 = base64.b64encode(bytes(self.saveGeometry())).decode("ascii")
            state = {
                "window_geometry": geom_b64,
                "window_maximized": self.isMaximized(),
                "active_tab": self.tabs.currentIndex(),
                "selected_band_id": self._selected_band_id,
                "h_splitter_sizes": self.main_h_splitter.sizes(),
                "v_splitter_sizes": self.right_v_splitter.sizes(),
                "search_text": self.search_input.text(),
                "band_filter": self.band_filter.currentData(),
                "status_filter": self.status_filter.currentData(),
                "anom_search": self.anom_search.text(),
                "cal_sweeps": self.cal_sweeps_spin.value(),
                "was_scanning": bool(self._worker and self._worker.isRunning()),
            }
            UI_STATE_PATH.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass

    def _restore_ui_state(self) -> None:
        """Restores the last session UI state saved before closing."""
        if not UI_STATE_PATH.exists():
            return
        try:
            state = json.loads(UI_STATE_PATH.read_text(encoding="utf-8"))
            if not isinstance(state, dict):
                return

            geom_b64 = state.get("window_geometry")
            if isinstance(geom_b64, str) and geom_b64:
                self.restoreGeometry(QByteArray(base64.b64decode(geom_b64)))
            if state.get("window_maximized"):
                self.setWindowState(self.windowState() | Qt.WindowMaximized)

            h_sizes = state.get("h_splitter_sizes")
            if isinstance(h_sizes, list) and len(h_sizes) == 2 and all(isinstance(v, int) and v > 40 for v in h_sizes):
                self.main_h_splitter.setSizes(h_sizes)
            v_sizes = state.get("v_splitter_sizes")
            if isinstance(v_sizes, list) and len(v_sizes) == 2 and all(isinstance(v, int) and v > 40 for v in v_sizes):
                self.right_v_splitter.setSizes(v_sizes)

            tab_idx = state.get("active_tab")
            if isinstance(tab_idx, int) and 0 <= tab_idx < self.tabs.count():
                self.tabs.setCurrentIndex(tab_idx)

            saved_band = state.get("selected_band_id")
            if isinstance(saved_band, str) and any(p.id == saved_band for p in self._config.profiles):
                self._selected_band_id = saved_band
                self._populate_band_list()
                self._update_selected_spectrum()

            if isinstance(state.get("search_text"), str):
                self.search_input.setText(state["search_text"])
            if state.get("band_filter") is not None:
                b_idx = self.band_filter.findData(state["band_filter"])
                if b_idx >= 0:
                    self.band_filter.setCurrentIndex(b_idx)
            if state.get("status_filter") is not None:
                s_idx = self.status_filter.findData(state["status_filter"])
                if s_idx >= 0:
                    self.status_filter.setCurrentIndex(s_idx)
            if isinstance(state.get("anom_search"), str):
                self.anom_search.setText(state["anom_search"])
            cal_sweeps = state.get("cal_sweeps")
            if isinstance(cal_sweeps, int) and 1 <= cal_sweeps <= 50:
                self.cal_sweeps_spin.setValue(cal_sweeps)

            if state.get("was_scanning"):
                QTimer.singleShot(350, self._auto_resume_scan_if_connected)
        except Exception:
            pass

    def _auto_resume_scan_if_connected(self) -> None:
        """Auto-resumes scanning on launch only if tinySA Ultra USB hardware is attached."""
        try:
            find_tinysa_port()
        except Exception:
            return
        if not (self._worker and self._worker.isRunning()):
            self._toggle_scan()

    def closeEvent(self, event) -> None:  # type: ignore[override]
        # Persist active state and config BEFORE stopping scanner so was_scanning is captured accurately
        try:
            save_config(self._config, CONFIG_PATH)
        except Exception:
            pass
        self._save_ui_state()

        if self._cal_worker and self._cal_worker.isRunning():
            self._cal_worker.stop()
            self._cal_worker.wait(3000)
        if self._worker and self._worker.isRunning():
            self._worker.stop()
            self._worker.wait(3000)
        self._csv_writer.stop()
        super().closeEvent(event)


if __name__ == "__main__":
    app = SafeApplication(sys.argv)
    app.setStyleSheet(DARK_QSS)
    win: Optional[MainWindow] = None
    install_global_exception_handlers(app, lambda: win.current_language() if win is not None else "uk")
    try:
        win = MainWindow()
        win.show()
    except Exception:
        report_exception(*sys.exc_info(), context=tr("uk", "err_startup_ctx"))
        sys.exit(1)
    sys.exit(app.exec_())
