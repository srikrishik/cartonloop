import { useEffect, useMemo, useRef, useState } from 'react';
import { Canvas, useThree } from '@react-three/fiber';
import { Edges } from '@react-three/drei/core/Edges.js';
import { OrbitControls } from '@react-three/drei/core/OrbitControls.js';
import { Html } from '@react-three/drei/web/Html.js';
import { sceneCarton, scenePlacement } from './geometry.js';

export default function PackingScene({
  packed, visible, selected, colors, labels, showClearance, cameraAction, selectStep, onUnavailable,
}) {
  const [ready, setReady] = useState(false);
  const model = useMemo(() => sceneCarton(packed.carton), [packed.carton]);
  const [cx, cy, cz] = model.box.center;
  const unavailable = useRef(onUnavailable);
  unavailable.current = onUnavailable;
  return <div className="packing-canvas" role="img" aria-label="Interactive 3D packing layout" data-webgl-ready={ready || undefined}>
    <Canvas dpr={[1, 1.75]} frameloop="demand" camera={{ position: [cx + 5.5, cy + 4, cz + 6], fov: 42 }}
      gl={{ antialias: true, alpha: false }} onCreated={() => setReady(true)}>
      <color attach="background" args={['#102821']} />
      <ambientLight intensity={1.05} />
      <directionalLight position={[5, 8, 4]} intensity={2} />
      <directionalLight position={[-3, 2, -4]} color="#8bc9b5" intensity={0.8} />
      <gridHelper args={[10, 20, '#335f51', '#1c4236']} position={[cx, -0.012, cz]} />
      <ContextMonitor unavailable={unavailable} />
      <CameraRig center={model.box.center} action={cameraAction} />
      <mesh position={model.box.center} raycast={() => null}>
        <boxGeometry args={model.box.size} />
        <meshBasicMaterial visible={false} />
        <Edges color="#c3e5cf" />
      </mesh>
      {visible.map((placement, index) => {
        const { product, clearance } = scenePlacement(placement, model.scale);
        const active = selected?.item_id === placement.item_id;
        const color = colors[placement.product_sku];
        return <group key={placement.item_id}>
          <mesh position={product.center} onClick={(event) => {
            event.stopPropagation();
            selectStep(index + 1);
          }}>
            <boxGeometry args={product.size} />
            <meshStandardMaterial color={color} roughness={0.55} emissive={color} emissiveIntensity={active ? 0.22 : 0.04} />
            <Edges color={active ? '#f5f9dd' : '#274439'} />
          </mesh>
          {clearance && showClearance && <mesh position={clearance.center} raycast={() => null}>
            <boxGeometry args={clearance.size} />
            <meshBasicMaterial color="#edbe74" transparent opacity={0.13} depthWrite={false} />
            <Edges color="#f7c16b" />
          </mesh>}
          {active && <Html center position={[
            product.center[0], product.center[1] + product.size[1] / 2 + 0.16, product.center[2],
          ]} style={{ pointerEvents: 'none' }}>
            <span className="scene-label" aria-hidden="true">{labels[placement.product_sku]?.name || placement.product_sku}</span>
          </Html>}
        </group>;
      })}
    </Canvas>
  </div>;
}

function ContextMonitor({ unavailable }) {
  const canvas = useThree((state) => state.gl.domElement);
  useEffect(() => {
    function handleLoss(event) {
      event.preventDefault();
      unavailable.current();
    }
    canvas.addEventListener('webglcontextlost', handleLoss);
    return () => canvas.removeEventListener('webglcontextlost', handleLoss);
  }, [canvas, unavailable]);
  return null;
}

function CameraRig({ center, action }) {
  const controls = useRef();
  const { camera, invalidate } = useThree();
  useEffect(() => {
    if (!controls.current || !action) return;
    const orbit = controls.current;
    if (action.kind === 'reset') {
      camera.position.set(center[0] + 5.5, center[1] + 4, center[2] + 6);
      orbit.target.set(...center);
    } else {
      const distance = camera.position.distanceTo(orbit.target);
      const factor = action.kind === 'in' ? 0.8 : 1.25;
      const targetDistance = Math.max(3, Math.min(18, distance * factor));
      camera.position.sub(orbit.target).multiplyScalar(targetDistance / distance).add(orbit.target);
    }
    orbit.update();
    invalidate();
  }, [action, camera, center, invalidate]);
  return <OrbitControls ref={controls} target={center} minDistance={3} maxDistance={18} enablePan={false} enableDamping={false} />;
}
