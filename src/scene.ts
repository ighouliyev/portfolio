// Hero scene: the circuit board modeled in Blender (blender/board.py), with
// signal pulses running along its traces. Pulses are drawn in the browser from
// routes.json, which the same Blender script exports, so geometry and traces agree.
import * as THREE from 'three'
import {GLTFLoader} from 'three/examples/jsm/loaders/GLTFLoader.js'
import {MeshoptDecoder} from 'three/examples/jsm/libs/meshopt_decoder.module.js'
import {RoomEnvironment} from 'three/examples/jsm/environments/RoomEnvironment.js'
import {EffectComposer} from 'three/examples/jsm/postprocessing/EffectComposer.js'
import {RenderPass} from 'three/examples/jsm/postprocessing/RenderPass.js'
import {UnrealBloomPass} from 'three/examples/jsm/postprocessing/UnrealBloomPass.js'
import {OutputPass} from 'three/examples/jsm/postprocessing/OutputPass.js'

interface Routes { seed: number; board: [number, number]; width: number; routes: [number, number][][] }

// Perceptual parameters, grouped by role.
const LOOK = {
  accent: new THREE.Color('#38f2c0'),
  traceBase: 0.16,        // brightness of an idle trace
  pulseGain: 5.0,         // HDR brightness of a pulse (above the bloom threshold)
  pulseLength: 0.55,      // world units
  pulseSpeed: 1.25,       // world units per second
  bloom: {strength: 0.85, radius: 0.55, threshold: 0.9},
}
const MOTION = {tilt: 0.16, follow: 2.5, float: 0.06}

const PULSE_VERT = /* glsl */ `
  attribute float aU;
  attribute float aLen;
  attribute float aPhase;
  varying float vU;
  varying float vLen;
  varying float vPhase;
  varying float vEdge;
  attribute float aEdge;
  void main() {
    vU = aU; vLen = aLen; vPhase = aPhase; vEdge = aEdge;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
  }`
const PULSE_FRAG = /* glsl */ `
  uniform float uTime;
  uniform vec3 uColor;
  uniform float uBase;
  uniform float uGain;
  uniform float uPulse;
  uniform float uSpeed;
  varying float vU;
  varying float vLen;
  varying float vPhase;
  varying float vEdge;
  void main() {
    // one pulse per route, looping with a gap so routes don't fire in sync
    float cycle = vLen + 3.0;
    float head = mod(uTime * uSpeed + vPhase * cycle, cycle);
    float d = head - vU;                       // distance behind the pulse head
    float tail = smoothstep(uPulse, 0.0, d) * step(0.0, d);
    float core = 1.0 - smoothstep(0.35, 1.0, abs(vEdge));  // soft ribbon edges
    float i = (uBase + uGain * tail * tail) * core;
    gl_FragColor = vec4(uColor * i, 1.0);
  }`

function traceGeometry(data: Routes, width: number): THREE.BufferGeometry {
  const pos: number[] = [], u: number[] = [], len: number[] = [], phase: number[] = [], edge: number[] = []
  const idx: number[] = []
  let base = 0
  const y = 0.004
  data.routes.forEach((pts, r) => {
    const cum = [0]
    for (let i = 1; i < pts.length; i++) cum.push(cum[i - 1] + Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]))
    const total = cum[cum.length - 1]
    const ph = ((r * 0.6180339887) % 1)        // golden-ratio spread: deterministic, uneven
    pts.forEach((p, i) => {
      const a = pts[Math.max(i - 1, 0)], b = pts[Math.min(i + 1, pts.length - 1)]
      let tx = b[0] - a[0], tz = b[1] - a[1]
      const l = Math.hypot(tx, tz) || 1; tx /= l; tz /= l
      const nx = -tz * width / 2, nz = tx * width / 2
      pos.push(p[0] + nx, y, p[1] + nz, p[0] - nx, y, p[1] - nz)
      for (const e of [1, -1]) { u.push(cum[i]); len.push(total); phase.push(ph); edge.push(e) }
    })
    for (let i = 0; i < pts.length - 1; i++) {
      const k = base + i * 2
      idx.push(k, k + 1, k + 3, k, k + 3, k + 2)
    }
    base += pts.length * 2
  })
  const g = new THREE.BufferGeometry()
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3))
  g.setAttribute('aU', new THREE.Float32BufferAttribute(u, 1))
  g.setAttribute('aLen', new THREE.Float32BufferAttribute(len, 1))
  g.setAttribute('aPhase', new THREE.Float32BufferAttribute(phase, 1))
  g.setAttribute('aEdge', new THREE.Float32BufferAttribute(edge, 1))
  g.setIndex(idx)
  return g
}

