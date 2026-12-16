"""Excel (.xlsx), CSV (.csv), and PDF (.pdf) anomaly report exporters."""
from __future__ import annotations

import csv
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

import openpyxl
from openpyxl.styles import Font, PatternFill
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from config_models import AppConfig


def export_anomalies_csv(anomalies: List[Dict[str, Any]], filepath: Path) -> None:
    headers = [
        "Date_Time",
        "Sweep",
        "Severity",
        "Band",
        "Category",
        "Source_Hypothesis",
        "Frequency_MHz",
        "Bandwidth_kHz",
        "Peak_dBm",
        "SNR_dB",
        "NoiseFloor_dBm",
        "Acceptable_QC_Range",
        "Breach_Reason",
    ]
    with filepath.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(headers)
        for a in anomalies:
            writer.writerow(
                [
                    a["timestamp"],
                    a["sweep"],
                    a["severity"],
                    a["band_name"],
                    a["category"],
                    a["source"],
                    f"{a['freq_mhz']:.3f}",
                    f"{a['bw_khz']:.1f}",
                    f"{a['peak_dbm']:.1f}",
                    f"{a['snr_db']:.1f}",
                    f"{a['noise_floor_dbm']:.1f}",
                    a["acceptable_range"],
                    a["breach_reason"],
                ]
            )


def export_anomalies_excel(
    anomalies: List[Dict[str, Any]],
    config: AppConfig,
    total_scanned: int,
    filepath: Path,
) -> None:
    wb = openpyxl.Workbook()

    # Sheet 1: Summary
    ws_sum = wb.active
    ws_sum.title = "Executive Summary"
    ws_sum.append(["SpectrumQC — RF Quality Control Anomaly Report"])
    ws_sum["A1"].font = Font(bold=True, size=14)
    ws_sum.append(["Generated At", datetime.now().strftime("%Y-%m-%d %H:%M:%S")])
    ws_sum.append(["Max-Hold Passes", config.passes])
    ws_sum.append(["LNA Enabled", "ON" if config.lna_enabled else "OFF"])
    ws_sum.append(["Total Scanned Signals", total_scanned])
    ws_sum.append(["Detected Anomalies", len(anomalies)])

    # Sheet 2: Anomalies
    ws_anom = wb.create_sheet("Detected Anomalies")
    headers = [
        "Date / Time",
        "Sweep",
        "Severity",
        "Frequency Band",
        "Source Hypothesis",
        "Freq (MHz)",
        "BW (kHz)",
        "Peak (dBm)",
        "SNR (dB)",
        "Acceptable QC Range",
        "Breach Reason",
    ]
    ws_anom.append(headers)
    header_fill = PatternFill("solid", fgColor="0F172A")
    header_font = Font(bold=True, color="F8FAFC")
    for cell in ws_anom[1]:
        cell.fill = header_fill
        cell.font = header_font

    red_fill = PatternFill("solid", fgColor="FEE2E2")
    for a in anomalies:
        ws_anom.append(
            [
                a["timestamp"],
                a["sweep"],
                a["severity"],
                a["band_name"],
                a["source"],
                a["freq_mhz"],
                a["bw_khz"],
                a["peak_dbm"],
                a["snr_db"],
                a["acceptable_range"],
                a["breach_reason"],
            ]
        )
        for cell in ws_anom[ws_anom.max_row]:
            cell.fill = red_fill

    # Sheet 3: QC Configuration
    ws_cfg = wb.create_sheet("QC Configuration")
    ws_cfg.append(
        [
            "Band Name",
            "Enabled",
            "Start MHz",
            "Stop MHz",
            "Points",
            "RBW kHz",
            "SNR Thresh dB",
            "QC Min Peak dBm",
            "QC Max Peak dBm",
            "QC Min BW kHz",
            "QC Max BW kHz",
            "QC Max SNR dB",
        ]
    )
    for p in config.profiles:
        ws_cfg.append(
            [
                p.name,
                "YES" if p.enabled else "NO",
                p.start_mhz,
                p.stop_mhz,
                p.pts,
                p.rbw_khz,
                p.snr_thresh_db,
                p.qc.min_peak_dbm,
                p.qc.max_peak_dbm,
                p.qc.min_bw_khz,
                p.qc.max_bw_khz,
                p.qc.max_snr_db,
            ]
        )

    wb.save(filepath)


def export_anomalies_pdf(
    anomalies: List[Dict[str, Any]],
    total_scanned: int,
    filepath: Path,
) -> None:
    doc = SimpleDocTemplate(str(filepath), pagesize=landscape(A4), leftMargin=24, rightMargin=24)
    styles = getSampleStyleSheet()
    story = [
        Paragraph("<b>SpectrumQC — RF Anomaly Audit Report</b>", styles["Title"]),
        Paragraph(
            f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} | "
            f"Total Scanned Signals: {total_scanned} | Detected Anomalies: {len(anomalies)}",
            styles["Normal"],
        ),
        Spacer(1, 14),
    ]

    data = [
        ["Date & Time", "Severity", "Band", "Freq (MHz)", "BW (kHz)", "Peak (dBm)", "SNR (dB)", "Breach Reason"]
    ]
    for a in anomalies:
        data.append(
            [
                a["timestamp"],
                a["severity"],
                a["band_name"],
                f"{a['freq_mhz']:.3f}",
                f"{a['bw_khz']:.1f}",
                f"{a['peak_dbm']:.1f}",
                f"+{a['snr_db']:.1f}",
                a["breach_reason"],
            ]
        )
    if len(data) == 1:
        data.append(["—", "—", "No anomalies detected", "—", "—", "—", "—", "—"])

    table = Table(data, repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#FEF2F2")]),
            ]
        )
    )
    story.append(table)
    doc.build(story)
