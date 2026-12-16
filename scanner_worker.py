"""QThread tinySA Ultra scanner built directly from the prototype protocol."""
from __future__ import annotations

from datetime import datetime
import struct
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from PyQt5.QtCore import QThread, pyqtSignal
import serial
from serial.tools import list_ports

from config_models import (
    AppConfig,
    BandProfile,
    TINYSA_IDS,
    evaluate_qc_anomalies,
)


def find_tinysa_port() -> str:
    for p in list_ports.comports():
        if (p.vid, p.pid) in TINYSA_IDS:
            return p.device
    raise RuntimeError("tinySA Ultra not found on USB COM ports.")


def send_cmd(ser: serial.Serial, cmd: str) -> None:
    ser.write(f"{cmd}\r".encode())
    ser.read_until(b"ch> ")


def scan_band(
    ser: serial.Serial, start_hz: float, stop_hz: float, pts: int, rbw_khz: float
) -> Tuple[np.ndarray, np.ndarray]:
    send_cmd(ser, f"rbw {int(max(1, round(rbw_khz)))}")
    ser.timeout = max(3.0, ((stop_hz - start_hz) / 20e3) / (max(rbw_khz, 1.0) ** 2) + pts / 400.0 + 2.0)

    ser.write(f"scanraw {int(start_hz)} {int(stop_hz)} {int(pts)}\r".encode())
    ser.read_until(b"{")
    raw = ser.read_until(b"}ch> ")

    expected_bytes = 3 * pts
    payload = raw[:-5]
    if len(payload) != expected_bytes:
        raise ValueError(f"Incomplete scanraw: got {len(payload)} bytes, expected {expected_bytes}")

    unpacked = struct.unpack("<" + "xH" * pts, payload)
    power_dbm = np.array(unpacked, dtype=np.float32) / 32.0 - 128.0
    freqs_hz = np.linspace(start_hz, stop_hz, pts)
    return freqs_hz, power_dbm


def extract_signals(
    freqs_hz: np.ndarray,
    power_dbm: np.ndarray,
    profile: BandProfile,
    sweep_num: int,
    noise_cfg=None,
) -> Tuple[List[Dict[str, Any]], float]:
    """Clusters adjacent bins above effective noise floor (adaptive, calibrated base, or manual)."""
    pct = int(getattr(noise_cfg, "adaptive_percentile", 30)) if noise_cfg else 30
    raw_floor = float(np.percentile(power_dbm, pct))
    mode = getattr(noise_cfg, "mode", "adaptive") if noise_cfg else "adaptive"
    offset_db = float(getattr(noise_cfg, "noise_margin_offset_db", 0.0)) if noise_cfg else 0.0

    base_floor = raw_floor
    if mode == "manual" and noise_cfg is not None:
        base_floor = float(noise_cfg.manual_base_noise_dbm)
    elif mode == "calibrated" and noise_cfg is not None:
        base_floor = float(noise_cfg.calibrated_baselines.get(profile.id, raw_floor))

    noise_floor = base_floor + offset_db
    active = power_dbm > (noise_floor + profile.snr_thresh_db)

    if profile.cat in ("CELL_UL", "CELL_DL", "WIFI_24", "WIFI_5"):
        active = np.convolve(active.astype(int), [1, 1, 1], mode="same") > 0

    step_hz = float(freqs_hz[1] - freqs_hz[0]) if len(freqs_hz) > 1 else 1000.0
    detections: List[Tuple[int, int]] = []
    in_blob = False
    start_idx = 0

    for i, val in enumerate(active):
        if val and not in_blob:
            in_blob = True
            start_idx = i
        elif not val and in_blob:
            in_blob = False
            detections.append((start_idx, i - 1))
    if in_blob:
        detections.append((start_idx, len(active) - 1))

    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
    results: List[Dict[str, Any]] = []
    for s, e in detections:
        bw_khz = round(max((e - s + 1) * step_hz, step_hz) / 1e3, 1)
        peak_dbm = round(float(np.max(power_dbm[s : e + 1])), 1)
        center_mhz = round(float(freqs_hz[s + int(np.argmax(power_dbm[s : e + 1]))]) / 1e6, 3)
        snr_db = round(peak_dbm - noise_floor, 1)

        cat = profile.cat
        label = "Unknown Signal"
        if cat == "VHF_AIR" and bw_khz < 100:
            label = "VHF Airband / AM Radio"
        elif cat == "VHF_RADIO" and bw_khz < 100:
            label = "VHF Radiostation (FM/DMR)"
        elif cat == "UHF_RADIO":
            label = "UHF Radiostation (PMR/DMR)" if bw_khz < 120 else "UHF Wideband Emitter"
        elif cat == "CELL_UL":
            label = "Phone/Modem GSM Uplink" if bw_khz < 600 else "Phone/Modem LTE Uplink"
        elif cat == "CELL_DL":
            label = "Cell Base Station (GSM/LTE)"
        elif cat == "WIFI_24":
            label = "Wi-Fi 2.4 GHz (or Wideband ISM)" if bw_khz >= 10000 else "Narrowband 2.4 GHz (BT/RC/Zigbee)"
        elif cat == "WIFI_5":
            label = "Wi-Fi 5 GHz Hardware" if bw_khz >= 10000 else "5 GHz Narrowband Emitter"

        is_anomaly, severity, breach_reason = evaluate_qc_anomalies(profile, peak_dbm, bw_khz, snr_db)

        results.append(
            {
                "timestamp": ts,
                "sweep": sweep_num,
                "band_id": profile.id,
                "band_name": profile.name,
                "category": profile.cat,
                "source": label,
                "freq_mhz": center_mhz,
                "bw_khz": bw_khz,
                "peak_dbm": peak_dbm,
                "snr_db": snr_db,
                "noise_floor_dbm": round(noise_floor, 1),
                "is_anomaly": is_anomaly,
                "severity": severity,
                "breach_reason": breach_reason,
                "acceptable_range": profile.acceptable_summary(),
            }
        )
    return results, round(noise_floor, 1)


