# PEB 360 — Commercial FEA Parity & Validation Guide

This document tracks **PEB 360** solver verification against:
1. **Closed-form analytical mechanics benchmarks** (already verified automatically in `peb_core/validation/benchmarks.py`).
2. **Commercial FEA cross-check runs** (**STAAD.Pro / SAP2000 / OpenSees**) using exported `.std` files — left as `TBD` until executed in a licensed commercial solver.

> **Engineering Notice:** Do **not** fabricate or assume commercial FEA parity values. Run the exported `.std` model in your licensed STAAD.Pro / SAP2000 installation, record the actual output values below, and obtain a licensed structural engineer's review and stamp before fabricating or constructing any real structure.

---

## 1. Automated Analytical Benchmarks (Verified — `11/11 PASS`)

Run on `warehouse_24x45` via `POST /api/v1/validation/report` (maximum error **`0.0033%`**):

| ID | Category | Benchmark | PEB 360 | Unit | Error % | Status |
|---|---|---|---|---:|---:|:---:|
| `BM-01` | `analytical_fea` | Cantilever Beam (Tip Load) — Deflection | `42.273` | mm | `0.0000` | PASS |
| `BM-02` | `analytical_fea` | Cantilever Beam (Tip Load) — Moment | `250.000` | kN·m | `0.0000` | PASS |
| `BM-03` | `analytical_fea` | Simply Supported Beam (UDL) — Deflection | `21.644` | mm | `0.0000` | PASS |
| `BM-04` | `analytical_fea` | Simply Supported Beam (UDL) — Moment | `160.000` | kN·m | `0.0000` | PASS |
| `BM-05` | `analytical_fea` | Fixed-Fixed Beam (UDL) — Deflection | `1.644` | mm | `0.0000` | PASS |
| `BM-06` | `analytical_fea` | Fixed-Fixed Beam (UDL) — Moment | `72.000` | kN·m | `0.0000` | PASS |
| `BK-01` | `buckling` | Fixed-Free Column Euler Buckling | `3,377.943` | kN | `0.0033` | PASS |
| `CF-01` | `code_formula` | AISC F1-1 Uniform Moment Factor (`Cb`) | `1.000` | — | `0.0000` | PASS |
| `CF-02` | `code_formula` | AISC F1-1 Reverse Curvature (`Cb`) | `2.270` | — | `0.0000` | PASS |
| `EQ-01` | `model_equilibrium` | Active Model Equilibrium (`DL`) | `66.065` | kN | `0.0000` | PASS |
| `EQ-02` | `model_equilibrium` | Active Model Equilibrium (`WL 0°`) | `-56.878` | kN | `0.0000` | PASS |

---

## 2. How to Run a Commercial FEA Cross-Check

1. Open **PEB 360** (`http://127.0.0.1:5173/`), select one of the reference presets below, and click **Analyze**.
2. Click **`Export ▾ → STAAD.Pro Model (.std)`** (or call `POST /api/v1/exports/staad`).
3. Open the `.std` file in **STAAD.Pro** (or import the equivalent geometry/loads in **SAP2000**).
4. Verify before running:
   - Units (`KN`, `METER`) and steel properties (`E = 200 GPa`, `ν = 0.30`, density `78.5 kN/m³`).
   - Support restraints match (`PINNED` vs `FIXED`, plus optional vertical `KY` spring if enabled).
   - Tapered I-section cards (`TAPERED`) match start/end clear web depths, flange widths/thicknesses, and orientation (`BETA` angle).
   - Same primary load cases and governing ULS/SLS combinations (`1.5(DL+CL+LL)`, `SLS: DL+CL+WL0+`, `SLS: DL+CL+LL`).
   - P-Δ analysis enabled to match PEB 360's `enable_p_delta = true`.
5. Run analysis and compare **Base Reactions**, **Knee Moment**, **Ridge Moment**, **Eave Sway**, **Apex Deflection**, **Elastic Buckling Factor (`α_cr`)**, and **Max Member D/C**.

### Acceptance Targets
| Quantity | Suggested Target Delta |
|---|---|
| Global Equilibrium (`ΣR_x`, `ΣR_y`) | `≤ 0.5%` |
| Elastic Support Reactions (`R_x`, `R_y`) | `≤ 2.0%` |
| Knee & Ridge Bending Moments (`M_z`) | `≤ 2.0%` |
| SLS Eave Sway & Apex Deflection | `≤ 3.0%` |
| Governing Member Strength D/C | `≤ 5.0%` *(check taper/LTB clause differences such as `AISC DG25` vs `IS 800`)* |

---

## 3. Reference Building Parity Tables (PEB 360 Baselines)

*All **PEB 360** baselines below were computed directly from the engine (`compute_buckling=True`, `fast_mode=False`, `IS 800:2007` + `IS 875/1893`, rigid pinned bases).*

### 3A. `warehouse_18x36` — Light Industrial Shed 18 × 36 m (`.std`: `3,595` lines)
- **Governing ULS**: `1.5(DL+CL+LL)` (`PASS`, `D/C = 0.8935`, `α_cr = 12.40`)
- **Primary Steel**: `9,351.3 kg` (`20,870.8 kg` full building incl. secondary, bracing, connections & accessories)

