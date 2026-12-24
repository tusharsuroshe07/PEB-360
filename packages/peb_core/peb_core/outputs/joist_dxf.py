"""Manufacturing DXF generator for SJI Open-Web Steel Joists (Warren truss shop drawing)."""

from __future__ import annotations

import io
import math

import ezdxf

from ..modules.open_web_joist import JoistInput, JoistResult


def compute_joist_panels(inp: JoistInput, res: JoistResult) -> list[dict[str, float | str]]:
    """Compute exact Warren truss panel forces (chord compression/tension & web diagonal shear)."""
    L = inp.span_mm
    d_eff = max(200.0, res.depth_mm - 50.0)
    n_panels = max(6, min(20, int(round(L / max(d_eff * 1.6, 500.0)))))
    if n_panels % 2 != 0:
        n_panels += 1
    panel_w = L / n_panels
    diag_len = math.hypot(panel_w, d_eff)
    sin_a = d_eff / diag_len
    w_u = res.factored_load_kn_per_m  # kN/m

    panels: list[dict[str, float | str]] = []
    for i in range(n_panels):
        x0 = (i * panel_w) / 1000.0
        x1 = ((i + 1) * panel_w) / 1000.0
        xm = 0.5 * (x0 + x1)
        l_m = L / 1000.0
        m_knm = 0.5 * w_u * xm * (l_m - xm)
        v_kn = abs(w_u * (0.5 * l_m - xm))
        chord_kn = m_knm / (d_eff / 1000.0)
        web_kn = v_kn / max(sin_a, 0.25)
        web_sense = "T" if (i % 2 == 0) else "C"
        panels.append(
            {
                "panel": i + 1,
                "x_start_mm": round(i * panel_w, 0),
                "x_end_mm": round((i + 1) * panel_w, 0),
                "chord_kn": round(chord_kn, 1),
                "web_kn": round(web_kn, 1),
                "web_sense": web_sense,
            }
        )
    return panels


def export_joist_shop_dxf(inp: JoistInput, res: JoistResult) -> bytes:
    """Export a true panel-by-panel Warren Open-Web Steel Joist manufacturing DXF."""
    doc = ezdxf.new("R2010")
    msp = doc.modelspace()

    doc.layers.add("CHORDS", color=4)
    doc.layers.add("WEBS", color=3)
    doc.layers.add("SEATS", color=2)
    doc.layers.add("DIMENSIONS", color=7)
    doc.layers.add("TEXT", color=7)

    L = inp.span_mm
    d = res.depth_mm
    panels = compute_joist_panels(inp, res)
    n_p = len(panels)
    pw = L / n_p

    # Top & bottom chords
    msp.add_line((0, d), (L, d), dxfattribs={"layer": "CHORDS"})
    msp.add_line((0, d - 35), (L, d - 35), dxfattribs={"layer": "CHORDS"})
    msp.add_line((pw * 0.5, 0), (L - pw * 0.5, 0), dxfattribs={"layer": "CHORDS"})
    msp.add_line((pw * 0.5, 35), (L - pw * 0.5, 35), dxfattribs={"layer": "CHORDS"})

    # Bearing seats (standard 2.5" = 65 mm deep shoe)
    msp.add_lwpolyline([(0, d), (250, d), (250, d - 65), (0, d - 65)], close=True, dxfattribs={"layer": "SEATS"})
    msp.add_lwpolyline([(L - 250, d), (L, d), (L, d - 65), (L - 250, d - 65)], close=True, dxfattribs={"layer": "SEATS"})

    # Warren diagonal webs
    for i in range(n_p):
        x0 = i * pw
        x1 = (i + 1) * pw
        if i % 2 == 0:
            msp.add_line((x0, d - 35), (x1, 35), dxfattribs={"layer": "WEBS"})
        else:
            msp.add_line((x0, 35), (x1, d - 35), dxfattribs={"layer": "WEBS"})

    # Dimensions & title
    msp.add_linear_dim(base=(L / 2, -450), p1=(0, 0), p2=(L, 0), dxfattribs={"layer": "DIMENSIONS"}).render()
    msp.add_linear_dim(base=(-450, d / 2), p1=(0, 0), p2=(0, d), angle=90, dxfattribs={"layer": "DIMENSIONS"}).render()

    camber = max(6.0, round(L / 1000.0 * 0.8, 1))
    n_bridging = max(2, int(math.ceil(L / 3000.0)) - 1)
    msp.add_text(
        f"SJI OPEN-WEB STEEL JOIST SHOP DRAWING — {res.suggested_designation} ({res.series})",
        dxfattribs={"layer": "TEXT", "height": 180},
    ).set_placement((0, d + 480))
    msp.add_text(
        f"SPAN={L/1000:.2f}m | DEPTH={d:.0f}mm | PANELS={n_p} | BRIDGING ROWS={n_bridging} | CAMBER={camber:.0f}mm | CHORD={res.chord_force_kn:.1f}kN | SHEAR={res.end_shear_kn:.1f}kN",
        dxfattribs={"layer": "TEXT", "height": 120},
    ).set_placement((0, d + 220))

    stream = io.StringIO()
    doc.write(stream)
    return stream.getvalue().encode("utf-8")
