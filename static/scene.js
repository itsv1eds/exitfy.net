import {
  WebGLRenderer,
  Scene,
  PerspectiveCamera,
  Mesh,
  Shape,
  Path,
  ExtrudeGeometry,
  MeshStandardMaterial,
  DirectionalLight,
  HemisphereLight,
  Color,
  Float32BufferAttribute,
} from "three";
const root = document.querySelector(".mascot");
function init() {
  const renderer = new WebGLRenderer({ alpha: true, antialias: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  let size = 0;
  const resize = () => {
    const width = Math.max(100, root.clientWidth);
    if (size === width) return;
    size = width;
    renderer.setSize(size, size, false);
  };
  resize();
  const scene = new Scene(),
    camera = new PerspectiveCamera(35, 1, 0.1, 20);
  camera.position.z = 5.45;
  const face = new Shape();
  face.moveTo(0, 1);
  face.bezierCurveTo(0.92, 1, 1, 0.93, 1, 0);
  face.bezierCurveTo(1, -0.92, 0.93, -1, 0, -1);
  face.bezierCurveTo(-0.92, -1, -1, -0.93, -1, 0);
  face.bezierCurveTo(-1, 0.93, -0.92, 1, 0, 1);
  const eye = new Path();
  eye.absarc(-0.36, 0.24, 0.253, 0, 2 * Math.PI, false);
  const wink = new Path();
  wink.moveTo(0.12, 0.13);
  wink.bezierCurveTo(0.12, 0.56, 0.67, 0.56, 0.64, 0.13);
  wink.bezierCurveTo(0.63, -0.04, 0.49, 0.108, 0.38, 0.108);
  wink.bezierCurveTo(0.26, 0.108, 0.11, -0.04, 0.12, 0.13);
  const mouth = new Path();
  mouth.moveTo(-0.5, -0.4);
  mouth.bezierCurveTo(-0.61, -0.26, -0.46, -0.08, -0.29, -0.18);
  mouth.quadraticCurveTo(0, -0.36, 0.3, -0.18);
  mouth.bezierCurveTo(0.47, -0.08, 0.61, -0.26, 0.5, -0.4);
  mouth.quadraticCurveTo(0, -0.77, -0.5, -0.4);
  face.holes.push(eye, wink, mouth);
  const geo = new ExtrudeGeometry(face, {
    depth: 0.28,
    bevelThickness: 0.082,
    bevelSize: 0.069,
    bevelSegments: 6,
    curveSegments: 18,
  });
  geo.translate(0, 0, -0.14);
  const pos = geo.attributes.position,
    colors = [];
  for (let i = 0; i < pos.count; i++) {
    const x = pos.getX(i),
      y = pos.getY(i),
      z = pos.getZ(i);
    const c = new Color("#9371ed").lerp(
      new Color("#ffbbeb"),
      Math.min(1, Math.max(0, 0.41 - x * 0.52 - y * 0.22)),
    );
    if (z < 0.16) c.lerp(new Color("#6531c5"), 0.55);
    colors.push(c.r, c.g, c.b);
  }
  geo.setAttribute("color", new Float32BufferAttribute(colors, 3));
  const logo = new Mesh(
    geo,
    new MeshStandardMaterial({
      vertexColors: true,
      roughness: 0.29,
      metalness: 0.12,
    }),
  );
  scene.add(logo, new HemisphereLight(0xffedff, 0xd193fe, 1.75));
  for (const [color, power, x, y, z] of [
    [0xffecd4, 2.4, -3, 3, 3],
    [0xfaa3ff, 2, 2, -3, 1],
    [0xb6b8ff, 3, 3, 3, -2],
  ]) {
    const light = new DirectionalLight(color, power);
    light.position.set(x, y, z);
    scene.add(light);
  }
  const reduce = matchMedia("(prefers-reduced-motion: reduce)");
  let tx = 0,
    ty = 0,
    x = 0,
    y = 0,
    spin = 0,
    goal = 0,
    id = 0,
    visible = true,
    last = 0;
  function render(t) {
    id = 0;
    if (!visible || document.hidden || document.querySelector("dialog[open]"))
      return;
    const dt = last ? Math.min(50, t - last) : 16;
    last = t;
    if (reduce.matches) tx = ty = x = y = goal = spin = 0;
    const follow = 1 - Math.exp(-dt / 245);
    x += (tx - x) * follow;
    y += (ty - y) * follow;
    spin += (goal - spin) * (1 - Math.exp(-dt / 320));
    const moving =
      Math.max(Math.abs(tx - x), Math.abs(ty - y), goal - spin) > 0.001;
    if (!moving) {
      x = tx;
      y = ty;
      spin = goal = last = 0;
    }
    logo.rotation.set(0.14 + y, -0.26 + x + spin, -0.245);
    renderer.render(scene, camera);
    if (moving) id = requestAnimationFrame(render);
  }
  const wake = () => {
    if (!id) id = requestAnimationFrame(render);
  };
  new IntersectionObserver(([entry]) => {
    visible = entry.isIntersecting;
    if (visible) wake();
  }).observe(root);
  new ResizeObserver(() => {
    resize();
    wake();
  }).observe(root);
  document.addEventListener("visibilitychange", wake);
  document.querySelector("dialog").addEventListener("close", wake);
  reduce.onchange = wake;
  root.onpointermove = (e) => {
    if (reduce.matches) return;
    const r = root.getBoundingClientRect();
    tx = ((e.clientX - r.left) / r.width - 0.5) * 1.3;
    ty = ((e.clientY - r.top) / r.height - 0.5) * 1.2;
    wake();
  };
  root.onpointerleave = () => {
    tx = ty = 0;
    wake();
  };
  root.onclick = () => {
    if (reduce.matches) return;
    goal += Math.PI * 2;
    wake();
  };
  renderer.domElement.addEventListener("webglcontextlost", () =>
    root.classList.remove("rendered"),
  );
  renderer.domElement.addEventListener("webglcontextrestored", () => {
    root.classList.add("rendered");
    wake();
  });
  root.append(renderer.domElement);
  render(100);
  root.classList.add("rendered");
}
try {
  init();
} catch {
  root.disabled = true;
}
document.querySelector(".sky").classList.add("ready");
