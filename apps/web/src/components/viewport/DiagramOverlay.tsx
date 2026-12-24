import React, { useMemo, useRef } from 'react';
import { useFrame } from '@react-three/fiber';
import { Billboard, Line, Text } from '@react-three/drei';
import * as THREE from 'three';
import type { AnalysisResult, ViewMode } from '../../types';
import { SCALE } from './TaperedSubMesh';

const AnimatedDeflectionOverlay: React.FC<{
  result: AnalysisResult;
  nodeMap: Map<string, { x_mm: number; y_mm: number; support: string }>;
  displacements: Record<string, [number, number, number]>;
  z: number;
  exag: number;
  animate: boolean;
}> = ({ result, nodeMap, displacements, z, exag, animate }) => {
  const geomRef = useRef<THREE.BufferGeometry>(null);

  const initialPos = useMemo(() => {
    const arr = new Float32Array(result.sub_elements.length * 6);
    result.sub_elements.forEach((se, i) => {
      const n0 = nodeMap.get(se.start_node)!;
      const n1 = nodeMap.get(se.end_node)!;
      const d0 = displacements[se.start_node] || [0, 0, 0];
      const d1 = displacements[se.end_node] || [0, 0, 0];
      arr[i * 6 + 0] = (n0.x_mm + d0[0] * exag) * SCALE;
      arr[i * 6 + 1] = (n0.y_mm + d0[1] * exag) * SCALE;
      arr[i * 6 + 2] = z;
      arr[i * 6 + 3] = (n1.x_mm + d1[0] * exag) * SCALE;
      arr[i * 6 + 4] = (n1.y_mm + d1[1] * exag) * SCALE;
      arr[i * 6 + 5] = z;
    });
    return arr;
  }, [result.sub_elements, nodeMap, displacements, z, exag]);

  const peakInfo = useMemo(() => {
    let maxD = 0;
    let bestPos: [number, number, number] = [0, 0, z];
    for (const n of result.nodes) {
      const d = displacements[n.id] || [0, 0, 0];
      const mag = Math.hypot(d[0], d[1]);
      if (mag > maxD) {
        maxD = mag;
        bestPos = [(n.x_mm + d[0] * exag) * SCALE, (n.y_mm + d[1] * exag) * SCALE + 0.75, z + 0.25];
      }
    }
    return { maxD, bestPos };
  }, [result.nodes, displacements, exag, z]);

  useFrame(({ clock }) => {
    const geom = geomRef.current;
    if (!geom) return;
    const pos = geom.attributes.position as THREE.BufferAttribute;
    const arr = pos.array as Float32Array;
    const factor = animate ? Math.abs(Math.sin(clock.elapsedTime * 1.6)) : 1.0;
    for (let i = 0; i < result.sub_elements.length; i++) {
      const se = result.sub_elements[i];
      const n0 = nodeMap.get(se.start_node)!;
      const n1 = nodeMap.get(se.end_node)!;
      const d0 = displacements[se.start_node] || [0, 0, 0];
      const d1 = displacements[se.end_node] || [0, 0, 0];
      arr[i * 6 + 0] = (n0.x_mm + d0[0] * exag * factor) * SCALE;
      arr[i * 6 + 1] = (n0.y_mm + d0[1] * exag * factor) * SCALE;
      arr[i * 6 + 2] = z;
      arr[i * 6 + 3] = (n1.x_mm + d1[0] * exag * factor) * SCALE;
      arr[i * 6 + 4] = (n1.y_mm + d1[1] * exag * factor) * SCALE;
      arr[i * 6 + 5] = z;
    }
    pos.needsUpdate = true;
  });

  return (
    <group>
      <lineSegments>
        <bufferGeometry ref={geomRef}>
          <bufferAttribute attach="attributes-position" args={[initialPos, 3]} />
        </bufferGeometry>
        <lineBasicMaterial color="#38bdf8" linewidth={2} />
      </lineSegments>
      {peakInfo.maxD > 0.01 && (
        <Billboard position={peakInfo.bestPos}>
          <Text fontSize={0.58} color="#e0f2fe" outlineWidth={0.07} outlineColor="#020617" anchorX="center" anchorY="middle">
            {`δmax = ${peakInfo.maxD.toFixed(1)} mm`}
          </Text>
        </Billboard>
      )}
    </group>
  );
};

