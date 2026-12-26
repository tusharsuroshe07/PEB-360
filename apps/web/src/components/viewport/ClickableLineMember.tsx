import React, { useMemo } from 'react';
import { Line } from '@react-three/drei';
import * as THREE from 'three';

const UNIT_CYLINDER = new THREE.CylinderGeometry(1, 1, 1, 6);
const UP_VEC = new THREE.Vector3(0, 1, 0);

export const ClickableLineMember: React.FC<{
  start: [number, number, number];
  end: [number, number, number];
  color: string;
  lineWidth: number;
  opacity?: number;
  dashed?: boolean;
  hitRadius?: number;
  selected?: boolean;
  onClick: () => void;
}> = ({ start, end, color, lineWidth, opacity = 1, dashed = false, hitRadius = 0.09, selected = false, onClick }) => {
  const { midpoint, quaternion, length } = useMemo(() => {
    const a = new THREE.Vector3(...start);
    const b = new THREE.Vector3(...end);
    const dir = new THREE.Vector3().subVectors(b, a);
    const len = Math.max(dir.length(), 1e-4);
    const mid = new THREE.Vector3().addVectors(a, b).multiplyScalar(0.5);
    const quat = new THREE.Quaternion().setFromUnitVectors(UP_VEC, dir.clone().normalize());
    return { midpoint: mid, quaternion: quat, length: len };
  }, [start[0], start[1], start[2], end[0], end[1], end[2]]);

  return (
    <group>
      <Line
        points={[start, end]}
        color={selected ? '#38bdf8' : color}
        lineWidth={selected ? Math.max(lineWidth * 2, 3.2) : lineWidth}
        dashed={dashed}
        dashSize={0.55}
        gapSize={0.38}
        transparent
        opacity={selected ? 1 : opacity}
      />
      <mesh
        geometry={UNIT_CYLINDER}
        position={midpoint}
        quaternion={quaternion}
        scale={[hitRadius, length, hitRadius]}
        onClick={(e) => {
          e.stopPropagation();
          onClick();
        }}
      >
        <meshBasicMaterial transparent opacity={0} depthWrite={false} />
      </mesh>
    </group>
  );
};
