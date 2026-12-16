"""Illustrated bilingual Help Dialog with annotated miniature screenshots for SpectrumQC."""
from __future__ import annotations

from typing import Dict, List, Optional, Tuple

from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import QBrush, QColor, QFont, QFontDatabase, QPainter, QPainterPath, QPen, QPixmap
from PyQt5.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QScrollArea,
    QSplitter,
    QVBoxLayout,
    QWidget,
)


def _sys_font(size_pt: float, weight: int = QFont.Normal, mono: bool = False) -> QFont:
    """Returns a cross-platform system UI or monospace font using float-safe setPointSizeF."""
    base = QFontDatabase.systemFont(
        QFontDatabase.FixedFont if mono else QFontDatabase.GeneralFont
    )
    font = QFont(base)
    font.setPointSizeF(float(size_pt))
    font.setWeight(int(weight))
    return font


def _new_pixmap(w: int, h: int) -> Tuple[QPixmap, QPainter]:
    dpr = 2.0
    pm = QPixmap(int(w * dpr), int(h * dpr))
    pm.setDevicePixelRatio(dpr)
    pm.fill(QColor("#07090E"))
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setRenderHint(QPainter.TextAntialiasing)
    # Outer frame
    p.setPen(QPen(QColor("#1E293B"), 1.2))
    p.setBrush(QBrush(QColor("#0B0E17")))
    p.drawRoundedRect(QRectF(1, 1, w - 2, h - 2), 6, 6)
    return pm, p


def _draw_badge(p: QPainter, cx: float, cy: float, num: str, color: str = "#06B6D4") -> None:
    r = 9.0
    p.setPen(QPen(QColor("#041016"), 1.5))
    p.setBrush(QBrush(QColor(color)))
    p.drawEllipse(QPointF(cx, cy), r, r)
    p.setPen(QColor("#041016"))
    p.setFont(_sys_font(8.0, QFont.Bold))
    p.drawText(QRectF(cx - r, cy - r, r * 2, r * 2), Qt.AlignCenter, num)


def _draw_btn(
    p: QPainter,
    rect: QRectF,
    text: str,
    primary: bool = False,
    border: str = "#334155",
    bg: str = "#1E293B",
    fg: str = "#F8FAFC",
) -> None:
    if primary:
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(QColor("#06B6D4")))
        p.drawRoundedRect(rect, 4, 4)
        p.setPen(QColor("#041016"))
    else:
        p.setPen(QPen(QColor(border), 1.0))
        p.setBrush(QBrush(QColor(bg)))
        p.drawRoundedRect(rect, 4, 4)
        p.setPen(QColor(fg))
    p.setFont(_sys_font(8.0, QFont.DemiBold))
    p.drawText(rect, Qt.AlignCenter, text)


def _draw_input(p: QPainter, rect: QRectF, text: str, fg: str = "#CBD5E1") -> None:
    p.setPen(QPen(QColor("#334155"), 1.0))
    p.setBrush(QBrush(QColor("#111827")))
    p.drawRoundedRect(rect, 3, 3)
    p.setPen(QColor(fg))
    p.setFont(_sys_font(8.0))
    p.drawText(rect.adjusted(6, 0, -6, 0), Qt.AlignVCenter | Qt.AlignLeft, text)


def _render_shot_toolbar(lang: str) -> QPixmap:
    w, h = 540, 108
    pm, p = _new_pixmap(w, h)
    uk = lang == "uk"
    try:
        # Top bar container
        p.setPen(QPen(QColor("#1E293B"), 1))
        p.setBrush(QBrush(QColor("#0F141D")))
        p.drawRoundedRect(QRectF(10, 30, w - 20, 44), 4, 4)

        # 1. Status text
        p.setPen(QColor("#E2E8F0"))
        p.setFont(_sys_font(8.0))
        p.drawText(QRectF(18, 38, 130, 28), Qt.AlignVCenter | Qt.AlignLeft, "tinySA COM11")
        _draw_badge(p, 58, 22, "1")

        # 2. CSV Counter
        p.setPen(QColor("#94A3B8"))
        p.drawText(QRectF(140, 38, 110, 28), Qt.AlignVCenter | Qt.AlignLeft, "CSV: 142 | 0")
        _draw_badge(p, 185, 22, "2")

        # 3. Language selector
        _draw_input(p, QRectF(252, 39, 76, 26), "Українська" if uk else "English", "#F8FAFC")
        _draw_badge(p, 290, 22, "3")

        # 4. Help button
        _draw_btn(p, QRectF(334, 39, 58, 26), "? F1", border="#06B6D4", bg="#0E2A35", fg="#67E8F9")
        _draw_badge(p, 363, 22, "4", "#38BDF8")

        # 5. Excel button
        _draw_btn(p, QRectF(398, 39, 58, 26), "Excel")
        _draw_badge(p, 427, 22, "5")

        # 6. Start/Stop button
        _draw_btn(p, QRectF(462, 39, 62, 26), "Старт" if uk else "Start", primary=True)
        _draw_badge(p, 493, 22, "6", "#34D399")

        # Tabs preview below
        tabs = ["Живий монітор", "Журнал (3)", "Діапазони та КЯ"] if uk else ["Live Monitor", "Anomaly Log (3)", "Band & QC"]
        tx = 12
        for idx, t in enumerate(tabs):
            rect = QRectF(tx, 80, 118, 20)
            p.setPen(QPen(QColor("#06B6D4" if idx == 0 else "#1E293B"), 1))
            p.setBrush(QBrush(QColor("#162032" if idx == 0 else "#0F141D")))
            p.drawRect(rect)
            p.setPen(QColor("#22D3EE" if idx == 0 else "#94A3B8"))
            p.setFont(_sys_font(7.5, QFont.DemiBold if idx == 0 else QFont.Normal))
            p.drawText(rect, Qt.AlignCenter, t)
            tx += 122
    finally:
        p.end()
    return pm