class TinySAScannerWorker(QThread):
    signal_batch_ready = pyqtSignal(list)
    trace_ready = pyqtSignal(dict)
    status_changed = pyqtSignal(str)
    error_occurred = pyqtSignal(str)
    calibration_progress = pyqtSignal(str, int, int)
    calibration_finished = pyqtSignal(str, str, float, float, int)
    calibration_error = pyqtSignal(str)

    def __init__(self, config: AppConfig) -> None:
        super().__init__()
        self._config = config
        self._running = False
        self._sweep_num = 0
        self._cal_lock = threading.Lock()
        self._pending_cal: Optional[Tuple[str, int, int]] = None

    def update_config(self, config: AppConfig) -> None:
        self._config = config

    def request_calibration(self, band_id: str, sweeps: int, percentile: int) -> None:
        """Queues base-noise calibration to run on the already-open tinySA serial handle."""
        with self._cal_lock:
            self._pending_cal = (band_id, max(1, sweeps), max(10, min(50, percentile)))

    def stop(self) -> None:
        self._running = False

    def _process_pending_calibration(self, ser: Optional[serial.Serial]) -> None:
        with self._cal_lock:
            req = self._pending_cal
            self._pending_cal = None
        if req is None:
            return

        band_id, n_sweeps, pct = req
        prof = next((p for p in self._config.profiles if p.id == band_id), None)
        if prof is None:
            self.calibration_error.emit("Selected band not found for base noise calibration.")
            return

        samples: List[float] = []
        self.status_changed.emit(f"Calibrating base noise on {prof.name} ({n_sweeps} sweeps)...")
        try:
            for idx in range(1, n_sweeps + 1):
                if not self._running:
                    return
                if ser is None:
                    raise RuntimeError("tinySA Ultra USB port is not open.")
                freqs, pwr = scan_band(ser, prof.start_hz, prof.stop_hz, prof.pts, prof.rbw_khz)

                raw_floor = float(np.percentile(pwr, pct))
                samples.append(raw_floor)
                self.trace_ready.emit(
                    {
                        "band_id": prof.id,
                        "band_name": prof.name,
                        "freqs_mhz": (freqs / 1e6).tolist(),
                        "power_dbm": pwr.tolist(),
                        "noise_floor_dbm": round(raw_floor, 1),
                        "qc_max_peak_dbm": prof.qc.max_peak_dbm,
                        "hits": [],
                    }
                )
                self.calibration_progress.emit(prof.name, idx, n_sweeps)

            if samples:
                mean_floor = round(float(np.mean(samples)), 1)
                std_floor = round(float(np.std(samples)), 2)
                self.calibration_finished.emit(prof.id, prof.name, mean_floor, std_floor, len(samples))
        except Exception as exc:
            self.calibration_error.emit(str(exc))

    def run(self) -> None:
        self._running = True
        ser = None
        try:
            port = find_tinysa_port()
            self.status_changed.emit(f"Connected to tinySA on {port}")
            ser = serial.Serial(port, 115200, timeout=2)
            ser.reset_input_buffer()
            send_cmd(ser, "lna on" if self._config.lna_enabled else "lna off")

            while self._running:
                self._process_pending_calibration(ser)
                enabled_profiles = [p for p in self._config.profiles if p.enabled]
                if not enabled_profiles:
                    self.status_changed.emit("No frequency bands enabled — waiting...")
                    time.sleep(0.3)
                    continue

                self._sweep_num += 1
                for prof in enabled_profiles:
                    if not self._running:
                        break
                    self._process_pending_calibration(ser)
                    max_trace = None
                    freqs = None
                    for _ in range(max(1, self._config.passes)):
                        if not self._running:
                            break
                        freqs, pwr = scan_band(ser, prof.start_hz, prof.stop_hz, prof.pts, prof.rbw_khz)
                        max_trace = pwr if max_trace is None else np.maximum(max_trace, pwr)

                    if freqs is None or max_trace is None:
                        continue

                    hits, noise_floor = extract_signals(
                        freqs, max_trace, prof, self._sweep_num, self._config.noise
                    )
                    self.trace_ready.emit(
                        {
                            "band_id": prof.id,
                            "band_name": prof.name,
                            "freqs_mhz": (freqs / 1e6).tolist(),
                            "power_dbm": max_trace.tolist(),
                            "noise_floor_dbm": noise_floor,
                            "qc_max_peak_dbm": prof.qc.max_peak_dbm,
                            "hits": hits,
                        }
                    )
                    if hits:
                        self.signal_batch_ready.emit(hits)

                    time.sleep(max(0.15, self._config.sweep_interval_ms / 1000.0 / max(1, len(enabled_profiles))))
        except Exception as exc:
            self.error_occurred.emit(str(exc))
        finally:
            if ser is not None:
                try:
                    send_cmd(ser, "rbw auto")
                    send_cmd(ser, "resume")
                    ser.close()
                except Exception:
                    pass
            self.status_changed.emit("Scanner Stopped")


