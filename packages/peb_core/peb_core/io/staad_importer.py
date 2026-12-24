"""STAAD.Pro (.std) parser / importer for two-way PEB 360 interoperability.

Extracts 3D joint coordinates, member incidences, ``TAPERED`` I-section cards,
``SUPPORTS``, job metadata, steel material constants, and design code headers,
mapping any portal-frame ``.std`` file back into a canonical ``ProjectModel``.
"""

from __future__ import annotations

import math
import re
from collections import Counter

from pydantic import BaseModel

from ..model.schema import (
    BaseCondition,
    FrameSectionConfig,
    GeometryInput,
    ProjectMeta,
    ProjectModel,
    SteelGrade,
    TaperedISection,
)


class StaadImportSummary(BaseModel):
    job_name: str
    unit_system: str
    joints_parsed: int
    members_parsed: int
    frames_detected: int
    supports_detected: int
    tapered_cards_parsed: int
    loads_parsed_count: int = 0
    detected_code: str
    base_condition: str
    span_m: float
    length_m: float
    warnings: list[str] = []


class StaadImportResult(BaseModel):
    model: ProjectModel
    summary: StaadImportSummary


def _clean_lines(raw_text: str) -> list[str]:
    lines: list[str] = []
    for raw in raw_text.splitlines():
        s = raw.strip()
        if not s or s.startswith("*"):
            continue
        # Remove inline trailing comments if any
        if "*" in s:
            s = s.split("*", 1)[0].strip()
        if s:
            lines.append(s)
    return lines


def _unit_to_mm_scale(unit_line: str) -> float:
    up = unit_line.upper()
    if "MMS" in up or "MM " in f"{up} ":
        return 1.0
    if "CM" in up:
        return 10.0
    if "FEET" in up or "FT" in up:
        return 304.8
    if "INCH" in up or "IN " in f"{up} ":
        return 25.4
    return 1000.0  # default METER -> mm


def _expand_id_tokens(tokens: list[str]) -> list[int]:
    """Expand STAAD id tokens supporting simple integers and 'a TO b' ranges."""
    out: list[int] = []
    i = 0
    while i < len(tokens):
        tok = tokens[i].upper()
        if tok == "TO" and i > 0 and i + 1 < len(tokens):
            try:
                start = int(out[-1])
                end = int(tokens[i + 1])
                step = 1 if end >= start else -1
                out.extend(range(start + step, end + step, step))
                i += 2
                continue
            except ValueError:
                pass
        try:
            out.append(int(tokens[i]))
        except ValueError:
            pass
        i += 1
    return out


