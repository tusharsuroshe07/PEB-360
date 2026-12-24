"""2D steel mother-plate nesting optimizer with tapered-web pairing & Maximal Rectangles packing.

Groups primary BOM plates by ``(thickness_mm, grade)`` and packs them onto
standard commercial stock plates (default ``2500 × 12000 mm``) with ``6 mm``
flame/plasma kerf. Uses:
- Head-to-tail pairing of identical tapered webs (matching PEB fab shops)
- Cross-sheet Best-Short-Side-Fit (BSSF) Maximal Rectangles packing with 90° rotation
- Best-of-3 sort strategies (area, max side, width) picking minimum sheet count
- Multi-sheet layout previews & downloadable CNC cut-list CSV
"""

from __future__ import annotations

import csv
import io
import math
from collections import defaultdict
from dataclasses import dataclass

from pydantic import BaseModel

from ..model.schema import BOMSummary


class NestedPiecePlacement(BaseModel):
    mark: str
    plate_type: str
    x_mm: float
    y_mm: float
    length_mm: float
    width_mm: float
    paired_taper: bool = False
    rotated: bool = False


class NestingSheetPreview(BaseModel):
    sheet_index: int
    stock_width_mm: float
    stock_length_mm: float
    used_area_pct: float
    placements: list[NestedPiecePlacement]


class NestingThicknessSummary(BaseModel):
    thickness_mm: float
    grade: str
    pieces_count: int
    paired_web_groups: int
    sheets_required: int
    net_weight_kg: float
    gross_stock_weight_kg: float
    scrap_weight_kg: float
    scrap_pct: float
    utilization_pct: float
    sample_sheet_placements: list[NestedPiecePlacement]
    preview_sheet: NestingSheetPreview | None = None
    sheets: list[NestingSheetPreview] = []


class PlateNestingResult(BaseModel):
    stock_width_mm: float
    stock_length_mm: float
    kerf_mm: float
    total_sheets: int
    total_net_kg: float
    total_gross_kg: float
    total_scrap_kg: float
    overall_scrap_pct: float
    overall_utilization_pct: float
    naive_scrap_pct_est: float
    pairing_savings_kg: float
    by_thickness: list[NestingThicknessSummary]


@dataclass
class _RectPiece:
    mark: str
    plate_type: str
    length_mm: float  # nominal X (stock_length_mm)
    width_mm: float   # nominal Y (stock_width_mm)
    net_area_mm2: float
    net_weight_kg: float
    paired_taper: bool = False


@dataclass
class _FreeRect:
    x: float
    y: float
    w: float
    h: float


def _prune_free_rects(rects: list[_FreeRect]) -> list[_FreeRect]:
    out: list[_FreeRect] = []
    for i, a in enumerate(rects):
        if a.w < 1.0 or a.h < 1.0:
            continue
        contained = False
        for j, b in enumerate(rects):
            if i == j:
                continue
            if a.x >= b.x - 1e-6 and a.y >= b.y - 1e-6 and (a.x + a.w) <= (b.x + b.w) + 1e-6 and (a.y + a.h) <= (b.y + b.h) + 1e-6:
                contained = True
                break
        if not contained:
            out.append(a)
    return out


def _place_in_sheet(free_rects: list[_FreeRect], px: float, py: float, pw: float, ph: float) -> list[_FreeRect]:
    """Subtract placed rectangle (with kerf already included in pw, ph) from all overlapping free rects."""
    new_free: list[_FreeRect] = []
    p_right = px + pw
    p_top = py + ph
    for r in free_rects:
        r_right = r.x + r.w
        r_top = r.y + r.h
        if p_right <= r.x + 1e-6 or px >= r_right - 1e-6 or p_top <= r.y + 1e-6 or py >= r_top - 1e-6:
            new_free.append(r)
            continue
        # Left strip
        if px > r.x + 1.0:
            new_free.append(_FreeRect(r.x, r.y, px - r.x, r.h))
        # Right strip
        if p_right < r_right - 1.0:
            new_free.append(_FreeRect(p_right, r.y, r_right - p_right, r.h))
        # Bottom strip
        if py > r.y + 1.0:
            new_free.append(_FreeRect(r.x, r.y, r.w, py - r.y))
        # Top strip
        if p_top < r_top - 1.0:
            new_free.append(_FreeRect(r.x, p_top, r.w, r_top - p_top))
    return _prune_free_rects(new_free)


