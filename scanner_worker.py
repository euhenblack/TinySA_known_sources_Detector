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
    HYSTERESIS_DB,
    TINYSA_IDS,
    evaluate_qc_anomalies,
    interpolate_mask_limit,
)


def find_tinysa_port() -> str:
    for p in list_ports.comports():
        if (p.vid, p.pid) in TINYSA_IDS:
            return p.device
    raise RuntimeError("tinySA Ultra not found on USB COM ports.")


def send_cmd(ser: serial.Serial, cmd: str) -> str:
    ser.write(f"{cmd}\r".encode())
    raw = ser.read_until(b"ch> ")
    return raw.decode("ascii", errors="ignore")


def detect_scanraw_offset(ser: serial.Serial) -> float:
    """Returns scanraw dBm offset: 174.0 for tinySA Ultra (tinySA4), 128.0 for tinySA Basic."""
    try:
        prev_timeout = ser.timeout
        ser.timeout = 2.0
        resp = send_cmd(ser, "version").lower()
        ser.timeout = prev_timeout
        if "tinysa4" in resp or "ultra" in resp:
            return 174.0
        if "tinysa_" in resp or "tinysa " in resp:
            return 128.0
    except Exception:
        pass
    return 174.0


def _read_exact(ser: serial.Serial, count: int) -> bytes:
    """Bulk-reads an exact binary payload length without pySerial's byte-by-byte read_until overhead."""
    buf = bytearray(count)
    mv = memoryview(buf)
    received = 0
    while received < count:
        chunk = ser.read(count - received)
        if not chunk:
            break
        n = len(chunk)
        mv[received : received + n] = chunk
        received += n
    return bytes(buf[:received])


def scan_band(
    ser: serial.Serial,
    start_hz: float,
    stop_hz: float,
    pts: int,
    rbw_khz: float,
    offset_db: float = 174.0,
    send_rbw: bool = True,
) -> Tuple[np.ndarray, np.ndarray]:
    if send_rbw:
        send_cmd(ser, f"rbw {int(max(1, round(rbw_khz)))}")
    ser.timeout = max(3.0, ((stop_hz - start_hz) / 20e3) / (max(rbw_khz, 1.0) ** 2) + pts / 400.0 + 2.0)

    ser.write(f"scanraw {int(start_hz)} {int(stop_hz)} {int(pts)}\r".encode())
    ser.read_until(b"{")
    expected_bytes = 3 * pts
    payload = _read_exact(ser, expected_bytes)
    # Consume short closing trailer "}ch> " (5 bytes)
    trailer = _read_exact(ser, 5)
    if trailer != b"}ch> " and b"ch> " not in trailer:
        ser.read_until(b"ch> ")

    if len(payload) != expected_bytes:
        raise ValueError(f"Incomplete scanraw: got {len(payload)} bytes, expected {expected_bytes}")

    unpacked = struct.unpack("<" + "xH" * pts, payload)
    power_dbm = np.array(unpacked, dtype=np.float32) / 32.0 - float(offset_db)
    freqs_hz = np.linspace(start_hz, stop_hz, pts)
    return freqs_hz, power_dbm


def extract_signals(
    freqs_hz: np.ndarray,
    power_dbm: np.ndarray,
    profile: BandProfile,
    sweep_num: int,
    noise_cfg=None,
    mask_dict: Optional[Dict[str, Any]] = None,
    hysteresis_state: Optional[Dict[str, bool]] = None,
    hysteresis_db: float = HYSTERESIS_DB,
) -> Tuple[List[Dict[str, Any]], float]:
    """Clusters adjacent bins above effective noise floor with Background Mask & 3 dB Hysteresis."""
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
    bucket_mhz = max(0.05, (profile.stop_mhz - profile.start_mhz) / 40.0)
    seen_buckets = set()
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

        mask_limit = interpolate_mask_limit(center_mhz, mask_dict)
        b_key = f"{profile.id}:{int(round(center_mhz / bucket_mhz))}"
        was_breaching = bool(hysteresis_state.get(b_key, False)) if hysteresis_state is not None else False
        is_anomaly, severity, breach_reason = evaluate_qc_anomalies(
            profile,
            peak_dbm,
            bw_khz,
            snr_db,
            mask_limit_dbm=mask_limit,
            was_breaching=was_breaching,
            hysteresis_db=hysteresis_db,
        )
        if hysteresis_state is not None:
            hysteresis_state[b_key] = is_anomaly
            if is_anomaly:
                seen_buckets.add(b_key)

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
                "hit_count": 1,
                "last_seen": ts,
            }
        )

    if hysteresis_state is not None:
        prefix = f"{profile.id}:"
        for k in list(hysteresis_state.keys()):
            if k.startswith(prefix) and k not in seen_buckets:
                hysteresis_state[k] = False

    return results, round(noise_floor, 1)