class BaseNoiseCalibrationWorker(QThread):
    """Standalone background QThread used for base-noise calibration when live scan is stopped."""

    trace_ready = pyqtSignal(dict)
    calibration_progress = pyqtSignal(str, int, int)
    calibration_finished = pyqtSignal(str, str, float, float, int)
    calibration_error = pyqtSignal(str)

    def __init__(
        self,
        config: AppConfig,
        profile: BandProfile,
        sweeps: int,
        percentile: int,
    ) -> None:
        super().__init__()
        self._config = config
        self._profile = profile
        self._sweeps = max(1, sweeps)
        self._percentile = max(10, min(50, percentile))
        self._running = True

    def stop(self) -> None:
        self._running = False

    def run(self) -> None:
        ser = None
        samples: List[float] = []
        try:
            port = find_tinysa_port()
            ser = serial.Serial(port, 115200, timeout=2)
            ser.reset_input_buffer()
            send_cmd(ser, "lna on" if self._config.lna_enabled else "lna off")

            for idx in range(1, self._sweeps + 1):
                if not self._running:
                    return
                freqs, pwr = scan_band(
                    ser,
                    self._profile.start_hz,
                    self._profile.stop_hz,
                    self._profile.pts,
                    self._profile.rbw_khz,
                )
                raw_floor = float(np.percentile(pwr, self._percentile))
                samples.append(raw_floor)
                self.trace_ready.emit(
                    {
                        "band_id": self._profile.id,
                        "band_name": self._profile.name,
                        "freqs_mhz": (freqs / 1e6).tolist(),
                        "power_dbm": pwr.tolist(),
                        "noise_floor_dbm": round(raw_floor, 1),
                        "qc_max_peak_dbm": self._profile.qc.max_peak_dbm,
                        "hits": [],
                    }
                )
                self.calibration_progress.emit(self._profile.name, idx, self._sweeps)

            if samples:
                mean_floor = round(float(np.mean(samples)), 1)
                std_floor = round(float(np.std(samples)), 2)
                self.calibration_finished.emit(
                    self._profile.id, self._profile.name, mean_floor, std_floor, len(samples)
                )
        except Exception as exc:
            self.calibration_error.emit(str(exc))
        finally:
            if ser is not None:
                try:
                    send_cmd(ser, "rbw auto")
                    send_cmd(ser, "resume")
                    ser.close()
                except Exception:
                    pass