def _pack_maxrects(
    ordered: list[_RectPiece],
    stock_length_mm: float,
    stock_width_mm: float,
    kerf_mm: float,
) -> tuple[int, list[NestingSheetPreview]]:
    """Cross-sheet Maximal Rectangles BSSF packing with 90° rotation."""
    if not ordered:
        return 0, []

    sheet_frees: list[list[_FreeRect]] = []
    sheet_places: list[list[NestedPiecePlacement]] = []
    sheet_used_area: list[float] = []

    for p in ordered:
        # Clamp oversized pieces to stock sheet (rare safety guard after splitting)
        pl0 = min(p.length_mm, stock_length_mm)
        pw0 = min(p.width_mm, stock_width_mm)
        orientations = [(pl0, pw0, False)]
        if abs(pl0 - pw0) > 1.0 and pw0 <= stock_length_mm and pl0 <= stock_width_mm:
            orientations.append((pw0, pl0, True))

        best_score: tuple[float, float, int] | None = None
        best_choice: tuple[int, float, float, float, float, bool] | None = None

        for s_idx, frees in enumerate(sheet_frees):
            for r in frees:
                for ol, ow, rot in orientations:
                    if ol <= r.w + 1e-6 and ow <= r.h + 1e-6:
                        short_fit = min(r.w - ol, r.h - ow)
                        long_fit = max(r.w - ol, r.h - ow)
                        # Prefer tighter fit on existing open sheets
                        score = (short_fit, long_fit, s_idx)
                        if best_score is None or score < best_score:
                            best_score = score
                            best_choice = (s_idx, r.x, r.y, ol, ow, rot)

        if best_choice is not None:
            s_idx, x, y, ol, ow, rot = best_choice
        else:
            s_idx = len(sheet_frees)
            sheet_frees.append([_FreeRect(0.0, 0.0, stock_length_mm, stock_width_mm)])
            sheet_places.append([])
            sheet_used_area.append(0.0)
            x, y, ol, ow, rot = 0.0, 0.0, pl0, pw0, False

        sheet_frees[s_idx] = _place_in_sheet(sheet_frees[s_idx], x, y, ol + kerf_mm, ow + kerf_mm)
        sheet_used_area[s_idx] += p.net_area_mm2
        sheet_places[s_idx].append(
            NestedPiecePlacement(
                mark=p.mark,
                plate_type=p.plate_type,
                x_mm=round(x, 1),
                y_mm=round(y, 1),
                length_mm=round(ol, 1),
                width_mm=round(ow, 1),
                paired_taper=p.paired_taper,
                rotated=rot,
            )
        )

    stock_area = max(stock_length_mm * stock_width_mm, 1.0)
    previews: list[NestingSheetPreview] = []
    for i, pls in enumerate(sheet_places[:20]):
        previews.append(
            NestingSheetPreview(
                sheet_index=i + 1,
                stock_width_mm=stock_width_mm,
                stock_length_mm=stock_length_mm,
                used_area_pct=round(min(100.0, sheet_used_area[i] / stock_area * 100.0), 1),
                placements=pls[:120],
            )
        )
    return len(sheet_frees), previews


def _pack_best_of_strategies(
    pieces: list[_RectPiece],
    stock_length_mm: float,
    stock_width_mm: float,
    kerf_mm: float,
) -> tuple[int, list[NestingSheetPreview]]:
    """Run multiple BFD sort heuristics and keep the packing with fewest sheets."""
    if not pieces:
        return 0, []
    strategies = [
        sorted(pieces, key=lambda p: (p.length_mm * p.width_mm, max(p.length_mm, p.width_mm)), reverse=True),
        sorted(pieces, key=lambda p: (max(p.length_mm, p.width_mm), p.length_mm * p.width_mm), reverse=True),
        sorted(pieces, key=lambda p: (p.width_mm, p.length_mm), reverse=True),
    ]
    best_n = 10**9
    best_previews: list[NestingSheetPreview] = []
    for ord_pieces in strategies:
        n, prevs = _pack_maxrects(ord_pieces, stock_length_mm, stock_width_mm, kerf_mm)
        if n < best_n or (
            n == best_n
            and prevs
            and best_previews
            and prevs[-1].used_area_pct < best_previews[-1].used_area_pct
        ):
            best_n = n
            best_previews = prevs
    return best_n, best_previews