def _render_shot_spectrum(lang: str) -> QPixmap:
    w, h = 540, 208
    pm, p = _new_pixmap(w, h)
    uk = lang == "uk"
    try:
        # Mini zoom toolbar at top
        p.setPen(QPen(QColor("#1E293B"), 1))
        p.setBrush(QBrush(QColor("#0F141D")))
        p.drawRoundedRect(QRectF(10, 8, w - 20, 26), 4, 4)

        p.setPen(QColor("#22D3EE"))
        p.setFont(_sys_font(8.0, QFont.Bold, mono=True))
        p.drawText(QRectF(18, 10, 195, 22), Qt.AlignVCenter | Qt.AlignLeft, "118.40–126.80 MHz  (3.2x)")
        _draw_btn(p, QRectF(230, 11, 24, 20), "-")
        _draw_btn(p, QRectF(258, 11, 24, 20), "+")
        _draw_btn(
            p,
            QRectF(288, 11, 134, 20),
            "Застосувати діапазон" if uk else "Apply Range to Band",
            border="#0E7490",
            bg="#0B2733",
            fg="#67E8F9",
        )
        _draw_btn(
            p,
            QRectF(428, 11, 96, 20),
            "Скинути (Esc)" if uk else "Reset (Esc)",
            border="#F59E0B",
            bg="#2B2110",
            fg="#FCD34D",
        )

        # Plot rect
        ml, mr, mt, mb = 48, 16, 44, 38
        pw, ph = w - ml - mr, h - mt - mb
        p.setPen(QPen(QColor("#1E293B"), 1))
        p.setBrush(QBrush(QColor("#070A12")))
        p.drawRect(QRectF(ml, mt, pw, ph))

        # Grid & Y ticks
        p.setFont(_sys_font(7.0, mono=True))
        for i in range(5):
            y = mt + ph * i / 4.0
            p.setPen(QPen(QColor("#172033"), 1))
            p.drawLine(QPointF(ml, y), QPointF(ml + pw, y))
            p.setPen(QColor("#64748B"))
            p.drawText(QRectF(4, y - 6, ml - 8, 12), Qt.AlignRight | Qt.AlignVCenter, f"{-20 - i * 25}")

        # Vertical grid & X ticks
        freqs = [110.0, 115.4, 120.8, 126.2, 131.6, 137.0]
        for i, fv in enumerate(freqs):
            x = ml + pw * i / (len(freqs) - 1)
            p.setPen(QPen(QColor("#172033"), 1))
            p.drawLine(QPointF(x, mt), QPointF(x, mt + ph))
            p.setPen(QColor("#94A3B8"))
            p.drawText(QRectF(x - 22, mt + ph + 3, 44, 14), Qt.AlignCenter, f"{fv:.1f}")

        # X axis legend
        p.setPen(QColor("#CBD5E1"))
        p.setFont(_sys_font(8.0, QFont.DemiBold))
        p.drawText(
            QRectF(ml, mt + ph + 18, pw, 16),
            Qt.AlignCenter,
            "Частота (МГц)" if uk else "Frequency (MHz)",
        )

        # QC Max line (red dashed)
        qc_y = mt + ph * 0.34
        p.setPen(QPen(QColor("#EF4444"), 1.2, Qt.DashLine))
        p.drawLine(QPointF(ml, qc_y), QPointF(ml + pw, qc_y))

        # Base Noise line (green dotted)
        nf_y = mt + ph * 0.80
        p.setPen(QPen(QColor("#34D399"), 1.2, Qt.DotLine))
        p.drawLine(QPointF(ml, nf_y), QPointF(ml + pw, nf_y))

        # Drag-zoom selection band
        sel_x1, sel_x2 = ml + pw * 0.30, ml + pw * 0.66
        p.setPen(QPen(QColor("#22D3EE"), 1.2, Qt.DashLine))
        p.setBrush(QBrush(QColor(6, 182, 212, 42)))
        p.drawRect(QRectF(sel_x1, mt, sel_x2 - sel_x1, ph))

        # Synthetic trace polyline
        path = QPainterPath()
        pts_y = [
            0.82, 0.80, 0.83, 0.79, 0.81, 0.80, 0.56, 0.24, 0.58, 0.81,
            0.82, 0.79, 0.81, 0.78, 0.82, 0.65, 0.45, 0.68, 0.80, 0.82,
            0.81, 0.79, 0.83, 0.80, 0.78, 0.81,
        ]
        for idx, norm in enumerate(pts_y):
            px = ml + pw * idx / (len(pts_y) - 1)
            py = mt + ph * norm
            if idx == 0:
                path.moveTo(px, py)
            else:
                path.lineTo(px, py)
        p.setPen(QPen(QColor("#06B6D4"), 1.6))
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)

        # Anomaly highlight circle on peak above QC Max
        ax = ml + pw * 7 / (len(pts_y) - 1)
        ay = mt + ph * 0.24
        p.setPen(QPen(QColor("#EF4444"), 2.0))
        p.drawEllipse(QPointF(ax, ay), 5.5, 5.5)

        # Callout badges
        _draw_badge(p, ml + pw * 0.48, mt + 20, "1")  # Drag-select zoom region
        _draw_badge(p, ml + pw * 0.50, mt + ph + 14, "2")  # X-axis values & legend
        _draw_badge(p, 256, 21, "3")  # +/- zoom buttons
        _draw_badge(p, 355, 21, "4", "#38BDF8")  # Apply range to band
        _draw_badge(p, 476, 21, "5", "#F59E0B")  # Reset Esc
        _draw_badge(p, ax + 14, ay, "6", "#EF4444")  # Anomaly marker & QC line
    finally:
        p.end()
    return pm


