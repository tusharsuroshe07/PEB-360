"""GMatrix-style text-file / CSV batch frame API parser & runner."""

from __future__ import annotations

from copy import deepcopy

from pydantic import BaseModel

from ..engine import analyze_model
from ..model.presets import get_preset_by_id


class BatchRowResult(BaseModel):
    name: str
    span_m: float
    length_m: float
    eave_m: float
    code: str
    status: str
    max_dc: float
    primary_mt: float
    total_steel_mt: float
    steel_rate_kg_m2: float
    est_cost: float


def run_batch_text(text_input: str) -> list[BatchRowResult]:
    """Parse CSV/text lines and analyze each warehouse variant.

    Format per line: ``name, span_m, length_m, eave_m, slope_deg, bay_m, vb_mps, primary_code``
    Lines starting with ``#`` or blank lines are ignored.
    """
    base = get_preset_by_id("warehouse_24x45")
    results: list[BatchRowResult] = []

    for raw_line in text_input.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        parts = [p.strip() for p in line.split(",")]
        if len(parts) < 4:
            continue
        name = parts[0]
        span_m = float(parts[1])
        len_m = float(parts[2])
        eave_m = float(parts[3])
        slope_deg = float(parts[4]) if len(parts) > 4 else 5.71
        bay_m = float(parts[5]) if len(parts) > 5 else 7.5
        vb_mps = float(parts[6]) if len(parts) > 6 else 44.0
        code = parts[7].upper() if len(parts) > 7 else "IS800"
        if code not in ("IS800", "AISC", "EC3", "3ECP", "NSCP", "BNBC"):
            code = "IS800"

        m = deepcopy(base)
        m.meta.name = name
        m.meta.primary_code = code  # type: ignore[assignment]
        m.meta.load_code = "ASCE7" if code == "AISC" else code  # type: ignore[assignment]
        m.geometry.span_mm = span_m * 1000.0
        m.geometry.eave_height_left_mm = eave_m * 1000.0
        m.geometry.eave_height_right_mm = eave_m * 1000.0
        m.geometry.roof_slope_deg = slope_deg
        n_bays = max(1, int(round(len_m / max(bay_m, 3.0))))
        actual_bay_mm = (len_m * 1000.0) / n_bays
        m.geometry.bay_spacings_mm = [actual_bay_mm] * n_bays
        m.loads.wind.basic_wind_speed_vb_mps = vb_mps

        res = analyze_model(m, compute_buckling=False)
        total_mt = (res.full_bom.total_steel_kg if res.full_bom else res.bom.total_primary_weight_kg) / 1000.0
        rate = res.full_bom.overall_steel_rate_kg_m2 if res.full_bom else res.bom.kg_per_m2_plan
        est_cost = res.full_bom.est_total_cost if res.full_bom else 0.0

        results.append(
            BatchRowResult(
                name=name,
                span_m=span_m,
                length_m=len_m,
                eave_m=eave_m,
                code=code,
                status=res.status,
                max_dc=res.max_strength_ratio,
                primary_mt=round(res.bom.total_primary_weight_kg / 1000.0, 2),
                total_steel_mt=round(total_mt, 2),
                steel_rate_kg_m2=rate,
                est_cost=est_cost,
            )
        )
    return results