export const DiagramOverlay: React.FC<{
  result: AnalysisResult;
  viewMode: ViewMode;
  caseName: string;
  zPosMm: number;
  animateDeflect: boolean;
}> = ({ result, viewMode, caseName, zPosMm, animateDeflect }) => {
  if (viewMode !== 'bmd' && viewMode !== 'sfd' && viewMode !== 'axial' && viewMode !== 'deflection') {
    return null;
  }

  const lcr = result.load_cases.find((c) => c.name === caseName) || result.load_cases[0];
  if (!lcr) return null;

  const nodeMap = new Map(result.nodes.map((n) => [n.id, n]));
  const z = zPosMm * SCALE;

  if (viewMode === 'deflection') {
    let maxD = 1e-6;
    for (const d of Object.values(lcr.nodal_displacements)) {
      maxD = Math.max(maxD, Math.hypot(d[0], d[1]));
    }
    const exag = 1.8 / (maxD * SCALE);
    return (
      <AnimatedDeflectionOverlay
        result={result}
        nodeMap={nodeMap}
        displacements={lcr.nodal_displacements}
        z={z}
        exag={exag}
        animate={animateDeflect}
      />
    );
  }

  const keyStart = viewMode === 'bmd' ? 'm_start' : viewMode === 'sfd' ? 'v_start' : 'n_start';
  const keyMid = viewMode === 'bmd' ? 'm_mid' : viewMode === 'sfd' ? 'v_mid' : 'n_mid';
  const keyEnd = viewMode === 'bmd' ? 'm_end' : viewMode === 'sfd' ? 'v_end' : 'n_end';

  let maxVal = 1e-6;
  for (const se of result.sub_elements) {
    const ef = lcr.element_forces[se.id];
    if (!ef) continue;
    maxVal = Math.max(maxVal, Math.abs(ef[keyStart]), Math.abs(ef[keyMid]), Math.abs(ef[keyEnd]));
  }
  const amp = 2.6 / maxVal;
  const strokeColor = viewMode === 'bmd' ? '#f59e0b' : viewMode === 'sfd' ? '#22d3ee' : '#a78bfa';

  let peakAbs = -1;
  let peakPos: [number, number, number] = [0, 0, z];
  let peakLabel = '';
  let peakTens = 0;
  let peakTensPos: [number, number, number] = [0, 0, z];

  const curves = result.sub_elements.map((se) => {
    const ef = lcr.element_forces[se.id];
    const n0 = nodeMap.get(se.start_node)!;
    const n1 = nodeMap.get(se.end_node)!;
    const nx = -Math.sin(se.angle_rad);
    const ny = Math.cos(se.angle_rad);

    const r0 = ef[keyStart];
    const rm = ef[keyMid];
    const r1 = ef[keyEnd];

    const p0: [number, number, number] = [n0.x_mm * SCALE, n0.y_mm * SCALE, z];
    const pm: [number, number, number] = [0.5 * (n0.x_mm + n1.x_mm) * SCALE, 0.5 * (n0.y_mm + n1.y_mm) * SCALE, z];
    const p1: [number, number, number] = [n1.x_mm * SCALE, n1.y_mm * SCALE, z];

    const q0: [number, number, number] = [p0[0] + nx * r0 * amp, p0[1] + ny * r0 * amp, z];
    const qm: [number, number, number] = [pm[0] + nx * rm * amp, pm[1] + ny * rm * amp, z];
    const q1: [number, number, number] = [p1[0] + nx * r1 * amp, p1[1] + ny * r1 * amp, z];

    for (const [val, pt] of [
      [r0, q0],
      [rm, qm],
      [r1, q1],
    ] as Array<[number, [number, number, number]]>) {
      if (Math.abs(val) > peakAbs) {
        peakAbs = Math.abs(val);
        peakPos = [pt[0] + nx * 0.45, pt[1] + ny * 0.45 + 0.35, z + 0.35];
        if (viewMode === 'bmd') peakLabel = `${(Math.abs(val) / 1e6).toFixed(1)} kN·m`;
        else if (viewMode === 'sfd') peakLabel = `${(Math.abs(val) / 1e3).toFixed(1)} kN`;
        else peakLabel = `${(val / 1e3).toFixed(1)} kN`;
      }
      if (viewMode === 'axial' && val > peakTens) {
        peakTens = val;
        peakTensPos = [pt[0] + nx * 0.45, pt[1] + ny * 0.45 + 0.35, z + 0.35];
      }
    }

    return { id: se.id, p0, p1, q0, qm, q1 };
  });

  const labelColor = viewMode === 'bmd' ? '#fef3c7' : viewMode === 'sfd' ? '#cffafe' : '#ede9fe';

  return (
    <group>
      {curves.map((cv) => (
        <group key={`diag_${cv.id}`}>
          <Line points={[cv.q0, cv.qm, cv.q1]} color={strokeColor} lineWidth={2.5} />
          <Line points={[cv.p0, cv.q0]} color={strokeColor} lineWidth={0.8} transparent opacity={0.45} />
          <Line points={[cv.p1, cv.q1]} color={strokeColor} lineWidth={0.8} transparent opacity={0.45} />
        </group>
      ))}
      {peakLabel && (
        <Billboard position={peakPos}>
          <Text fontSize={0.58} color={labelColor} outlineWidth={0.07} outlineColor="#020617" anchorX="center" anchorY="middle">
            {peakLabel}
          </Text>
        </Billboard>
      )}
      {viewMode === 'axial' && peakTens / 1e3 > 1.0 && peakAbs !== peakTens && (
        <Billboard position={peakTensPos}>
          <Text fontSize={0.52} color="#a7f3d0" outlineWidth={0.07} outlineColor="#020617" anchorX="center" anchorY="middle">
            {`+${(peakTens / 1e3).toFixed(1)} kN (T)`}
          </Text>
        </Billboard>
      )}
    </group>
  );
};
