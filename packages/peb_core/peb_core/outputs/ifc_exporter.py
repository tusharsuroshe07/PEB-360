"""Pure-Python ISO-10303-21 IFC 4 (BIM) exporter for PEB steel buildings.

Exports a valid ``IFC4`` STEP physical file containing:
- Spatial hierarchy: ``IFCPROJECT`` -> ``IFCSITE`` -> ``IFCBUILDING`` -> ``IFCBUILDINGSTOREY``
- Every primary portal frame member (``IFCCOLUMN`` / ``IFCBEAM``) across all bays
  using ``IFCEXTRUDEDAREASOLID`` with ``IFCIShapeProfileDef`` cross-section geometry
- Foundation isolated pad footings (``IFCFOOTING``) under every support node
- Secondary purlins, girts, and eave struts (``IFCMEMBER``)
- Openable in Autodesk Revit, Tekla Structures, Navisworks, FreeCAD, and BIMvision.
"""

from __future__ import annotations

import math
import uuid
from datetime import datetime, timezone

from ..model.schema import AnalysisResult, ProjectModel

MM_TO_M = 0.001

_IFC_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz_$"


def _ifc_guid() -> str:
    """Encode a random UUID4 into a 22-character IFC Base64 GlobalId."""
    n = uuid.uuid4().int
    out = []
    for i in range(22):
        shift = (21 - i) * 6
        out.append(_IFC_CHARS[(n >> shift) & 0x3F])
    return "".join(out)


def _esc(s: str) -> str:
    return s.replace("'", "''")


class _StepBuilder:
    def __init__(self) -> None:
        self._id = 1
        self.lines: list[str] = []

    def add(self, entity: str) -> str:
        ref = f"#{self._id}"
        self._id += 1
        self.lines.append(f"{ref}={entity};")
        return ref