def _render_shot_bands(lang: str) -> QPixmap:
    w, h = 540, 152
    pm, p = _new_pixmap(w, h)
    uk = lang == "uk"
    try:
        # Left panel box
        box = QRectF(18, 12, 330, 128)
        p.setPen(QPen(QColor("#1E293B"), 1))
        p.setBrush(QBrush(QColor("#0B0F19")))
        p.drawRoundedRect(box, 5, 5)

        # Header
        p.setPen(QColor("#94A3B8"))
        p.setFont(_sys_font(8.0, QFont.Bold))
        p.drawText(QRectF(28, 18, 140, 18), Qt.AlignVCenter | Qt.AlignLeft, "10 / 12 активні" if uk else "10 of 12 active")
        p.setPen(QColor("#22D3EE"))
        p.drawText(QRectF(215, 18, 120, 18), Qt.AlignVCenter | Qt.AlignRight, "Усі УВІМК / ВИМК" if uk else "All On / All Off")
        _draw_badge(p, 335, 24, "1")

        rows = [
            ("VHF Air/Radio (110-137)", "110–137 MHz · RBW 25k", True, True, "2 аномалії" if uk else "2 alerts"),
            ("UHF Radio (430-470)", "430–470 MHz · RBW 25k", True, False, ""),
            ("Wi-Fi 2.4 GHz", "2400–2484 MHz · RBW 300k", False, False, ""),
        ]
        ry = 42
        for name, meta, enabled, selected, alert_txt in rows:
            rrect = QRectF(24, ry, 318, 29)
            p.setPen(QPen(QColor("#1E293B"), 0.8))
            p.setBrush(QBrush(QColor("#162032" if selected else "#07090E")))
            p.drawRect(rrect)
            if selected:
                p.fillRect(QRectF(24, ry, 3, 29), QColor("#06B6D4"))
            p.setPen(QColor("#F1F5F9" if enabled else "#64748B"))
            p.setFont(_sys_font(8.0, QFont.DemiBold))
            p.drawText(QRectF(34, ry + 2, 230, 14), Qt.AlignVCenter | Qt.AlignLeft, name)
            p.setPen(QColor("#64748B"))
            p.setFont(_sys_font(7.0, mono=True))
            p.drawText(QRectF(34, ry + 15, 160, 12), Qt.AlignVCenter | Qt.AlignLeft, meta)
            if alert_txt:
                p.setPen(QColor("#F87171"))
                p.drawText(QRectF(192, ry + 15, 90, 12), Qt.AlignVCenter | Qt.AlignLeft, alert_txt)

            # Toggle switch pill
            sx, sy = 300, ry + 6
            p.setPen(QPen(QColor("#06B6D4" if enabled else "#334155"), 1.2))
            p.setBrush(QBrush(QColor("#0E3A4A" if enabled else "#0F172A")))
            p.drawRoundedRect(QRectF(sx, sy, 32, 16), 8, 8)
            p.setPen(Qt.NoPen)
            p.setBrush(QBrush(QColor("#22D3EE" if enabled else "#64748B")))
            p.drawEllipse(QPointF(sx + (24 if enabled else 8), sy + 8), 5, 5)
            ry += 31

        _draw_badge(p, 16, 56, "2")
        _draw_badge(p, 238, 68, "3", "#EF4444")
        _draw_badge(p, 355, 86, "4", "#34D399")

        # Right explanatory mini note
        p.setPen(QColor("#94A3B8"))
        p.setFont(_sys_font(8.0))
        note = (
            "1 клік = перегляд спектра\n2 кліки = УВІМК / ВИМК\nПеремикач = миттєвий стан"
            if uk
            else "1 click = view spectrum\n2 clicks = toggle ON/OFF\nSwitch = instant toggle"
        )
        p.drawText(QRectF(372, 34, 154, 90), Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap, note)
    finally:
        p.end()
    return pm


def _render_shot_noise(lang: str) -> QPixmap:
    w, h = 540, 102
    pm, p = _new_pixmap(w, h)
    uk = lang == "uk"
    try:
        p.setPen(QPen(QColor("#1E293B"), 1))
        p.setBrush(QBrush(QColor("#0F141D")))
        p.drawRoundedRect(QRectF(10, 26, w - 20, 56), 5, 5)

        p.setPen(QColor("#CBD5E1"))
        p.setFont(_sys_font(8.0, QFont.Bold))
        p.drawText(
            QRectF(18, 12, 340, 18),
            Qt.AlignVCenter | Qt.AlignLeft,
            "Рівень шуму та калібрування бази" if uk else "Noise Floor & Base Calibration",
        )

        _draw_input(p, QRectF(18, 42, 108, 26), "Калібрована" if uk else "Calibrated", "#F8FAFC")
        _draw_badge(p, 72, 26, "1")

        _draw_input(p, QRectF(134, 42, 48, 26), "30%")
        _draw_badge(p, 158, 26, "2")

        _draw_input(p, QRectF(190, 42, 48, 26), "10")
        _draw_badge(p, 214, 26, "3")

        _draw_btn(
            p,
            QRectF(246, 42, 134, 26),
            "Виміряти шум" if uk else "Measure Base Noise",
            primary=True,
        )
        _draw_badge(p, 313, 26, "4", "#34D399")

        p.setPen(QColor("#34D399"))
        p.setFont(_sys_font(8.0, QFont.Bold, mono=True))
        p.drawText(QRectF(388, 42, 134, 26), Qt.AlignVCenter | Qt.AlignLeft, "-104.2 dBm ±0.35")
        _draw_badge(p, 455, 26, "5", "#38BDF8")
    finally:
        p.end()
    return pm


def _render_shot_csv(lang: str) -> QPixmap:
    w, h = 540, 118
    pm, p = _new_pixmap(w, h)
    uk = lang == "uk"
    try:
        p.setPen(QPen(QColor("#1E293B"), 1))
        p.setBrush(QBrush(QColor("#0F141D")))
        p.drawRoundedRect(QRectF(14, 14, 340, 92), 5, 5)

        # Checkbox Active
        p.setPen(QPen(QColor("#10B981"), 1.2))
        p.setBrush(QBrush(QColor("#064E3B")))
        p.drawRoundedRect(QRectF(24, 26, 14, 14), 3, 3)
        p.setPen(QColor("#34D399"))
        p.setFont(_sys_font(8.5, QFont.Bold))
        p.drawText(QRectF(44, 24, 100, 18), Qt.AlignVCenter | Qt.AlignLeft, "Активно" if uk else "Active")
        _draw_badge(p, 118, 32, "1", "#34D399")

        # Path + ...
        _draw_input(p, QRectF(24, 48, 282, 22), "./scans/{date}/tinysa_qc_{date}_{session}.csv", "#94A3B8")
        _draw_btn(p, QRectF(312, 48, 32, 22), "...")
        _draw_badge(p, 165, 48, "2")
        _draw_badge(p, 344, 59, "3", "#38BDF8")

        # Export CSV button
        _draw_btn(p, QRectF(24, 76, 320, 22), "Експорт CSV" if uk else "Export CSV")
        _draw_badge(p, 184, 102, "4")

        # Token legend on right
        p.setPen(QColor("#94A3B8"))
        p.setFont(_sys_font(7.5, mono=True))
        tok = (
            "{date}    -> 2026-12-15\n{time}    -> 14-30-00\n{session} -> S143000"
        )
        p.drawText(QRectF(368, 28, 160, 74), Qt.AlignLeft | Qt.AlignTop, tok)
    finally:
        p.end()
    return pm