class TinySAScannerWorker(QThread):
    signal_batch_ready = pyqtSignal(list)
    trace_ready = pyqtSignal(dict)
    status_changed = pyqtSignal(str)
    error_occurred = pyqtSignal(str)
    calibration_progress = pyqtSignal(str, int, int)
    calibration_finished = pyqtSignal(str, str, float, float, int)
    calibration_error = pyqtSignal(str)
    mask_progress = pyqtSignal(str, int, int)
    mask_finished = pyqtSignal(str, str, dict)
    mask_error = pyqtSignal(str)

    def __init__(self, config: AppConfig) -> None:
        super().__init__()
        self._config = config
        self._running = False
        self._sweep_num = 0
        self._cal_lock = threading.Lock()
        self._pending_cal: Optional[Tuple[str, int, int]] = None
        self._pending_mask: Optional[Tuple[str, int]] = None
        self._hysteresis_state: Dict[str, bool] = {}
        self._scanraw_offset_db: float = 174.0
        self._last_rbw_khz: Optional[int] = None

    def update_config(self, config: AppConfig) -> None:
        self._config = config

    def request_calibration(self, band_id: str, sweeps: int, percentile: int) -> None:
        """Queues base-noise calibration to run on the already-open tinySA serial handle."""
        with self._cal_lock:
            self._pending_cal = (band_id, max(1, sweeps), max(10, min(50, percentile)))

    def request_mask_recording(self, band_id: str, sweeps: int = 10) -> None:
        """Queues 10-sweep background mask capture on the already-open tinySA serial handle."""
        with self._cal_lock:
            self._pending_mask = (band_id, max(3, sweeps))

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
                rbw_int = int(max(1, round(prof.rbw_khz)))
                freqs, pwr = scan_band(
                    ser,
                    prof.start_hz,
                    prof.stop_hz,
                    prof.pts,
                    prof.rbw_khz,
                    self._scanraw_offset_db,
                    send_rbw=(self._last_rbw_khz != rbw_int),
                )
                self._last_rbw_khz = rbw_int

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

    def _process_pending_mask(self, ser: Optional[serial.Serial]) -> None:
        with self._cal_lock:
            req = self._pending_mask
            self._pending_mask = None
        if req is None:
            return

        band_id, n_sweeps = req
        prof = next((p for p in self._config.profiles if p.id == band_id), None)
        if prof is None:
            self.mask_error.emit("Selected band not found for background mask recording.")
            return

        envelope = None
        freqs = None
        self.status_changed.emit(f"Recording background mask on {prof.name} ({n_sweeps} sweeps)...")
        try:
            for idx in range(1, n_sweeps + 1):
                if not self._running:
                    return
                if ser is None:
                    raise RuntimeError("tinySA Ultra USB port is not open.")
                rbw_int = int(max(1, round(prof.rbw_khz)))
                freqs, pwr = scan_band(
                    ser,
                    prof.start_hz,
                    prof.stop_hz,
                    prof.pts,
                    prof.rbw_khz,
                    self._scanraw_offset_db,
                    send_rbw=(self._last_rbw_khz != rbw_int),
                )
                self._last_rbw_khz = rbw_int
                envelope = pwr.copy() if envelope is None else np.maximum(envelope, pwr)
                raw_floor = float(np.percentile(pwr, 30))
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
                self.mask_progress.emit(prof.name, idx, n_sweeps)

            if freqs is not None and envelope is not None:
                prev = self._config.reference_masks.get(prof.id, {})
                margin_db = float(prev.get("margin_db", 10.0)) if isinstance(prev, dict) else 10.0
                mask_dict = {
                    "freqs_mhz": [round(float(x), 4) for x in (freqs / 1e6).tolist()],
                    "mask_dbm": [round(float(x), 2) for x in envelope.tolist()],
                    "margin_db": margin_db,
                    "enabled": True,
                    "sweeps": n_sweeps,
                    "recorded_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                }
                self.mask_finished.emit(prof.id, prof.name, mask_dict)
        except Exception as exc:
            self.mask_error.emit(str(exc))

    def run(self) -> None:
        self._running = True
        ser = None
        try:
            port = find_tinysa_port()
            self.status_changed.emit(f"Connected to tinySA on {port}")
            ser = serial.Serial(port, 115200, timeout=2)
            ser.reset_input_buffer()
            self._scanraw_offset_db = detect_scanraw_offset(ser)
            self._last_rbw_khz = None
            send_cmd(ser, "lna on" if self._config.lna_enabled else "lna off")

            while self._running:
                self._process_pending_calibration(ser)
                self._process_pending_mask(ser)
                enabled_profiles = [p for p in self._config.profiles if p.enabled]
                if not enabled_profiles:
                    self.status_changed.emit("No frequency bands enabled — waiting...")
                    time.sleep(0.25)
                    continue

                self._sweep_num += 1
                for prof in enabled_profiles:
                    if not self._running:
                        break
                    self._process_pending_calibration(ser)
                    self._process_pending_mask(ser)
                    t_start = time.monotonic()
                    max_trace = None
                    freqs = None
                    rbw_int = int(max(1, round(prof.rbw_khz)))
                    for _ in range(max(1, self._config.passes)):
                        if not self._running:
                            break
                        freqs, pwr = scan_band(
                            ser,
                            prof.start_hz,
                            prof.stop_hz,
                            prof.pts,
                            prof.rbw_khz,
                            self._scanraw_offset_db,
                            send_rbw=(self._last_rbw_khz != rbw_int),
                        )
                        self._last_rbw_khz = rbw_int
                        max_trace = pwr if max_trace is None else np.maximum(max_trace, pwr)

                    if freqs is None or max_trace is None:
                        continue

                    band_mask = self._config.reference_masks.get(prof.id)
                    hits, noise_floor = extract_signals(
                        freqs,
                        max_trace,
                        prof,
                        self._sweep_num,
                        self._config.noise,
                        mask_dict=band_mask,
                        hysteresis_state=self._hysteresis_state,
                        hysteresis_db=self._config.hysteresis_db,
                    )
                    freqs_mhz_list = (freqs / 1e6).tolist()
                    mask_limit_list = None
                    if isinstance(band_mask, dict) and band_mask.get("enabled"):
                        mask_limit_list = [interpolate_mask_limit(float(f), band_mask) for f in freqs_mhz_list]

                    self.trace_ready.emit(
                        {
                            "band_id": prof.id,
                            "band_name": prof.name,
                            "freqs_mhz": freqs_mhz_list,
                            "power_dbm": max_trace.tolist(),
                            "noise_floor_dbm": noise_floor,
                            "qc_max_peak_dbm": prof.qc.max_peak_dbm,
                            "mask_limit_dbm": mask_limit_list,
                            "mask_margin_db": float(band_mask.get("margin_db", 10.0)) if isinstance(band_mask, dict) else 10.0,
                            "hits": hits,
                        }
                    )
                    if hits:
                        self.signal_batch_ready.emit(hits)

                    # Elapsed-time pacing: 0 ms = full unthrottled hardware speed; >0 waits ONLY remaining interval
                    if self._config.sweep_interval_ms > 0:
                        target_s = (self._config.sweep_interval_ms / 1000.0) / max(1, len(enabled_profiles))
                        remaining_s = target_s - (time.monotonic() - t_start)
                        while remaining_s > 0.005 and self._running:
                            step = min(0.025, remaining_s)
                            time.sleep(step)
                            remaining_s -= step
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
            offset_db = detect_scanraw_offset(ser)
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
                    offset_db,
                    send_rbw=(idx == 1),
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


class MaskRecordingWorker(QThread):
    """Standalone background QThread used to capture a 10-sweep background mask when live scan is stopped."""

    trace_ready = pyqtSignal(dict)
    mask_progress = pyqtSignal(str, int, int)
    mask_finished = pyqtSignal(str, str, dict)
    mask_error = pyqtSignal(str)

    def __init__(self, config: AppConfig, profile: BandProfile, sweeps: int = 10) -> None:
        super().__init__()
        self._config = config
        self._profile = profile
        self._sweeps = max(3, sweeps)
        self._running = True

    def stop(self) -> None:
        self._running = False

    def run(self) -> None:
        ser = None
        envelope = None
        freqs = None
        try:
            port = find_tinysa_port()
            ser = serial.Serial(port, 115200, timeout=2)
            ser.reset_input_buffer()
            offset_db = detect_scanraw_offset(ser)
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
                    offset_db,
                    send_rbw=(idx == 1),
                )
                envelope = pwr.copy() if envelope is None else np.maximum(envelope, pwr)
                raw_floor = float(np.percentile(pwr, 30))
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
                self.mask_progress.emit(self._profile.name, idx, self._sweeps)

            if freqs is not None and envelope is not None:
                prev = self._config.reference_masks.get(self._profile.id, {})
                margin_db = float(prev.get("margin_db", 10.0)) if isinstance(prev, dict) else 10.0
                mask_dict = {
                    "freqs_mhz": [round(float(x), 4) for x in (freqs / 1e6).tolist()],
                    "mask_dbm": [round(float(x), 2) for x in envelope.tolist()],
                    "margin_db": margin_db,
                    "enabled": True,
                    "sweeps": self._sweeps,
                    "recorded_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                }
                self.mask_finished.emit(self._profile.id, self._profile.name, mask_dict)
        except Exception as exc:
            self.mask_error.emit(str(exc))
        finally:
            if ser is not None:
                try:
                    send_cmd(ser, "rbw auto")
                    send_cmd(ser, "resume")
                    ser.close()
                except Exception:
                    pass
