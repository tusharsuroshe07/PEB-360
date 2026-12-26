import React, { useEffect, useMemo, useState } from 'react';
import { Canvas, useThree } from '@react-three/fiber';
import { ContactShadows, Grid, Line, OrbitControls, Text } from '@react-three/drei';
import { useAppStore } from '../store';
import type { SelectedObjectInfo, StationResult, ViewMode } from '../types';
import { RealWarehouse3D } from './RealWarehouse3D';
import { ClickableLineMember } from './viewport/ClickableLineMember';
import { DiagramOverlay } from './viewport/DiagramOverlay';
import { ModalModeOverlay } from './viewport/ModalModeOverlay';
import { PropertyCard } from './viewport/PropertyCard';
import { SCALE, TaperedSubMesh, ratioColor } from './viewport/TaperedSubMesh';

type CameraPreset = 'iso' | 'front' | 'side' | 'roof' | 'inside' | 'knee';

const CAMERA_PRESETS: Array<{ id: CameraPreset; label: string; title: string }> = [
  { id: 'iso', label: 'Iso', title: 'Default 3D Isometric View' },
  { id: 'front', label: 'Front', title: 'Front Portal Frame Elevation' },
  { id: 'side', label: 'Side', title: 'Longitudinal Side Elevation' },
  { id: 'roof', label: 'Roof Plan', title: 'Top-Down Roof Framing Plan' },
  { id: 'inside', label: 'Inside Bay', title: 'Interior Clear-Span Walkthrough View' },
  { id: 'knee', label: 'Front Knee', title: 'Close-Up on Front-Left Knee Connection' },
];