def _render_shot_anomalies(lang: str) -> QPixmap:
    w, h = 540, 146
    pm, p = _new_pixmap(w, h)
    uk = lang == "uk"
    try:
        # Filter bar
        _draw_input(p, QRectF(14, 16, 180, 24), "Пошук..." if uk else "Search...", "#94A3B8")
        _draw_badge(p, 104, 14, "1")

        _draw_input(p, QRectF(200, 16, 100, 24), "Усі діапазони" if uk else "All Bands")
        _draw_input(p, QRectF(306, 16, 100, 24), "Лише аномалії" if uk else "Anomalies Only")
        _draw_badge(p, 356, 14, "2")

        _draw_btn(p, QRectF(412, 16, 54, 24), "CSV")
        _draw_btn(p, QRectF(472, 16, 54, 24), "PDF")
        _draw_badge(p, 468, 14, "3", "#38BDF8")

        # Table header
        p.setPen(QPen(QColor("#1E293B"), 1))
        p.setBrush(QBrush(QColor("#111827")))
        p.drawRect(QRectF(14, 48, w - 28, 22))
        p.setPen(QColor("#94A3B8"))
        p.setFont(_sys_font(7.5, QFont.Bold))
        hdr = "Дата/Час        |  Діапазон       |  Частота   |  Пік (дБм)  |  Статус КЯ" if uk else "Date/Time       |  Band           |  Freq MHz  |  Peak dBm   |  QC Status"
        p.drawText(QRectF(20, 48, w - 40, 22), Qt.AlignVCenter | Qt.AlignLeft, hdr)

        # Anomaly red row
        p.setBrush(QBrush(QColor(127, 29, 29, 175)))
        p.drawRect(QRectF(14, 70, w - 28, 26))
        p.setPen(QColor("#FECACA"))
        p.setFont(_sys_font(7.5, mono=True))
        row1 = "14:22:08.412    |  UHF Radio      |  446.062   |   -41.2     |  АНОМАЛІЯ" if uk else "14:22:08.412    |  UHF Radio      |  446.062   |   -41.2     |  ANOMALY"
        p.drawText(QRectF(20, 70, w - 40, 26), Qt.AlignVCenter | Qt.AlignLeft, row1)
        _draw_badge(p, 502, 83, "4", "#EF4444")

        # Nominal row
        p.setBrush(QBrush(QColor("#0B0E17")))
        p.drawRect(QRectF(14, 96, w - 28, 26))
        p.setPen(QColor("#CBD5E1"))
        row2 = "14:22:09.104    |  VHF Air        |  123.450   |   -68.5     |  Норма" if uk else "14:22:09.104    |  VHF Air        |  123.450   |   -68.5     |  Nominal"
        p.drawText(QRectF(20, 96, w - 40, 26), Qt.AlignVCenter | Qt.AlignLeft, row2)
    finally:
        p.end()
    return pm


def _render_shot_config(lang: str) -> QPixmap:
    w, h = 540, 146
    pm, p = _new_pixmap(w, h)
    uk = lang == "uk"
    try:
        # CSV config top box
        p.setPen(QPen(QColor("#1E293B"), 1))
        p.setBrush(QBrush(QColor("#0F141D")))
        p.drawRoundedRect(QRectF(14, 12, w - 28, 34), 4, 4)
        _draw_input(p, QRectF(22, 18, 220, 22), "./scans/{date}")
        _draw_input(p, QRectF(248, 18, 178, 22), "tinysa_qc_{date}.csv")
        _draw_btn(p, QRectF(432, 18, 86, 22), "Папка..." if uk else "Folder...")
        _draw_badge(p, 240, 14, "1")

        # QC editable table
        p.setBrush(QBrush(QColor("#111827")))
        p.drawRect(QRectF(14, 54, w - 28, 20))
        p.setPen(QColor("#94A3B8"))
        p.setFont(_sys_font(7.5, QFont.Bold))
        hdr = "Назва        | Старт | Стоп | Точки | RBW | Мін дБм | Макс дБм | Макс SNR" if uk else "Band Name    | Start | Stop |  Pts  | RBW | Min dBm | Max dBm  | Max SNR"
        p.drawText(QRectF(20, 54, w - 40, 20), Qt.AlignVCenter | Qt.AlignLeft, hdr)
        _draw_badge(p, 160, 54, "2")
        _draw_badge(p, 385, 54, "3", "#F59E0B")

        p.setBrush(QBrush(QColor("#0B0E17")))
        p.drawRect(QRectF(14, 74, w - 28, 24))
        p.setPen(QColor("#E2E8F0"))
        p.setFont(_sys_font(7.5, mono=True))
        p.drawText(QRectF(20, 74, w - 40, 24), Qt.AlignVCenter | Qt.AlignLeft, "UHF Radio    | 430.0 | 470  |  600  |  25 |  -115   |   -50    |   48.0")

        # Apply button
        _draw_btn(
            p,
            QRectF(14, 108, w - 28, 26),
            "Перевірити та застосувати конфігурацію КЯ" if uk else "Validate & Apply Quality Control Configuration",
            primary=True,
        )
        _draw_badge(p, w - 28, 121, "4", "#34D399")
    finally:
        p.end()
    return pm


def _safe_render(fn, lang: str) -> Optional[QPixmap]:
    try:
        return fn(lang)
    except Exception:
        return None


