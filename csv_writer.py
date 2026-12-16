"""Asynchronous non-blocking CSV writer backed by a background queue thread."""
from __future__ import annotations

import csv
from datetime import datetime
from pathlib import Path
import queue
import threading
import time
from typing import Any, Dict, List, Optional

from config_models import AsyncCsvConfig


class AsyncCsvWriter:
    """Buffers scanned RF records in memory and flushes asynchronously to CSV."""

    def __init__(self, config: AsyncCsvConfig, session_id: str) -> None:
        self._config = config
        self._session_id = session_id
        self._queue: queue.Queue[Dict[str, Any]] = queue.Queue()
        self._stop_event = threading.Event()
        self._lock = threading.Lock()
        self._thread: Optional[threading.Thread] = None
        self._rows_written = 0
        self._file_index = 1
        self._active_path: Optional[Path] = None

    @property
    def rows_written(self) -> int:
        return self._rows_written

    @property
    def queued_count(self) -> int:
        return self._queue.qsize()

    @property
    def active_path(self) -> Optional[Path]:
        return self._active_path

    def update_config(self, config: AsyncCsvConfig) -> None:
        with self._lock:
            self._config = config

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run_loop, name="AsyncCsvWriter", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=3.0)

    def enqueue(self, record: Dict[str, Any]) -> None:
        if self._config.enabled:
            self._queue.put(record)

    def _resolve_target_path(self, cfg: AsyncCsvConfig) -> Path:
        now = datetime.now()
        tokens = {
            "date": now.strftime("%Y-%m-%d"),
            "time": now.strftime("%H-%M-%S"),
            "session": self._session_id,
            "band": "all_bands",
            "profile": "all_bands",
        }
        dir_str = cfg.directory_path
        fname = cfg.filename_pattern
        for key, val in tokens.items():
            dir_str = dir_str.replace(f"{{{key}}}", val)
            fname = fname.replace(f"{{{key}}}", val)

        if self._file_index > 1:
            stem = Path(fname).stem
            fname = f"{stem}_part{self._file_index}.csv"

        target_dir = Path(dir_str)
        target_dir.mkdir(parents=True, exist_ok=True)
        return target_dir / fname

    def _run_loop(self) -> None:
        buffer: List[Dict[str, Any]] = []
        last_flush = time.monotonic()

        while not self._stop_event.is_set() or not self._queue.empty():
            try:
                item = self._queue.get(timeout=0.15)
                buffer.append(item)
            except queue.Empty:
                pass

            with self._lock:
                cfg = self._config

            elapsed_ms = (time.monotonic() - last_flush) * 1000.0
            should_flush = (
                len(buffer) >= cfg.batch_size
                or (buffer and elapsed_ms >= cfg.flush_interval_ms)
                or (buffer and self._stop_event.is_set())
            )
            if should_flush:
                self._flush_batch(buffer, cfg)
                buffer.clear()
                last_flush = time.monotonic()

    def _flush_batch(self, rows: List[Dict[str, Any]], cfg: AsyncCsvConfig) -> None:
        if not rows or not cfg.enabled:
            return

        if self._active_path is None or self._rows_written >= cfg.max_rows_per_file * self._file_index:
            if self._active_path is not None and self._rows_written >= cfg.max_rows_per_file * self._file_index:
                self._file_index += 1
            self._active_path = self._resolve_target_path(cfg)

        file_exists = self._active_path.exists() and self._active_path.stat().st_size > 0
        headers = [
            "Timestamp",
            "Sweep",
            "Band",
            "Category",
            "Source_Hypothesis",
            "Frequency_MHz",
            "Bandwidth_kHz",
            "Peak_dBm",
            "SNR_dB",
            "NoiseFloor_dBm",
        ]
        if cfg.auto_write_anomalies_flag:
            headers.extend(["QC_Status", "Anomaly_Reason"])

        with self._active_path.open("a", newline="", encoding="utf-8") as fh:
            if not file_exists and cfg.include_metadata_header:
                fh.write(f"# SpectrumQC Async Scan Archive — {datetime.now().isoformat()}\n")
            writer = csv.writer(fh)
            if not file_exists:
                writer.writerow(headers)

            for r in rows:
                line = [
                    r["timestamp"],
                    r["sweep"],
                    r["band_name"],
                    r["category"],
                    r["source"],
                    f"{r['freq_mhz']:.3f}",
                    f"{r['bw_khz']:.1f}",
                    f"{r['peak_dbm']:.1f}",
                    f"{r['snr_db']:.1f}",
                    f"{r['noise_floor_dbm']:.1f}",
                ]
                if cfg.auto_write_anomalies_flag:
                    line.extend(["ANOMALY" if r["is_anomaly"] else "NOMINAL", r["breach_reason"]])
                writer.writerow(line)
            fh.flush()
        self._rows_written += len(rows)