def export_ifc4(model: ProjectModel, result: AnalysisResult) -> bytes:
    """Export the PEB warehouse model as a valid IFC4 STEP file (UTF-8 bytes)."""
    sb = _StepBuilder()

    # Units & geometric context
    u_len = sb.add("IFCSIUNIT(*,.LENGTHUNIT.,$,.METRE.)")
    u_area = sb.add("IFCSIUNIT(*,.AREAUNIT.,$,.SQUARE_METRE.)")
    u_vol = sb.add("IFCSIUNIT(*,.VOLUMEUNIT.,$,.CUBIC_METRE.)")
    u_ang = sb.add("IFCSIUNIT(*,.PLANEANGLEUNIT.,$,.RADIAN.)")
    u_mass = sb.add("IFCSIUNIT(*,.MASSUNIT.,.KILO.,.GRAM.)")
    units = sb.add(f"IFCUNITASSIGNMENT(({u_len},{u_area},{u_vol},{u_ang},{u_mass}))")

    origin = sb.add("IFCCARTESIANPOINT((0.,0.,0.))")
    dir_z = sb.add("IFCDIRECTION((0.,0.,1.))")
    dir_x = sb.add("IFCDIRECTION((1.,0.,0.))")
    wcs = sb.add(f"IFCAXIS2PLACEMENT3D({origin},{dir_z},{dir_x})")
    ctx = sb.add(f"IFCGEOMETRICREPRESENTATIONCONTEXT($,'Model',3,1.E-05,{wcs},$)")
    sub_ctx = sb.add(f"IFCGEOMETRICREPRESENTATIONSUBCONTEXT('Body','Model',*,*,*,*,{ctx},$,.MODEL_VIEW.,$)")

    proj_name = _esc(model.meta.name)
    project = sb.add(f"IFCPROJECT('{_ifc_guid()}',$,'{proj_name}','{model.meta.primary_code} PEB Building',$,$,$,({ctx}),{units})")

    lp_site = sb.add(f"IFCLOCALPLACEMENT($,{wcs})")
    site = sb.add(f"IFCSITE('{_ifc_guid()}',$,'{_esc(model.meta.location or 'Site')}',$,$,{lp_site},$,$,.ELEMENT.,$,$,$,$,$)")

    lp_bldg = sb.add(f"IFCLOCALPLACEMENT({lp_site},{wcs})")
    bldg = sb.add(f"IFCBUILDING('{_ifc_guid()}',$,'{proj_name}',$,$,{lp_bldg},$,$,.ELEMENT.,$,$,$)")

    lp_storey = sb.add(f"IFCLOCALPLACEMENT({lp_bldg},{wcs})")
    storey = sb.add(f"IFCBUILDINGSTOREY('{_ifc_guid()}',$,'Level 0 - FFL',$,$,{lp_storey},$,$,.ELEMENT.,0.)")

    sb.add(f"IFCRELAGGREGATES('{_ifc_guid()}',$,$,$,{project},({site}))")
    sb.add(f"IFCRELAGGREGATES('{_ifc_guid()}',$,$,$,{site},({bldg}))")
    sb.add(f"IFCRELAGGREGATES('{_ifc_guid()}',$,$,$,{bldg},({storey}))")

    dir_pos_z = sb.add("IFCDIRECTION((0.,0.,1.))")
    origin_2d = sb.add("IFCCARTESIANPOINT((0.,0.))")
    axis_2d = sb.add(f"IFCAXIS2PLACEMENT2D({origin_2d},$)")

    def make_extruded_box(
        px: float,
        py: float,
        pz: float,
        ax_z: tuple[float, float, float],
        ax_x: tuple[float, float, float],
        prof_ref: str,
        length_m: float,
    ) -> tuple[str, str]:
        pt = sb.add(f"IFCCARTESIANPOINT(({px:.4f},{py:.4f},{pz:.4f}))")
        dz = sb.add(f"IFCDIRECTION(({ax_z[0]:.6f},{ax_z[1]:.6f},{ax_z[2]:.6f}))")
        dx = sb.add(f"IFCDIRECTION(({ax_x[0]:.6f},{ax_x[1]:.6f},{ax_x[2]:.6f}))")
        pl_ax = sb.add(f"IFCAXIS2PLACEMENT3D({pt},{dz},{dx})")
        loc_pl = sb.add(f"IFCLOCALPLACEMENT({lp_storey},{pl_ax})")
        solid = sb.add(f"IFCEXTRUDEDAREASOLID({prof_ref},{wcs},{dir_pos_z},{length_m:.4f})")
        shape_rep = sb.add(f"IFCSHAPEREPRESENTATION({sub_ctx},'Body','SweptSolid',({solid}))")
        prod_def = sb.add(f"IFCPRODUCTDEFINITIONSHAPE($,$,({shape_rep}))")
        return loc_pl, prod_def

    def _orthonormal_frame(vx: float, vy: float, vz: float) -> tuple[tuple[float, float, float], tuple[float, float, float], float]:
        ln = math.sqrt(vx * vx + vy * vy + vz * vz)
        if ln < 1e-9:
            return (0.0, 0.0, 1.0), (1.0, 0.0, 0.0), 0.001
        az = (vx / ln, vy / ln, vz / ln)
        # Pick perpendicular local X axis (web plane aligns with global XY when possible)
        if abs(az[2]) < 0.9:
            # Cross with (0, 0, 1) -> in global XY plane
            cx, cy, cz = az[1], -az[0], 0.0
        else:
            cx, cy, cz = 1.0, 0.0, 0.0
        cl = math.sqrt(cx * cx + cy * cy + cz * cz)
        ax = (cx / cl, cy / cl, cz / cl)
        return az, ax, ln

    contained_refs: list[str] = []
    node_map = {n.id: n for n in result.nodes}
    z_list = result.frame_z_positions_mm

    # 1. Primary Tapered Portal Frame Sub-Elements (replicated across all frames)
    for f_idx, z_mm in enumerate(z_list):
        zm = z_mm * MM_TO_M
        for se in result.sub_elements:
            n0 = node_map[se.start_node]
            n1 = node_map[se.end_node]
            x0, y0 = n0.x_mm * MM_TO_M, n0.y_mm * MM_TO_M
            x1, y1 = n1.x_mm * MM_TO_M, n1.y_mm * MM_TO_M
            az, ax, ln = _orthonormal_frame(x1 - x0, y1 - y0, 0.0)

            d_tot = max(0.15, se.total_depth_mid_mm * MM_TO_M)
            bf = max(0.10, max(se.bf_top_mm, se.bf_bot_mm) * MM_TO_M)
            tw = max(0.005, se.tw_mm * MM_TO_M)
            tf = max(0.006, 0.5 * (se.tf_top_mm + se.tf_bot_mm) * MM_TO_M)
            prof = sb.add(f"IFCISHAPEPROFILEDEF(.AREA.,'{se.id}',{axis_2d},{bf:.4f},{d_tot:.4f},{tw:.4f},{tf:.4f},0.005)")
            lp, pds = make_extruded_box(x0, y0, zm, az, ax, prof, ln)

            is_col = "column" in se.role
            tag = f"F{f_idx + 1}_{se.id}"
            name = _esc(f"Frame {f_idx + 1} {se.member_id} ({se.role})")
            if is_col:
                ref = sb.add(f"IFCCOLUMN('{_ifc_guid()}',$,'{tag}','{name}',$,{lp},{pds},'{tag}',.COLUMN.)")
            else:
                ref = sb.add(f"IFCBEAM('{_ifc_guid()}',$,'{tag}','{name}',$,{lp},{pds},'{tag}',.BEAM.)")
            contained_refs.append(ref)

        # 2. Isolated Pad Footings under every support node
        fdn = result.foundation
        fl = (fdn.footing_length_mm if fdn else 2000.0) * MM_TO_M
        fw = (fdn.footing_width_mm if fdn else 2000.0) * MM_TO_M
        ft = (fdn.footing_thickness_mm if fdn else 450.0) * MM_TO_M
        fdn_prof = sb.add(f"IFCRECTANGLEPROFILEDEF(.AREA.,'PAD',{axis_2d},{fl:.4f},{fw:.4f})")
        for n in result.nodes:
            if n.support == "none":
                continue
            lp, pds = make_extruded_box(n.x_mm * MM_TO_M, -ft, zm, (0.0, 1.0, 0.0), (1.0, 0.0, 0.0), fdn_prof, ft)
            tag = f"F{f_idx + 1}_FDN_{n.id}"
            ref = sb.add(f"IFCFOOTING('{_ifc_guid()}',$,'{tag}','Pad Footing',$,{lp},{pds},'{tag}',.PAD_FOOTING.)")
            contained_refs.append(ref)

    # 3. Secondary Members (purlins, girts, eave struts)
    purlin_prof = sb.add(f"IFCRECTANGLEPROFILEDEF(.AREA.,'Z200',{axis_2d},0.075,0.200)")
    for idx, sm in enumerate(result.secondary_members_3d):
        x0, y0, z0 = sm.start[0] * MM_TO_M, sm.start[1] * MM_TO_M, sm.start[2] * MM_TO_M
        x1, y1, z1 = sm.end[0] * MM_TO_M, sm.end[1] * MM_TO_M, sm.end[2] * MM_TO_M
        az, ax, ln = _orthonormal_frame(x1 - x0, y1 - y0, z1 - z0)
        lp, pds = make_extruded_box(x0, y0, z0, az, ax, purlin_prof, ln)
        tag = f"SEC_{idx + 1}"
        ref = sb.add(f"IFCMEMBER('{_ifc_guid()}',$,'{tag}','{sm.kind}',$,{lp},{pds},'{tag}',.PURLIN.)")
        contained_refs.append(ref)

    sb.add(f"IFCRELCONTAINEDINSPATIALSTRUCTURE('{_ifc_guid()}',$,'Building Elements',$,({','.join(contained_refs)}),{storey})")

    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
    header = [
        "ISO-10303-21;",
        "HEADER;",
        "FILE_DESCRIPTION(('ViewDefinition [CoordinationView]'),'2;1');",
        f"FILE_NAME('{proj_name}.ifc','{ts}',('PEB 360'),('PEB 360'),'PEB 360 IFC4','PEB 360','Preliminary BIM Export');",
        "FILE_SCHEMA(('IFC4'));",
        "ENDSEC;",
        "DATA;",
    ]
    footer = ["ENDSEC;", "END-ISO-10303-21;", ""]
    return "\n".join(header + sb.lines + footer).encode("utf-8")