export async function startHero(canvas: HTMLCanvasElement, onReady: () => void): Promise<void> {
  const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches
  const renderer = new THREE.WebGLRenderer({canvas, antialias: true, powerPreference: 'high-performance'})
  renderer.setPixelRatio(Math.min(devicePixelRatio, 1.75))
  renderer.toneMapping = THREE.AgXToneMapping
  renderer.toneMappingExposure = 1.15
  renderer.outputColorSpace = THREE.SRGBColorSpace

  const scene = new THREE.Scene()
  scene.background = new THREE.Color('#05080a')
  scene.fog = new THREE.Fog('#05080a', 14, 30)
  const pmrem = new THREE.PMREMGenerator(renderer)
  scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture
  scene.environmentIntensity = 0.35

  const key = new THREE.DirectionalLight('#dbe9ff', 2.2); key.position.set(-6, 8, 5); scene.add(key)
  const rim = new THREE.DirectionalLight('#7dffe0', 1.4); rim.position.set(7, 3, -6); scene.add(rim)
  scene.add(new THREE.HemisphereLight('#1b2a30', '#000000', 0.6))

  const camera = new THREE.PerspectiveCamera(32, 1, 0.1, 100)
  camera.position.set(7.2, 9.0, 11.5)
  camera.lookAt(0, 0, 0)

  const rig = new THREE.Group(); scene.add(rig)          // pointer tilt + float
  const board = new THREE.Group(); rig.add(board)
  board.rotation.y = -0.32

  const loader = new GLTFLoader().setMeshoptDecoder(MeshoptDecoder)
  const [gltf, routes] = await Promise.all([
    loader.loadAsync('/assets/board.glb'),
    fetch('/assets/routes.json').then(r => r.json() as Promise<Routes>),
  ])
  board.add(gltf.scene)

  const pulseMat = new THREE.ShaderMaterial({
    vertexShader: PULSE_VERT, fragmentShader: PULSE_FRAG,
    uniforms: {
      uTime: {value: 0}, uColor: {value: LOOK.accent}, uBase: {value: LOOK.traceBase},
      uGain: {value: LOOK.pulseGain}, uPulse: {value: LOOK.pulseLength}, uSpeed: {value: LOOK.pulseSpeed},
    },
    transparent: true, blending: THREE.AdditiveBlending, depthWrite: false, side: THREE.DoubleSide,
  })
  const traces = new THREE.Mesh(traceGeometry(routes, routes.width * 0.8), pulseMat)
  board.add(traces)

  const composer = new EffectComposer(renderer)
  composer.addPass(new RenderPass(scene, camera))
  const bloom = new UnrealBloomPass(new THREE.Vector2(1, 1), LOOK.bloom.strength, LOOK.bloom.radius, LOOK.bloom.threshold)
  composer.addPass(bloom)
  composer.addPass(new OutputPass())

  // Layout: on wide screens the board sits right of the headline.
  function resize(): void {
    const w = canvas.clientWidth, h = canvas.clientHeight
    renderer.setSize(w, h, false); composer.setSize(w, h)
    camera.aspect = w / h
    const wide = w / h > 1.15
    if (wide) camera.setViewOffset(w, h, -w * 0.25, 0, w, h)
    else camera.setViewOffset(w, h, 0, h * 0.27, w, h)   // narrow: board in the upper part
    camera.position.setLength(wide ? 19.5 : 24)
    camera.updateProjectionMatrix()
  }
  new ResizeObserver(resize).observe(canvas)
  resize()

  const target = new THREE.Vector2(), current = new THREE.Vector2()
  addEventListener('pointermove', e => {
    target.set(e.clientX / innerWidth * 2 - 1, e.clientY / innerHeight * 2 - 1)
  }, {passive: true})

  let visible = true
  new IntersectionObserver(([e]) => { visible = e.isIntersecting }).observe(canvas)

  const clock = new THREE.Clock()
  let first = true
  renderer.setAnimationLoop(() => {
    const dt = Math.min(clock.getDelta(), 0.05)
    if (!visible && !first) return
    const t = clock.elapsedTime
    const k = 1 - Math.exp(-MOTION.follow * dt)
    current.lerp(target, k)
    rig.rotation.x = current.y * MOTION.tilt * 0.6
    rig.rotation.z = -current.x * MOTION.tilt * 0.4
    rig.rotation.y = current.x * MOTION.tilt
    rig.position.y = reduced ? 0 : Math.sin(t * 0.6) * MOTION.float
    pulseMat.uniforms.uTime.value = reduced ? 1.5 : t
    composer.render()
    if (first) { first = false; onReady() }
  })
}