def _pack_naive_shelves(
    pieces: list[_RectPiece],
    stock_length_mm: float,
    stock_width_mm: float,
    kerf_mm: float,
) -> int:
    """Baseline un-rotated first-fit shelf packer (without taper pairing) to quantify savings."""
    if not pieces:
        return 0
    ordered = sorted(pieces, key=lambda p: (p.width_mm, p.length_mm), reverse=True)
    sheets: list[list[list[float]]] = []
    for p in ordered:
        pw = min(p.width_mm, stock_width_mm)
        pl = min(p.length_mm, stock_length_mm)
        placed = False
        for shelves in sheets:
            for sh in shelves:
                _, sh_h, x_cur = sh
                if pw <= sh_h and x_cur + pl <= stock_length_mm:
                    sh[2] = x_cur + pl + kerf_mm
                    placed = True
                    break
            if placed:
                break
            y_next = sum(sh[1] + kerf_mm for sh in shelves)
            if y_next + pw <= stock_width_mm and pl <= stock_length_mm:
                shelves.append([y_next, pw, pl + kerf_mm])
                placed = True
                break
        if not placed:
            sheets.append([[0.0, pw, pl + kerf_mm]])
    return max(1, len(sheets))


def compute_plate_nesting(
    bom: BOMSummary,
    stock_width_mm: float = 2500.0,
    stock_length_mm: float = 12000.0,
    kerf_mm: float = 6.0,
    density_kg_m3: float = 7850.0,
) -> PlateNestingResult:
    """Compute realistic mother-plate purchase quantities, scrap %, and sheet cut layouts."""
    grouped: dict[tuple[float, str], list] = defaultdict(list)
    for it in bom.items:
        grouped[(it.thickness_mm, it.grade)].append(it)

    summaries: list[NestingThicknessSummary] = []
    total_sheets = 0
    total_net_kg = 0.0
    total_gross_kg = 0.0
    naive_gross_kg = 0.0

    for (thk, grade), items in sorted(grouped.items(), key=lambda kv: kv[0][0]):
        rect_pieces: list[_RectPiece] = []
        naive_pieces: list[_RectPiece] = []
        paired_groups = 0
        group_pieces_count = 0
        group_net_kg = 0.0

        for it in items:
            qty = it.total_qty
            if qty <= 0:
                continue
            group_pieces_count += qty
            group_net_kg += it.total_weight_kg

            w_lo = min(it.width_start_mm, it.width_end_mm)
            w_hi = max(it.width_start_mm, it.width_end_mm)
            avg_w = 0.5 * (w_lo + w_hi)
            n_splits = max(1, math.ceil(it.length_mm / max(stock_length_mm - kerf_mm, 100.0)))
            seg_len = it.length_mm / n_splits
            unit_net_wt = it.unit_weight_kg / n_splits

            for _ in range(qty * n_splits):
                naive_pieces.append(
                    _RectPiece(
                        mark=it.mark,
                        plate_type=it.plate_type,
                        length_mm=seg_len,
                        width_mm=w_hi,
                        net_area_mm2=avg_w * seg_len,
                        net_weight_kg=unit_net_wt,
                    )
                )

            is_tapered_web = it.plate_type == "web" and (w_hi - w_lo) > 25.0
            pair_w = w_lo + w_hi + kerf_mm
            if is_tapered_web and qty * n_splits >= 2 and pair_w <= stock_width_mm:
                n_pairs = (qty * n_splits) // 2
                rem = (qty * n_splits) % 2
                paired_groups += n_pairs
                for _ in range(n_pairs):
                    rect_pieces.append(
                        _RectPiece(
                            mark=f"{it.mark}×2",
                            plate_type=it.plate_type,
                            length_mm=seg_len,
                            width_mm=pair_w,
                            net_area_mm2=2.0 * avg_w * seg_len,
                            net_weight_kg=2.0 * unit_net_wt,
                            paired_taper=True,
                        )
                    )
                if rem:
                    rect_pieces.append(
                        _RectPiece(
                            mark=it.mark,
                            plate_type=it.plate_type,
                            length_mm=seg_len,
                            width_mm=w_hi,
                            net_area_mm2=avg_w * seg_len,
                            net_weight_kg=unit_net_wt,
                        )
                    )
            else:
                for _ in range(qty * n_splits):
                    rect_pieces.append(
                        _RectPiece(
                            mark=it.mark,
                            plate_type=it.plate_type,
                            length_mm=seg_len,
                            width_mm=w_hi,
                            net_area_mm2=avg_w * seg_len,
                            net_weight_kg=unit_net_wt,
                        )
                    )

        sheets_req, previews = _pack_best_of_strategies(rect_pieces, stock_length_mm, stock_width_mm, kerf_mm)
        naive_sheets = _pack_naive_shelves(naive_pieces, stock_length_mm, stock_width_mm, kerf_mm)

        sheet_wt = (stock_width_mm * stock_length_mm * thk * 1e-9) * density_kg_m3
        gross_wt = sheets_req * sheet_wt
        naive_gross_kg += naive_sheets * sheet_wt
        scrap_wt = max(0.0, gross_wt - group_net_kg)
        scrap_pct = (scrap_wt / gross_wt * 100.0) if gross_wt > 0 else 0.0
        util_pct = (group_net_kg / gross_wt * 100.0) if gross_wt > 0 else 0.0

        total_sheets += sheets_req
        total_net_kg += group_net_kg
        total_gross_kg += gross_wt

        first_sheet = previews[0] if previews else None
        summaries.append(
            NestingThicknessSummary(
                thickness_mm=thk,
                grade=grade,
                pieces_count=group_pieces_count,
                paired_web_groups=paired_groups,
                sheets_required=sheets_req,
                net_weight_kg=round(group_net_kg, 1),
                gross_stock_weight_kg=round(gross_wt, 1),
                scrap_weight_kg=round(scrap_wt, 1),
                scrap_pct=round(scrap_pct, 1),
                utilization_pct=round(util_pct, 1),
                sample_sheet_placements=first_sheet.placements[:40] if first_sheet else [],
                preview_sheet=first_sheet,
                sheets=previews,
            )
        )

    total_scrap_kg = max(0.0, total_gross_kg - total_net_kg)
    overall_scrap_pct = (total_scrap_kg / total_gross_kg * 100.0) if total_gross_kg > 0 else 0.0
    overall_util_pct = (total_net_kg / total_gross_kg * 100.0) if total_gross_kg > 0 else 0.0
    naive_scrap_pct = ((naive_gross_kg - total_net_kg) / naive_gross_kg * 100.0) if naive_gross_kg > 0 else 0.0
    savings_kg = max(0.0, naive_gross_kg - total_gross_kg)

    return PlateNestingResult(
        stock_width_mm=stock_width_mm,
        stock_length_mm=stock_length_mm,
        kerf_mm=kerf_mm,
        total_sheets=total_sheets,
        total_net_kg=round(total_net_kg, 1),
        total_gross_kg=round(total_gross_kg, 1),
        total_scrap_kg=round(total_scrap_kg, 1),
        overall_scrap_pct=round(overall_scrap_pct, 1),
        overall_utilization_pct=round(overall_util_pct, 1),
        naive_scrap_pct_est=round(max(0.0, naive_scrap_pct), 1),
        pairing_savings_kg=round(savings_kg, 1),
        by_thickness=summaries,
    )


def export_nesting_csv(nesting: PlateNestingResult) -> bytes:
    """Export CNC cutting-plan placements as a CSV file."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "Thickness_mm",
            "Grade",
            "Sheet_No",
            "Stock_Length_mm",
            "Stock_Width_mm",
            "Mark",
            "Plate_Type",
            "X_mm",
            "Y_mm",
            "Length_mm",
            "Width_mm",
            "Paired_Taper",
            "Rotated_90",
        ]
    )
    for row in nesting.by_thickness:
        for sh in row.sheets:
            for p in sh.placements:
                writer.writerow(
                    [
                        row.thickness_mm,
                        row.grade,
                        sh.sheet_index,
                        sh.stock_length_mm,
                        sh.stock_width_mm,
                        p.mark,
                        p.plate_type,
                        p.x_mm,
                        p.y_mm,
                        p.length_mm,
                        p.width_mm,
                        "YES" if p.paired_taper else "NO",
                        "YES" if p.rotated else "NO",
                    ]
                )
    return buf.getvalue().encode("utf-8")
