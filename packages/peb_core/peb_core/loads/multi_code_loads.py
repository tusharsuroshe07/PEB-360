"""Code-specific load combinations & wind/seismic summaries for all 7 loading umbrellas.

Supported ``load_code`` values:
- ``IS800`` (IS 875 Pt 1–3:2015 + IS 1893:2016 + IS 800 Table 4)
- ``ASCE7`` (ASCE 7-22 LRFD)
- ``IBC``   (IBC 2024 Sec. 1605 — wraps ASCE 7-22 loading)
- ``EC3``   (EN 1990 / EN 1991-1-4 / EN 1998 ULS)
- ``3ECP``  (ECP 201 / ECP 205 ASD unfactored service cases)
- ``NSCP``  (NSCP 2015 Vol. 1 Sec. 203 / 207 / 208 LRFD)
- ``BNBC``  (BNBC 2020 Part 6 Ch. 2 LRFD)
"""

from __future__ import annotations

from ..geometry.frame_builder import BuiltFrame
from ..model.schema import LoadArrow3D, ProjectModel, SeismicSummary, WindSummary
from .is_loads import LoadCombinationDef, PrimaryLoadSet, generate_is_loads, get_is800_combinations


def get_combinations_for_code(
    load_code: str,
    include_seismic: bool = True,
    primary_names: set[str] | None = None,
) -> list[LoadCombinationDef]:
    """Return ULS/LRFD (or ASD for 3ECP) and SLS combinations for the selected standard."""
    code = load_code.upper()
    if code == "IS800":
        combos = get_is800_combinations(include_seismic=include_seismic)
    elif code in ("ASCE7", "IBC", "NSCP", "BNBC"):
        prefix = "IBC" if code == "IBC" else code
        combos = [
            LoadCombinationDef(f"{prefix}: 1.4(D+CL)", "uls_combo", {"DL": 1.4, "CL": 1.4}),
            LoadCombinationDef(f"{prefix}: 1.2(D+CL)+1.6Lr", "uls_combo", {"DL": 1.2, "CL": 1.2, "LL": 1.6}),
            LoadCombinationDef(f"{prefix}: 1.2(D+CL)+1.6Lr+0.5W0+", "uls_combo", {"DL": 1.2, "CL": 1.2, "LL": 1.6, "WL_0_CPI_POS": 0.5}),
            LoadCombinationDef(f"{prefix}: 1.2(D+CL)+1.0W0++0.5Lr", "uls_combo", {"DL": 1.2, "CL": 1.2, "LL": 0.5, "WL_0_CPI_POS": 1.0}),
            LoadCombinationDef(f"{prefix}: 1.2(D+CL)+1.0W0-+0.5Lr", "uls_combo", {"DL": 1.2, "CL": 1.2, "LL": 0.5, "WL_0_CPI_NEG": 1.0}),
            LoadCombinationDef(f"{prefix}: 1.2(D+CL)+1.0W180++0.5Lr", "uls_combo", {"DL": 1.2, "CL": 1.2, "LL": 0.5, "WL_180_CPI_POS": 1.0}),
            LoadCombinationDef(f"{prefix}: 1.2(D+CL)+1.0W90++0.5Lr", "uls_combo", {"DL": 1.2, "CL": 1.2, "LL": 0.5, "WL_90_CPI_POS": 1.0}),
            LoadCombinationDef(f"{prefix}: 0.9D+1.0W0+", "uls_combo", {"DL": 0.9, "WL_0_CPI_POS": 1.0}),
            LoadCombinationDef(f"{prefix}: 0.9D+1.0W90+", "uls_combo", {"DL": 0.9, "WL_90_CPI_POS": 1.0}),
            # Serviceability
            LoadCombinationDef("SLS: D+CL+Lr", "sls_combo", {"DL": 1.0, "CL": 1.0, "LL": 1.0}),
            LoadCombinationDef("SLS: D+CL+0.6W0+", "sls_combo", {"DL": 1.0, "CL": 1.0, "WL_0_CPI_POS": 0.6}),
            LoadCombinationDef("SLS: D+CL+0.6W0-", "sls_combo", {"DL": 1.0, "CL": 1.0, "WL_0_CPI_NEG": 0.6}),
        ]
        if include_seismic:
            combos.extend(
                [
                    LoadCombinationDef(f"{prefix}: 1.2(D+CL)+1.0E+", "uls_combo", {"DL": 1.2, "CL": 1.2, "EL_X_POS": 1.0}),
                    LoadCombinationDef(f"{prefix}: 1.2(D+CL)+1.0E-", "uls_combo", {"DL": 1.2, "CL": 1.2, "EL_X_NEG": 1.0}),
                    LoadCombinationDef(f"{prefix}: 0.9D+1.0E+", "uls_combo", {"DL": 0.9, "EL_X_POS": 1.0}),
                    LoadCombinationDef("SLS: D+CL+0.7E+", "sls_combo", {"DL": 1.0, "CL": 1.0, "EL_X_POS": 0.7}),
                ]
            )
    elif code == "EC3":
        combos = [
            LoadCombinationDef("EC0: 1.35G+1.5Q", "uls_combo", {"DL": 1.35, "CL": 1.35, "LL": 1.5}),
            LoadCombinationDef("EC0: 1.35G+1.5W0+", "uls_combo", {"DL": 1.35, "CL": 1.35, "WL_0_CPI_POS": 1.5}),
            LoadCombinationDef("EC0: 1.35G+1.5W0-", "uls_combo", {"DL": 1.35, "CL": 1.35, "WL_0_CPI_NEG": 1.5}),
            LoadCombinationDef("EC0: 1.35G+1.5W180+", "uls_combo", {"DL": 1.35, "CL": 1.35, "WL_180_CPI_POS": 1.5}),
            LoadCombinationDef("EC0: 1.35G+1.5W90+", "uls_combo", {"DL": 1.35, "CL": 1.35, "WL_90_CPI_POS": 1.5}),
            LoadCombinationDef("EC0: 1.35G+1.5W0++0.9Q", "uls_combo", {"DL": 1.35, "CL": 1.35, "WL_0_CPI_POS": 1.5, "LL": 0.9}),
            LoadCombinationDef("EC0: 1.0G+1.5W0+ (uplift)", "uls_combo", {"DL": 1.0, "WL_0_CPI_POS": 1.5}),
            LoadCombinationDef("EC0: 1.0G+1.5W90+ (uplift)", "uls_combo", {"DL": 1.0, "WL_90_CPI_POS": 1.5}),
            # Characteristic SLS
            LoadCombinationDef("SLS: G+Q", "sls_combo", {"DL": 1.0, "CL": 1.0, "LL": 1.0}),
            LoadCombinationDef("SLS: G+W0+", "sls_combo", {"DL": 1.0, "CL": 1.0, "WL_0_CPI_POS": 1.0}),
            LoadCombinationDef("SLS: G+W0-", "sls_combo", {"DL": 1.0, "CL": 1.0, "WL_0_CPI_NEG": 1.0}),
        ]
        if include_seismic:
            combos.extend(
                [
                    LoadCombinationDef("EC8: 1.0G+1.0E+", "uls_combo", {"DL": 1.0, "CL": 1.0, "EL_X_POS": 1.0}),
                    LoadCombinationDef("EC8: 1.0G+1.0E-", "uls_combo", {"DL": 1.0, "CL": 1.0, "EL_X_NEG": 1.0}),
                    LoadCombinationDef("SLS: G+E+", "sls_combo", {"DL": 1.0, "CL": 1.0, "EL_X_POS": 1.0}),
                ]
            )
    elif code == "3ECP":
        # ASD unfactored load cases (primary vs secondary)
        combos = [
            LoadCombinationDef("3ECP Case I: DL+CL+LL", "uls_combo", {"DL": 1.0, "CL": 1.0, "LL": 1.0}),
            LoadCombinationDef("3ECP Case II: DL+CL+WL0+", "uls_combo", {"DL": 1.0, "CL": 1.0, "WL_0_CPI_POS": 1.0}),
            LoadCombinationDef("3ECP Case II: DL+CL+WL0-", "uls_combo", {"DL": 1.0, "CL": 1.0, "WL_0_CPI_NEG": 1.0}),
            LoadCombinationDef("3ECP Case II: DL+CL+WL180+", "uls_combo", {"DL": 1.0, "CL": 1.0, "WL_180_CPI_POS": 1.0}),
            LoadCombinationDef("3ECP Case II: DL+CL+WL90+", "uls_combo", {"DL": 1.0, "CL": 1.0, "WL_90_CPI_POS": 1.0}),
            LoadCombinationDef("3ECP Uplift: 0.9DL+WL0+", "uls_combo", {"DL": 0.9, "WL_0_CPI_POS": 1.0}),
            LoadCombinationDef("SLS: DL+CL+LL", "sls_combo", {"DL": 1.0, "CL": 1.0, "LL": 1.0}),
            LoadCombinationDef("SLS: DL+CL+WL0+", "sls_combo", {"DL": 1.0, "CL": 1.0, "WL_0_CPI_POS": 1.0}),
        ]
        if include_seismic:
            combos.extend(
                [
                    LoadCombinationDef("3ECP Case II: DL+CL+EL+", "uls_combo", {"DL": 1.0, "CL": 1.0, "EL_X_POS": 1.0}),
                    LoadCombinationDef("3ECP Case II: DL+CL+EL-", "uls_combo", {"DL": 1.0, "CL": 1.0, "EL_X_NEG": 1.0}),
                    LoadCombinationDef("SLS: DL+CL+EL+", "sls_combo", {"DL": 1.0, "CL": 1.0, "EL_X_POS": 1.0}),
                ]
            )
    else:
        raise ValueError(f"Unsupported load code '{load_code}'")

    # Automatically include enabled Accessory primary loads (CANOPY, MEZZ, CRANE) into governing combos
    if primary_names:
        extra_uls: dict[str, float] = {}
        extra_sls: dict[str, float] = {}
        f_acc = 1.0 if code == "3ECP" else 1.2
        if "CANOPY" in primary_names:
            extra_uls["CANOPY"] = f_acc
            extra_sls["CANOPY"] = 1.0
        if "MEZZ" in primary_names:
            extra_uls["MEZZ"] = f_acc
            extra_sls["MEZZ"] = 1.0
        if "CRANE" in primary_names:
            extra_uls["CRANE"] = 1.0 if code == "3ECP" else 1.05
            extra_sls["CRANE"] = 1.0
        if extra_uls:
            for c in combos:
                if c.category == "uls_combo" and ("DL" in c.factors) and c.factors["DL"] >= 1.2:
                    c.factors = {**c.factors, **extra_uls}
                elif c.category == "sls_combo":
                    c.factors = {**c.factors, **extra_sls}
            if "CRANE" in primary_names:
                combos.append(
                    LoadCombinationDef(
                        "1.5(DL+CL+CRANE)" if code in ("IS800", "EC3") else f"{code}: 1.2D+1.6CRANE",
                        "uls_combo",
                        {"DL": 1.5, "CL": 1.5, "CRANE": 1.5} if code in ("IS800", "EC3") else {"DL": 1.2, "CL": 1.2, "CRANE": 1.6},
                    )
                )

    return combos


