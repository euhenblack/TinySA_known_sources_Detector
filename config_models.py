"""Configuration dataclasses, JSON persistence, and strict QC parameter validation."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
import json
from pathlib import Path
import re
from typing import Any, Dict, List, Optional, Tuple

TINYSA_IDS = [
    (0x1781, 0x0A44),  # tinySA Ultra (FW >= V1.4273)
    (0x0483, 0x5740),  # ST Virtual COM Port (older FW / basic)
]

QC_ENVELOPE = {
    "min_freq_mhz": 0.1,
    "max_freq_mhz": 6000.0,
    "min_span_mhz": 0.05,
    "min_pts": 50,
    "max_pts": 4500,
    "min_rbw_khz": 0.2,
    "max_rbw_khz": 850.0,
    "min_snr_thresh_db": 3.0,
    "max_snr_thresh_db": 40.0,
    "min_peak_dbm": -130.0,
    "max_peak_dbm": 10.0,
    "min_bw_khz": 1.0,
    "max_bw_khz": 100000.0,
    "min_max_snr_db": 5.0,
    "max_max_snr_db": 90.0,
}


@dataclass
class QcLimits:
    min_peak_dbm: float = -110.0
    max_peak_dbm: float = -45.0
    min_bw_khz: float = 5.0
    max_bw_khz: float = 20000.0
    max_snr_db: float = 50.0


@dataclass
class BandProfile:
    id: str
    name: str
    enabled: bool
    start_mhz: float
    stop_mhz: float
    pts: int
    rbw_khz: float
    cat: str
    snr_thresh_db: float = 10.0
    qc: QcLimits = field(default_factory=QcLimits)

    @property
    def start_hz(self) -> float:
        return self.start_mhz * 1e6

    @property
    def stop_hz(self) -> float:
        return self.stop_mhz * 1e6

    def acceptable_summary(self) -> str:
        return (
            f"Peak {self.qc.min_peak_dbm:.1f}..{self.qc.max_peak_dbm:.1f} dBm | "
            f"BW {self.qc.min_bw_khz:.1f}..{self.qc.max_bw_khz:.1f} kHz | "
            f"SNR <= {self.qc.max_snr_db:.1f} dB"
        )


@dataclass
class AsyncCsvConfig:
    enabled: bool = True
    directory_path: str = "./scans/{date}"
    filename_pattern: str = "tinysa_qc_{date}_{session}.csv"
    flush_interval_ms: int = 1500
    batch_size: int = 25
    max_rows_per_file: int = 50000
    include_metadata_header: bool = True
    auto_write_anomalies_flag: bool = True


@dataclass
class NoiseConfig:
    mode: str = "calibrated"  # "adaptive" | "calibrated" | "manual"
    adaptive_percentile: int = 30
    manual_base_noise_dbm: float = -104
    calibration_sweeps: int = 10
    noise_margin_offset_db: float = 0
    calibrated_baselines: Dict[str, float] = field(default_factory=lambda: {
        "vhf-air": -106.8,
    })


@dataclass
class AppConfig:
    config_schema_version: int = 2
    language: str = "en"  # "uk" | "en"
    passes: int = 1
    lna_enabled: bool = True
    sweep_interval_ms: int = 0
    peak_hold_enabled: bool = True
    y_axis_mode: str = "fixed"  # "fixed" | "adaptive"
    debounce_sec: float = 8.0
    hysteresis_db: float = 3.0
    reference_masks: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    csv: AsyncCsvConfig = field(default_factory=AsyncCsvConfig)
    noise: NoiseConfig = field(default_factory=NoiseConfig)
    profiles: List[BandProfile] = field(default_factory=lambda: default_profiles())


def default_profiles() -> List[BandProfile]:
    return [
    BandProfile(
        id="vhf-air",
        name="VHF Air/Radio (110-137)",
        enabled=False,
        start_mhz=110,
        stop_mhz=137,
        pts=900,
        rbw_khz=25,
        cat="VHF_AIR",
        snr_thresh_db=10,
        qc=QcLimits(
            min_peak_dbm=-115,
            max_peak_dbm=-55,
            min_bw_khz=5,
            max_bw_khz=100,
            max_snr_db=45,
        ),
    ),
    BandProfile(
        id="vhf-radio",
        name="VHF Radio (137-150)",
        enabled=False,
        start_mhz=137,
        stop_mhz=150,
        pts=650,
        rbw_khz=15,
        cat="VHF_RADIO",
        snr_thresh_db=10,
        qc=QcLimits(
            min_peak_dbm=-115,
            max_peak_dbm=-52,
            min_bw_khz=5,
            max_bw_khz=100,
            max_snr_db=48,
        ),
    ),
    BandProfile(
        id="uhf-radio",
        name="UHF Radio (430-470)",
        enabled=False,
        start_mhz=430,
        stop_mhz=470,
        pts=600,
        rbw_khz=25,
        cat="UHF_RADIO",
        snr_thresh_db=10,
        qc=QcLimits(
            min_peak_dbm=-115,
            max_peak_dbm=-50,
            min_bw_khz=8,
            max_bw_khz=120,
            max_snr_db=48,
        ),
    ),
    BandProfile(
        id="lte-b20-ul",
        name="LTE B20 UL (Phone 800)",
        enabled=False,
        start_mhz=832,
        stop_mhz=862,
        pts=200,
        rbw_khz=300,
        cat="CELL_UL",
        snr_thresh_db=10,
        qc=QcLimits(
            min_peak_dbm=-110,
            max_peak_dbm=-48,
            min_bw_khz=100,
            max_bw_khz=12000,
            max_snr_db=50,
        ),
    ),
    BandProfile(
        id="gsm-b8-ul",
        name="GSM/LTE B8 UL (Phone 900)",
        enabled=False,
        start_mhz=880,
        stop_mhz=915,
        pts=250,
        rbw_khz=200,
        cat="CELL_UL",
        snr_thresh_db=10,
        qc=QcLimits(
            min_peak_dbm=-110,
            max_peak_dbm=-48,
            min_bw_khz=100,
            max_bw_khz=10000,
            max_snr_db=50,
        ),
    ),
    BandProfile(
        id="gsm-b8-dl",
        name="GSM/LTE B8 DL (Tower 900)",
        enabled=False,
        start_mhz=925,
        stop_mhz=960,
        pts=250,
        rbw_khz=200,
        cat="CELL_DL",
        snr_thresh_db=10,
        qc=QcLimits(
            min_peak_dbm=-105,
            max_peak_dbm=-38,
            min_bw_khz=100,
            max_bw_khz=15000,
            max_snr_db=58,
        ),
    ),
    BandProfile(
        id="lte-b3-ul",
        name="LTE B3 UL (Phone 1800)",
        enabled=True,
        start_mhz=1710,
        stop_mhz=1785,
        pts=300,
        rbw_khz=600,
        cat="CELL_UL",
        snr_thresh_db=10,
        qc=QcLimits(
            min_peak_dbm=-110,
            max_peak_dbm=-50,
            min_bw_khz=150,
            max_bw_khz=22000,
            max_snr_db=50,
        ),
    ),
    BandProfile(
        id="lte-b3-dl",
        name="LTE B3 DL (Tower 1800)",
        enabled=False,
        start_mhz=1805,
        stop_mhz=1880,
        pts=300,
        rbw_khz=600,
        cat="CELL_DL",
        snr_thresh_db=10,
        qc=QcLimits(
            min_peak_dbm=-105,
            max_peak_dbm=-38,
            min_bw_khz=150,
            max_bw_khz=25000,
            max_snr_db=58,
        ),
    ),
    BandProfile(
        id="lte-b1-ul",
        name="LTE B1 UL (Phone 2100)",
        enabled=False,
        start_mhz=1920,
        stop_mhz=1980,
        pts=250,
        rbw_khz=600,
        cat="CELL_UL",
        snr_thresh_db=10,
        qc=QcLimits(
            min_peak_dbm=-110,
            max_peak_dbm=-50,
            min_bw_khz=150,
            max_bw_khz=20000,
            max_snr_db=50,
        ),
    ),
    BandProfile(
        id="lte-b7-ul",
        name="LTE B7 UL (Phone 2600)",
        enabled=False,
        start_mhz=2500,
        stop_mhz=2570,
        pts=250,
        rbw_khz=600,
        cat="CELL_UL",
        snr_thresh_db=10,
        qc=QcLimits(
            min_peak_dbm=-110,
            max_peak_dbm=-50,
            min_bw_khz=150,
            max_bw_khz=22000,
            max_snr_db=50,
        ),
    ),
    BandProfile(
        id="wifi-24",
        name="Wi-Fi 2.4 GHz",
        enabled=True,
        start_mhz=2400,
        stop_mhz=2484,
        pts=200,
        rbw_khz=600,
        cat="WIFI_24",
        snr_thresh_db=10,
        qc=QcLimits(
            min_peak_dbm=-108,
            max_peak_dbm=-42,
            min_bw_khz=400,
            max_bw_khz=26000,
            max_snr_db=55,
        ),
    ),
    BandProfile(
        id="wifi-5",
        name="Wi-Fi 5 GHz (Low-Mid)",
        enabled=False,
        start_mhz=5150,
        stop_mhz=5850,
        pts=450,
        rbw_khz=600,
        cat="WIFI_5",
        snr_thresh_db=10,
        qc=QcLimits(
            min_peak_dbm=-108,
            max_peak_dbm=-45,
            min_bw_khz=1000,
            max_bw_khz=45000,
            max_snr_db=52,
        ),
    )
    ]


def validate_band_profile(p: BandProfile) -> List[str]:
    """Enforces tinySA hardware and Quality Control acceptable value bounds."""
    errors: List[str] = []
    e = QC_ENVELOPE

    if not p.name.strip():
        errors.append("Band name cannot be empty.")
    if not (e["min_freq_mhz"] <= p.start_mhz <= e["max_freq_mhz"]):
        errors.append(f"Start MHz must be in [{e['min_freq_mhz']}, {e['max_freq_mhz']}].")
    if not (e["min_freq_mhz"] <= p.stop_mhz <= e["max_freq_mhz"]):
        errors.append(f"Stop MHz must be in [{e['min_freq_mhz']}, {e['max_freq_mhz']}].")
    if p.stop_mhz - p.start_mhz < e["min_span_mhz"]:
        errors.append(f"Stop MHz must exceed Start MHz by >= {e['min_span_mhz']} MHz.")
    if not (e["min_pts"] <= int(p.pts) <= e["max_pts"]):
        errors.append(f"Points must be in [{e['min_pts']}, {e['max_pts']}].")
    if not (e["min_rbw_khz"] <= p.rbw_khz <= e["max_rbw_khz"]):
        errors.append(f"RBW kHz must be in [{e['min_rbw_khz']}, {e['max_rbw_khz']}].")
    if not (e["min_snr_thresh_db"] <= p.snr_thresh_db <= e["max_snr_thresh_db"]):
        errors.append(f"SNR threshold must be in [{e['min_snr_thresh_db']}, {e['max_snr_thresh_db']}] dB.")

    qc = p.qc
    if not (e["min_peak_dbm"] <= qc.min_peak_dbm < qc.max_peak_dbm <= e["max_peak_dbm"]):
        errors.append(f"QC Peak bounds must satisfy {e['min_peak_dbm']} <= Min < Max <= {e['max_peak_dbm']} dBm.")
    if not (e["min_bw_khz"] <= qc.min_bw_khz < qc.max_bw_khz <= e["max_bw_khz"]):
        errors.append(f"QC Bandwidth bounds must satisfy {e['min_bw_khz']} <= Min < Max <= {e['max_bw_khz']} kHz.")
    if not (e["min_max_snr_db"] <= qc.max_snr_db <= e["max_max_snr_db"]):
        errors.append(f"QC Max SNR must be in [{e['min_max_snr_db']}, {e['max_max_snr_db']}] dB.")
    if qc.max_snr_db <= p.snr_thresh_db:
        errors.append("QC Max SNR must exceed the band detection SNR threshold.")
    return errors


def validate_csv_config(cfg: AsyncCsvConfig) -> List[str]:
    errors: List[str] = []
    if not cfg.directory_path.strip() or ".." in cfg.directory_path:
        errors.append("Invalid CSV storage directory path.")
    if not cfg.filename_pattern.lower().endswith(".csv"):
        errors.append("Filename pattern must end with '.csv'.")
    stripped = re.sub(r"\{[a-z_]+\}", "", cfg.filename_pattern, flags=re.IGNORECASE)
    if re.search(r'[<>:"|?*\\/]', stripped):
        errors.append("Filename pattern contains illegal filesystem characters.")
    if not (250 <= cfg.flush_interval_ms <= 60000):
        errors.append("Flush interval must be between 250 and 60000 ms.")
    if not (1 <= cfg.batch_size <= 500):
        errors.append("Batch size must be between 1 and 500.")
    if not (100 <= cfg.max_rows_per_file <= 500000):
        errors.append("Max rows per file must be between 100 and 500000.")
    return errors


HYSTERESIS_DB = 3.0


def interpolate_mask_limit(freq_mhz: float, mask_dict: Optional[Dict[str, Any]]) -> Optional[float]:
    """Interpolates per-frequency background mask threshold (envelope + margin dB)."""
    if not mask_dict or not mask_dict.get("enabled"):
        return None
    freqs = mask_dict.get("freqs_mhz")
    vals = mask_dict.get("mask_dbm")
    if not freqs or not vals or len(freqs) < 2 or len(freqs) != len(vals):
        return None
    margin = float(mask_dict.get("margin_db", 10.0))
    f0, f1 = float(freqs[0]), float(freqs[-1])
    if freq_mhz <= f0:
        return float(vals[0]) + margin
    if freq_mhz >= f1:
        return float(vals[-1]) + margin
    span = max(1e-6, f1 - f0)
    pos = ((freq_mhz - f0) / span) * (len(freqs) - 1)
    i0 = max(0, min(len(freqs) - 2, int(pos)))
    frac = pos - i0
    base_val = float(vals[i0]) + (float(vals[i0 + 1]) - float(vals[i0])) * frac
    return base_val + margin


def evaluate_qc_anomalies(
    profile: BandProfile,
    peak_dbm: float,
    bw_khz: float,
    snr_db: float,
    mask_limit_dbm: Optional[float] = None,
    was_breaching: bool = False,
    hysteresis_db: float = HYSTERESIS_DB,
) -> Tuple[bool, str, str]:
    """Returns (is_anomaly, severity, breach_reason) with 3 dB hysteresis & optional background mask."""
    reasons: List[str] = []
    qc = profile.qc
    eff_limit = mask_limit_dbm if mask_limit_dbm is not None else qc.max_peak_dbm
    trigger_limit = (eff_limit - hysteresis_db) if was_breaching else eff_limit

    if peak_dbm > trigger_limit:
        if mask_limit_dbm is not None:
            reasons.append(f"Peak {peak_dbm:.1f} dBm > Mask {mask_limit_dbm:.1f} dBm")
        else:
            reasons.append(f"Peak {peak_dbm:.1f} dBm > Max {qc.max_peak_dbm:.1f} dBm")
    elif peak_dbm < qc.min_peak_dbm:
        reasons.append(f"Peak {peak_dbm:.1f} dBm < Min {qc.min_peak_dbm:.1f} dBm")

    if mask_limit_dbm is None:
        if bw_khz > qc.max_bw_khz:
            reasons.append(f"BW {bw_khz:.1f} kHz > Max {qc.max_bw_khz:.1f} kHz")
        elif bw_khz < qc.min_bw_khz:
            reasons.append(f"BW {bw_khz:.1f} kHz < Min {qc.min_bw_khz:.1f} kHz")
        if snr_db > qc.max_snr_db:
            reasons.append(f"SNR +{snr_db:.1f} dB > Max +{qc.max_snr_db:.1f} dB")

    if not reasons:
        return False, "Nominal", ""
    severity = "Critical" if (len(reasons) > 1 or peak_dbm > eff_limit + 8.0) else "High"
    return True, severity, " | ".join(reasons)


def save_config(cfg: AppConfig, path: Path) -> None:
    path.write_text(json.dumps(asdict(cfg), indent=2), encoding="utf-8")


def load_config(path: Path) -> AppConfig:
    if not path.exists():
        return AppConfig()
    raw = json.loads(path.read_text(encoding="utf-8"))
    profiles = [
        BandProfile(
            **{k: v for k, v in p.items() if k != "qc"},
            qc=QcLimits(**p.get("qc", {})),
        )
        for p in raw.get("profiles", [])
    ]
    lang = str(raw.get("language", "en"))
    if lang not in ("uk", "en"):
        lang = "uk"
    masks = raw.get("reference_masks", {})
    if not isinstance(masks, dict):
        masks = {}
    y_mode = str(raw.get("y_axis_mode", "fixed"))
    if y_mode not in ("fixed", "adaptive"):
        y_mode = "fixed"
    schema_ver = int(raw.get("config_schema_version", 1))
    loaded_passes = int(raw.get("passes", 1))
    loaded_interval = int(raw.get("sweep_interval_ms", 0))
    # One-time migration from legacy v1 hardcoded defaults (3 passes + 1400 ms post-sweep sleep)
    if schema_ver < 2 and loaded_passes == 3 and loaded_interval == 1400:
        loaded_passes = 1
        loaded_interval = 0
    return AppConfig(
        config_schema_version=2,
        language=lang,
        passes=max(1, min(10, loaded_passes)),
        lna_enabled=bool(raw.get("lna_enabled", True)),
        sweep_interval_ms=max(0, min(30000, loaded_interval)),
        peak_hold_enabled=bool(raw.get("peak_hold_enabled", True)),
        y_axis_mode=y_mode,
        debounce_sec=float(raw.get("debounce_sec", 8.0)),
        hysteresis_db=float(raw.get("hysteresis_db", 3.0)),
        reference_masks=masks,
        csv=AsyncCsvConfig(**raw.get("csv", {})),
        noise=NoiseConfig(**raw.get("noise", {})),
        profiles=profiles or default_profiles(),
    )