def _build_topics(lang: str) -> List[Dict[str, object]]:
    if lang == "uk":
        return [
            {
                "id": "toolbar",
                "title": "1. Швидкий старт і верхня панель",
                "subtitle": "Запуск сканування tinySA Ultra, статус асинхронного CSV, вибір мови та експорт.",
                "shot": _safe_render(_render_shot_toolbar, lang),
                "intro": (
                    "Підключіть tinySA / tinySA Ultra через USB. Верхня панель керує життєвим циклом сканування "
                    "та швидким доступом до основних функцій."
                ),
                "callouts": [
                    ("1", "Індикатор стану", "Відображає підключений COM-порт tinySA Ultra або поточний етап калібрування."),
                    ("2", "Лічильник асинхронного CSV", "Показує кількість рядків, записаних на диск, і кількість записів у фоновій черзі."),
                    ("3", "Перемикач мови (Українська / English)", "Миттєво перекладає весь інтерфейс, підказки та графік без перезапуску; вибір зберігається у spectrum_qc_config.json."),
                    ("4", "Довідка (? F1)", "Відкриває цей інтерактивний посібник із візуальними схемами. Доступна з будь-якої вкладки клавішею F1."),
                    ("5", "Експорт аномалій Excel (.xlsx)", "Формує 3-аркушний звіт: зведення, підсвічений журнал аномалій та активні межі КЯ."),
                    ("6", "Запустити / Зупинити скан", "Запускає неблокуючий потік сканування обраних діапазонів та фоновий запис CSV."),
                ],
                "tip": "Порада: якщо tinySA зайнятий іншою програмою (наприклад, tinySA-App), закрийте її перед натисканням «Запустити скан».",
            },
            {
                "id": "spectrum",
                "title": "2. Живий спектр, вісь X і масштабування",
                "subtitle": "Точний вибір частотного діапазону, перегляд амплітуди, панорамування та скидання клавішею Esc.",
                "shot": _safe_render(_render_shot_spectrum, lang),
                "intro": (
                    "Графік живого спектра відображає криву потужності (дБм) за частотою (МГц) із лініями "
                    "максимального ліміту КЯ (червоний пунктир) і базового шуму (зелена пунктирна лінія). "
                    "Підтримується точне наближення, вибір потрібної ділянки частот та миттєве повернення до повного діапазону."
                ),
                "callouts": [
                    ("1", "Виділення діапазону ЛКМ (Drag-Zoom)", "Затисніть ліву кнопку миші та проведіть по графіку, щоб наблизити саме обраний інтервал частот. Наведення курсора показує перехрестя з точною частотою (МГц) та потужністю (дБм)."),
                    ("2", "Вісь X (значення та легенда «Частота (МГц)»)", "Автоматично оновлює поділки та кількість знаків після коми відповідно до поточного масштабу."),
                    ("3", "Кнопки «−» та «+» / Колесо миші", "Плавно зменшують або збільшують масштаб. Колесо миші масштабує точно відносно позиції курсора; ПКМ + перетягування (або Shift+ЛКМ) зсуває спектр ліворуч/праворуч."),
                    ("4", "Застосувати діапазон до профілю", "Записує поточну наближену ділянку [Старт..Стоп МГц] як новий робочий діапазон сканування для активної смуги з перевіркою КЯ."),
                    ("5", "Скинути масштаб (Esc)", "Натисніть клавішу Esc у будь-який момент (або кнопку «Скинути (Esc)», або подвійний клік по графіку), щоб повернутися до повного діапазону за замовчуванням."),
                    ("6", "Позначки аномалій і лінія КЯ", "Червоні кола виділяють сигнали, що перевищили допустимі межі КЯ (пік дБм, смугу або SNR)."),
                ],
                "tip": "Гарячі клавіші на графіку: Esc — повернення до повного діапазону; + / − — масштаб; Стрілки ← / → — зсув при збільшенні; Подвійний клік — скидання.",
            },
            {
                "id": "bands",
                "title": "3. Керування діапазонами частот",
                "subtitle": "Перемикання діапазонів сканування та вибір спектра для моніторингу.",
                "shot": _safe_render(_render_shot_bands, lang),
                "intro": (
                    "Ліва панель «Діапазони частот» дозволяє контролювати всі визначені смуги (VHF, UHF, LTE, Wi-Fi 2.4 / 5 ГГц) "
                    "без зупинки сканування."
                ),
                "callouts": [
                    ("1", "Усі УВІМК / Усі ВИМК", "Швидко вмикає або вимикає всі частотні діапазони однією дією."),
                    ("2", "Вибір рядка (один клік)", "Виділений синьою смужкою діапазон визначає, який саме спектр зараз відображається на графіку та калібрується по шуму."),
                    ("3", "Лічильник аномалій діапазону", "Червоний напис поруч із параметрами діапазону показує кількість виявлених порушень КЯ в останньому скані."),
                    ("4", "Перемикач УВІМК/ВИМК (або подвійний клік)", "Вмикає або вимикає сканування цього діапазону. Налаштування автоматично зберігається."),
                ],
                "tip": "Порада: клік по будь-якому рядку в нижній таблиці сигналів також автоматично перемикає графік на відповідний діапазон.",
            },
            {
                "id": "noise",
                "title": "4. Рівень шуму та калібрування бази",
                "subtitle": "Визначення базового рівня шуму за реальними даними для точного виявлення сигналів.",
                "shot": _safe_render(_render_shot_noise, lang),
                "intro": (
                    "Панель контролю шуму визначає точку відліку, від якої розраховується поріг виявлення "
                    "(Базовий шум + SNR). Вимірювання бази за реальними проходами зменшує хибні спрацювання."
                ),
                "callouts": [
                    ("1", "Режим рівня шуму", "Адаптивний (розрахунок перцентиля на кожному скані), Калібрована база (використовує виміряний еталон для кожного діапазону) або Ручний."),
                    ("2", "Перцентиль (%)", "Задає відсоток найнижчих точок спектра (10–50%), що використовуються для оцінки шумової полиці без впливу сильних піків."),
                    ("3", "Кількість сканів калібрування", "Скільки реальних проходів (1–50) усереднити для визначення стабільної бази та стандартного відхилення ±σ."),
                    ("4", "Виміряти базовий шум", "Запускає серію реальних вимірювань для вибраного діапазону. Безпечно використовує вже відкритий COM-порт під час живого сканування."),
                    ("5", "Поточний еталон бази", "Відображає збережене значення базового шуму в дБм та розкид (±σ) для вибраного діапазону."),
                ],
                "tip": "Рекомендація: для найкращої точності вимірюйте базовий шум з навантаженим входом (50 Ом) або в чистій зоні, після чого режим автоматично перейде на «Калібрована база».",
            },
            {
                "id": "csv",
                "title": "5. Асинхронне автозбереження CSV",
                "subtitle": "Фоновий запис усіх виявлених сигналів без затримок інтерфейсу.",
                "shot": _safe_render(_render_shot_csv, lang),
                "intro": (
                    "Окремий фоновий потік накопичує виявлені сигнали в черзі та періодично записує їх у CSV-файл, "
                    "що гарантує плавну роботу інтерфейсу навіть при інтенсивному скануванні."
                ),
                "callouts": [
                    ("1", "Прапорець Активно / Пауза", "Миттєво вмикає або призупиняє автоматичний запис нових сигналів у файл."),
                    ("2", "Поточний шлях і шаблон імені", "Підтримує динамічні токени {date}, {time}, {session} для автоматичного сортування архівів за днями та сесіями."),
                    ("3", "Кнопка «...» (Вибір каталогу)", "Дозволяє швидко змінити папку збереження за замовчуванням прямо з вкладки «Живий монітор»."),
                    ("4", "Експорт CSV", "Зберігає поточний список просканованих сигналів у вибраний вручну CSV-файл."),
                ],
                "tip": "При досягненні максимальної кількості рядків автоматично створюється файл _part2.csv, _part3.csv тощо.",
            },
            {
                "id": "anomalies",
                "title": "6. Фільтрація та журнал аномалій",
                "subtitle": "Пошук у реальному часі, червоне підсвічування порушень КЯ та експорт звітів.",
                "shot": _safe_render(_render_shot_anomalies, lang),
                "intro": (
                    "Кожен виявлений сигнал автоматично перевіряється на відповідність допустимим межам КЯ. "
                    "Усі порушення підсвічуються червоним у живій таблиці та дублюються з міткою дати й часу на вкладці «Журнал аномалій»."
                ),
                "callouts": [
                    ("1", "Пошук у реальному часі", "Миттєво фільтрує записи за джерелом сигналу, назвою діапазону, частотою (МГц) або причиною порушення."),
                    ("2", "Фільтри діапазону та статусу", "Дозволяють переглядати лише вибраний діапазон або відібрати «Лише аномалії» / «Лише норма»."),
                    ("3", "Експорт CSV / PDF / Excel", "На вкладці «Журнал аномалій» доступний експорт у CSV, оформлений PDF-звіт або багатоаркушний Excel."),
                    ("4", "Червоні рядки аномалій", "Чітко відображають рівень серйозності (Високий / Критичний) та точну причину виходу за межі КЯ."),
                ],
                "tip": "Порада: на вкладці «Живий монітор» натисніть на рядок таблиці, щоб одразу відкрити спектр цього діапазону.",
            },
            {
                "id": "config",
                "title": "7. Налаштування КЯ та гарячі клавіші",
                "subtitle": "Редагування всіх параметрів діапазонів із суворою інженерною валідацією.",
                "shot": _safe_render(_render_shot_config, lang),
                "intro": (
                    "Вкладка «Діапазони та КЯ» дозволяє налаштувати кожен частотний діапазон, кількість точок, RBW, "
                    "поріг виявлення SNR та всі допустимі межі контролю якості."
                ),
                "callouts": [
                    ("1", "Параметри асинхронного CSV", "Каталог, шаблон імені файлу, інтервал запису на диск (мс) та розмір пакета рядків."),
                    ("2", "Параметри сканування tinySA", "Початок/Кінець (0.1–6000 МГц), Точки (50–2000), RBW (1–850 кГц), поріг SNR (3–40 дБ)."),
                    ("3", "Допустимі межі контролю якості (КЯ)", "Мін/Макс пік (дБм), Мін/Макс ширина смуги (кГц) та Макс SNR (дБ). Вихід за будь-яку межу реєструється як аномалія."),
                    ("4", "Перевірити та застосувати", "Перевіряє коректність усіх чисел і співвідношень (наприклад, Початок < Кінець, Мін < Макс) перед збереженням у spectrum_qc_config.json."),
                ],
                "tip": "Зведення клавіш: [Esc] — скинути масштаб спектра до повного діапазону | [F1] — відкрити Довідку | [ЛКМ+перетягування] — вибір області зуму | [Колесо] — зум біля курсора | [ПКМ+перетягування] — панорамування | [Подвійний клік по спектру] — скидання зуму.",
            },
        ]

    return [
        {
            "id": "toolbar",
            "title": "1. Quick Start & Top Toolbar",
            "subtitle": "Launching tinySA Ultra sweeps, async CSV telemetry, language switcher, and exports.",
            "shot": _safe_render(_render_shot_toolbar, lang),
            "intro": (
                "Connect your tinySA / tinySA Ultra via USB. "
                "The top toolbar controls live scanning, language switching, help, and report exports."
            ),
            "callouts": [
                ("1", "Status Readout", "Shows the connected tinySA COM port or active calibration progress."),
                ("2", "Async CSV Counter", "Displays total rows flushed to disk and rows currently queued in the background writer."),
                ("3", "Language Selector (Українська / English)", "Switches every label, tooltip, plot legend, and dialog live without restart; saved in spectrum_qc_config.json."),
                ("4", "Illustrated Help (? F1)", "Opens this visual manual with annotated screenshots. Available anywhere via F1."),
                ("5", "Export Anomaly Excel (.xlsx)", "Generates a 3-sheet workbook containing Executive Summary, red-highlighted Anomalies, and active QC limits."),
                ("6", "Start / Stop Scan", "Starts or stops the non-blocking tinySA sweep thread and background CSV writer."),
            ],
            "tip": "Tip: If another utility (such as tinySA-App) holds the COM port open, close it before clicking Start Scan.",
        },
        {
            "id": "spectrum",
            "title": "2. Live Spectrum, X-Axis & Zooming",
            "subtitle": "Precision range selection, frequency X-axis ticks/legend, panning, and Esc reset.",
            "shot": _safe_render(_render_shot_spectrum, lang),
            "intro": (
                "The Live Spectrum viewport plots RF power (dBm) over frequency (MHz) alongside the red QC Max Limit "
                "and emerald Base Noise reference. You can zoom into any sub-range, inspect exact peaks, apply the selected "
                "range to the band profile, and reset instantly with Esc."
            ),
            "callouts": [
                ("1", "Left-Drag Range Selection (Zoom)", "Click and drag horizontally across the plot to zoom directly into a sub-range. Hovering displays a live crosshair with exact frequency (MHz) and power (dBm)."),
                ("2", "X-Axis Values & Legend (Frequency MHz)", "Automatically adapts tick labels and decimal precision to the current zoomed span."),
                ("3", "Zoom − / + Buttons & Mouse Wheel", "Step-zoom with buttons or zoom smoothly around your cursor with the mouse wheel. Right-drag (or Shift+Left-drag) pans left/right when zoomed."),
                ("4", "Apply Range to Band", "Writes the current zoomed [Start..Stop MHz] span directly into the active band's scan configuration after QC validation."),
                ("5", "Reset Zoom (Esc)", "Press Esc anywhere (or click Reset (Esc), or double-click the canvas) to immediately restore the band's full default frequency span."),
                ("6", "Anomaly Markers & QC Threshold", "Red circles pinpoint emitters breaching any configured QC bound (Peak dBm, Bandwidth, or Max SNR)."),
            ],
            "tip": "Spectrum shortcuts: Esc = reset to default range | + / − = zoom | Left / Right arrows = pan while zoomed | Double-click = reset.",
        },
        {
            "id": "bands",
            "title": "3. Frequency Ranges Control",
            "subtitle": "Choosing which spectrum trace is displayed and toggling bands ON/OFF.",
            "shot": _safe_render(_render_shot_bands, lang),
            "intro": (
                "The Frequency Ranges rail manages all configured RF bands (VHF, UHF, LTE, Wi-Fi 2.4 / 5 GHz) "
                "live without stopping active acquisition."
            ),
            "callouts": [
                ("1", "All On / All Off", "Batch-enables or disables all frequency ranges in one click."),
                ("2", "Row Selection (Single Click)", "The cyan-highlighted row controls which band's spectrum is shown in Live Monitor and targeted by Base Noise calibration."),
                ("3", "Band Anomaly Badge", "Red count next to the band's frequency/RBW metadata shows active QC alerts detected on the latest sweep."),
                ("4", "ON/OFF Switch (or Double-Click)", "Toggles scanning for that band immediately and saves to spectrum_qc_config.json."),
            ],
            "tip": "Tip: Clicking any signal row in the live table also selects its band on the spectrum plot automatically.",
        },
        {
            "id": "noise",
            "title": "4. Noise Floor & Base Calibration",
            "subtitle": "Measuring real-data base noise over N sweeps for reliable signal detection.",
            "shot": _safe_render(_render_shot_noise, lang),
            "intro": (
                "The Noise Floor panel controls the baseline used for emitter extraction (Base Noise + SNR Threshold). "
                "Calibrating against real sweeps stabilizes detection thresholds across environments."
            ),
            "callouts": [
                ("1", "Noise Reference Mode", "Adaptive (live percentile per sweep), Calibrated Base (uses measured per-band reference), or Manual."),
                ("2", "Adaptive Percentile (%)", "Lower power percentile (10–50%) used to estimate the noise floor while ignoring strong emitter peaks."),
                ("3", "Calibration Sweeps", "Number of real sweeps (1–50) averaged when measuring base noise and computing standard deviation (±σ)."),
                ("4", "Measure Base Noise", "Runs real-data baseline calibration for the selected band. Safely shares the active COM port even while live scanning is running."),
                ("5", "Calibrated Baseline Readout", "Shows the measured base noise floor in dBm and variance (±σ) for the currently selected band."),
            ],
            "tip": "Best practice: Measure base noise with a 50-ohm termination or in a quiet RF environment; the app automatically switches to Calibrated Base upon completion.",
        },
        {
            "id": "csv",
            "title": "5. Async CSV Auto-Save",
            "subtitle": "Non-blocking background archival of every scanned emitter.",
            "shot": _safe_render(_render_shot_csv, lang),
            "intro": (
                "A dedicated background worker thread batches scanned RF records and writes them asynchronously "
                "to CSV without blocking sweeps or UI responsiveness."
            ),
            "callouts": [
                ("1", "Active / Paused Checkbox", "Enables or pauses automatic asynchronous writing of newly scanned signals."),
                ("2", "Storage Path & Filename Pattern", "Supports {date}, {time}, and {session} tokens to organize daily/session CSV archives automatically."),
                ("3", "Browse Button (...)", "Opens a folder picker to change the default CSV storage directory directly from Live Monitor."),
                ("4", "Export CSV Button", "Exports the current in-memory scanned signal list to a chosen CSV file."),
            ],
            "tip": "Files rotate automatically (_part2.csv, _part3.csv) once the configured max row threshold is reached.",
        },
        {
            "id": "anomalies",
            "title": "6. Live Filtering & Anomaly Audit Log",
            "subtitle": "Real-time search, red anomaly highlighting, and CSV/PDF/Excel reporting.",
            "shot": _safe_render(_render_shot_anomalies, lang),
            "intro": (
                "Every detected emitter is evaluated against its band's acceptable QC limits. Out-of-spec signals "
                "are highlighted in red in the live table and logged with timestamps in the Anomaly Log tab."
            ),
            "callouts": [
                ("1", "Instant Search", "Filters live or anomaly rows by source hypothesis, band name, frequency (MHz), or breach reason."),
                ("2", "Band & Status Filters", "Narrow the table to a single frequency band or show Anomalies Only / Nominal Only."),
                ("3", "CSV / PDF / Excel Exports", "Export timestamped audit logs from the Anomaly Log tab in CSV, formatted landscape PDF, or Excel."),
                ("4", "Red Anomaly Rows", "Clearly highlight severity (High / Critical) and the exact QC parameter that breached limits."),
            ],
            "tip": "Tip: Click any row in the Live Monitor table to jump straight to that band's spectrum view.",
        },
        {
            "id": "config",
            "title": "7. Band & QC Config + Shortcuts",
            "subtitle": "Editing frequency ranges and acceptable quality-control limits with strict validation.",
            "shot": _safe_render(_render_shot_config, lang),
            "intro": (
                "The Band & QC Config tab lets you configure every frequency range, sweep resolution, RBW, "
                "SNR detection threshold, and quality-control envelope."
            ),
            "callouts": [
                ("1", "Async CSV Policy", "Configure target folder, filename pattern, disk flush interval (ms), and batch size."),
                ("2", "tinySA Sweep Parameters", "Start/Stop (0.1–6000 MHz), Points (50–2000), RBW (1–850 kHz), and SNR threshold (3–40 dB)."),
                ("3", "Acceptable QC Bounds", "Min/Max Peak (dBm), Min/Max Bandwidth (kHz), and Max SNR (dB). Exceeding any bound flags an anomaly."),
                ("4", "Validate & Apply", "Checks every numeric bound against tinySA engineering limits before saving to spectrum_qc_config.json."),
            ],
            "tip": "Shortcuts: [Esc] Reset spectrum zoom to default range | [F1] Open Help | [Left-Drag] Zoom range | [Wheel] Cursor zoom | [Right-Drag] Pan | [Double-Click plot] Reset zoom.",
        },
    ]