| Metric | Load Case | PEB 360 | STAAD.Pro | SAP2000 | Δ % | Status |
|---|---|---:|---:|---:|---:|:---:|
| Left Base Shear `R_x` (kN) | `1.5(DL+CL+LL)` | `33.72` | TBD | TBD | TBD | Pending |
| Left Base Vertical `R_y` (kN) | `1.5(DL+CL+LL)` | `97.63` | TBD | TBD | TBD | Pending |
| Right Base Shear `R_x` (kN) | `1.5(DL+CL+LL)` | `-33.72` | TBD | TBD | TBD | Pending |
| Right Base Vertical `R_y` (kN) | `1.5(DL+CL+LL)` | `97.63` | TBD | TBD | TBD | Pending |
| Left Knee Moment `M` (kN·m) | `1.5(DL+CL+LL)` | `-236.97` | TBD | TBD | TBD | Pending |
| Ridge Moment `M` (kN·m) | `1.5(DL+CL+LL)` | `118.98` | TBD | TBD | TBD | Pending |
| Eave Sway (mm) | `SLS: DL+CL+WL0+` | `31.31` | TBD | TBD | TBD | Pending |
| Apex Deflection (mm) | `SLS: DL+CL+LL` | `59.00` | TBD | TBD | TBD | Pending |
| Max Strength D/C | `1.5(DL+CL+LL)` | `0.8935` | TBD | TBD | TBD | Pending |

### 3B. `warehouse_24x45` — Standard PEB Warehouse 24 × 45 m (`.std`: `3,595` lines)
- **Governing ULS**: `1.5(DL+CL+LL)` (`PASS`, `D/C = 0.9547`, `α_cr = 10.92`)
- **Primary Steel**: `16,867.7 kg` (`35,035.5 kg` full building)

| Metric | Load Case | PEB 360 | STAAD.Pro | SAP2000 | Δ % | Status |
|---|---|---:|---:|---:|---:|:---:|
| Left Base Shear `R_x` (kN) | `1.5(DL+CL+LL)` | `65.10` | TBD | TBD | TBD | Pending |
| Left Base Vertical `R_y` (kN) | `1.5(DL+CL+LL)` | `164.30` | TBD | TBD | TBD | Pending |
| Right Base Shear `R_x` (kN) | `1.5(DL+CL+LL)` | `-65.10` | TBD | TBD | TBD | Pending |
| Right Base Vertical `R_y` (kN) | `1.5(DL+CL+LL)` | `164.30` | TBD | TBD | TBD | Pending |
| Left Knee Moment `M` (kN·m) | `1.5(DL+CL+LL)` | `-555.71` | TBD | TBD | TBD | Pending |
| Ridge Moment `M` (kN·m) | `1.5(DL+CL+LL)` | `239.67` | TBD | TBD | TBD | Pending |
| Eave Sway (mm) | `SLS: DL+CL+WL0+` | `50.66` | TBD | TBD | TBD | Pending |
| Apex Deflection (mm) | `SLS: DL+CL+LL` | `93.22` | TBD | TBD | TBD | Pending |
| Max Strength D/C | `1.5(DL+CL+LL)` | `0.9547` | TBD | TBD | TBD | Pending |

### 3C. `logistics_36x60` — Clear-Span Logistics Hub 36 × 60 m (`.std`: `5,336` lines)
- **Governing ULS**: `1.5(DL+CL+LL)` (`FAIL`, `D/C = 1.1525`, `α_cr = 9.78`)
- **Primary Steel**: `46,624.5 kg` (`79,730.9 kg` full building)

| Metric | Load Case | PEB 360 | STAAD.Pro | SAP2000 | Δ % | Status |
|---|---|---:|---:|---:|---:|:---:|
| Left Base Shear `R_x` (kN) | `1.5(DL+CL+LL)` | `138.13` | TBD | TBD | TBD | Pending |
| Left Base Vertical `R_y` (kN) | `1.5(DL+CL+LL)` | `266.41` | TBD | TBD | TBD | Pending |
| Right Base Shear `R_x` (kN) | `1.5(DL+CL+LL)` | `-138.13` | TBD | TBD | TBD | Pending |
| Right Base Vertical `R_y` (kN) | `1.5(DL+CL+LL)` | `266.41` | TBD | TBD | TBD | Pending |
| Left Knee Moment `M` (kN·m) | `1.5(DL+CL+LL)` | `-1,388.05` | TBD | TBD | TBD | Pending |
| Ridge Moment `M` (kN·m) | `1.5(DL+CL+LL)` | `519.17` | TBD | TBD | TBD | Pending |
| Eave Sway (mm) | `SLS: DL+CL+WL0+` | `38.52` | TBD | TBD | TBD | Pending |
| Apex Deflection (mm) | `SLS: DL+CL+LL` | `170.89` | TBD | TBD | TBD | Pending |
| Max Strength D/C | `1.5(DL+CL+LL)` | `1.1525` | TBD | TBD | TBD | Pending |

---

## 4. Engineer Review Sign-Off

| Field | Value |
|---|---|
| Reviewer Name | TBD |
| License / Registration No. | TBD |
| Commercial Software & Version | TBD (e.g. STAAD.Pro 2024 / SAP2000 v25) |
| Review Date | TBD |
| Notes / Deviations Observed | TBD |
