import React, { useEffect, useMemo } from 'react';
import * as THREE from 'three';
import type { SubElement } from '../../types';

export const SCALE = 0.001; // mm -> meters for Three.js

export function ratioColor(ratio: number): string {
  if (ratio <= 0.65) return '#10b981'; // emerald-500
  if (ratio <= 0.85) return '#84cc16'; // lime-500
  if (ratio <= 1.0) return '#f59e0b';  // amber-500
  return '#ef4444';                    // red-500
}

/** Build a true 3D tapered I-section BufferGeometry in local frame (X along segment, Y depth, Z width). */
export function buildTaperedIGeometry(se: SubElement): THREE.BufferGeometry {
  const L = se.length_mm * SCALE;
  const d0 = se.d_start_mm * SCALE;
  const d1 = se.d_end_mm * SCALE;
  const tw = Math.max(se.tw_mm * SCALE, 0.015);
  const bfT = se.bf_top_mm * SCALE;
  const tfT = Math.max(se.tf_top_mm * SCALE, 0.015);
  const bfB = se.bf_bot_mm * SCALE;
  const tfB = Math.max(se.tf_bot_mm * SCALE, 0.015);

  const positions: number[] = [];
  const pushBoxTapered = (
    y0Bot: number, y0Top: number,
    y1Bot: number, y1Top: number,
    width: number
  ) => {
    const hz = width * 0.5;
    const v = [
      [0, y0Bot, -hz], [0, y0Top, -hz], [0, y0Top, hz], [0, y0Bot, hz],
      [L, y1Bot, -hz], [L, y1Top, -hz], [L, y1Top, hz], [L, y1Bot, hz],
    ];
    const quads = [
      [0, 1, 2, 3],
      [7, 6, 5, 4],
      [0, 4, 5, 1],
      [2, 6, 7, 3],
      [1, 5, 6, 2],
      [4, 0, 3, 7],
    ];
    for (const [a, b, c, d] of quads) {
      positions.push(...v[a], ...v[b], ...v[c], ...v[a], ...v[c], ...v[d]);
    }
  };

  pushBoxTapered(-d0 * 0.5, d0 * 0.5, -d1 * 0.5, d1 * 0.5, tw);
  pushBoxTapered(d0 * 0.5, d0 * 0.5 + tfT, d1 * 0.5, d1 * 0.5 + tfT, bfT);
  pushBoxTapered(-d0 * 0.5 - tfB, -d0 * 0.5, -d1 * 0.5 - tfB, -d1 * 0.5, bfB);

  const geom = new THREE.BufferGeometry();
  geom.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3));
  geom.computeVertexNormals();
  return geom;
}

export const TaperedSubMesh: React.FC<{
  se: SubElement;
  x0: number;
  y0: number;
  z: number;
  color: string;
  opacity?: number;
  emissive?: string;
  onClick?: () => void;
}> = ({ se, x0, y0, z, color, opacity = 1, emissive = '#000000', onClick }) => {
  const geom = useMemo(
    () => buildTaperedIGeometry(se),
    [se.length_mm, se.d_start_mm, se.d_end_mm, se.tw_mm, se.bf_top_mm, se.tf_top_mm, se.bf_bot_mm, se.tf_bot_mm]
  );

  useEffect(() => {
    return () => {
      geom.dispose();
    };
  }, [geom]);

  return (
    <mesh
      geometry={geom}
      position={[x0 * SCALE, y0 * SCALE, z * SCALE]}
      rotation={[0, 0, se.angle_rad]}
      onClick={(e) => {
        if (onClick) {
          e.stopPropagation();
          onClick();
        }
      }}
    >
      <meshStandardMaterial
        color={color}
        metalness={0.55}
        roughness={0.38}
        transparent={opacity < 1}
        opacity={opacity}
        emissive={emissive}
        emissiveIntensity={emissive === '#000000' ? 0 : 0.45}
      />
    </mesh>
  );
};
