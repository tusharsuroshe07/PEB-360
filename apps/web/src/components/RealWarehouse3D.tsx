import React, { useEffect, useMemo } from 'react';
import * as THREE from 'three';
import type { AnalysisResult, ProjectModel, SelectedObjectInfo } from '../types';

const SCALE = 0.001; // mm -> meters

/** Create a crisp procedural corrugated PPGI metal sheet CanvasTexture (ribs + subtle shading). */
function createCorrugatedTexture(baseHex: string, ribHex: string, repeatX = 12, repeatY = 2): THREE.CanvasTexture {
  const canvas = document.createElement('canvas');
  canvas.width = 256;
  canvas.height = 64;
  const ctx = canvas.getContext('2d')!;
  ctx.fillStyle = baseHex;
  ctx.fillRect(0, 0, 256, 64);

  const stripes = 8;
  const sw = 256 / stripes;
  for (let i = 0; i < stripes; i++) {
    const grad = ctx.createLinearGradient(i * sw, 0, (i + 1) * sw, 0);
    grad.addColorStop(0, baseHex);
    grad.addColorStop(0.28, ribHex);
    grad.addColorStop(0.55, baseHex);
    grad.addColorStop(0.82, 'rgba(0,0,0,0.08)');
    grad.addColorStop(1, baseHex);
    ctx.fillStyle = grad;
    ctx.fillRect(i * sw, 0, sw, 64);
  }

  const tex = new THREE.CanvasTexture(canvas);
  tex.wrapS = THREE.RepeatWrapping;
  tex.wrapT = THREE.RepeatWrapping;
  tex.repeat.set(repeatX, repeatY);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

/** Create a concrete floor slab texture with subtle expansion joints. */
function createConcreteTexture(repeatX = 10, repeatY = 14): THREE.CanvasTexture {
  const canvas = document.createElement('canvas');
  canvas.width = 256;
  canvas.height = 256;
  const ctx = canvas.getContext('2d')!;
  ctx.fillStyle = '#8b95a5';
  ctx.fillRect(0, 0, 256, 256);

  // Subtle noise speckles
  for (let i = 0; i < 650; i++) {
    const x = (i * 73) % 256;
    const y = (i * 139) % 256;
    ctx.fillStyle = i % 2 === 0 ? 'rgba(255,255,255,0.04)' : 'rgba(0,0,0,0.05)';
    ctx.fillRect(x, y, 2, 2);
  }
  ctx.strokeStyle = 'rgba(30,41,59,0.28)';
  ctx.lineWidth = 2;
  ctx.strokeRect(0, 0, 256, 256);

  const tex = new THREE.CanvasTexture(canvas);
  tex.wrapS = THREE.RepeatWrapping;
  tex.wrapT = THREE.RepeatWrapping;
  tex.repeat.set(repeatX, repeatY);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

/** Build a rectangular side-wall panel with optional true rectangular opening cutouts. */
function buildSideWallGeometry(
  lengthM: number,
  yBottomM: number,
  yTopM: number,
  openings: Array<{ zCenterM: number; widthM: number; heightM: number }>,
  thicknessM = 0.08,
): THREE.ExtrudeGeometry {
  const heightM = Math.max(0.05, yTopM - yBottomM);
  const shape = new THREE.Shape();
  shape.moveTo(0, 0);
  shape.lineTo(lengthM, 0);
  shape.lineTo(lengthM, heightM);
  shape.lineTo(0, heightM);
  shape.closePath();

  for (const op of openings) {
    const z0 = Math.max(0.05, op.zCenterM - op.widthM * 0.5);
    const z1 = Math.min(lengthM - 0.05, op.zCenterM + op.widthM * 0.5);
    const h0 = Math.max(0, 0 - yBottomM);
    const h1 = Math.min(heightM, op.heightM - yBottomM);
    if (z1 <= z0 + 0.05 || h1 <= h0 + 0.05) continue;
    const hole = new THREE.Path();
    // Clamp slightly above bottom edge when hole starts at y=0 so earcut keeps valid polygon
    const hb = h0 === 0 ? 0.01 : h0;
    hole.moveTo(z0, hb);
    hole.lineTo(z1, hb);
    hole.lineTo(z1, h1);
    hole.lineTo(z0, h1);
    hole.closePath();
    shape.holes.push(hole);
  }

  const geom = new THREE.ExtrudeGeometry(shape, { depth: thicknessM, bevelEnabled: false });
  // Normalize UVs into [0..1] over wall span/height so CanvasTexture repeat matches box geometry
  const uv = geom.attributes.uv;
  if (uv) {
    for (let i = 0; i < uv.count; i++) {
      uv.setXY(i, uv.getX(i) / Math.max(lengthM, 1), uv.getY(i) / Math.max(heightM, 1));
    }
    uv.needsUpdate = true;
  }
  return geom;
}

/** Build a gable end-wall trapezoid extruded shape (with optional thickness). */
function buildGableGeometry(spanM: number, hLeftM: number, hRightM: number, ridgeXM: number, ridgeYM: number): THREE.ShapeGeometry {
  const shape = new THREE.Shape();
  shape.moveTo(0, 0);
  shape.lineTo(spanM, 0);
  shape.lineTo(spanM, hRightM);
  shape.lineTo(ridgeXM, ridgeYM);
  shape.lineTo(0, hLeftM);
  shape.closePath();
  return new THREE.ShapeGeometry(shape);
}

export const RealWarehouse3D: React.FC<{
  model: ProjectModel;
  result: AnalysisResult;
  cutaway: boolean;
  showWalls?: boolean;
  onSelect: (obj: SelectedObjectInfo) => void;
}> = ({ model, result, cutaway, showWalls = false, onSelect }) => {
  const stopAndSelect = (obj: SelectedObjectInfo) => (e: { stopPropagation: () => void }) => {
    e.stopPropagation();
    onSelect(obj);
  };
  const g = model.geometry;
  const topology = g.building_topology ?? 'gable';
  const spanM = g.span_mm * SCALE;
  const lenM = (result.frame_z_positions_mm[result.frame_z_positions_mm.length - 1] ?? 0) * SCALE;
  const eaveLeftNode = result.nodes.find((n) => n.role === 'eave_left');
  const eaveRightNode = result.nodes.find((n) => n.role === 'eave_right');
  const hLeftM = (eaveLeftNode?.y_mm ?? g.eave_height_left_mm) * SCALE;
  const hRightM = (eaveRightNode?.y_mm ?? g.eave_height_right_mm) * SCALE;
  const slopeRad = (g.roof_slope_deg * Math.PI) / 180;
  const isSingleSlope = topology === 'mono_slope' || topology === 'lean_to';
  const isMultiGable = topology === 'multi_gable';
  const isCustomRoof = topology === 'saw_tooth' || topology === 'curved_arch';
  const ridgeXM = topology === 'mono_slope' ? spanM : topology === 'lean_to' ? 0 : isMultiGable ? spanM * 0.25 : spanM * g.ridge_offset_ratio;
  const ridgeYM = isSingleSlope
    ? Math.max(hLeftM, hRightM)
    : isMultiGable
      ? Math.min(hLeftM, hRightM) + (spanM * 0.25) * Math.tan(slopeRad)
      : isCustomRoof
        ? Math.max(...result.nodes.map((n) => n.y_mm)) * SCALE
        : Math.max(hLeftM + ridgeXM * Math.tan(slopeRad), hRightM + (spanM - ridgeXM) * Math.tan(slopeRad));

  const singleSlopeLen = Math.hypot(spanM, hRightM - hLeftM) + 0.5;
  const singleSlopeAngle = Math.atan2(hRightM - hLeftM, spanM);
  const leftSlopeLen = Math.hypot(ridgeXM, ridgeYM - hLeftM) + 0.45; // overhang
  const rightSlopeLen = Math.hypot(spanM - ridgeXM, ridgeYM - hRightM) + 0.45;
  const leftAngle = Math.atan2(ridgeYM - hLeftM, Math.max(ridgeXM, 0.001));
  const rightAngle = Math.atan2(ridgeYM - hRightM, Math.max(spanM - ridgeXM, 0.001));

  const textures = useMemo(() => {
    return {
      wall: createCorrugatedTexture('#e2e8f0', '#cbd5e1', Math.max(6, Math.round(lenM / 3)), 2),
      dado: createCorrugatedTexture('#1e3a5f', '#2c5282', Math.max(6, Math.round(lenM / 3)), 1),
      roof: createCorrugatedTexture('#475569', '#64748b', Math.max(6, Math.round(lenM / 2.5)), 2),
      shutter: createCorrugatedTexture('#64748b', '#94a3b8', 1, 8),
      concrete: createConcreteTexture(Math.max(4, Math.round(spanM / 5)), Math.max(6, Math.round(lenM / 5))),
    };
  }, [spanM, lenM]);

  const gableGeom = useMemo(
    () => buildGableGeometry(spanM, hLeftM, hRightM, ridgeXM, ridgeYM),
    [spanM, hLeftM, hRightM, ridgeXM, ridgeYM]
  );

  const dadoH = Math.min(2.4, Math.min(hLeftM, hRightM) * 0.32);
  const sheetOff = 0.28; // sit just outside purlins/girts

  const { leftOpenings, rightOpenings } = useMemo(() => {
    const left: Array<{ zCenterM: number; widthM: number; heightM: number }> = [];
    const right: Array<{ zCenterM: number; widthM: number; heightM: number }> = [];
    for (const bx of result.accessories?.boxes_3d ?? []) {
      if (bx.kind !== 'opening') continue;
      const entry = {
        zCenterM: bx.center[2] * SCALE,
        widthM: bx.size[2] * SCALE,
        heightM: bx.size[1] * SCALE,
      };
      if (bx.center[0] * SCALE < spanM * 0.5) left.push(entry);
      else right.push(entry);
    }
    return { leftOpenings: left, rightOpenings: right };
  }, [result.accessories, spanM]);

  const wallGeoms = useMemo(() => {
    return {
      leftUpper: buildSideWallGeometry(lenM, dadoH, hLeftM, leftOpenings, 0.08),
      leftDado: buildSideWallGeometry(lenM, 0, dadoH, leftOpenings, 0.09),
      rightUpper: buildSideWallGeometry(lenM, dadoH, hRightM, rightOpenings, 0.08),
      rightDado: buildSideWallGeometry(lenM, 0, dadoH, rightOpenings, 0.09),
    };
  }, [lenM, dadoH, hLeftM, hRightM, leftOpenings, rightOpenings]);

  useEffect(() => {
    return () => {
      Object.values(textures).forEach((t) => t.dispose());
      gableGeom.dispose();
    };
  }, [textures, gableGeom]);

  useEffect(() => {
    return () => {
      Object.values(wallGeoms).forEach((wg) => wg.dispose());
    };
  }, [wallGeoms]);

  const wallOpacity = cutaway ? 0.24 : 0.98;
  const roofOpacity = cutaway ? 0.22 : 0.99;

  // Translucent FRP skylight strips along both slopes
  const numSkylights = Math.max(2, Math.floor(lenM / 9));

  return (
    <group>
      {/* Concrete Floor Slab (inside building) */}
      <mesh
        position={[spanM * 0.5, -0.04, lenM * 0.5]}
        receiveShadow
        onClick={stopAndSelect({
          id: 'floor_slab',
          name: 'Industrial RCC Floor Slab',
          category: 'Civil / Floor',
          status: 'INFO',
          props: [
            { label: 'Dimensions', value: `${(spanM + 0.8).toFixed(1)} × ${(lenM + 0.8).toFixed(1)} m` },
            { label: 'Plan Area', value: `${(spanM * lenM).toFixed(0)} m²` },
            { label: 'Concrete Grade', value: `M${model.foundation_config?.concrete_fck_mpa ?? 25}` },
            { label: 'Finish', value: 'Trimix / Power-Troweled' },
          ],
          jumpTab: 'warehouse',
        })}
      >
        <boxGeometry args={[spanM + 0.8, 0.08, lenM + 0.8]} />
        <meshStandardMaterial map={textures.concrete} roughness={0.92} metalness={0.05} />
      </mesh>

      {/* Exterior Concrete Apron / Site Pad */}
      <mesh
        position={[spanM * 0.5, -0.1, lenM * 0.5]}
        receiveShadow
        onClick={stopAndSelect({
          id: 'site_apron',
          name: 'Exterior Apron / Paving',
          category: 'Site / Civil',
          status: 'INFO',
          props: [
            { label: 'Footprint', value: `${(spanM + 16).toFixed(1)} × ${(lenM + 16).toFixed(1)} m` },
            { label: 'Clearance Margin', value: '8.0 m around perimeter' },
            { label: 'Purpose', value: 'Truck loading & drainage apron' },
          ],
        })}
      >
        <boxGeometry args={[spanM + 16, 0.06, lenM + 16]} />
        <meshStandardMaterial color="#334155" roughness={0.95} />
      </mesh>

      {/* Left Side Wall (Upper PPGI + Blue Dado Band with true shutter cutouts) */}
      <mesh
        geometry={wallGeoms.leftUpper}
        position={[-sheetOff + 0.04, dadoH, 0]}
        rotation={[0, -Math.PI / 2, 0]}
        onClick={stopAndSelect({
          id: 'wall_left_upper',
          name: 'Left Side Wall — Upper Sheeting',
          category: 'Envelope / Wall',
          status: 'INFO',
          props: [
            { label: 'Material', value: '0.50 mm PPGI Trapezoidal Sheet' },
            { label: 'Height', value: `${(hLeftM - dadoH).toFixed(2)} m (above dado)` },
            { label: 'Length', value: `${lenM.toFixed(1)} m` },
            { label: 'Gross Area', value: `${((hLeftM - dadoH) * lenM).toFixed(0)} m²` },
            { label: 'Openings Cut', value: `${leftOpenings.length} shutter(s)` },
            { label: 'Color', value: 'Off-White RAL 9002' },
          ],
          jumpTab: 'warehouse',
        })}
      >
        <meshStandardMaterial
          map={textures.wall}
          roughness={0.55}
          metalness={0.25}
          transparent={cutaway}
          opacity={wallOpacity}
          side={THREE.DoubleSide}
        />
      </mesh>
      <mesh
        geometry={wallGeoms.leftDado}
        position={[-sheetOff + 0.045, 0, 0]}
        rotation={[0, -Math.PI / 2, 0]}
        onClick={stopAndSelect({
          id: 'wall_left_dado',
          name: 'Left Side Wall — Dado Band',
          category: 'Envelope / Wall',
          status: 'INFO',
          props: [
            { label: 'Material', value: '0.50 mm PPGI Ribbed Dado' },
            { label: 'Height', value: `${dadoH.toFixed(2)} m from FFL` },
            { label: 'Length', value: `${lenM.toFixed(1)} m` },
            { label: 'Openings Cut', value: `${leftOpenings.length} shutter(s)` },
            { label: 'Color', value: 'Industrial Slate Blue' },
          ],
          jumpTab: 'warehouse',
        })}
      >
        <meshStandardMaterial
          map={textures.dado}
          roughness={0.5}
          metalness={0.35}
          transparent={cutaway}
          opacity={cutaway ? 0.32 : 1}
          side={THREE.DoubleSide}
        />
      </mesh>

      {/* Right Side Wall (Upper PPGI + Blue Dado Band with true shutter cutouts) */}
      <mesh
        geometry={wallGeoms.rightUpper}
        position={[spanM + sheetOff + 0.04, dadoH, 0]}
        rotation={[0, -Math.PI / 2, 0]}
        onClick={stopAndSelect({
          id: 'wall_right_upper',
          name: 'Right Side Wall — Upper Sheeting',
          category: 'Envelope / Wall',
          status: 'INFO',
          props: [
            { label: 'Material', value: '0.50 mm PPGI Trapezoidal Sheet' },
            { label: 'Height', value: `${(hRightM - dadoH).toFixed(2)} m (above dado)` },
            { label: 'Length', value: `${lenM.toFixed(1)} m` },
            { label: 'Gross Area', value: `${((hRightM - dadoH) * lenM).toFixed(0)} m²` },
            { label: 'Openings Cut', value: `${rightOpenings.length} shutter(s)` },
            { label: 'Color', value: 'Off-White RAL 9002' },
          ],
          jumpTab: 'warehouse',
        })}
      >
        <meshStandardMaterial
          map={textures.wall}
          roughness={0.55}
          metalness={0.25}
          transparent={cutaway}
          opacity={wallOpacity}
          side={THREE.DoubleSide}
        />
      </mesh>
      <mesh
        geometry={wallGeoms.rightDado}
        position={[spanM + sheetOff + 0.045, 0, 0]}
        rotation={[0, -Math.PI / 2, 0]}
        onClick={stopAndSelect({
          id: 'wall_right_dado',
          name: 'Right Side Wall — Dado Band',
          category: 'Envelope / Wall',
          status: 'INFO',
          props: [
            { label: 'Material', value: '0.50 mm PPGI Ribbed Dado' },
            { label: 'Height', value: `${dadoH.toFixed(2)} m from FFL` },
            { label: 'Length', value: `${lenM.toFixed(1)} m` },
            { label: 'Openings Cut', value: `${rightOpenings.length} shutter(s)` },
            { label: 'Color', value: 'Industrial Slate Blue' },
          ],
          jumpTab: 'warehouse',
        })}
      >
        <meshStandardMaterial
          map={textures.dado}
          roughness={0.5}
          metalness={0.35}
          transparent={cutaway}
          opacity={cutaway ? 0.32 : 1}
          side={THREE.DoubleSide}
        />
      </mesh>

      {/* Front & Back Gable End Walls (hidden by default so you can see inside) */}
      {showWalls && (
        <>
      <mesh
        geometry={gableGeom}
        position={[0, 0, -sheetOff]}
        onClick={stopAndSelect({
          id: 'gable_front',
          name: 'Front Gable End Wall (Grid A)',
          category: 'Envelope / Gable',
          status: 'INFO',
          props: [
            { label: 'Span', value: `${spanM.toFixed(1)} m` },
            { label: 'Eave / Ridge', value: `${hLeftM.toFixed(1)} m / ${ridgeYM.toFixed(2)} m` },
            { label: 'Wind Columns', value: `${result.lateral?.wind_column_count_per_end ?? 3}× ${result.lateral?.wind_column_profile ?? 'ISMB'}` },
            { label: 'Cladding', value: '0.50 mm PPGI Sheet' },
          ],
          jumpTab: 'warehouse',
        })}
      >
        <meshStandardMaterial
          map={textures.wall}
          side={THREE.DoubleSide}
          roughness={0.55}
          metalness={0.22}
          transparent={cutaway}
          opacity={cutaway ? 0.14 : 0.96}
        />
      </mesh>
      <mesh
        geometry={gableGeom}
        position={[0, 0, lenM + sheetOff]}
        onClick={stopAndSelect({
          id: 'gable_back',
          name: 'Back Gable End Wall (Last Grid)',
          category: 'Envelope / Gable',
          status: 'INFO',
          props: [
            { label: 'Span', value: `${spanM.toFixed(1)} m` },
            { label: 'Eave / Ridge', value: `${hRightM.toFixed(1)} m / ${ridgeYM.toFixed(2)} m` },
            { label: 'Wind Columns', value: `${result.lateral?.wind_column_count_per_end ?? 3}× ${result.lateral?.wind_column_profile ?? 'ISMB'}` },
            { label: 'Cladding', value: '0.50 mm PPGI Sheet' },
          ],
          jumpTab: 'warehouse',
        })}
      >
        <meshStandardMaterial
          map={textures.wall}
          side={THREE.DoubleSide}
          roughness={0.55}
          metalness={0.22}
          transparent={cutaway}
          opacity={cutaway ? 0.22 : 0.98}
        />
      </mesh>
        </>
      )}

      {/* Roof Sheeting: Saw-Tooth / Curved Arch (built directly from frame rafters), Multi-Gable, Mono-Slope / Lean-To, or Gable */}
      {isCustomRoof ? (
        <>
          {result.members
            .filter((m) => m.role.startsWith('rafter_'))
            .map((m) => {
              const ns = result.nodes.find((n) => n.id === m.start_node);
              const ne = result.nodes.find((n) => n.id === m.end_node);
              if (!ns || !ne) return null;
              const x0 = ns.x_mm * SCALE;
              const y0 = ns.y_mm * SCALE;
              const x1 = ne.x_mm * SCALE;
              const y1 = ne.y_mm * SCALE;
              const dx = x1 - x0;
              const dy = y1 - y0;
              const slen = Math.hypot(dx, dy) + 0.12;
              const ang = Math.atan2(dy, dx);
              const isGlazing = topology === 'saw_tooth' && dy < -0.5;
              return (
                <mesh
                  key={`cr_${m.id}`}
                  position={[0.5 * (x0 + x1), 0.5 * (y0 + y1) + 0.22, lenM * 0.5]}
                  rotation={[0, 0, ang]}
                  onClick={stopAndSelect({
                    id: `cr_${m.id}`,
                    name: `${topology === 'saw_tooth' ? 'Saw-Tooth' : 'Curved Arch'} ${isGlazing ? 'Northlight Glazing' : 'Roof Panel'} (${m.id})`,
                    category: 'Envelope / Roof',
                    status: 'INFO',
                    props: [
                      { label: 'Length', value: `${slen.toFixed(2)} m` },
                      { label: 'Material', value: isGlazing ? 'Polycarbonate Daylight Glazing' : '0.50 mm Galvalume / PPGI' },
                    ],
                  })}
                >
                  <boxGeometry args={[slen, 0.08, lenM + 0.6]} />
                  {isGlazing ? (
                    <meshStandardMaterial color="#bae6fd" emissive="#38bdf8" emissiveIntensity={0.22} transparent opacity={0.58} />
                  ) : (
                    <meshStandardMaterial map={textures.roof} roughness={0.48} metalness={0.45} transparent={cutaway} opacity={roofOpacity} />
                  )}
                </mesh>
              );
            })}
        </>
      ) : isMultiGable ? (
        <>
          {[
            [0, hLeftM, spanM * 0.25, ridgeYM, 'Left Bay — Outer Slope'],
            [spanM * 0.25, ridgeYM, spanM * 0.5, Math.min(hLeftM, hRightM), 'Left Bay — Inner Valley Slope'],
            [spanM * 0.5, Math.min(hLeftM, hRightM), spanM * 0.75, ridgeYM, 'Right Bay — Inner Valley Slope'],
            [spanM * 0.75, ridgeYM, spanM, hRightM, 'Right Bay — Outer Slope'],
          ].map(([x0, y0, x1, y1, lbl], idx) => {
            const dx = Number(x1) - Number(x0);
            const dy = Number(y1) - Number(y0);
            const slen = Math.hypot(dx, dy) + 0.15;
            const ang = Math.atan2(dy, dx);
            return (
              <mesh
                key={`mg_roof_${idx}`}
                position={[0.5 * (Number(x0) + Number(x1)), 0.5 * (Number(y0) + Number(y1)) + 0.24, lenM * 0.5]}
                rotation={[0, 0, ang]}
                castShadow
                onClick={stopAndSelect({
                  id: `mg_roof_${idx}`,
                  name: `Multi-Gable Roof (${lbl})`,
                  category: 'Envelope / Roof',
                  status: 'INFO',
                  props: [
                    { label: 'Slope Length', value: `${slen.toFixed(2)} m` },
                    { label: 'Slope Angle', value: `${g.roof_slope_deg.toFixed(2)}°` },
                    { label: 'Material', value: '0.50 mm Galvalume / PPGI' },
                  ],
                })}
              >
                <boxGeometry args={[slen, 0.08, lenM + 0.6]} />
                <meshStandardMaterial map={textures.roof} roughness={0.48} metalness={0.45} transparent={cutaway} opacity={roofOpacity} />
              </mesh>
            );
          })}
          {/* Twin Ridge Caps */}
          {[0.25, 0.75].map((rf, i) => (
            <mesh key={`mg_rc_${i}`} position={[spanM * rf, ridgeYM + 0.34, lenM * 0.5]}>
              <boxGeometry args={[0.7, 0.12, lenM + 0.7]} />
              <meshStandardMaterial color="#1e3a5f" metalness={0.5} roughness={0.4} />
            </mesh>
          ))}
          {/* Internal Valley Gutter */}
          <mesh
            position={[spanM * 0.5, Math.min(hLeftM, hRightM) + 0.16, lenM * 0.5]}
            onClick={stopAndSelect({
              id: 'valley_gutter',
              name: 'Internal Valley Gutter (Centerline)',
              category: 'Drainage',
              status: 'INFO',
              props: [
                { label: 'Section', value: '450 × 280 mm GI Box Valley Gutter' },
                { label: 'Length', value: `${(lenM + 0.6).toFixed(1)} m` },
                { label: 'Elevation', value: `+${Math.min(hLeftM, hRightM).toFixed(2)} m` },
              ],
            })}
          >
            <boxGeometry args={[0.45, 0.28, lenM + 0.6]} />
            <meshStandardMaterial color="#0f172a" metalness={0.55} roughness={0.35} />
          </mesh>
        </>
      ) : isSingleSlope ? (
        <mesh
          position={[spanM * 0.5, 0.5 * (hLeftM + hRightM) + 0.24, lenM * 0.5]}
          rotation={[0, 0, singleSlopeAngle]}
          castShadow
          onClick={stopAndSelect({
            id: 'roof_single',
            name: topology === 'mono_slope' ? 'Mono-Slope Roof Sheeting' : 'Lean-To Roof Sheeting',
            category: 'Envelope / Roof',
            status: 'INFO',
            props: [
              { label: 'Material', value: '0.50 mm Galvalume / PPGI' },
              { label: 'Slope Length', value: `${singleSlopeLen.toFixed(2)} m` },
              { label: 'Building Length', value: `${lenM.toFixed(1)} m` },
              { label: 'Low / High Eave', value: `${Math.min(hLeftM, hRightM).toFixed(2)} / ${Math.max(hLeftM, hRightM).toFixed(2)} m` },
              { label: 'Slope Angle', value: `${g.roof_slope_deg.toFixed(2)}°` },
            ],
            jumpTab: 'warehouse',
          })}
        >
          <boxGeometry args={[singleSlopeLen, 0.08, lenM + 0.6]} />
          <meshStandardMaterial
            map={textures.roof}
            roughness={0.48}
            metalness={0.45}
            transparent={cutaway}
            opacity={roofOpacity}
          />
        </mesh>
      ) : (
        <>
      {/* Left Roof Slope Sheeting */}
      <mesh
        position={[ridgeXM * 0.5 - 0.15, 0.5 * (hLeftM + ridgeYM) + 0.24, lenM * 0.5]}
        rotation={[0, 0, leftAngle]}
        castShadow
        onClick={stopAndSelect({
          id: 'roof_left',
          name: 'Left Roof Slope Sheeting',
          category: 'Envelope / Roof',
          status: 'INFO',
          props: [
            { label: 'Material', value: '0.50 mm Galvalume / PPGI' },
            { label: 'Slope Length', value: `${leftSlopeLen.toFixed(2)} m` },
            { label: 'Building Length', value: `${lenM.toFixed(1)} m` },
            { label: 'Slope Angle', value: `${g.roof_slope_deg.toFixed(2)}°` },
            { label: 'Area', value: `${(leftSlopeLen * lenM).toFixed(0)} m²` },
          ],
          jumpTab: 'warehouse',
        })}
      >
        <boxGeometry args={[leftSlopeLen, 0.08, lenM + 0.6]} />
        <meshStandardMaterial
          map={textures.roof}
          roughness={0.48}
          metalness={0.45}
          transparent={cutaway}
          opacity={roofOpacity}
        />
      </mesh>

      {/* Right Roof Slope Sheeting */}
      <mesh
        position={[ridgeXM + (spanM - ridgeXM) * 0.5 + 0.15, 0.5 * (hRightM + ridgeYM) + 0.24, lenM * 0.5]}
        rotation={[0, 0, -rightAngle]}
        castShadow
        onClick={stopAndSelect({
          id: 'roof_right',
          name: 'Right Roof Slope Sheeting',
          category: 'Envelope / Roof',
          status: 'INFO',
          props: [
            { label: 'Material', value: '0.50 mm Galvalume / PPGI' },
            { label: 'Slope Length', value: `${rightSlopeLen.toFixed(2)} m` },
            { label: 'Building Length', value: `${lenM.toFixed(1)} m` },
            { label: 'Slope Angle', value: `${g.roof_slope_deg.toFixed(2)}°` },
            { label: 'Area', value: `${(rightSlopeLen * lenM).toFixed(0)} m²` },
          ],
          jumpTab: 'warehouse',
        })}
      >
        <boxGeometry args={[rightSlopeLen, 0.08, lenM + 0.6]} />
        <meshStandardMaterial
          map={textures.roof}
          roughness={0.48}
          metalness={0.45}
          transparent={cutaway}
          opacity={roofOpacity}
        />
      </mesh>
        </>
      )}

      {/* Ridge Cap Flashing (gable only) */}
      {!isSingleSlope && !isMultiGable && !isCustomRoof && (
      <mesh
        position={[ridgeXM, ridgeYM + 0.34, lenM * 0.5]}
        onClick={stopAndSelect({
          id: 'ridge_cap',
          name: 'Ridge Cap Flashing',
          category: 'Envelope / Trim',
          status: 'INFO',
          props: [
            { label: 'Material', value: '0.50 mm PPGI Folded Cap' },
            { label: 'Girth Width', value: '700 mm' },
            { label: 'Length', value: `${(lenM + 0.7).toFixed(1)} m` },
            { label: 'Elevation', value: `+${ridgeYM.toFixed(2)} m` },
          ],
        })}
      >
        <boxGeometry args={[0.7, 0.12, lenM + 0.7]} />
        <meshStandardMaterial color="#1e3a5f" metalness={0.5} roughness={0.4} />
      </mesh>
      )}

      {/* Translucent FRP Skylight Strips */}
      {Array.from({ length: numSkylights }).map((_, idx) => {
        const zPos = ((idx + 0.5) / numSkylights) * lenM;
        const skyInfo = (side: string): SelectedObjectInfo => ({
          id: `sky_${side}_${idx}`,
          name: `FRP Skylight Panel (${side} #${idx + 1})`,
          category: 'Envelope / Daylight',
          status: 'INFO',
          props: [
            { label: 'Material', value: '2.0 mm UV-Stabilized FRP Sheet' },
            { label: 'Panel Size', value: `${((side === 'Left' ? leftSlopeLen : rightSlopeLen) * 0.45).toFixed(2)} × 1.05 m` },
            { label: 'Position Z', value: `${zPos.toFixed(1)} m` },
            { label: 'Light Transmittance', value: '~75% diffused daylight' },
          ],
        });
        return (
          <group key={`sky_${idx}`}>
            <mesh
              position={[ridgeXM * 0.5, 0.5 * (hLeftM + ridgeYM) + 0.295, zPos]}
              rotation={[0, 0, leftAngle]}
              onClick={stopAndSelect(skyInfo('Left'))}
            >
              <boxGeometry args={[leftSlopeLen * 0.45, 0.02, 1.05]} />
              <meshStandardMaterial color="#bae6fd" emissive="#38bdf8" emissiveIntensity={0.18} transparent opacity={0.78} />
            </mesh>
            <mesh
              position={[ridgeXM + (spanM - ridgeXM) * 0.5, 0.5 * (hRightM + ridgeYM) + 0.295, zPos]}
              rotation={[0, 0, -rightAngle]}
              onClick={stopAndSelect(skyInfo('Right'))}
            >
              <boxGeometry args={[rightSlopeLen * 0.45, 0.02, 1.05]} />
              <meshStandardMaterial color="#bae6fd" emissive="#38bdf8" emissiveIntensity={0.18} transparent opacity={0.78} />
            </mesh>
          </group>
        );
      })}

      {/* Eave Gutters & Downspouts */}
      <mesh
        position={[-sheetOff - 0.18, hLeftM + 0.05, lenM * 0.5]}
        onClick={stopAndSelect({
          id: 'gutter_left',
          name: 'Left Eave Gutter',
          category: 'Drainage',
          status: 'INFO',
          props: [
            { label: 'Section', value: '220 × 220 mm GI/PPGI Box Gutter' },
            { label: 'Length', value: `${(lenM + 0.5).toFixed(1)} m` },
            { label: 'Elevation', value: `+${hLeftM.toFixed(2)} m` },
          ],
        })}
      >
        <boxGeometry args={[0.22, 0.22, lenM + 0.5]} />
        <meshStandardMaterial color="#0f172a" metalness={0.5} roughness={0.4} />
      </mesh>
      <mesh
        position={[spanM + sheetOff + 0.18, hRightM + 0.05, lenM * 0.5]}
        onClick={stopAndSelect({
          id: 'gutter_right',
          name: 'Right Eave Gutter',
          category: 'Drainage',
          status: 'INFO',
          props: [
            { label: 'Section', value: '220 × 220 mm GI/PPGI Box Gutter' },
            { label: 'Length', value: `${(lenM + 0.5).toFixed(1)} m` },
            { label: 'Elevation', value: `+${hRightM.toFixed(2)} m` },
          ],
        })}
      >
        <boxGeometry args={[0.22, 0.22, lenM + 0.5]} />
        <meshStandardMaterial color="#0f172a" metalness={0.5} roughness={0.4} />
      </mesh>
      {[0.1, 0.5, 0.9].map((f, idx) => (
        <group key={`ds_${idx}`}>
          <mesh
            position={[-sheetOff - 0.14, hLeftM * 0.5, lenM * f]}
            onClick={stopAndSelect({
              id: `ds_l_${idx}`,
              name: `Downspout Pipe (Left #${idx + 1})`,
              category: 'Drainage',
              status: 'INFO',
              props: [
                { label: 'Diameter', value: 'Ø140 mm uPVC / GI' },
                { label: 'Height', value: `${hLeftM.toFixed(2)} m` },
                { label: 'Position Z', value: `${(lenM * f).toFixed(1)} m` },
              ],
            })}
          >
            <cylinderGeometry args={[0.07, 0.07, hLeftM, 10]} />
            <meshStandardMaterial color="#1e293b" metalness={0.5} roughness={0.4} />
          </mesh>
          <mesh
            position={[spanM + sheetOff + 0.14, hRightM * 0.5, lenM * f]}
            onClick={stopAndSelect({
              id: `ds_r_${idx}`,
              name: `Downspout Pipe (Right #${idx + 1})`,
              category: 'Drainage',
              status: 'INFO',
              props: [
                { label: 'Diameter', value: 'Ø140 mm uPVC / GI' },
                { label: 'Height', value: `${hRightM.toFixed(2)} m` },
                { label: 'Position Z', value: `${(lenM * f).toFixed(1)} m` },
              ],
            })}
          >
            <cylinderGeometry args={[0.07, 0.07, hRightM, 10]} />
            <meshStandardMaterial color="#1e293b" metalness={0.5} roughness={0.4} />
          </mesh>
        </group>
      ))}

      {/* Corner Blue Trim Flashings */}
      {[
        [-sheetOff - 0.03, hLeftM * 0.5, -sheetOff - 0.03, hLeftM, 'Front-Left'],
        [-sheetOff - 0.03, hLeftM * 0.5, lenM + sheetOff + 0.03, hLeftM, 'Back-Left'],
        [spanM + sheetOff + 0.03, hRightM * 0.5, -sheetOff - 0.03, hRightM, 'Front-Right'],
        [spanM + sheetOff + 0.03, hRightM * 0.5, lenM + sheetOff + 0.03, hRightM, 'Back-Right'],
      ].map(([tx, ty, tz, th, lbl], i) => (
        <mesh
          key={`trim_${i}`}
          position={[Number(tx), Number(ty), Number(tz)]}
          onClick={stopAndSelect({
            id: `trim_${i}`,
            name: `Corner Flashing (${lbl})`,
            category: 'Envelope / Trim',
            status: 'INFO',
            props: [
              { label: 'Section', value: '240 × 240 mm PPGI Corner Trim' },
              { label: 'Height', value: `${Number(th).toFixed(2)} m` },
              { label: 'Color', value: 'Industrial Slate Blue' },
            ],
          })}
        >
          <boxGeometry args={[0.24, Number(th) + 0.15, 0.24]} />
          <meshStandardMaterial color="#1e3a5f" metalness={0.4} roughness={0.45} />
        </mesh>
      ))}

      {/* Real Corrugated Rolling Shutter Doors + Safety Bollards */}
      {result.accessories?.boxes_3d
        .filter((b) => b.kind === 'opening')
        .map((bx, i) => {
          const isLeft = bx.center[0] * SCALE < spanM * 0.5;
          const xDoor = isLeft ? -sheetOff - 0.04 : spanM + sheetOff + 0.04;
          const xBol = isLeft ? -sheetOff - 0.45 : spanM + sheetOff + 0.45;
          const doorH = bx.size[1] * SCALE;
          const doorW = bx.size[2] * SCALE;
          const doorZ = bx.center[2] * SCALE;
          const doorInfo: SelectedObjectInfo = {
            id: `door_${i}`,
            name: `Rolling Shutter Door (${bx.label})`,
            category: 'Accessory / Opening',
            status: 'INFO',
            props: [
              { label: 'Wall', value: isLeft ? 'Left Side Wall' : 'Right Side Wall' },
              { label: 'Clear Size', value: `${doorW.toFixed(1)} × ${doorH.toFixed(1)} m` },
              { label: 'Opening Area', value: `${(doorW * doorH).toFixed(1)} m² (deducted)` },
              { label: 'Position Z', value: `${doorZ.toFixed(1)} m` },
              { label: 'Framing', value: 'ISMC Jambs & Header + Bollards' },
            ],
            jumpTab: 'pro',
          };
          return (
            <group key={`door_${i}`}>
              <mesh position={[xDoor, doorH + 0.22, doorZ]} onClick={stopAndSelect(doorInfo)}>
                <boxGeometry args={[0.35, 0.45, doorW + 0.3]} />
                <meshStandardMaterial color="#1e3a5f" metalness={0.5} roughness={0.4} />
              </mesh>
              <mesh position={[xDoor, doorH * 0.5, doorZ]} onClick={stopAndSelect(doorInfo)}>
                <boxGeometry args={[0.1, doorH, doorW]} />
                <meshStandardMaterial map={textures.shutter} metalness={0.55} roughness={0.4} />
              </mesh>
              {[-doorW * 0.5 - 0.2, doorW * 0.5 + 0.2].map((dz, bi) => (
                <mesh
                  key={bi}
                  position={[xBol, 0.55, doorZ + dz]}
                  onClick={stopAndSelect({
                    id: `bollard_${i}_${bi}`,
                    name: `Safety Bollard (${bx.label})`,
                    category: 'Safety / Protection',
                    status: 'INFO',
                    props: [
                      { label: 'Pipe Size', value: 'Ø180 mm Concrete-Filled Steel' },
                      { label: 'Height', value: '1.10 m above FFL' },
                      { label: 'Finish', value: 'Safety Yellow Enamel' },
                    ],
                  })}
                >
                  <cylinderGeometry args={[0.09, 0.09, 1.1, 10]} />
                  <meshStandardMaterial color="#facc15" roughness={0.35} metalness={0.3} />
                </mesh>
              ))}
            </group>
          );
        })}

      {/* Architectural Ridge Monitor Ventilator */}
      {result.accessories?.boxes_3d
        .filter((b) => b.kind === 'monitor_vent')
        .map((bx, i) => {
          const vw = bx.size[0] * SCALE;
          const vh = bx.size[1] * SCALE;
          const vl = bx.size[2] * SCALE;
          const vy = bx.center[1] * SCALE;
          const vz = bx.center[2] * SCALE;
          const ventInfo: SelectedObjectInfo = {
            id: `vent_${i}`,
            name: 'Continuous Ridge Monitor Ventilator',
            category: 'Accessory / Ventilation',
            status: 'INFO',
            props: [
              { label: 'Width × Height', value: `${vw.toFixed(1)} × ${vh.toFixed(1)} m` },
              { label: 'Length', value: `${vl.toFixed(1)} m` },
              { label: 'Elevation', value: `+${vy.toFixed(2)} m (center)` },
              { label: 'Est. Steel', value: `${(vl * 32).toFixed(0)} kg` },
            ],
            jumpTab: 'pro',
          };
          return (
            <group key={`vent_${i}`}>
              <mesh position={[ridgeXM, vy, vz]} onClick={stopAndSelect(ventInfo)}>
                <boxGeometry args={[vw, vh, vl]} />
                <meshStandardMaterial color="#334155" metalness={0.45} roughness={0.5} />
              </mesh>
              <mesh position={[ridgeXM, vy + vh * 0.58, vz]} onClick={stopAndSelect(ventInfo)}>
                <boxGeometry args={[vw + 0.9, 0.14, vl + 0.5]} />
                <meshStandardMaterial color="#1e3a5f" metalness={0.5} roughness={0.38} />
              </mesh>
            </group>
          );
        })}

      {/* Real Side Canopy Roofs */}
      {result.accessories?.boxes_3d
        .filter((b) => b.kind === 'canopy')
        .map((bx, i) => {
          const cInfo: SelectedObjectInfo = {
            id: `canopy_real_${i}`,
            name: `Cantilever Canopy #${i + 1}`,
            category: 'Accessory / Canopy',
            status: 'INFO',
            props: [
              { label: 'Projection', value: `${(bx.size[0] * SCALE).toFixed(1)} m` },
              { label: 'Length', value: `${(bx.size[2] * SCALE).toFixed(1)} m` },
              { label: 'Area', value: `${(bx.size[0] * bx.size[2] * 1e-6).toFixed(1)} m²` },
              { label: 'Load Feed', value: 'Applied to main column eave node' },
            ],
            jumpTab: 'pro',
          };
          return (
            <group key={`canopy_${i}`}>
              <mesh position={[bx.center[0] * SCALE, bx.center[1] * SCALE, bx.center[2] * SCALE]} onClick={stopAndSelect(cInfo)}>
                <boxGeometry args={[bx.size[0] * SCALE, 0.14, bx.size[2] * SCALE]} />
                <meshStandardMaterial color="#1e3a5f" metalness={0.5} roughness={0.35} />
              </mesh>
              <mesh position={[bx.center[0] * SCALE, bx.center[1] * SCALE + 0.08, bx.center[2] * SCALE]} onClick={stopAndSelect(cInfo)}>
                <boxGeometry args={[bx.size[0] * SCALE - 0.1, 0.05, bx.size[2] * SCALE - 0.1]} />
                <meshStandardMaterial map={textures.roof} metalness={0.45} roughness={0.45} />
              </mesh>
            </group>
          );
        })}

      {/* Steel Mezzanine Guardrail (visible in Cutaway mode) */}
      {cutaway &&
        result.accessories?.boxes_3d
          .filter((b) => b.kind === 'mezzanine')
          .map((bx, i) => (
            <mesh
              key={`rail_${i}`}
              position={[bx.center[0] * SCALE, bx.center[1] * SCALE + 0.65, (bx.center[2] - bx.size[2] * 0.5) * SCALE]}
              onClick={stopAndSelect({
                id: `mezz_rail_${i}`,
                name: `Mezzanine Safety Guardrail #${i + 1}`,
                category: 'Safety / Mezzanine',
                status: 'INFO',
                props: [
                  { label: 'Length', value: `${(bx.size[0] * SCALE).toFixed(1)} m` },
                  { label: 'Rail Elevation', value: `+${(bx.center[1] * SCALE + 0.65).toFixed(2)} m` },
                  { label: 'Finish', value: 'Safety Yellow Enamel' },
                  { label: 'Profile', value: 'RHS / Tubular Handrail' },
                ],
                jumpTab: 'pro',
              })}
            >
              <boxGeometry args={[bx.size[0] * SCALE, 0.08, 0.08]} />
              <meshStandardMaterial color="#facc15" roughness={0.4} metalness={0.3} />
            </mesh>
          ))}
    </group>
  );
};
