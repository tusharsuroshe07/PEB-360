import React, { useMemo, useRef } from 'react';
import { useFrame } from '@react-three/fiber';
import { Billboard, Text } from '@react-three/drei';
import * as THREE from 'three';
import type { AnalysisResult, ModalModeResult } from '../../types';
import { SCALE } from './TaperedSubMesh';

export const ModalModeOverlay: React.FC<{
  result: AnalysisResult;
  nodeMap: Map<string, { x_mm: number; y_mm: number; support: string }>;
  mode: ModalModeResult;
  zPosMm: number;
}> = ({ result, nodeMap, mode, zPosMm }) => {
  const geomRef = useRef<THREE.BufferGeometry>(null);
  const z = zPosMm * SCALE;
  const ampM = 2.0; // peak visual oscillation amplitude in meters

  const initialPos = useMemo(() => {
    const arr = new Float32Array(result.sub_elements.length * 6);
    result.sub_elements.forEach((se, i) => {
      const n0 = nodeMap.get(se.start_node)!;
      const n1 = nodeMap.get(se.end_node)!;
      arr[i * 6 + 0] = n0.x_mm * SCALE;
      arr[i * 6 + 1] = n0.y_mm * SCALE;
      arr[i * 6 + 2] = z;
      arr[i * 6 + 3] = n1.x_mm * SCALE;
      arr[i * 6 + 4] = n1.y_mm * SCALE;
      arr[i * 6 + 5] = z;
    });
    return arr;
  }, [result.sub_elements, nodeMap, z]);

  const labelPos = useMemo<[number, number, number]>(() => {
    const maxX = Math.max(...result.nodes.map((n) => n.x_mm)) * SCALE;
    const maxY = Math.max(...result.nodes.map((n) => n.y_mm)) * SCALE;
    return [maxX * 0.5, maxY + 2.4, z + 0.4];
  }, [result.nodes, z]);

  useFrame(({ clock }) => {
    const geom = geomRef.current;
    if (!geom) return;
    const pos = geom.attributes.position as THREE.BufferAttribute;
    const arr = pos.array as Float32Array;
    // Scale visual frequency slightly by mode number while keeping readable speed
    const visOmega = 2.4 + Math.min(mode.mode_number - 1, 4) * 0.9;
    const osc = Math.sin(clock.elapsedTime * visOmega) * ampM;
    for (let i = 0; i < result.sub_elements.length; i++) {
      const se = result.sub_elements[i];
      const n0 = nodeMap.get(se.start_node)!;
      const n1 = nodeMap.get(se.end_node)!;
      const s0 = mode.mode_shape[se.start_node] || [0, 0];
      const s1 = mode.mode_shape[se.end_node] || [0, 0];
      arr[i * 6 + 0] = n0.x_mm * SCALE + s0[0] * osc;
      arr[i * 6 + 1] = n0.y_mm * SCALE + s0[1] * osc;
      arr[i * 6 + 2] = z;
      arr[i * 6 + 3] = n1.x_mm * SCALE + s1[0] * osc;
      arr[i * 6 + 4] = n1.y_mm * SCALE + s1[1] * osc;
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
        <lineBasicMaterial color="#e879f9" linewidth={3} />
      </lineSegments>
      <Billboard position={labelPos}>
        <Text fontSize={0.62} color="#f5d0fe" outlineWidth={0.08} outlineColor="#020617" anchorX="center" anchorY="middle">
          {`Mode ${mode.mode_number} · T=${mode.period_sec.toFixed(3)}s · f=${mode.frequency_hz.toFixed(2)}Hz`}
        </Text>
      </Billboard>
    </group>
  );
};