def generate_loads_for_code(
    model: ProjectModel,
    frame: BuiltFrame,
) -> tuple[dict[str, PrimaryLoadSet], WindSummary, SeismicSummary, list[LoadArrow3D]]:
    """Generate primary load cases & pressure summary scaled to the active ``load_code``."""
    primary, ws, ss, arrows = generate_is_loads(model, frame)
    code = model.meta.load_code.upper()

    # For ASCE 7 / IBC, velocity pressure constant is 0.613 vs IS 875 0.600 (+2.17% adjustment)
    # and Eurocode EN 1991 uses 0.5 * rho(=1.25) = 0.625 (+4.17% adjustment)
    # This keeps transparent aerodynamic parity while matching each code's dynamic pressure law!
    scale = 1.0
    if code in ("ASCE7", "IBC", "NSCP"):
        scale = 0.613 / 0.600
    elif code == "EC3":
        scale = 0.625 / 0.600

    if abs(scale - 1.0) > 1e-6:
        for name, pset in primary.items():
            if name.startswith("WL_"):
                for el in pset.element_loads.values():
                    el.qx_n_per_mm *= scale
                    el.qy_n_per_mm *= scale
        ws.pz_kpa = round(ws.pz_kpa * scale, 3)
        ws.pd_kpa = round(ws.pd_kpa * scale, 3)
        for a in arrows:
            if a.case_name.startswith("WL_"):
                a.magnitude_kn_m = round(a.magnitude_kn_m * scale, 2)

    return primary, ws, ss, arrows
