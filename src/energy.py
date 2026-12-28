from dataclasses import dataclass
from pathlib import Path
import platform
import time
from typing import Any, Dict, Optional

import codecarbon
from codecarbon import OfflineEmissionsTracker

from src.config import CODECARBON_MEASURE_SECS, COUNTRY_ISO, IDLE_BASELINE_SEC

KWH_TO_MWH = 1_000_000.0
KG_TO_G = 1_000.0


@dataclass
class EnergyReading:
    duration_sec: float
    energy_mwh: float
    cpu_energy_mwh: float
    gpu_energy_mwh: float
    ram_energy_mwh: float
    emissions_gco2eq: float
    avg_power_w: float


class EnergyMeter:
    """Wraps a single query or baseline window with CodeCarbon in machine mode."""

    def __init__(
        self,
        project_name: str,
        output_dir: Path,
        country_iso: str = COUNTRY_ISO,
        measure_power_secs: int = CODECARBON_MEASURE_SECS,
        output_file: str = "codecarbon_raw.csv",
    ):
        self.project_name = project_name
        self.output_dir = Path(output_dir)
        self.country_iso = country_iso
        self.measure_power_secs = measure_power_secs
        self.output_file = output_file
        self._tracker: Optional[OfflineEmissionsTracker] = None
        self._t0: float = 0.0
        self.reading: Optional[EnergyReading] = None

    def __enter__(self) -> "EnergyMeter":
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self._tracker = OfflineEmissionsTracker(
            project_name=self.project_name,
            country_iso_code=self.country_iso,
            tracking_mode="machine",
            measure_power_secs=self.measure_power_secs,
            output_dir=str(self.output_dir),
            output_file=self.output_file,
            save_to_file=True,
            log_level="error",
            allow_multiple_runs=True,
        )
        self._t0 = time.perf_counter()
        self._tracker.start()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        if self._tracker is None:
            return
        emissions_kg = self._tracker.stop() or 0.0
        wall_sec = max(1e-6, time.perf_counter() - self._t0)

        data = getattr(self._tracker, "final_emissions_data", None)
        if data is not None:
            duration_sec = float(getattr(data, "duration", wall_sec) or wall_sec)
            total_kwh = float(getattr(data, "energy_consumed", 0.0) or 0.0)
            cpu_kwh = float(getattr(data, "cpu_energy", 0.0) or 0.0)
            gpu_kwh = float(getattr(data, "gpu_energy", 0.0) or 0.0)
            ram_kwh = float(getattr(data, "ram_energy", 0.0) or 0.0)
            em_kg = float(getattr(data, "emissions", emissions_kg) or emissions_kg)
        else:
            duration_sec = wall_sec
            total_kwh = cpu_kwh = gpu_kwh = ram_kwh = 0.0
            em_kg = float(emissions_kg)

        energy_mwh = total_kwh * KWH_TO_MWH
        avg_power_w = (total_kwh * 1000.0 * 3600.0) / max(1e-6, duration_sec)

        self.reading = EnergyReading(
            duration_sec=duration_sec,
            energy_mwh=energy_mwh,
            cpu_energy_mwh=cpu_kwh * KWH_TO_MWH,
            gpu_energy_mwh=gpu_kwh * KWH_TO_MWH,
            ram_energy_mwh=ram_kwh * KWH_TO_MWH,
            emissions_gco2eq=em_kg * KG_TO_G,
            avg_power_w=avg_power_w,
        )


def measure_idle_baseline(
    output_dir: Path,
    seconds: int = IDLE_BASELINE_SEC,
    country_iso: str = COUNTRY_ISO,
) -> EnergyReading:
    with EnergyMeter(
        project_name="idle_baseline",
        output_dir=output_dir,
        country_iso=country_iso,
    ) as meter:
        time.sleep(seconds)
    assert meter.reading is not None
    return meter.reading


def collect_machine_metadata() -> Dict[str, Any]:
    info: Dict[str, Any] = {
        "os": platform.platform(),
        "machine": platform.machine(),
        "processor": platform.processor(),
        "python_version": platform.python_version(),
        "codecarbon_version": getattr(codecarbon, "__version__", "unknown"),
        "tracking_mode": "machine",
        "measure_power_secs": CODECARBON_MEASURE_SECS,
        "measurement_note": (
            "Without a hardware energy counter, CodeCarbon models CPU power from load "
            "and uses a fixed RAM power estimate (~10 W). Runtime is logged alongside mWh."
        ),
    }
    try:
        import psutil

        info["cpu_physical_cores"] = psutil.cpu_count(logical=False)
        info["cpu_logical_cores"] = psutil.cpu_count(logical=True)
        info["ram_total_gb"] = round(psutil.virtual_memory().total / (1024**3), 2)
    except ImportError:
        pass
    return info
