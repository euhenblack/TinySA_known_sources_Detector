# SpectrumQC — PyQt5 Desktop Application for tinySA Ultra

Generated from your configured frequency bands, quality-control acceptable limits, and async CSV storage policy.

## Quick Start

```bash
python -m venv .venv
# Linux / macOS:
source .venv/bin/activate
# Windows:
.venv\Scripts\activate

pip install -r requirements.txt
```

### Run with tinySA / tinySA Ultra USB hardware
```bash
python main.py
```

## Included Features
- **Automatic Session State Restore**: Remembers window size/position, panel splitter proportions, active tab, selected frequency range, filters, band toggles, noise calibration, and auto-resumes scanning when tinySA Ultra USB is connected.
- **Interactive Spectrum with X-Axis, Zooming & Esc Reset (`main.py`)**: Real-time RF trace with X-axis frequency ticks & legend, left-drag range selection, cursor-anchored wheel zoom, right-drag panning, crosshair readout, optional 1-click "Apply Range to Band", and instant `Esc` reset back to the default band span.
- **Detailed Control Tooltips & Illustrated Help (`help_dialog.py`)**: Hover tooltips on every control and configuration column, plus a searchable bilingual (`Ukrainian` default / `English`) Help window (`F1`) with annotated miniature screenshots.
- **Async CSV Storage (`csv_writer.py`)**: Non-blocking queue thread with configurable directory, filename pattern (`{date}`, `{time}`, `{session}`), flush interval, batch size, and automatic file rotation.
- **Anomaly Log Tab & Exports (`exporters.py`)**: Timestamped anomaly audit log with native export to **Excel (.xlsx)**, **CSV (.csv)**, and **PDF (.pdf)**.
- **Strict QC Configuration (`config_models.py`)**: All frequency ranges and acceptable QC bounds are editable and validated against tinySA Ultra engineering envelopes before saving to `spectrum_qc_config.json`.
