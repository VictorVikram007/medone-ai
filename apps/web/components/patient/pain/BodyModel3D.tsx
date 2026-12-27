// 3D "Pain Locator" body model (web port of the Expo app's BodyModel3D.web.tsx).
// Tap the mesh to place a pain marker at the exact surface point; tap a marker
// to remove it. `readOnly` renders submitted points for the doctor viewer.
import React, { Suspense, useEffect, useMemo, useRef, useState } from 'react';
import { Canvas, useFrame, type ThreeEvent } from '@react-three/fiber';
import { OrbitControls, useGLTF, useProgress } from '@react-three/drei';
import * as THREE from 'three';
// The GLB is a rigged/skinned model (1 skin, 105 bones). THREE's own
// Object3D.clone() does NOT rebind a SkinnedMesh to the cloned skeleton, so the
// copy collapses to a point and the render throws — which used to take the whole
// screen down with it. SkeletonUtils.clone does the rebinding.
import { clone as cloneSkinned } from 'three/addons/utils/SkeletonUtils.js';

import {
    buildPointFromHit,
    CLICK_MOVE_THRESHOLD,
    fitObject,
    markerColorForLevel,
    MODEL_TARGET_SIZE,
    MODEL_URL,
    type PainPoint,
} from './painShared';

interface BodyModel3DProps {
    /** Currently selected pain level (1..5) applied to the next tap. */
    level?: number;
    /** All placed pain points (owned by the parent screen). */
    points: PainPoint[];
    onAddPoint?: (point: PainPoint) => void;
    onRemovePoint?: (id: string) => void;
    /** Doctor viewer: show points, ignore taps. */
    readOnly?: boolean;
}

// The body mesh. A click (not a drag) raycasts to the exact surface point.
function Model({
    level,
    onPlace,
    onFit,
}: {
    level: number;
    /** Reports where the posed body really is, so the camera can frame it. */
    onFit: (body: THREE.Box3) => void;
    onPlace?: (p: PainPoint) => void;
}) {
    const { scene } = useGLTF(MODEL_URL);
    const object = useMemo(() => {
        const clone = cloneSkinned(scene);
        // The GLB ships a ground plane ("Floor_Floor_0") that would otherwise
        // sit across the body and swallow taps.
        clone.traverse((o) => {
            if (/floor/i.test(o.name)) o.visible = false;
        });
        fitObject(clone, MODEL_TARGET_SIZE);
        clone.updateWorldMatrix(true, true);
        return clone;
    }, [scene]);

    // SkinnedMesh raycasts against cached bounds. Those were computed before the
    // skeleton was posed and the model rescaled, so every tap missed the body.
    // Recompute once the first frames have posed the skeleton.
    const frames = useRef(0);
    useFrame(() => {
        if (frames.current > 2) return;
        frames.current += 1;
        if (frames.current === 2) {
            const body = new THREE.Box3();
            object.traverse((o) => {
                const m = o as THREE.SkinnedMesh;
                if (m.isSkinnedMesh) {
                    m.computeBoundingBox();
                    m.computeBoundingSphere();
                }
                if (m.isMesh && m.visible && m.parent?.visible) body.expandByObject(m);
            });
            if (!body.isEmpty()) onFit(body);
        }
    });

    const handleClick = (e: ThreeEvent<MouseEvent>) => {
        if (!onPlace) return;
        if (e.delta > CLICK_MOVE_THRESHOLD) return; // it was a rotate-drag
        e.stopPropagation();
        onPlace(buildPointFromHit({ point: e.point, face: e.face, object: e.object,
                                    bounds: new THREE.Box3().setFromObject(e.object), level }));
    };

    return <primitive object={object} onClick={handleClick} />;
}

// A placed marker: a sphere + a ring lying flat on the surface (oriented to
// the stored world normal). Tapping it removes the point (unless readOnly).
function Marker({
    p,
    onRemove,
    onInteract,
}: {
    p: PainPoint;
    onRemove?: (id: string) => void;
    onInteract: () => void;
}) {
    const color = markerColorForLevel(p.level);
    const quaternion = useMemo(() => {
        if (!p.normal) return undefined;
        return new THREE.Quaternion().setFromUnitVectors(
            new THREE.Vector3(0, 0, 1),
            new THREE.Vector3(p.normal.x, p.normal.y, p.normal.z).normalize(),
        );
    }, [p.normal]);

    const handleClick = (e: ThreeEvent<MouseEvent>) => {
        if (!onRemove) return;
        if (e.delta > CLICK_MOVE_THRESHOLD) return;
        e.stopPropagation();
        onRemove(p.id);
        onInteract();
    };

    return (
        <group position={[p.point.x, p.point.y, p.point.z]} quaternion={quaternion} onClick={handleClick}>
            <mesh>
                <sphereGeometry args={[0.05, 20, 20]} />
                <meshStandardMaterial color={color} emissive={color} emissiveIntensity={0.4} roughness={0.35} />
            </mesh>
            <mesh position={[0, 0, 0.001]}>
                <ringGeometry args={[0.06, 0.088, 28]} />
                <meshBasicMaterial color={color} transparent opacity={0.55} side={THREE.DoubleSide} />
            </mesh>
        </group>
    );
}