def import_staad_std(raw_text: str) -> StaadImportResult:
    """Parse a STAAD.Pro ``.std`` file into a canonical ``ProjectModel`` + summary."""
    lines = _clean_lines(raw_text)
    if not lines or "STAAD" not in lines[0].upper():
        raise ValueError("Not a valid STAAD.Pro .std file (missing 'STAAD' header).")

    warnings: list[str] = []
    job_name = "Imported STAAD Building"
    unit_line = "UNIT METER KN"
    length_scale = 1000.0  # default METER -> mm
    stress_to_mpa = 0.001  # default kN/m^2 -> MPa
    e_mpa = 200_000.0
    fy_mpa = 350.0
    fu_mpa = 490.0
    primary_code = "IS800"

    joints: dict[int, tuple[float, float, float]] = {}
    members: list[tuple[int, int, int]] = []
    supports: dict[int, str] = {}
    tapered_props: dict[int, TaperedISection] = {}
    loads_parsed_count = 0

    section = "HEADER"
    for line in lines:
        up = line.upper()

        if up.startswith("JOB NAME"):
            job_name = line[len("JOB NAME") :].strip() or job_name
            continue
        if up.startswith("UNIT "):
            unit_line = line
            length_scale = _unit_to_mm_scale(line)
            if "KN" in up and "METER" in up:
                stress_to_mpa = 0.001  # 1 kN/m2 = 0.001 MPa
            elif "N" in up and "MM" in up:
                stress_to_mpa = 1.0
            continue
        if up.startswith("CODE "):
            if "AISC" in up:
                primary_code = "AISC"
            elif "EN 1993" in up or "EUROCODE" in up or "EC3" in up:
                primary_code = "EC3"
            elif "IS800" in up:
                primary_code = "IS800"
            continue
        if up.startswith("FYLD "):
            m = re.search(r"FYLD\s+([0-9.eE+-]+)", up)
            if m:
                val = float(m.group(1))
                fy_mpa = max(200.0, min(550.0, val * stress_to_mpa if val > 2000 else val))
            continue
        if up.startswith("FU "):
            m = re.search(r"FU\s+([0-9.eE+-]+)", up)
            if m:
                val = float(m.group(1))
                fu_mpa = max(fy_mpa + 50.0, min(750.0, val * stress_to_mpa if val > 2000 else val))
            continue
        if up.startswith("E ") and section == "MATERIAL":
            m = re.search(r"^E\s+([0-9.eE+-]+)", up)
            if m:
                val = float(m.group(1))
                e_mpa = max(180_000.0, min(220_000.0, val * stress_to_mpa if val > 1e6 else val))
            continue

        # Section switches
        if up.startswith("JOINT COORDINATES"):
            section = "JOINTS"
            continue
        if up.startswith("MEMBER INCIDENCES"):
            section = "MEMBERS"
            continue
        if up.startswith("DEFINE MATERIAL"):
            section = "MATERIAL"
            continue
        if up.startswith("END DEFINE MATERIAL"):
            section = "OTHER"
            continue
        if up.startswith("MEMBER PROPERTY"):
            section = "PROPS"
            continue
        if up.startswith("SUPPORTS"):
            section = "SUPPORTS"
            continue
        if up.startswith(("MEMBER LOAD", "JOINT LOAD")):
            section = "LOADS"
            continue
        if up.startswith(("CONSTANTS", "MEMBER TENSION", "LOAD ", "PERFORM ANALYSIS", "PARAMETER ", "CHECK CODE", "FINISH")):
            section = "OTHER"
            continue

        # Section parsers (support semicolon-separated records)
        for rec in [r.strip() for r in line.split(";") if r.strip()]:
            toks = rec.split()
            if section == "JOINTS" and len(toks) >= 4:
                try:
                    jid = int(toks[0])
                    x = float(toks[1]) * length_scale
                    y = float(toks[2]) * length_scale
                    z = float(toks[3]) * length_scale
                    joints[jid] = (x, y, z)
                except ValueError:
                    continue
            elif section == "MEMBERS" and len(toks) >= 3:
                try:
                    mid = int(toks[0])
                    js = int(toks[1])
                    je = int(toks[2])
                    members.append((mid, js, je))
                except ValueError:
                    continue
            elif section == "LOADS":
                if any(k in rec.upper() for k in ("UNI", "CON", "FX", "FY", "FZ", "MX", "MY", "MZ")):
                    loads_parsed_count += 1
            elif section == "SUPPORTS" and len(toks) >= 2:
                kind = toks[-1].upper()
                if kind in ("PINNED", "FIXED", "ENFORCED", "FIXED BUT"):
                    norm = "fixed" if "FIXED" in kind else "pinned"
                    for jid in _expand_id_tokens(toks[:-1]):
                        supports[jid] = norm
            elif section == "PROPS" and "TAPERED" in rec.upper():
                ru = rec.upper()
                idx_t = ru.index("TAPERED")
                id_part = rec[:idx_t].split()
                val_part = rec[idx_t + len("TAPERED") :].split()
                if len(val_part) >= 7:
                    try:
                        d1_tot = float(val_part[0]) * length_scale
                        tw = float(val_part[1]) * length_scale
                        d2_tot = float(val_part[2]) * length_scale
                        bft = float(val_part[3]) * length_scale
                        tft = float(val_part[4]) * length_scale
                        bfb = float(val_part[5]) * length_scale
                        tfb = float(val_part[6]) * length_scale
                        sec = TaperedISection(
                            d_start_mm=max(100.0, d1_tot - tft - tfb),
                            d_end_mm=max(100.0, d2_tot - tft - tfb),
                            tw_mm=max(3.0, tw),
                            bf_top_mm=max(50.0, bft),
                            tf_top_mm=max(3.0, tft),
                            bf_bot_mm=max(50.0, bfb),
                            tf_bot_mm=max(3.0, tfb),
                        )
                        for mid in _expand_id_tokens(id_part):
                            tapered_props[mid] = sec
                    except ValueError:
                        continue

    if len(joints) < 4:
        raise ValueError("STAAD file contains fewer than 4 joint coordinates.")

    xs = [p[0] for p in joints.values()]
    ys = [p[1] for p in joints.values()]
    zs = [p[2] for p in joints.values()]

    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    span_mm = max(6_000.0, min(90_000.0, max_x - min_x))

    # Detect unique frame Z-positions (bucket to nearest 10 mm)
    unique_zs = sorted({round(z / 10.0) * 10.0 for z in zs})
    if len(unique_zs) >= 2:
        bays = [round(unique_zs[i + 1] - unique_zs[i], 1) for i in range(len(unique_zs) - 1) if unique_zs[i + 1] - unique_zs[i] > 100.0]
    else:
        bays = [7500.0] * 4
        warnings.append("Single 2D frame detected — defaulted building length to 4 × 7.5 m bays.")
    if not bays:
        bays = [7500.0]

    # Detect eave heights & roof topology from nodes on the first frame
    z0 = unique_zs[0] if unique_zs else 0.0
    frame0_pts = [(p[0] - min_x, p[1] - min_y) for p in joints.values() if abs(p[2] - z0) <= 50.0]
    left_pts = [y for x, y in frame0_pts if x <= 100.0 and y > 1000.0]
    right_pts = [y for x, y in frame0_pts if x >= span_mm - 100.0 and y > 1000.0]
    eave_l = max(left_pts) if left_pts else 8000.0
    eave_r = max(right_pts) if right_pts else 8000.0
    eave_l = max(3000.0, min(25_000.0, eave_l))
    eave_r = max(3000.0, min(25_000.0, eave_r))
    peak_y = max(y for _, y in frame0_pts) if frame0_pts else max(eave_l, eave_r) + 1200.0

    # Topology & slope inference
    if eave_r > eave_l + 600.0 and abs(peak_y - eave_r) < 300.0:
        topology = "mono_slope"
        slope_deg = math.degrees(math.atan2(eave_r - eave_l, span_mm))
        ridge_ratio = 0.5
    elif eave_l > eave_r + 600.0 and abs(peak_y - eave_l) < 300.0:
        topology = "lean_to"
        slope_deg = math.degrees(math.atan2(eave_l - eave_r, span_mm))
        ridge_ratio = 0.5
    else:
        topology = "gable"
        peak_xs = [x for x, y in frame0_pts if abs(y - peak_y) < 100.0]
        rx = sum(peak_xs) / len(peak_xs) if peak_xs else span_mm * 0.5
        ridge_ratio = max(0.25, min(0.75, rx / max(span_mm, 1.0)))
        slope_deg = math.degrees(math.atan2(max(100.0, peak_y - max(eave_l, eave_r)), max(span_mm * min(ridge_ratio, 1.0 - ridge_ratio), 1000.0)))
    slope_deg = max(1.0, min(30.0, slope_deg))

    # Dominant base condition
    if supports:
        most_common = Counter(supports.values()).most_common(1)[0][0]
        base_cond = BaseCondition.FIXED if most_common == "fixed" else BaseCondition.PINNED
    else:
        base_cond = BaseCondition.PINNED
        warnings.append("No SUPPORTS block found — defaulted to PINNED bases.")

    # Representative tapered sections (infer from column/rafter properties if available)
    default_sec = FrameSectionConfig()
    if tapered_props:
        sorted_by_depth = sorted(tapered_props.values(), key=lambda s: max(s.d_start_mm, s.d_end_mm), reverse=True)
        deepest = sorted_by_depth[0]
        shallowest = sorted_by_depth[-1]
        col_sec = TaperedISection(
            d_start_mm=round(min(deepest.d_start_mm, deepest.d_end_mm), 1),
            d_end_mm=round(max(deepest.d_start_mm, deepest.d_end_mm), 1),
            tw_mm=deepest.tw_mm,
            bf_top_mm=deepest.bf_top_mm,
            tf_top_mm=deepest.tf_top_mm,
            bf_bot_mm=deepest.bf_bot_mm,
            tf_bot_mm=deepest.tf_bot_mm,
        )
        haunch_sec = TaperedISection(
            d_start_mm=round(max(deepest.d_start_mm, deepest.d_end_mm), 1),
            d_end_mm=round(min(deepest.d_start_mm, deepest.d_end_mm), 1),
            tw_mm=deepest.tw_mm,
            bf_top_mm=deepest.bf_top_mm,
            tf_top_mm=deepest.tf_top_mm,
            bf_bot_mm=deepest.bf_bot_mm,
            tf_bot_mm=deepest.tf_bot_mm,
        )
        mid_sec = shallowest
        sections = FrameSectionConfig(column=col_sec, rafter_haunch=haunch_sec, rafter_mid=mid_sec)
    else:
        sections = default_sec
        warnings.append("No TAPERED member property cards found — used default PEB tapered sections.")

    load_code = "ASCE7" if primary_code == "AISC" else primary_code
    model = ProjectModel(
        meta=ProjectMeta(
            name=job_name,
            location="Imported from STAAD.Pro",
            primary_code=primary_code,  # type: ignore[arg-type]
            load_code=load_code,  # type: ignore[arg-type]
            steel_grade=SteelGrade(name=f"Steel {fy_mpa:.0f}", fy_mpa=fy_mpa, fu_mpa=fu_mpa, e_mpa=e_mpa),
        ),
        geometry=GeometryInput(
            building_topology=topology,  # type: ignore[arg-type]
            span_mm=round(span_mm, 1),
            bay_spacings_mm=bays,
            eave_height_left_mm=round(eave_l, 1),
            eave_height_right_mm=round(eave_r, 1),
            roof_slope_deg=round(slope_deg, 2),
            ridge_offset_ratio=round(ridge_ratio, 3),
            base_condition=base_cond,
        ),
        sections=sections,
    )

    summary = StaadImportSummary(
        job_name=job_name,
        unit_system=unit_line,
        joints_parsed=len(joints),
        members_parsed=len(members),
        frames_detected=len(unique_zs),
        supports_detected=len(supports),
        tapered_cards_parsed=len(tapered_props),
        loads_parsed_count=loads_parsed_count,
        detected_code=primary_code,
        base_condition=base_cond.value,
        span_m=round(span_mm / 1000.0, 2),
        length_m=round(sum(bays) / 1000.0, 2),
        warnings=warnings,
    )
    return StaadImportResult(model=model, summary=summary)