/** Exposes snapshot capture and applies camera preset / project-switch resets. */
const SnapshotBridge: React.FC<{
  viewResetCounter: number;
  camReq: { preset: CameraPreset; seq: number };
  spanM: number;
  lenM: number;
  eaveM: number;
}> = ({ viewResetCounter, camReq, spanM, lenM, eaveM }) => {
  const { gl, scene, camera, controls } = useThree();
  useEffect(() => {
    (window as unknown as Record<string, () => string>).__PEB_CAPTURE_3D__ = () => {
      gl.render(scene, camera);
      return gl.domElement.toDataURL('image/png');
    };
    return () => {
      delete (window as unknown as Record<string, unknown>).__PEB_CAPTURE_3D__;
    };
  }, [gl, scene, camera]);

  const applyCamera = (preset: CameraPreset) => {
    const s = Math.max(spanM, 12);
    const l = Math.max(lenM, 18);
    const h = Math.max(eaveM, 5);
    let pos: [number, number, number];
    let tgt: [number, number, number];
    switch (preset) {
      case 'front':
        pos = [0, h * 0.62, Math.max(30, l * 0.5 + s * 1.1)];
        tgt = [0, h * 0.52, 0];
        break;
      case 'side':
        pos = [Math.max(34, s * 0.5 + l * 0.85), h * 0.72, 0];
        tgt = [0, h * 0.52, 0];
        break;
      case 'roof':
        pos = [0.01, Math.max(42, Math.max(s, l) * 1.35), 0.01];
        tgt = [0, 0, 0];
        break;
      case 'inside':
        pos = [0, h * 0.42, l * 0.36];
        tgt = [0, h * 0.55, -l * 0.35];
        break;
      case 'knee':
        pos = [-s * 0.28, h * 0.96, l * 0.5 + 9];
        tgt = [-s * 0.48, h * 0.95, l * 0.5];
        break;
      case 'iso':
      default:
        pos = [Math.max(34, l * 0.76), Math.max(18, h * 2.1), Math.max(44, l * 0.95)];
        tgt = [0, Math.max(5, h * 0.55), 0];
        break;
    }
    camera.position.set(pos[0], pos[1], pos[2]);
    const orbit = controls as unknown as { target?: { set: (x: number, y: number, z: number) => void }; update?: () => void } | null;
    if (orbit?.target) {
      orbit.target.set(tgt[0], tgt[1], tgt[2]);
      orbit.update?.();
    } else {
      camera.lookAt(tgt[0], tgt[1], tgt[2]);
    }
  };

  useEffect(() => {
    applyCamera('iso');
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [viewResetCounter]);

  useEffect(() => {
    if (camReq.seq > 0) applyCamera(camReq.preset);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [camReq]);

  return null;
};

type ShellMode = 'off' | 'cutaway' | 'real';

const SceneContent: React.FC<{ shellMode: ShellMode; showProps: boolean; showWalls: boolean; animateDeflect: boolean }> = ({
  shellMode,
  showProps,
  showWalls,
  animateDeflect,
}) => {
  const {
    model,
    result,
    viewMode,
    showSecondary,
    showBracing,
    bracingWindDir,
    showLoads,
    selectedCase,
    selectedStationId,
    selectedObject,
    setSelectedObject,
    activeModalMode,
  } = useAppStore();

  const handleSelect = (obj: SelectedObjectInfo) => {
    if (!showProps) return;
    setSelectedObject(obj);
  };

  const nodeMap = useMemo(() => {
    const m = new Map<string, { x_mm: number; y_mm: number; support: string; role: string }>();
    if (result) {
      for (const n of result.nodes) m.set(n.id, n);
    }
    return m;
  }, [result]);

  const stationMap = useMemo(() => {
    const m = new Map<string, StationResult>();
    if (result) {
      for (const sr of result.station_results) m.set(sr.sub_element_id, sr);
    }
    return m;
  }, [result]);

  if (!result) return null;

  const zList = result.frame_z_positions_mm;
  const zMax = zList[zList.length - 1] ?? 0;
  const spanM = Math.max(...result.nodes.map((n) => n.x_mm)) * SCALE;
  const lenM = zMax * SCALE;
  const centerX = spanM * 0.5;
  const centerZ = lenM * 0.5;

  // Highlighted analytical frame is the front-most frame facing the camera (+Z side)
  const activeFrameIdx = Math.max(0, zList.length - 1);
  const activeFrameZ = zList[activeFrameIdx] ?? 0;

  const isReal = shellMode === 'real' || shellMode === 'cutaway';
  const baseJoint = result.connections?.joints.find((j) => j.joint_type === 'base_plate');
  const fdn = result.foundation;
  const lat = result.lateral;

  return (
    <>
      <color attach="background" args={[isReal ? '#cbd5e1' : '#090e1a']} />
      {isReal && <hemisphereLight args={['#f0f9ff', '#334155', 0.95]} />}
      <ambientLight intensity={isReal ? 0.55 : 0.65} />
      <directionalLight position={[42, 60, 48]} intensity={isReal ? 1.55 : 1.15} color="#ffffff" />
      <directionalLight position={[-30, 25, -35]} intensity={isReal ? 0.55 : 0.45} color="#93c5fd" />

      <group position={[-centerX, 0, -centerZ]}>
        {/* Real Architectural Warehouse Cladding, Skylights, Gutters, Doors & Slab */}
        {isReal && model && (
          <RealWarehouse3D
            model={model}
            result={result}
            cutaway={shellMode === 'cutaway'}
            showWalls={showWalls}
            onSelect={handleSelect}
          />
        )}
        {/* All portal frames along building length */}
        {zList.map((zMm, fIdx) => {
          const isMain = fIdx === activeFrameIdx;
          return (
            <group key={`frame_${fIdx}`}>
              {result.sub_elements.map((se) => {
                const n0 = nodeMap.get(se.start_node)!;
                const sr = stationMap.get(se.id);
                const objId = `frame_${fIdx}_${se.id}`;
                const isSelected =
                  showProps && (selectedObject?.id === objId || (!selectedObject && isMain && se.id === selectedStationId));
                let color = isMain ? '#cbd5e1' : '#64748b';
                if (viewMode === 'utilization') {
                  color = ratioColor(sr?.max_ratio ?? 0);
                } else if (!isMain && viewMode !== 'solid') {
                  color = '#475569';
                }
                const opacity = isMain
                  ? viewMode === 'bmd' || viewMode === 'sfd' || viewMode === 'axial' || viewMode === 'deflection'
                    ? 0.35
                    : 1
                  : viewMode === 'solid'
                    ? 0.92
                    : viewMode === 'utilization'
                      ? 0.76
                      : 0.52;

                return (
                  <TaperedSubMesh
                    key={objId}
                    se={se}
                    x0={n0.x_mm}
                    y0={n0.y_mm}
                    z={zMm}
                    color={color}
                    opacity={opacity}
                    emissive={isSelected ? '#38bdf8' : '#000000'}
                    onClick={() =>
                      handleSelect({
                        id: objId,
                        name: `Frame ${fIdx + 1} · ${se.member_id} (${se.id})`,
                        category: `Primary Steel · ${se.role.replace(/_/g, ' ')}`,
                        status: sr?.status ?? 'INFO',
                        dc: sr?.max_ratio,
                        stationId: se.id,
                        jumpTab: 'trace',
                        props: [
                          { label: 'Frame Position', value: `Z = ${(zMm * SCALE).toFixed(2)} m` },
                          { label: 'Section Depth', value: `${se.d_start_mm.toFixed(0)} → ${se.d_end_mm.toFixed(0)} mm` },
                          { label: 'Top Flange', value: `${se.bf_top_mm.toFixed(0)} × ${se.tf_top_mm.toFixed(1)} mm` },
                          { label: 'Bot Flange', value: `${se.bf_bot_mm.toFixed(0)} × ${se.tf_bot_mm.toFixed(1)} mm` },
                          { label: 'Web', value: `${se.tw_mm.toFixed(1)} mm` },
                          { label: 'Segment Length', value: `${(se.length_mm * SCALE).toFixed(2)} m` },
                          ...(sr
                            ? [
                                { label: 'Section Class', value: sr.section_class.replace(/_/g, ' ') },
                                { label: 'Governing Combo', value: sr.governing_combo },
                                { label: 'Axial (N)', value: `${(sr.axial_n / 1000).toFixed(1)} kN` },
                                { label: 'Shear (V)', value: `${(sr.shear_n / 1000).toFixed(1)} kN` },
                                { label: 'Moment (M)', value: `${(sr.moment_nmm / 1e6).toFixed(1)} kN·m` },
                                { label: 'Web Stiffener', value: sr.requires_web_stiffener ? 'Required' : 'Not Required' },
                              ]
                            : []),
                          ...(model ? [{ label: 'Steel Grade', value: model.meta.steel_grade.name }] : []),
                        ],
                      })
                    }
                  />
                );
              })}

              {/* Foundation pedestals */}
              {result.nodes
                .filter((n) => n.support !== 'none')
                .map((n) => {
                  const pedId = `ped_${fIdx}_${n.id}`;
                  const isPedSelected = showProps && selectedObject?.id === pedId;
                  const gridLabel =
                    n.x_mm < 100 ? 'Left Grid' : n.x_mm > spanM * 1000 - 100 ? 'Right Grid' : `Interior (X=${(n.x_mm * SCALE).toFixed(1)}m)`;
                  return (
                    <mesh
                      key={pedId}
                      position={[n.x_mm * SCALE, -0.3, zMm * SCALE]}
                      onClick={(e) => {
                        if (!showProps) return;
                        e.stopPropagation();
                        handleSelect({
                          id: pedId,
                          name: `Foundation Pedestal · Frame ${fIdx + 1} (${n.id})`,
                          category: 'Civil / Foundation',
                          status: fdn?.status ?? 'INFO',
                          jumpTab: 'warehouse',
                          props: [
                            { label: 'Grid Line', value: `${gridLabel} · Z = ${(zMm * SCALE).toFixed(1)} m` },
                            { label: 'Support Type', value: n.support.toUpperCase() },
                            ...(baseJoint
                              ? [
                                  {
                                    label: 'Base Plate',
                                    value: `PL ${baseJoint.plate_width_mm.toFixed(0)}×${baseJoint.plate_height_mm.toFixed(0)}×${baseJoint.plate_thickness_mm.toFixed(0)} mm`,
                                  },
                                  {
                                    label: 'Anchor Bolts',
                                    value: `${baseJoint.bolt_count}×M${baseJoint.bolt_diameter_mm.toFixed(0)} Gr.${baseJoint.bolt_grade}`,
                                  },
                                ]
                              : []),
                            ...(fdn
                              ? [
                                  {
                                    label: 'Pad Footing',
                                    value: `${(fdn.footing_length_mm * SCALE).toFixed(2)}×${(fdn.footing_width_mm * SCALE).toFixed(2)}×${(fdn.footing_thickness_mm * SCALE).toFixed(2)} m`,
                                  },
                                  {
                                    label: 'Pedestal Size',
                                    value: `${fdn.pedestal_length_mm.toFixed(0)}×${fdn.pedestal_width_mm.toFixed(0)}×${fdn.pedestal_height_mm.toFixed(0)} mm`,
                                  },
                                  {
                                    label: 'Bearing / SBC',
                                    value: `${fdn.bearing_pressure_kpa.toFixed(1)} / ${fdn.allowable_sbc_kpa.toFixed(0)} kPa`,
                                  },
                                  { label: 'Uplift FOS', value: fdn.uplift_fos.toFixed(2) },
                                  { label: 'Sliding FOS', value: fdn.sliding_fos.toFixed(2) },
                                  { label: 'Concrete Vol.', value: `${fdn.concrete_volume_per_footing_m3.toFixed(2)} m³` },
                                  { label: 'Main Rebar', value: fdn.main_rebar_spec },
                                ]
                              : []),
                          ],
                        });
                      }}
                    >
                      <boxGeometry args={[0.9, 0.6, 0.9]} />
                      <meshStandardMaterial
                        color={isPedSelected ? '#38bdf8' : '#334155'}
                        emissive={isPedSelected ? '#0284c7' : '#000000'}
                        emissiveIntensity={isPedSelected ? 0.45 : 0}
                        roughness={0.9}
                      />
                    </mesh>
                  );
                })}
            </group>
          );
        })}

        {/* Purlins, girts, eave struts */}
        {showSecondary &&
          shellMode !== 'real' &&
          result.secondary_members_3d.map((sm, idx) => {
            const secId = `sec_${idx}`;
            const p0: [number, number, number] = [sm.start[0] * SCALE, sm.start[1] * SCALE, sm.start[2] * SCALE];
            const p1: [number, number, number] = [sm.end[0] * SCALE, sm.end[1] * SCALE, sm.end[2] * SCALE];
            const segLen = Math.hypot(p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]);
            const label =
              sm.kind === 'eave_strut'
                ? `Eave Strut #${idx + 1}`
                : sm.kind === 'purlin'
                  ? `Roof Purlin #${idx + 1}`
                  : `Wall Girt #${idx + 1}`;
            const spec =
              sm.kind === 'eave_strut'
                ? lat?.eave_strut_profile ?? 'SHS Eave Strut'
                : sm.kind === 'purlin'
                  ? 'Cold-Formed Z-Purlin'
                  : 'Cold-Formed Z/C Wall Girt';
            const spacingMm =
              sm.kind === 'purlin'
                ? model?.geometry.purlin_spacing_mm
                : sm.kind === 'girt'
                  ? model?.geometry.girt_spacing_mm
                  : undefined;
            return (
              <ClickableLineMember
                key={secId}
                start={p0}
                end={p1}
                color={sm.kind === 'eave_strut' ? '#38bdf8' : sm.kind === 'purlin' ? '#64748b' : '#475569'}
                lineWidth={sm.kind === 'eave_strut' ? 1.8 : 1.0}
                opacity={viewMode === 'solid' ? 0.85 : 0.42}
                hitRadius={0.08}
                selected={showProps && selectedObject?.id === secId}
                onClick={() =>
                  handleSelect({
                    id: secId,
                    name: label,
                    category: 'Secondary Steel',
                    status: 'INFO',
                    jumpTab: 'warehouse',
                    props: [
                      { label: 'Member Type', value: sm.kind.replace(/_/g, ' ') },
                      { label: 'Profile / Spec', value: spec },
                      { label: 'Bay Length', value: `${segLen.toFixed(2)} m` },
                      { label: 'Elevation', value: `+${(0.5 * (p0[1] + p1[1])).toFixed(2)} m` },
                      ...(spacingMm ? [{ label: 'Spacing', value: `${(spacingMm * SCALE).toFixed(2)} m` }] : []),
                      ...(sm.kind === 'eave_strut' && lat
                        ? [{ label: 'D/C Ratio', value: lat.eave_strut_ratio.toFixed(3) }]
                        : []),
                      ...(model ? [{ label: 'Design Code', value: model.meta.cold_formed_code }] : []),
                    ],
                  })
                }
              />
            );
          })}

        {/* 3D Warehouse Accessories (rendered in steel/cutaway modes; real shell renders upgraded doors/canopies/vent) */}
        {showBracing &&
          shellMode !== 'real' &&
          result.accessories?.boxes_3d.map((bx, idx) => {
            const accId = `acc_${idx}`;
            const isAccSelected = showProps && selectedObject?.id === accId;
            const colorMap = {
              opening: '#334155',
              canopy: '#0ea5e9',
              mezzanine: '#8b5cf6',
              crane_girder: '#f97316',
              monitor_vent: '#14b8a6',
            };
            const opMap = {
              opening: 0.72,
              canopy: 0.55,
              mezzanine: 0.42,
              crane_girder: 0.85,
              monitor_vent: 0.48,
            };
            const sx = bx.size[0] * SCALE;
            const sy = bx.size[1] * SCALE;
            const sz = bx.size[2] * SCALE;
            const extraProps: Array<{ label: string; value: string }> = [];
            if (bx.kind === 'crane_girder' && result.accessories) {
              extraProps.push({ label: 'Girder Profile', value: result.accessories.crane_girder_profile });
              if (model?.accessories_config) {
                extraProps.push({ label: 'Crane Capacity', value: `${model.accessories_config.crane_capacity_mt} MT` });
              }
            } else if (bx.kind === 'mezzanine' && result.accessories) {
              extraProps.push({ label: 'Deck Area', value: `${result.accessories.mezzanine_deck_area_m2.toFixed(1)} m²` });
              extraProps.push({ label: 'Beam Profile', value: result.accessories.mezzanine_beam_profile });
              if (model?.accessories_config) {
                extraProps.push({ label: 'Live Load', value: `${model.accessories_config.mezzanine_live_load_kpa} kPa` });
              }
            } else if (bx.kind === 'opening') {
              extraProps.push({ label: 'Opening Area', value: `${(Math.max(sx, sz) * sy).toFixed(1)} m² (deducted)` });
            } else if (bx.kind === 'canopy') {
              extraProps.push({ label: 'Plan Area', value: `${(sx * sz).toFixed(1)} m²` });
              extraProps.push({ label: 'Load Feed', value: 'Applied to eave node' });
            } else if (bx.kind === 'monitor_vent') {
              extraProps.push({ label: 'Est. Steel', value: `${(sz * 32).toFixed(0)} kg` });
            }
            return (
              <mesh
                key={accId}
                position={[bx.center[0] * SCALE, bx.center[1] * SCALE, bx.center[2] * SCALE]}
                onClick={(e) => {
                  if (!showProps) return;
                  e.stopPropagation();
                  handleSelect({
                    id: accId,
                    name: bx.label || bx.kind.replace(/_/g, ' '),
                    category: `Accessory · ${bx.kind.replace(/_/g, ' ')}`,
                    status: 'INFO',
                    jumpTab: 'pro',
                    props: [
                      { label: 'Size (W×H×L)', value: `${sx.toFixed(2)} × ${sy.toFixed(2)} × ${sz.toFixed(2)} m` },
                      { label: 'Center Elev.', value: `+${(bx.center[1] * SCALE).toFixed(2)} m` },
                      { label: 'Position Z', value: `${(bx.center[2] * SCALE).toFixed(2)} m` },
                      ...extraProps,
                    ],
                  });
                }}
              >
                <boxGeometry args={[sx, sy, sz]} />
                <meshStandardMaterial
                  color={isAccSelected ? '#38bdf8' : colorMap[bx.kind]}
                  emissive={isAccSelected ? '#0284c7' : '#000000'}
                  emissiveIntensity={isAccSelected ? 0.45 : 0}
                  transparent
                  opacity={isAccSelected ? Math.min(1, opMap[bx.kind] + 0.2) : opMap[bx.kind]}
                  roughness={0.5}
                  metalness={0.35}
                />
              </mesh>
            );
          })}

        {/* 3D Longitudinal X-Bracing Rods & Gable End-Wall Wind Columns */}
        {showBracing &&
          shellMode !== 'real' &&
          result.lateral?.members_3d.map((bm, idx) => {
            const brId = `br_${idx}`;
            const p0: [number, number, number] = [bm.start[0] * SCALE, bm.start[1] * SCALE, bm.start[2] * SCALE];
            const p1: [number, number, number] = [bm.end[0] * SCALE, bm.end[1] * SCALE, bm.end[2] * SCALE];
            const len = Math.hypot(p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]);
            const isTensionRod = Boolean(bm.tension_only);
            const activeState = bracingWindDir === 'neg_z' ? (bm.state_neg_z ?? bm.state) : bm.state;
            const activeForceKn = bracingWindDir === 'neg_z' ? (bm.axial_neg_z_kn ?? bm.axial_kn ?? 0) : (bm.axial_kn ?? 0);
            const isSlack = isTensionRod && activeState === 'slack';
            let name = bm.label || `Lateral Member #${idx + 1}`;
            let dc: number | undefined = bm.dc_ratio;
            const latProps: Array<{ label: string; value: string }> = [
              { label: 'Member Length', value: `${len.toFixed(2)} m` },
            ];
            if (bm.kind === 'wind_column' && lat) {
              name = bm.label || `Gable Wind Column #${idx + 1}`;
              dc = lat.wind_column_ratio;
              latProps.push(
                { label: 'Profile', value: lat.wind_column_profile },
                { label: 'Count / End', value: `${lat.wind_column_count_per_end}` },
                { label: '90° Wind Force', value: `${lat.longitudinal_wind_force_kn.toFixed(1)} kN` }
              );
            } else if (bm.kind === 'roof_x_brace' && lat) {
              name = bm.label || `Roof X-Bracing Rod #${idx + 1}`;
              dc = bm.dc_ratio ?? lat.roof_brace_ratio;
              latProps.push(
                { label: 'Solver State', value: isSlack ? 'SLACK (Deactivated)' : 'ACTIVE (Tension)' },
                { label: `Axial (${bracingWindDir === 'neg_z' ? 'WL-Z' : 'WL+Z'})`, value: `${activeForceKn.toFixed(2)} kN` },
                { label: 'Axial (+Z / -Z)', value: `${(bm.axial_kn ?? 0).toFixed(1)} / ${(bm.axial_neg_z_kn ?? 0).toFixed(1)} kN` },
                { label: 'Rod Diameter', value: `Ø${lat.roof_brace_rod_dia_mm.toFixed(0)} mm (tension-only)` },
                { label: 'Capacity', value: `${lat.roof_brace_capacity_kn.toFixed(1)} kN` }
              );
            } else if (bm.kind === 'wall_x_brace' && lat) {
              name = bm.label || `Wall X-Bracing Rod #${idx + 1}`;
              dc = bm.dc_ratio ?? lat.wall_brace_ratio;
              latProps.push(
                { label: 'Solver State', value: isSlack ? 'SLACK (Deactivated)' : 'ACTIVE (Tension)' },
                { label: `Axial (${bracingWindDir === 'neg_z' ? 'WL-Z' : 'WL+Z'})`, value: `${activeForceKn.toFixed(2)} kN` },
                { label: 'Axial (+Z / -Z)', value: `${(bm.axial_kn ?? 0).toFixed(1)} / ${(bm.axial_neg_z_kn ?? 0).toFixed(1)} kN` },
                { label: 'Rod Diameter', value: `Ø${lat.wall_brace_rod_dia_mm.toFixed(0)} mm (tension-only)` },
                { label: 'Capacity', value: `${lat.wall_brace_capacity_kn.toFixed(1)} kN` }
              );
            } else if (bm.kind === 'eave_strut' && lat) {
              name = bm.label || `Braced Eave Strut #${idx + 1}`;
              dc = lat.eave_strut_ratio;
              latProps.push({ label: 'Profile', value: lat.eave_strut_profile });
            } else if (bm.kind === 'end_rafter') {
              name = bm.label || `Gable End Rafter #${idx + 1}`;
            }
            const status = isSlack ? 'INFO' : dc !== undefined ? (dc <= 1.0 ? 'PASS' : 'FAIL') : 'INFO';
            const lineColor = isSlack
              ? '#64748b'
              : bm.kind === 'wind_column'
                ? '#10b981'
                : bm.kind === 'roof_x_brace'
                  ? '#22d3ee'
                  : '#f43f5e';
            return (
              <ClickableLineMember
                key={brId}
                start={p0}
                end={p1}
                color={lineColor}
                lineWidth={bm.kind === 'wind_column' ? 2.6 : isSlack ? 1.1 : 2.5}
                opacity={isSlack ? 0.45 : 0.96}
                dashed={isSlack}
                hitRadius={bm.kind === 'wind_column' ? 0.14 : 0.11}
                selected={showProps && selectedObject?.id === brId}
                onClick={() =>
                  handleSelect({
                    id: brId,
                    name,
                    category: isSlack ? 'Tension-Only Rod (Slack)' : 'Lateral Stability System',
                    status,
                    dc,
                    jumpTab: 'warehouse',
                    props: latProps,
                  })
                }
              />
            );
          })}

        {/* Diagram / Deflection Overlay on active frame */}
        {shellMode !== 'real' && (
          <DiagramOverlay
            result={result}
            viewMode={viewMode}
            caseName={selectedCase}
            zPosMm={activeFrameZ}
            animateDeflect={animateDeflect}
          />
        )}

        {/* Bolted 3D Steel Base Plates & Knee End-Plates on front frame (Steel / Cutaway mode) */}
        {shellMode !== 'real' &&
          result.connections &&
          result.nodes
            .filter((n) => n.role === 'eave_left' || n.role === 'eave_right' || n.support !== 'none')
            .map((n) => {
              const isBase = n.support !== 'none';
              return (
                <group key={`conn3d_${n.id}`} position={[n.x_mm * SCALE, n.y_mm * SCALE + (isBase ? 0.04 : 0), activeFrameZ * SCALE]}>
                  <mesh>
                    <boxGeometry args={isBase ? [0.58, 0.06, 0.58] : [0.22, 0.92, 0.36]} />
                    <meshStandardMaterial color="#f59e0b" metalness={0.75} roughness={0.28} />
                  </mesh>
                  {isBase &&
                    [-0.2, 0.2].map((bx) =>
                      [-0.2, 0.2].map((bz) => (
                        <mesh key={`${bx}_${bz}`} position={[bx, 0.06, bz]}>
                          <cylinderGeometry args={[0.025, 0.025, 0.09, 6]} />
                          <meshStandardMaterial color="#e2e8f0" metalness={0.85} roughness={0.2} />
                        </mesh>
                      ))
                    )}
                </group>
              );
            })}

        {/* Animated 3D Modal Vibration Mode Shape */}
        {activeModalMode && (
          <ModalModeOverlay result={result} nodeMap={nodeMap} mode={activeModalMode} zPosMm={activeFrameZ} />
        )}

        {/* Load Arrows on active front frame */}
        {showLoads &&
          shellMode !== 'real' &&
          result.load_arrows
            .filter((a) => (selectedCase.includes('WL') ? a.case_name === 'WL_0_CPI_POS' : a.case_name === 'LL'))
            .map((a, idx) => {
              const len = Math.max(1.2, Math.min(2.8, a.magnitude_kn_m * 0.28));
              const sx = a.start[0] * SCALE;
              const sy = a.start[1] * SCALE;
              const sz = activeFrameZ * SCALE;
              const tail: [number, number, number] = [sx - a.direction[0] * len, sy - a.direction[1] * len, sz];
              const head: [number, number, number] = [sx, sy, sz];
              const arrowColor = a.case_name.startsWith('WL') ? '#38bdf8' : '#fbbf24';
              return (
                <group key={`arr_${idx}`}>
                  <Line points={[tail, head]} color={arrowColor} lineWidth={2} />
                  <mesh position={head}>
                    <sphereGeometry args={[0.14, 8, 8]} />
                    <meshBasicMaterial color={arrowColor} />
                  </mesh>
                </group>
              );
            })}

        {/* Span & length labels */}
        <Text position={[centerX, -0.95, lenM + 1.8]} fontSize={0.95} color="#94a3b8" rotation={[-Math.PI / 2, 0, 0]}>
          {`SPAN ${spanM.toFixed(1)} m`}
        </Text>
        <Text position={[-2.2, -0.95, centerZ]} fontSize={0.95} color="#94a3b8" rotation={[-Math.PI / 2, 0, Math.PI / 2]}>
          {`LENGTH ${lenM.toFixed(1)} m (${zList.length} FRAMES)`}
        </Text>
      </group>

      <Grid
        position={[0, -0.6, 0]}
        args={[140, 140]}
        cellSize={2}
        cellThickness={0.5}
        cellColor="#1e293b"
        sectionSize={10}
        sectionThickness={1}
        sectionColor="#334155"
        fadeDistance={110}
      />
      <ContactShadows frames={1} resolution={256} position={[0, -0.59, 0]} opacity={0.35} scale={90} blur={2} far={25} />
      <OrbitControls makeDefault target={[0, 5, 0]} minDistance={8} maxDistance={140} maxPolarAngle={Math.PI * 0.495} />
    </>
  );
};