// A WebGL/model failure must degrade to a message, not blank the app — the
// Canvas mounts inside the patient console, so an uncaught throw here used to
// unmount every screen above it.
class CanvasBoundary extends React.Component<
    { children: React.ReactNode },
    { failed: boolean }
> {
    state = { failed: false };
    static getDerivedStateFromError() {
        return { failed: true };
    }
    componentDidCatch(error: unknown) {
        console.error('[PainLocator] 3D view failed to render:', error);
    }
    render() {
        if (this.state.failed) {
            return (
                <div
                    style={{
                        height: '100%',
                        display: 'flex',
                        flexDirection: 'column',
                        alignItems: 'center',
                        justifyContent: 'center',
                        gap: 8,
                        textAlign: 'center',
                        padding: 24,
                    }}
                >
                    <p style={{ margin: 0, fontFamily: "'League Spartan', sans-serif", fontWeight: 600, fontSize: 19, letterSpacing: '-.02em', color: '#1D1A28' }}>
                        3D view unavailable
                    </p>
                    <p style={{ margin: 0, fontSize: 13, color: '#7C7890', maxWidth: 280, lineHeight: 1.5 }}>
                        Your browser could not start WebGL. You can still describe the pain in the note below and send it.
                    </p>
                </div>
            );
        }
        return this.props.children;
    }
}

// Camera positions for the view buttons. The body faces +Z, so the patient's
// own left side is seen from +X.
const FOV = 42;
const VIEWS: { label: string; dir: [number, number, number] }[] = [
    { label: 'Front', dir: [0, 0, 1] },
    { label: 'Back', dir: [0, 0, -1] },
    { label: 'Left', dir: [1, 0, 0] },
    { label: 'Right', dir: [-1, 0, 0] },
];

const VIEW_BTN: React.CSSProperties = {
    height: 34, padding: '0 12px', borderRadius: 999, border: '1px solid rgba(255,255,255,.8)',
    background: 'rgba(255,255,255,.72)', backdropFilter: 'blur(14px)', WebkitBackdropFilter: 'blur(14px)',
    fontFamily: 'inherit', fontSize: 12.5, fontWeight: 500, color: '#1D1A28', cursor: 'pointer',
};