class HelpDialog(QDialog):
    """Interactive illustrated Help window with miniature annotated screenshots."""

    def __init__(self, lang: str = "uk", parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._lang = lang if lang in ("uk", "en") else "uk"
        self._topics = _build_topics(self._lang)
        self._cards: Dict[str, QFrame] = {}

        uk = self._lang == "uk"
        self.setWindowTitle(
            "SpectrumQC — Детальна довідка та посібник користувача"
            if uk
            else "SpectrumQC — Detailed Help & User Guide"
        )
        self.resize(1040, 720)
        self.setStyleSheet(
            """
            QDialog { background-color: #07090E; color: #F1F5F9; }
            QListWidget { background: #0B0F19; border: 1px solid #1E293B; outline: none; font-size: 12px; }
            QListWidget::item { padding: 10px 12px; border-bottom: 1px solid #1E293B; color: #CBD5E1; }
            QListWidget::item:selected { background: #162032; color: #22D3EE; border-left: 3px solid #06B6D4; font-weight: 600; }
            QListWidget::item:hover { background: #0F172A; }
            QScrollArea { background: #07090E; border: 1px solid #1E293B; }
            QFrame#HelpCard { background: #0B0F19; border: 1px solid #1E293B; border-radius: 6px; }
            QFrame#TipBox { background: #0D2230; border: 1px solid #0E7490; border-radius: 4px; }
            """
        )

        root = QVBoxLayout(self)
        root.setSpacing(10)

        # Header + search
        hdr = QHBoxLayout()
        title_lbl = QLabel(
            "Детальна довідка SpectrumQC" if uk else "SpectrumQC Detailed User Guide"
        )
        title_lbl.setStyleSheet("font-size: 16px; font-weight: 700; color: #F8FAFC;")
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText(
            "Пошук у довідці (наприклад: Esc, зум, шум, CSV, КЯ)..."
            if uk
            else "Search help topics (e.g. Esc, zoom, noise, CSV, QC)..."
        )
        self.search_edit.setMaximumWidth(360)
        self.search_edit.textChanged.connect(self._filter_topics)
        hdr.addWidget(title_lbl, 1)
        hdr.addWidget(self.search_edit)
        root.addLayout(hdr)

        # Splitter: Left TOC + Right illustrated cards
        splitter = QSplitter(Qt.Horizontal)

        self.toc_list = QListWidget()
        self.toc_list.setMinimumWidth(250)
        self.toc_list.setMaximumWidth(310)
        self.toc_list.currentRowChanged.connect(self._scroll_to_topic)
        splitter.addWidget(self.toc_list)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.content_widget = QWidget()
        self.content_layout = QVBoxLayout(self.content_widget)
        self.content_layout.setContentsMargins(14, 14, 14, 14)
        self.content_layout.setSpacing(16)

        for topic in self._topics:
            item = QListWidgetItem(str(topic["title"]))
            item.setData(Qt.UserRole, topic["id"])
            self.toc_list.addItem(item)

            card = self._build_card(topic)
            self._cards[str(topic["id"])] = card
            self.content_layout.addWidget(card)

        self.content_layout.addStretch(1)
        self.scroll.setWidget(self.content_widget)
        splitter.addWidget(self.scroll)
        splitter.setSizes([270, 740])
        root.addWidget(splitter, 1)

        # Footer close button
        foot = QHBoxLayout()
        hint_lbl = QLabel(
            "Наведіть курсор на будь-який елемент програми для швидкої підказки · F1 — Довідка · Esc — скинути масштаб спектра"
            if uk
            else "Hover over any control in the app for a detailed tooltip · F1 — Help · Esc — Reset spectrum zoom"
        )
        hint_lbl.setStyleSheet("font-size: 11px; color: #94A3B8;")
        close_btn = QPushButton("Закрити" if uk else "Close")
        close_btn.setObjectName("PrimaryBtn")
        close_btn.clicked.connect(self.accept)
        foot.addWidget(hint_lbl, 1)
        foot.addWidget(close_btn)
        root.addLayout(foot)

        if self.toc_list.count() > 0:
            self.toc_list.setCurrentRow(0)

    def _build_card(self, topic: Dict[str, object]) -> QFrame:
        card = QFrame()
        card.setObjectName("HelpCard")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(10)

        t_lbl = QLabel(str(topic["title"]))
        t_lbl.setStyleSheet("font-size: 15px; font-weight: 700; color: #22D3EE;")
        sub_lbl = QLabel(str(topic["subtitle"]))
        sub_lbl.setStyleSheet("font-size: 12px; color: #94A3B8;")
        sub_lbl.setWordWrap(True)

        intro_lbl = QLabel(str(topic["intro"]))
        intro_lbl.setStyleSheet("font-size: 12.5px; color: #E2E8F0;")
        intro_lbl.setWordWrap(True)

        lay.addWidget(t_lbl)
        lay.addWidget(sub_lbl)
        lay.addWidget(intro_lbl)

        # Annotated miniature screenshot
        shot = topic.get("shot")
        if isinstance(shot, QPixmap):
            shot_lbl = QLabel()
            shot_lbl.setPixmap(shot)
            shot_lbl.setAlignment(Qt.AlignCenter)
            shot_lbl.setStyleSheet("background: #05070B; border: 1px solid #1E293B; padding: 6px; border-radius: 5px;")
            lay.addWidget(shot_lbl)

        # Numbered callout descriptions
        callouts = topic.get("callouts", [])
        if isinstance(callouts, list):
            for num, name, desc in callouts:
                row = QHBoxLayout()
                row.setSpacing(10)
                badge = QLabel(str(num))
                badge.setFixedSize(22, 22)
                badge.setAlignment(Qt.AlignCenter)
                badge.setStyleSheet(
                    "background: #06B6D4; color: #041016; border-radius: 11px; font-weight: 700; font-size: 11px;"
                )
                txt = QLabel(f"<b>{name}</b> — {desc}")
                txt.setTextFormat(Qt.RichText)
                txt.setWordWrap(True)
                txt.setStyleSheet("font-size: 12px; color: #CBD5E1;")
                row.addWidget(badge, 0, Qt.AlignTop)
                row.addWidget(txt, 1)
                lay.addLayout(row)

        tip_text = str(topic.get("tip", ""))
        if tip_text:
            tip_box = QFrame()
            tip_box.setObjectName("TipBox")
            tip_lay = QHBoxLayout(tip_box)
            tip_lay.setContentsMargins(10, 8, 10, 8)
            tip_lbl = QLabel(tip_text)
            tip_lbl.setWordWrap(True)
            tip_lbl.setStyleSheet("font-size: 11.5px; color: #A5F3FC;")
            tip_lay.addWidget(tip_lbl)
            lay.addWidget(tip_box)

        return card

    def _scroll_to_topic(self, row: int) -> None:
        if row < 0 or row >= self.toc_list.count():
            return
        item = self.toc_list.item(row)
        topic_id = item.data(Qt.UserRole)
        card = self._cards.get(str(topic_id))
        if card is not None and card.isVisible():
            self.scroll.ensureWidgetVisible(card, 0, 20)

    def _filter_topics(self, query: str) -> None:
        q = query.strip().lower()
        for idx, topic in enumerate(self._topics):
            hay = " ".join(
                [
                    str(topic["title"]),
                    str(topic["subtitle"]),
                    str(topic["intro"]),
                    str(topic.get("tip", "")),
                    " ".join(f"{a} {b}" for _, a, b in topic.get("callouts", [])),  # type: ignore[misc]
                ]
            ).lower()
            visible = not q or q in hay
            card = self._cards.get(str(topic["id"]))
            if card is not None:
                card.setVisible(visible)
            item = self.toc_list.item(idx)
            if item is not None:
                item.setHidden(not visible)