export const Viewport3D: React.FC = () => {
  const {
    viewMode,
    setViewMode,
    showSecondary,
    setShowSecondary,
    showBracing,
    setShowBracing,
    bracingWindDir,
    setBracingWindDir,
    showLoads,
    setShowLoads,
    selectedCase,
    setSelectedCase,
    selectedObject,
    setSelectedObject,
    setSelectedStationId,
    setActiveTab,
    viewResetCounter,
    model,
    result,
  } = useAppStore();
  const [shellMode, setShellMode] = useState<ShellMode>('real');
  const [showProps, setShowProps] = useState<boolean>(false);
  const [showWalls, setShowWalls] = useState<boolean>(false);
  const [animateDeflect, setAnimateDeflect] = useState<boolean>(true);
  const [camReq, setCamReq] = useState<{ preset: CameraPreset; seq: number }>({ preset: 'iso', seq: 0 });

  useEffect(() => {
    setShellMode('real');
    setShowProps(false);
    setShowWalls(false);
    setAnimateDeflect(true);
    setCamReq({ preset: 'iso', seq: 0 });
  }, [viewResetCounter]);

  const spanM = model ? model.geometry.span_mm * 0.001 : 24;
  const lenM = model ? model.geometry.bay_spacings_mm.reduce((acc, b) => acc + b, 0) * 0.001 : 45;
  const eaveM = model ? Math.max(model.geometry.eave_height_left_mm, model.geometry.eave_height_right_mm) * 0.001 : 8.5;

  const modes: { id: ViewMode; label: string }[] = [
    { id: 'solid', label: 'Solid' },
    { id: 'utilization', label: 'D/C Map' },
    { id: 'bmd', label: 'BMD' },
    { id: 'sfd', label: 'SFD' },
    { id: 'axial', label: 'Axial' },
    { id: 'deflection', label: 'Deflect' },
  ];

  return (
    <div className="relative flex-1 bg-slate-950 overflow-hidden">
      <Canvas
        camera={{ position: [34, 18, 44], fov: 42, near: 0.1, far: 500 }}
        onPointerMissed={() => {
          if (showProps) setSelectedObject(null);
        }}
      >
        <SnapshotBridge viewResetCounter={viewResetCounter} camReq={camReq} spanM={spanM} lenM={lenM} eaveM={eaveM} />
        <SceneContent shellMode={shellMode} showProps={showProps} showWalls={showWalls} animateDeflect={animateDeflect} />
      </Canvas>

      {/* Top floating toolbar */}
      <div className="absolute top-3 left-3 right-3 flex flex-wrap items-center justify-between gap-2 pointer-events-none">
        <div className="flex items-center gap-1 bg-slate-900/90 backdrop-blur border border-slate-700/80 rounded-lg p-1 pointer-events-auto shadow-lg">
          {modes.map((m) => (
            <button
              key={m.id}
              onClick={() => {
                setViewMode(m.id);
                if (m.id !== 'solid' && shellMode !== 'off') setShellMode('off');
              }}
              className={`px-2.5 py-1 text-xs font-medium rounded-md transition ${
                viewMode === m.id
                  ? 'bg-sky-500 text-slate-950'
                  : 'text-slate-300 hover:bg-slate-800 hover:text-white'
              }`}
            >
              {m.label}
            </button>
          ))}
          <div className="w-px h-4 bg-slate-700 mx-0.5" />
          <button
            onClick={() => {
              const next = !showProps;
              setShowProps(next);
              if (!next) setSelectedObject(null);
            }}
            className={`px-2.5 py-1 text-xs font-medium rounded-md transition ${
              showProps
                ? 'bg-emerald-500 text-slate-950 font-semibold'
                : 'text-slate-300 hover:bg-slate-800 hover:text-white'
            }`}
            title="Toggle component info & properties on click"
          >
            Show Prop
          </button>
        </div>

        <div className="flex items-center gap-1.5 bg-slate-900/90 backdrop-blur border border-slate-700/80 rounded-lg px-2 py-1 pointer-events-auto shadow-lg">
          <div className="flex items-center rounded bg-slate-800 p-0.5 text-[11px] font-medium">
            {([
              ['real', 'Real 3D'],
              ['cutaway', 'Cutaway'],
              ['off', 'Steel'],
            ] as Array<[ShellMode, string]>).map(([id, lbl]) => (
              <button
                key={id}
                onClick={() => {
                setShellMode(id);
                if (id === 'real') setViewMode('solid');
              }}
                className={`px-2 py-0.5 rounded transition ${
                  shellMode === id ? 'bg-sky-500 text-slate-950 font-semibold' : 'text-slate-300 hover:text-white'
                }`}
              >
                {lbl}
              </button>
            ))}
          </div>
          <button
            onClick={() => setShowWalls(!showWalls)}
            className={`text-xs px-2 py-0.5 rounded ${showWalls ? 'bg-slate-700 text-emerald-300' : 'text-slate-400'}`}
            title="Show or hide front & back gable end walls"
          >
            End Walls
          </button>
          <button
            onClick={() => setShowSecondary(!showSecondary)}
            className={`text-xs px-2 py-0.5 rounded ${showSecondary ? 'bg-slate-700 text-sky-300' : 'text-slate-400'}`}
          >
            Purlins/Girts
          </button>
          <button
            onClick={() => setShowBracing(!showBracing)}
            className={`text-xs px-2 py-0.5 rounded ${showBracing ? 'bg-slate-700 text-cyan-300' : 'text-slate-400'}`}
          >
            Bracing
          </button>
          {showBracing && (
            <button
              onClick={() => setBracingWindDir(bracingWindDir === 'pos_z' ? 'neg_z' : 'pos_z')}
              title="Toggle longitudinal wind direction (+Z / -Z) to inspect active vs slack tension-only X-bracing rods"
              className="text-[11px] px-1.5 py-0.5 rounded bg-slate-800 border border-cyan-500/40 text-cyan-300 font-mono hover:bg-slate-700"
            >
              {bracingWindDir === 'pos_z' ? 'WL+Z' : 'WL-Z'}
            </button>
          )}
          <button
            onClick={() => setShowLoads(!showLoads)}
            className={`text-xs px-2 py-0.5 rounded ${showLoads ? 'bg-slate-700 text-amber-300' : 'text-slate-400'}`}
          >
            Loads
          </button>
          {result && (
            <select
              value={selectedCase}
              onChange={(e) => setSelectedCase(e.target.value)}
              className="bg-slate-800 text-xs text-slate-200 border border-slate-600 rounded px-2 py-1 focus:outline-none focus:border-sky-500 max-w-[200px]"
            >
              {result.load_cases.map((c) => (
                <option key={c.name} value={c.name}>
                  {c.name}
                </option>
              ))}
            </select>
          )}
        </div>
      </div>

      {/* Legend */}
      {viewMode === 'utilization' && shellMode !== 'real' && (
        <div className="absolute bottom-3 left-3 bg-slate-900/85 backdrop-blur border border-slate-700/70 rounded-md px-3 py-1.5 text-[11px] flex items-center gap-3">
          <span className="text-slate-400 font-medium">IS 800 D/C:</span>
          <span className="flex items-center gap-1"><i className="w-2.5 h-2.5 rounded-sm bg-emerald-500 inline-block" /> ≤0.65</span>
          <span className="flex items-center gap-1"><i className="w-2.5 h-2.5 rounded-sm bg-lime-500 inline-block" /> ≤0.85</span>
          <span className="flex items-center gap-1"><i className="w-2.5 h-2.5 rounded-sm bg-amber-500 inline-block" /> ≤1.00</span>
          <span className="flex items-center gap-1"><i className="w-2.5 h-2.5 rounded-sm bg-red-500 inline-block" /> &gt;1.00</span>
        </div>
      )}

      {/* Diagram Peak-Value & Quick Gravity/Wind Bar */}
      {result &&
        shellMode !== 'real' &&
        (viewMode === 'bmd' || viewMode === 'sfd' || viewMode === 'axial' || viewMode === 'deflection') &&
        (() => {
          const lcr = result.load_cases.find((c) => c.name === selectedCase) || result.load_cases[0];
          if (!lcr) return null;
          const gravityCase =
            result.load_cases.find((c) => c.name === '1.5(DL+CL+LL)')?.name ||
            result.load_cases.find((c) => c.name.includes('DL+CL+LL') || c.name.includes('DL+LL'))?.name ||
            result.load_cases[0]?.name;
          const windCase =
            result.load_cases.find((c) => c.name === 'WL_0_CPI_POS')?.name ||
            result.load_cases.find((c) => c.name.includes('WL'))?.name;

          let color = '#f59e0b';
          let label = 'BMD (Bending Moment)';
          let summary = '';

          if (viewMode === 'bmd') {
            let maxM = 0;
            for (const se of result.sub_elements) {
              const ef = lcr.element_forces[se.id];
              if (!ef) continue;
              maxM = Math.max(maxM, Math.abs(ef.m_start), Math.abs(ef.m_mid), Math.abs(ef.m_end));
            }
            summary = `Max |M| = ${(maxM / 1e6).toFixed(1)} kN·m`;
          } else if (viewMode === 'sfd') {
            color = '#22d3ee';
            label = 'SFD (Shear Force)';
            let maxV = 0;
            for (const se of result.sub_elements) {
              const ef = lcr.element_forces[se.id];
              if (!ef) continue;
              maxV = Math.max(maxV, Math.abs(ef.v_start), Math.abs(ef.v_mid), Math.abs(ef.v_end));
            }
            summary = `Max |V| = ${(maxV / 1e3).toFixed(1)} kN`;
          } else if (viewMode === 'axial') {
            color = '#a78bfa';
            label = 'Axial Force';
            let maxComp = 0;
            let maxTens = 0;
            for (const se of result.sub_elements) {
              const ef = lcr.element_forces[se.id];
              if (!ef) continue;
              for (const n of [ef.n_start, ef.n_mid, ef.n_end]) {
                if (n < 0) maxComp = Math.max(maxComp, -n);
                else maxTens = Math.max(maxTens, n);
              }
            }
            summary = `Comp ${(maxComp / 1e3).toFixed(1)} kN · Tens ${(maxTens / 1e3).toFixed(1)} kN`;
          } else {
            color = '#38bdf8';
            label = 'Deflected Shape (exaggerated)';
            let maxD = 0;
            for (const d of Object.values(lcr.nodal_displacements)) {
              maxD = Math.max(maxD, Math.hypot(d[0], d[1]));
            }
            summary = `Max Disp = ${maxD.toFixed(1)} mm`;
          }

          return (
            <div className="absolute bottom-3 left-3 bg-slate-900/90 backdrop-blur border border-slate-700/80 rounded-md px-3 py-1.5 text-[11px] flex flex-wrap items-center gap-2.5 shadow-lg">
              <span className="flex items-center gap-1.5 font-semibold text-white">
                <i className="w-2.5 h-2.5 rounded-sm inline-block" style={{ backgroundColor: color }} />
                {label}
              </span>
              <span className="text-slate-300 font-mono">{summary}</span>
              <span className="text-slate-500">({lcr.name})</span>
              {gravityCase && (
                <button
                  onClick={() => setSelectedCase(gravityCase)}
                  className={`px-1.5 py-0.5 rounded border text-[10px] font-medium transition ${
                    selectedCase === gravityCase
                      ? 'bg-amber-500/20 border-amber-500/50 text-amber-300'
                      : 'bg-slate-800 border-slate-700 text-slate-300 hover:text-white'
                  }`}
                >
                  Gravity
                </button>
              )}
              {windCase && (
                <button
                  onClick={() => setSelectedCase(windCase)}
                  className={`px-1.5 py-0.5 rounded border text-[10px] font-medium transition ${
                    selectedCase === windCase
                      ? 'bg-sky-500/20 border-sky-500/50 text-sky-300'
                      : 'bg-slate-800 border-slate-700 text-slate-300 hover:text-white'
                  }`}
                >
                  Wind
                </button>
              )}
              {viewMode === 'deflection' && (
                <button
                  onClick={() => setAnimateDeflect((a) => !a)}
                  className={`px-1.5 py-0.5 rounded border text-[10px] font-medium transition ${
                    animateDeflect
                      ? 'bg-emerald-500/20 border-emerald-500/50 text-emerald-300'
                      : 'bg-slate-800 border-slate-700 text-slate-300 hover:text-white'
                  }`}
                >
                  {animateDeflect ? 'Pause Sway' : 'Animate'}
                </button>
              )}
            </div>
          );
        })()}
      {/* Floating Property Inspector Card */}
      {showProps && selectedObject && (
        <PropertyCard
          obj={selectedObject}
          onClose={() => setSelectedObject(null)}
          onJump={(tab, stationId) => {
            if (stationId) setSelectedStationId(stationId);
            setActiveTab(tab);
          }}
        />
      )}

      {/* Compact camera viewpoint switcher */}
      <div className="absolute bottom-3 left-1/2 -translate-x-1/2 flex items-center gap-0.5 bg-slate-900/85 backdrop-blur border border-slate-700/70 rounded-lg px-1 py-1 text-[10px] font-medium shadow-lg">
        {CAMERA_PRESETS.map((cp) => (
          <button
            key={cp.id}
            onClick={() => setCamReq((prev) => ({ preset: cp.id, seq: prev.seq + 1 }))}
            title={cp.title}
            className={`px-2 py-0.5 rounded transition ${
              camReq.preset === cp.id
                ? 'bg-sky-500/25 text-sky-300 border border-sky-500/40'
                : 'text-slate-300 hover:bg-slate-800 hover:text-white border border-transparent'
            }`}
          >
            {cp.label}
          </button>
        ))}
      </div>

      {showProps && (
        <div className="absolute bottom-3 right-3 text-[11px] text-slate-400 bg-slate-900/70 px-2.5 py-1 rounded border border-slate-800">
          Click any component in 3D to view properties
        </div>
      )}
    </div>
  );
};