export const BodyModel3D: React.FC<BodyModel3DProps> = ({ level = 3, points, onAddPoint, onRemovePoint, readOnly = false }) => {
    // Auto-rotate is a showcase; once the patient starts marking, a moving
    // target makes taps miss, so it stays off until they turn it back on.
    const [spin, setSpin] = useState(true);
    const [userStopped, setUserStopped] = useState(false);
    const controlsRef = useRef<any>(null);
    const resumeRef = useRef<ReturnType<typeof setTimeout> | null>(null);

    const bodyRef = useRef(new THREE.Box3(new THREE.Vector3(-0.5, -1, -0.2), new THREE.Vector3(0.5, 1, 0.2)));

    // Aim the camera at the body's centre, far enough back to leave room for
    // the buttons above it. The model itself never moves: saved pain points
    // are world coordinates, so shifting it would misplace older reports.
    const frame = (dir: [number, number, number]) => {
        const c = controlsRef.current;
        if (!c) return;
        const size = bodyRef.current.getSize(new THREE.Vector3());
        const t = Math.tan(THREE.MathUtils.degToRad(FOV / 2));
        const distance = 1.35 * Math.max(size.y / 2 / t, size.x / 2 / (t * c.object.aspect));
        bodyRef.current.getCenter(c.target);
        c.object.position.copy(c.target).addScaledVector(new THREE.Vector3(...dir), distance);
        c.update();
    };
    const handleFit = (body: THREE.Box3) => {
        bodyRef.current = body;
        frame([0, 0, 1]);
    };

    const goTo = (dir: [number, number, number]) => {
        setSpin(false);
        setUserStopped(true);
        frame(dir);
    };
    // The GLB is ~8.9 MB; without this the panel is just an empty box for
    // several seconds and reads as a broken page.
    const { active, progress } = useProgress();

    useEffect(
        () => () => {
            if (resumeRef.current) clearTimeout(resumeRef.current);
        },
        [],
    );

    // Viewer (doctor) mode: pause briefly after a tap, then keep showcasing.
    // Marking mode: the first tap stops the rotation for good.
    const pauseSpin = () => {
        setSpin(false);
        if (resumeRef.current) clearTimeout(resumeRef.current);
        if (readOnly && !userStopped) resumeRef.current = setTimeout(() => setSpin(true), 2600);
        else setUserStopped(true);
    };

    const handlePlace = (p: PainPoint) => {
        onAddPoint?.(p);
        pauseSpin();
    };

    return (
        <CanvasBoundary>
            <div style={{ position: 'relative', width: '100%', height: '100%' }}>
                <Canvas
                    style={{ width: '100%', height: '100%' }}
                    camera={{ position: [0, 0.1, 3.4], fov: FOV }}
                    gl={{ alpha: true, antialias: true }}
                    dpr={[1, 2]}
                    onCreated={({ gl }) => gl.setClearColor(0x000000, 0)}
                >
                    <ambientLight intensity={1.05} />
                    <hemisphereLight args={[0xffffff, 0xC9B8F5, 0.8]} />
                    <directionalLight position={[3, 5, 4]} intensity={1.1} />
                    <directionalLight position={[-4, 2, -4]} intensity={0.4} />
                    <Suspense fallback={null}>
                        <Model level={level} onFit={handleFit} onPlace={readOnly ? undefined : handlePlace} />
                    </Suspense>
                    {points.map((p) => (
                        <Marker key={p.id} p={p} onRemove={readOnly ? undefined : onRemovePoint} onInteract={pauseSpin} />
                    ))}
                    <OrbitControls
                        ref={controlsRef}
                        makeDefault
                        enablePan={false}
                        enableZoom
                        minDistance={1.4}
                        maxDistance={4.4}
                        enableDamping
                        autoRotate={spin}
                        autoRotateSpeed={0.9}
                        minPolarAngle={Math.PI / 2 - 0.55}
                        maxPolarAngle={Math.PI / 2 + 0.35}
                    />
                </Canvas>

                {/* View presets + rotation toggle: on a phone, precise taps need a still body. */}
                <div style={{ position: 'absolute', left: 10, right: 10, top: 10, display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                    {VIEWS.map(v => (
                        <button key={v.label} type="button" style={VIEW_BTN} onClick={() => goTo(v.dir)}
                            aria-label={`Show the ${v.label.toLowerCase()} of the body`}>
                            {v.label}
                        </button>
                    ))}
                    <button type="button" style={{ ...VIEW_BTN, marginLeft: 'auto' }}
                        onClick={() => { setSpin(s => !s); setUserStopped(spin); }}
                        aria-pressed={spin}>
                        {spin ? 'Pause' : 'Rotate'}
                    </button>
                </div>
                {!readOnly && (
                    <p style={{ position: 'absolute', left: 0, right: 0, bottom: 10, margin: 0, textAlign: 'center',
                        fontSize: 12, color: '#7C7890', pointerEvents: 'none' }}>
                        Drag to turn · pinch or scroll to zoom · tap to mark
                    </p>
                )}

                {active && (
                    <div
                        style={{
                            position: 'absolute',
                            inset: 0,
                            display: 'flex',
                            flexDirection: 'column',
                            alignItems: 'center',
                            justifyContent: 'center',
                            gap: 14,
                            pointerEvents: 'none',
                        }}
                    >
                        <span
                            style={{
                                width: 40,
                                height: 40,
                                borderRadius: '50%',
                                background: 'conic-gradient(from 210deg,#C9B8F5,#9FD4F0,#F7C0D5,#FCE1B6,#C9B8F5)',
                                boxShadow: 'inset 0 -4px 8px rgba(255,255,255,.85), inset 0 4px 8px rgba(120,110,180,.28)',
                                animation: 'orbSpin 2.2s linear infinite',
                            }}
                        />
                        <span style={{ fontSize: 12.5, color: '#7C7890' }}>
                            Loading body model… {Math.round(progress)}%
                        </span>
                    </div>
                )}
            </div>
        </CanvasBoundary>
    );
};

useGLTF.preload(MODEL_URL);
