// 3D model viewer: WebGL2, no libraries. Drag = turn, right-drag or Shift+drag = move,
// wheel = zoom, double-click or 0 = reset, Alt+drag = turn the lights.
// Materials with base colour, normal, emissive, occlusion and metal/roughness maps; normal maps
// use tangents derived on the fly (screen-space derivatives), so models need no tangent data.
// View modes show single maps, normals or a UV checker; light presets and smooth/flat shading.
// Like Blender's solid view: matcaps, random colours per part, and cavity (ridges lighter, hollows
// darker - from the curvature at each vertex, worked out once when cavity is first switched on).
// Inspect modes colour the problems the server found (kurator/mesh3d/checks.py) or the texel density.

import { el, fmtNum, prefs, setKids } from './util.js';

const VS = `#version 300 es
in vec3 aPos; in vec4 aNrm; in vec2 aUV; in vec4 aCol; in float aCurv; in float aDens;
uniform mat4 uView; uniform mat4 uProj;
uniform float uRef;         // Inspect: the texel density to compare with
out vec3 vPos; out vec3 vNrm; out vec2 vUV; out vec3 vCol; out float vCurv; out float vDens;
void main() {
  vec4 p = uView * vec4(aPos, 1.0);
  vPos = p.xyz;
  vNrm = mat3(uView) * aNrm.xyz;
  vUV = aUV; vCol = aCol.rgb; vCurv = aCurv;
  vDens = aDens > 0.0 ? log2(aDens / uRef) : -99.0;
  gl_Position = uProj * p;
}`;

const FS = `#version 300 es
precision highp float;
in vec3 vPos; in vec3 vNrm; in vec2 vUV; in vec3 vCol; in float vCurv; in float vDens;
uniform int uMode;          // 0 lit, 1 base colour, 2 normals, 3 UV checker, 4 clay, 5 single map, 6 matcap, 7 random colours,
                            // 8 Inspect: problems, 9 Inspect: texel density
uniform int uSmooth;
uniform vec4 uColor; uniform vec3 uEmissive; uniform int uVCol;
uniform float uMetalF, uRoughF;   // the material's factors (-1: not given)
uniform int uHas[5];        // base, normal, emissive, occlusion, metal_rough
uniform sampler2D uBase, uNormal, uEmis, uOcc, uMR, uMatcap;
uniform vec3 uPartCol;      // mode 7: this part's colour
uniform vec4 uInspCol;      // mode 8: the colour of the problem drawn (a = 0: the model under them)
uniform int uCavity; uniform float uRadius;
uniform int uShowMap;       // for mode 5: which sampler
uniform float uNormalY;     // -1: OpenGL-style maps with glTF UVs (default), 1: DirectX-style
uniform vec3 uLightDir[3]; uniform vec3 uLightCol[3];
uniform vec3 uSky; uniform vec3 uGround; uniform float uExposure;
uniform int uEnv; uniform sampler2D uEnvMap; uniform vec3 uSH[9]; uniform mat3 uToWorld;
uniform float uEnvYaw, uEnvLod, uEnvScale;
out vec4 o;
const float PI = 3.14159265;
vec3 envDir(vec3 v) { vec3 d = uToWorld * v; float c = cos(uEnvYaw), s = sin(uEnvYaw); return vec3(d.x * c - d.z * s, d.y, d.x * s + d.z * c); }
vec2 envUV(vec3 d) { return vec2(atan(d.x, -d.z) / (2.0 * PI) + 0.5, 0.5 - asin(clamp(d.y, -1.0, 1.0)) / PI); }
vec3 irradiance(vec3 n) {      // nine spherical harmonics of the HDRI (hdrdata.sh9), convolved with the cosine
  return max(PI * 0.282095 * uSH[0] + 2.0 * PI / 3.0 * 0.488603 * (n.y * uSH[1] + n.z * uSH[2] + n.x * uSH[3])
    + PI / 4.0 * (1.092548 * (n.x * n.y * uSH[4] + n.y * n.z * uSH[5] + n.x * n.z * uSH[7])
                  + 0.315392 * (3.0 * n.z * n.z - 1.0) * uSH[6] + 0.546274 * (n.x * n.x - n.y * n.y) * uSH[8]), vec3(0.0));
}

vec3 toLin(vec3 c) { return pow(c, vec3(2.2)); }
vec3 densCol(float s) {     // stops from the reference: blue below, green at it, red above; dark grey: no UVs
  if (s < -50.0) return vec3(0.22);
  float t = clamp(s, -2.0, 2.0) * 0.5;
  return t < 0.0 ? mix(vec3(0.3, 0.8, 0.45), vec3(0.12, 0.3, 1.0), -t) : mix(vec3(0.3, 0.8, 0.45), vec3(1.0, 0.2, 0.12), t);
}
mat3 cotangentFrame(vec3 N, vec3 p, vec2 uv) {
  vec3 dp1 = dFdx(p), dp2 = dFdy(p);
  vec2 duv1 = dFdx(uv), duv2 = dFdy(uv);
  vec3 dp2perp = cross(dp2, N), dp1perp = cross(N, dp1);
  vec3 T = dp2perp * duv1.x + dp1perp * duv2.x;
  vec3 B = dp2perp * duv1.y + dp1perp * duv2.y;
  float m = max(dot(T, T), dot(B, B));
  if (m < 1e-20) return mat3(vec3(1, 0, 0), vec3(0, 1, 0), N);
  float inv = inversesqrt(m);
  return mat3(T * inv, B * inv, N);
}
void main() {
  vec3 flatN = normalize(cross(dFdx(vPos), dFdy(vPos)));
  vec3 N = uSmooth == 1 && dot(vNrm, vNrm) > 0.01 ? normalize(vNrm) : flatN;
  if (dot(N, -vPos) < 0.0) N = -N;                      // two-sided
  // cavity: the surface's curvature at the vertices (1 / length), in units of the model's size
  float cav = 1.0;
  if (uCavity == 1 && uMode != 2 && uMode != 3 && uMode != 5) {
    float c = clamp(vCurv * uRadius * 0.04, -1.0, 1.0);
    cav = 1.0 + (c > 0.0 ? 0.5 * c : 0.7 * c);
  }
  bool plain = uMode == 4 || uMode >= 6;                // no textures
  if (uMode == 3) {
    vec2 c = floor(vUV * 8.0);
    float k = mod(c.x + c.y, 2.0);
    vec3 col = mix(vec3(0.15, 0.17, 0.22), vec3(0.85, 0.55, 0.25), k);
    float l = 0.45 + 0.55 * max(dot(N, normalize(vec3(-0.3, 0.6, 0.8))), 0.0);
    o = vec4(col * l, 1.0); return;
  }
  if (uMode == 5) {
    vec3 t = uShowMap == 0 ? texture(uBase, vUV).rgb : uShowMap == 1 ? texture(uNormal, vUV).rgb :
             uShowMap == 2 ? texture(uEmis, vUV).rgb : uShowMap == 3 ? texture(uOcc, vUV).rrr : texture(uMR, vUV).rgb;
    o = vec4(uShowMap == 0 || uShowMap == 2 ? pow(t, vec3(1.0 / 2.2)) : t, 1.0); return;
  }
  if (uHas[1] == 1 && !plain) {
    vec3 tn = texture(uNormal, vUV).xyz * 2.0 - 1.0;
    tn.y *= uNormalY;
    N = normalize(cotangentFrame(N, vPos, vUV) * tn);
  }
  if (uMode == 2) { o = vec4(N * 0.5 + 0.5, 1.0); return; }
  if (uMode == 6) {                                      // matcap: a lit sphere, looked up by the normal
    o = vec4(texture(uMatcap, N.xy * 0.49 + 0.5).rgb * cav, 1.0); return;
  }
  vec3 base = uMode == 4 ? vec3(0.62) : uMode == 7 ? toLin(uPartCol) : toLin(uColor.rgb) * (uVCol == 1 ? toLin(vCol) : vec3(1.0));
  if (uMode == 8) base = mix(vec3(0.5), toLin(uInspCol.rgb), uInspCol.a);
  if (uMode == 9) {           // a fine checker shows stretching too
    float k = mod(floor(vUV.x * 32.0) + floor(vUV.y * 32.0), 2.0);
    base = toLin(densCol(vDens)) * (vDens < -50.0 ? 1.0 : 0.82 + 0.18 * k);
  }
  if (uHas[0] == 1 && !plain) base *= texture(uBase, vUV).rgb;   // sRGB texture: already linear
  if (uMode == 1) { o = vec4(pow(base * cav, vec3(1.0 / 2.2)), 1.0); return; }
  float rough = 0.6, metal = 0.0, occ = 1.0;
  if (uHas[4] == 1 && !plain) { vec3 mr = texture(uMR, vUV).rgb; rough = mr.g; metal = mr.b; }
  if (!plain && uRoughF >= 0.0) rough = (uHas[4] == 1 ? rough : 1.0) * uRoughF;     // glTF: texture x factor
  if (!plain && uMetalF >= 0.0) metal = (uHas[4] == 1 ? metal : 1.0) * uMetalF;
  if (uHas[3] == 1 && !plain) occ = texture(uOcc, vUV).r;
  vec3 V = normalize(-vPos);
  vec3 diffCol = base * (1.0 - metal);
  vec3 specCol = mix(vec3(0.04), base, metal);
  float shin = mix(256.0, 4.0, clamp(rough, 0.0, 1.0));
  vec3 col = mix(uGround, uSky, N.y * 0.5 + 0.5) * diffCol * occ;
  if (uEnv == 1) {                                       // an HDRI from the library: light from every direction
    vec3 Nw = envDir(N), Rw = envDir(reflect(-V, N));
    float nv = max(dot(N, V), 0.0);
    vec3 F = specCol + (max(vec3(1.0 - rough), specCol) - specCol) * pow(1.0 - nv, 5.0);
    col = (irradiance(Nw) / PI * diffCol + textureLod(uEnvMap, envUV(Rw), clamp(rough, 0.0, 1.0) * uEnvLod).rgb * F) * occ * uEnvScale;
  } else
  for (int i = 0; i < 3; i++) {
    vec3 L = normalize(uLightDir[i]);
    float nl = max(dot(N, L), 0.0);
    vec3 H = normalize(L + V);
    float sp = pow(max(dot(N, H), 0.0), shin) * (shin + 8.0) / 25.0;
    col += uLightCol[i] * nl * (diffCol + specCol * sp);
  }
  vec3 em = toLin(uEmissive);
  if (uHas[2] == 1 && !plain) em = (dot(em, em) > 0.0 ? em : vec3(1.0)) * texture(uEmis, vUV).rgb;
  if (plain) em = vec3(0.0);
  col = (col * uExposure + em) * cav;
  col = col / (1.0 + col * 0.15);                        // soft shoulder, keeps highlights
  o = vec4(pow(col, vec3(1.0 / 2.2)), 1.0);
}`;

export const VIEW_MODES = [['lit', 'Lit'], ['base', 'Base colour (flat)'], ['clay', 'Clay (no textures)'], ['matcap', 'Matcap'],
  ['random', 'Random colours (per part)'], ['normals', 'Normals'], ['uv', 'UV checker'],
  ['problems', 'Problems'], ['density', 'Texel density']];
const MODE_ID = { lit: 0, base: 1, normals: 2, uv: 3, clay: 4, map: 5, matcap: 6, random: 7, problems: 8, density: 9 };
const INSPECT = new Set(['problems', 'density']);
// which problems the Inspect mode colours (flag bits of kurator/mesh3d/checks.py)
export const INSP_MASKS = { all: ['Everything', 255], overlap: ['UVs: overlapping or no area', 2 | 64], mirrored: ['UVs: mirrored', 1],
  mesh: ['Mesh: holes, non-manifold, flipped, degenerate', 4 | 8 | 16 | 32 | 128] };
// drawn in this order over the model (later ones on top): colour, label, flag names, bits
export const INSP_LEGEND = [['#408cff', 'Mirrored UVs', ['flipped'], 1], ['#ff3833', 'Overlapping UVs', ['overlap'], 2],
  ['#ff8c1f', 'Degenerate / no UV area', ['degenerate', 'nouv'], 68], ['#b85aff', 'Flipped (winding or normals)', ['winding', 'against'], 160],
  ['#ffdb1f', 'Open or non-manifold edges', ['open', 'nonmanifold'], 24]];
const hex3 = (h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16) / 255);
/** A texel density for people: px/m (and px/cm) when the units are known. */
export function fmtDensity(v, per) {
  if (v == null) return '–';
  if (per === 'm') return `${fmtNum(Math.round(v))} px/m (${(v / 100).toFixed(v < 1000 ? 2 : 1)} px/cm)`;
  return `${fmtNum(+v.toPrecision(3))} px per ${per || 'unit'}`;
}
const DENSITY_REFS = [256, 512, 1024, 2048, 4096];       // px/m, common game targets

// Matcaps: a lit sphere, drawn here (no image files). base: colour; spec: highlight strength and
// tightness; wrap: light reaching round the side (wax, jade); chrome: a reflected sky and ground
export const MATCAPS = {
  clay: { name: 'Clay', base: [0.74, 0.69, 0.64], spec: [0.18, 18], wrap: 0.15 },
  grey: { name: 'Studio grey', base: [0.62, 0.63, 0.66], spec: [0.35, 40], wrap: 0.05 },
  wax: { name: 'Red wax', base: [0.72, 0.14, 0.1], spec: [0.55, 60], wrap: 0.45 },
  jade: { name: 'Jade', base: [0.3, 0.62, 0.46], spec: [0.5, 80], wrap: 0.6 },
  skin: { name: 'Skin', base: [0.86, 0.6, 0.5], spec: [0.2, 24], wrap: 0.5 },
  chrome: { name: 'Chrome', chrome: true },
  toon: { name: 'Toon', base: [0.55, 0.7, 0.95], toon: true },
};

function matcapPixels(def, n = 256) {
  const px = new Uint8ClampedArray(n * n * 4);
  const L = norm([-0.45, 0.6, 0.66]), H = norm([L[0], L[1], L[2] + 1]);
  const lin = (c) => c ** 2.2, srgb = (c) => Math.round(255 * Math.min(1, Math.max(0, c)) ** (1 / 2.2));
  for (let j = 0; j < n; j++) {
    for (let i = 0; i < n; i++) {
      const x = ((i + 0.5) / n) * 2 - 1, y = 1 - ((j + 0.5) / n) * 2;
      const r2 = x * x + y * y;
      const k = (j * n + i) * 4;
      if (r2 > 1) { px[k + 3] = 255; continue; }
      const z = Math.sqrt(1 - r2), N = [x, y, z];
      let c;
      if (def.chrome) {   // reflection of the view ray: sky above, a dark horizon, warm ground
        const ry = 2 * N[1] * N[2];
        const sky = [0.85, 0.9, 1], ground = [0.35, 0.3, 0.26], band = [0.06, 0.06, 0.07];
        const t = ry > 0 ? Math.min(1, ry * 1.6) : Math.min(1, -ry * 2.2);
        const far = ry > 0 ? sky : ground;
        c = [0, 1, 2].map((q) => lin(band[q] + (far[q] - band[q]) * t) + 0.9 * Math.max(0, dot(N, H)) ** 120);
      } else if (def.toon) {
        const d = dot(N, L);
        const step = d > 0.55 ? 1 : d > 0.05 ? 0.62 : 0.32;
        c = def.base.map((b) => lin(b) * step + (dot(N, H) > 0.97 ? 0.5 : 0));
      } else {
        const d = dot(N, L);
        const diff = Math.max(0, (d + def.wrap) / (1 + def.wrap));
        const spec = def.spec[0] * Math.max(0, dot(N, H)) ** def.spec[1];
        const rim = 0.12 * (1 - z) ** 3;
        c = def.base.map((b) => lin(b) * (0.16 + 0.95 * diff) + spec + rim);
      }
      px[k] = srgb(c[0]); px[k + 1] = srgb(c[1]); px[k + 2] = srgb(c[2]); px[k + 3] = 255;
    }
  }
  return px;
}

/** A pleasant colour per part (mode Random colours), the same every time for the same part. */
function partColour(i) {
  const h = (i * 0.61803398875 + 0.12) % 1;
  const f = (n) => { const k = (n + h * 6) % 6; return 0.62 - 0.42 * Math.max(0, Math.min(k, 4 - k, 1)); };
  return [f(5), f(3), f(1)];
}
const ROLE_SLOT = { base: 0, normal: 1, emissive: 2, occlusion: 3, metal_rough: 4 };
const ROLE_LABEL = { base: 'Base colour', normal: 'Normal', emissive: 'Emissive', occlusion: 'Occlusion', metal_rough: 'Metal / rough',
  roughness: 'Roughness', metallic: 'Metallic', opacity: 'Opacity', specular: 'Specular', height: 'Height' };
// Lights in world space (key, fill, rim): direction, colour × intensity; sky and ground ambient
const BG_VS = `#version 300 es
in vec2 p; out vec2 q;
void main() { q = p; gl_Position = vec4(p, 0.9999, 1.0); }`;
const BG_FS = `#version 300 es
precision highp float;
uniform sampler2D uEnvMap; uniform mat3 uToWorld; uniform float uEnvYaw, uLod, uScale, uTanY, uAspect;
in vec2 q; out vec4 o;
const float PI = 3.14159265;
void main() {
  vec3 d = uToWorld * normalize(vec3(q.x * uTanY * uAspect, q.y * uTanY, -1.0));
  float c = cos(uEnvYaw), s = sin(uEnvYaw);
  d = vec3(d.x * c - d.z * s, d.y, d.x * s + d.z * c);
  vec3 col = textureLod(uEnvMap, vec2(atan(d.x, -d.z) / (2.0 * PI) + 0.5, 0.5 - asin(clamp(d.y, -1.0, 1.0)) / PI), uLod).rgb * uScale;
  col = col / (1.0 + col * 0.15);
  o = vec4(pow(col, vec3(1.0 / 2.2)), 1.0);
}`;

let hdriList = null;                  // the library's HDRIs, for the Lights menu (fetched once per page)
export function forgetHdris() { hdriList = null; }

export const LIGHTS = {
  studio: { name: 'Studio', dirs: [[-0.45, 0.75, 0.5], [0.7, 0.25, 0.55], [0.15, 0.45, -0.9]],
    cols: [[1.05, 1.0, 0.95], [0.32, 0.34, 0.38], [0.55, 0.55, 0.6]], sky: [0.34, 0.36, 0.4], ground: [0.16, 0.15, 0.14] },
  sun: { name: 'Sun and sky', dirs: [[0.35, 0.85, 0.4], [0, 1, 0], [0, -1, 0]],
    cols: [[1.6, 1.5, 1.3], [0, 0, 0], [0, 0, 0]], sky: [0.3, 0.38, 0.5], ground: [0.15, 0.12, 0.09] },
  rim: { name: 'Rim light', dirs: [[0.2, 0.3, -0.95], [-0.8, 0.3, -0.4], [-0.3, 0.5, 0.8]],
    cols: [[1.4, 1.35, 1.3], [0.7, 0.75, 0.9], [0.25, 0.25, 0.27]], sky: [0.12, 0.13, 0.16], ground: [0.05, 0.05, 0.05] },
  head: { name: 'Headlight', head: true, dirs: [[0.2, 0.25, 1], [0, 1, 0], [0, 0, 0]],
    cols: [[1.15, 1.15, 1.15], [0.15, 0.15, 0.15], [0, 0, 0]], sky: [0.22, 0.22, 0.24], ground: [0.12, 0.12, 0.12] },
  soft: { name: 'Soft (even)', dirs: [[0, 1, 0], [0, 0, 1], [0, 0, -1]],
    cols: [[0.35, 0.35, 0.35], [0.3, 0.3, 0.3], [0.3, 0.3, 0.3]], sky: [0.75, 0.75, 0.78], ground: [0.45, 0.44, 0.42] },
};

const mat = {
  persp(fovy, aspect, near, far) {
    const f = 1 / Math.tan(fovy / 2), nf = 1 / (near - far);
    return new Float32Array([f / aspect, 0, 0, 0, 0, f, 0, 0, 0, 0, (far + near) * nf, -1, 0, 0, 2 * far * near * nf, 0]);
  },
  // camera on a sphere around the target (yaw/pitch in radians); returns a view matrix
  orbit(target, dist, yaw, pitch) {
    const cp = Math.cos(pitch), sp = Math.sin(pitch), cy = Math.cos(yaw), sy = Math.sin(yaw);
    const eye = [target[0] + dist * cp * sy, target[1] + dist * sp, target[2] + dist * cp * cy];
    const z = norm(sub(eye, target));
    const x = norm(cross([0, 1, 0], z));
    const y = cross(z, x);
    return {
      eye, x, y, z,
      m: new Float32Array([x[0], y[0], z[0], 0, x[1], y[1], z[1], 0, x[2], y[2], z[2], 0,
        -dot(x, eye), -dot(y, eye), -dot(z, eye), 1]),
    };
  },
};
const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const norm = (a) => { const l = Math.hypot(...a) || 1; return [a[0] / l, a[1] / l, a[2] / l]; };

export class MeshView {
  constructor(parent) {
    this.canvas = document.createElement('canvas');
    this.canvas.className = 'meshview';
    parent.append(this.canvas);
    this.gl = this.canvas.getContext('webgl2', { antialias: true, alpha: true, premultipliedAlpha: true });
    this.ok = !!this.gl;
    this.token = 0;
    this.n = 0;
    this.groups = [];
    this.mats = [];
    this.texs = [];
    const P = prefs.get('mesh', {});
    this.mode = P.mode || 'lit';
    this.lights = LIGHTS[P.lights] || /^hdri:\d+$/.test(P.lights || '') ? P.lights : 'studio';
    this.lightYaw = 0;
    this.envBehind = P.behind !== false;
    this.env = null;                     // {id, name, levels, sh, mean} of the HDRI lighting the model
    this.smoothPref = P.smooth ?? null;   // null: from the file (smooth when it has normals)
    this.dxNormals = !!P.dx;
    this.matcap = MATCAPS[P.matcap] ? P.matcap : 'clay';
    this.cavity = !!P.cavity;
    this.inspMask = INSP_MASKS[P.inspMask] ? P.inspMask : 'all';
    this.inspRef = P.inspRef || 'median';      // 'median' of the model, or px/m
    this.insp = null;                          // {head, error, loading} of the Inspect data for this model
    this.showMap = null;
    this.onChange = () => {};
    if (this.ok) this.initGL();
    this.bind();
    this.ro = new ResizeObserver(() => this.draw());
    this.ro.observe(this.canvas);
  }

  savePrefs() {
    prefs.set('mesh', { mode: this.mode, lights: this.lights, smooth: this.smoothPref, dx: this.dxNormals, matcap: this.matcap, cavity: this.cavity,
      behind: this.envBehind, inspMask: this.inspMask, inspRef: this.inspRef });
  }

  /** Inspect modes: per-vertex problem flags and texel density from the server (fetched once per model). */
  async ensureInspect() {
    if (!this.n || this.insp?.id === this.id || this.loc.insp < 0) return;
    const id = this.id, token = this.token;
    this.insp = { id, loading: true };
    this.onChange();
    try {
      const r = await fetch(`/api/items/${id}/inspect/vertices`);
      if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || r.statusText);
      const buf = await r.arrayBuffer();
      if (token !== this.token) return;
      const dv = new DataView(buf);
      if (dv.getUint32(0, true) !== 0x534e494b) throw new Error('bad inspect data');   // 'KINS'
      const hl = dv.getUint32(4, true);
      const head = JSON.parse(new TextDecoder().decode(new Uint8Array(buf, 8, hl)));
      const nv = head.vertices, nt = head.triangles;
      if (nv !== this.head.vertices || nt !== this.head.triangles) throw new Error('the model changed - open it again');
      const off = 8 + hl, pad = (4 - (nt % 4)) % 4;
      const flags = new Uint8Array(buf, off, nt);
      const gl = this.gl;
      if (head.density) {
        gl.bindVertexArray(this.vao);
        gl.bindBuffer(gl.ARRAY_BUFFER, this.bufs.insp);
        gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(buf, off + nt + pad, nv), gl.STATIC_DRAW);
        gl.enableVertexAttribArray(this.loc.insp);
        gl.vertexAttribPointer(this.loc.insp, 1, gl.FLOAT, false, 0, 0);
        gl.bindVertexArray(null);
      }
      this.insp = { id, head, flags, madeFor: null, ranges: [] };
    } catch (e) {
      if (token === this.token) this.insp = { id, error: e.message };
    }
    this.draw();
    this.onChange();
  }

  /** The problem triangles, one index range per colour (for the chosen kind of problem), drawn again
   * over the model: exact per triangle, where colours at the vertices would bleed over big faces. */
  inspectRanges() {
    const st = this.insp;
    if (!st?.flags) return [];
    const mask = INSP_MASKS[this.inspMask][1];
    if (st.madeFor === mask) return st.ranges;
    const idx = this.geo.idx, fl = st.flags, nt = fl.length;
    const parts = INSP_LEGEND.map(([c, , , bits]) => ({ col: hex3(c), bits: bits & mask, list: [] }));
    for (let t = 0; t < nt; t++) {
      const f = fl[t] & mask;
      if (!f) continue;
      for (let k = parts.length - 1; k >= 0; k--) {         // the colour on top only
        if (f & parts[k].bits) { parts[k].list.push(t); break; }
      }
    }
    const total = parts.reduce((a, p) => a + p.list.length, 0);
    const out = new Uint32Array(total * 3);
    let o = 0;
    st.ranges = parts.map((p) => {
      const start = o;
      for (const t of p.list) { out[o++] = idx[t * 3]; out[o++] = idx[t * 3 + 1]; out[o++] = idx[t * 3 + 2]; }
      return { col: p.col, start, count: o - start };
    }).filter((r) => r.count);
    const gl = this.gl;
    gl.bindVertexArray(null);                                 // (an element buffer bound with the VAO would become its own)
    if (!this.bufs.inspIdx) this.bufs.inspIdx = gl.createBuffer();
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, this.bufs.inspIdx);
    gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, out, gl.STATIC_DRAW);
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, null);
    st.madeFor = mask;
    return st.ranges;
  }

  /** The texel density the colours compare with, in pixels per unit of the model. */
  densityRef() {
    const h = this.insp?.head;
    if (!h?.median) return 1;
    if (this.inspRef !== 'median' && h.per_m) return +this.inspRef * (h.median / h.per_m);   // px/m -> px/unit
    return h.median;
  }

  /** An HDRI from the library as the light (and, if wanted, the background). */
  async loadEnv(id) {
    if (this.env?.id === id || this.envLoading === id) return;
    this.envLoading = id;
    try {
      const r = await fetch(`/api/items/${id}/env`);
      if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || r.statusText);
      const buf = await r.arrayBuffer();
      const dv = new DataView(buf);
      if (dv.getUint32(0, true) !== 0x564e454b) throw new Error('bad environment data');   // 'KENV'
      const hl = dv.getUint32(4, true);
      const head = JSON.parse(new TextDecoder().decode(new Uint8Array(buf, 8, hl)));
      if (this.envLoading !== id) return;
      const gl = this.gl;
      gl.bindTexture(gl.TEXTURE_2D, this.envTex);
      gl.pixelStorei(gl.UNPACK_ALIGNMENT, 2);
      let off = 8 + hl;
      head.levels.forEach(([w, h], k) => {
        gl.texImage2D(gl.TEXTURE_2D, k, gl.RGB16F, w, h, 0, gl.RGB, gl.HALF_FLOAT, new Uint16Array(buf, off, w * h * 3));
        off += w * h * 6;
      });
      gl.pixelStorei(gl.UNPACK_ALIGNMENT, 4);                // back to the default for the model's textures
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAX_LEVEL, head.levels.length - 1);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.REPEAT);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
      this.env = { id, levels: head.levels, sh: head.sh.flat(), mean: head.mean || 1, sun: head.hdri?.sun };
      if (this.env.sun && !this.envTurned) this.lightYaw = 0;
    } catch (e) {
      this.env = null;
      this.onEnvError?.(e);
      if (this.lights === `hdri:${id}`) this.lights = 'studio';
    } finally {
      if (this.envLoading === id) this.envLoading = null;
    }
    this.draw();
    this.onChange();
  }

  initGL() {
    const gl = this.gl;
    const sh = (type, src) => {
      const s = gl.createShader(type);
      gl.shaderSource(s, src); gl.compileShader(s);
      if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s));
      return s;
    };
    const p = gl.createProgram();
    gl.attachShader(p, sh(gl.VERTEX_SHADER, VS));
    gl.attachShader(p, sh(gl.FRAGMENT_SHADER, FS));
    gl.linkProgram(p);
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p));
    this.prog = p;
    const U = (n) => gl.getUniformLocation(p, n);
    this.loc = { pos: gl.getAttribLocation(p, 'aPos'), nrm: gl.getAttribLocation(p, 'aNrm'), uv: gl.getAttribLocation(p, 'aUV'),
      col: gl.getAttribLocation(p, 'aCol'), curv: gl.getAttribLocation(p, 'aCurv'), insp: gl.getAttribLocation(p, 'aDens'), inspCol: U('uInspCol'), ref: U('uRef'), view: U('uView'), proj: U('uProj'), mode: U('uMode'), smooth: U('uSmooth'),
      color: U('uColor'), emissive: U('uEmissive'), metalF: U('uMetalF'), roughF: U('uRoughF'), vcol: U('uVCol'), has: U('uHas'), showMap: U('uShowMap'), normalY: U('uNormalY'),
      lightDir: U('uLightDir'), lightCol: U('uLightCol'), sky: U('uSky'), ground: U('uGround'), exposure: U('uExposure'),
      samplers: ['uBase', 'uNormal', 'uEmis', 'uOcc', 'uMR', 'uMatcap'].map(U), partCol: U('uPartCol'), cavity: U('uCavity'), radius: U('uRadius'),
      env: U('uEnv'), envMap: U('uEnvMap'), sh: U('uSH'), toWorld: U('uToWorld'), envYaw: U('uEnvYaw'), envLod: U('uEnvLod'), envScale: U('uEnvScale') };
    const bp = gl.createProgram();
    gl.attachShader(bp, sh(gl.VERTEX_SHADER, BG_VS));
    gl.attachShader(bp, sh(gl.FRAGMENT_SHADER, BG_FS));
    gl.linkProgram(bp);
    if (!gl.getProgramParameter(bp, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(bp));
    const B = (n) => gl.getUniformLocation(bp, n);
    this.bg = { prog: bp, p: gl.getAttribLocation(bp, 'p'), map: B('uEnvMap'), toWorld: B('uToWorld'), yaw: B('uEnvYaw'), lod: B('uLod'),
      scale: B('uScale'), tanY: B('uTanY'), aspect: B('uAspect'), vao: gl.createVertexArray(), buf: gl.createBuffer() };
    gl.bindVertexArray(this.bg.vao);
    gl.bindBuffer(gl.ARRAY_BUFFER, this.bg.buf);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    gl.enableVertexAttribArray(this.bg.p);
    gl.vertexAttribPointer(this.bg.p, 2, gl.FLOAT, false, 0, 0);
    gl.bindVertexArray(null);
    this.envTex = gl.createTexture();
    this.vao = gl.createVertexArray();
    this.bufs = { pos: gl.createBuffer(), nrm: gl.createBuffer(), uv: gl.createBuffer(), col: gl.createBuffer(), idx: gl.createBuffer(), curv: gl.createBuffer(), insp: gl.createBuffer() };
    this.white = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, this.white);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, 1, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array([255, 255, 255, 255]));
    this.matcapTex = gl.createTexture();
    this.matcapMade = null;
  }

  /** Per-vertex curvature for the cavity: along each edge, how much the normal turns per length
   * (positive on ridges, negative in hollows), averaged at each point. Vertices split for UV seams
   * or hard edges count as one point with their normals averaged, so creases show too. */
  ensureCurvature() {
    if (!this.geo || this.curvFor === this.id || this.loc.curv < 0) return;
    this.curvFor = this.id;
    const { pos, nrm, idx } = this.geo;
    const nv = pos.length / 3;
    // weld split vertices: the same position (to 1/100000 of the model) is one point
    const lo = this.head.min, span = Math.max(1e-12, ...[0, 1, 2].map((k) => this.head.max[k] - lo[k]));
    const q = (v, k) => Math.round(((v - lo[k]) / span) * 100000);
    const ids = new Map(), weld = new Uint32Array(nv);
    for (let i = 0; i < nv; i++) {
      const key = q(pos[i * 3], 0) * 17179869184 + q(pos[i * 3 + 1], 1) * 131072 + q(pos[i * 3 + 2], 2);
      let w = ids.get(key);
      if (w === undefined) { w = ids.size; ids.set(key, w); }
      weld[i] = w;
    }
    const nw = ids.size, wn = new Float32Array(nw * 3), wp = new Float32Array(nw * 3);
    for (let i = 0; i < nv; i++) {
      const w = weld[i];
      for (let k = 0; k < 3; k++) { wn[w * 3 + k] += nrm[i * 4 + k] / 127; wp[w * 3 + k] = pos[i * 3 + k]; }
    }
    for (let w = 0; w < nw; w++) {
      const l = Math.hypot(wn[w * 3], wn[w * 3 + 1], wn[w * 3 + 2]) || 1;
      for (let k = 0; k < 3; k++) wn[w * 3 + k] /= l;
    }
    const sum = new Float32Array(nw), cnt = new Uint16Array(nw);
    const edge = (a, b) => {
      if (a === b) return;
      let dd = 0, dn = 0;
      for (let k = 0; k < 3; k++) {
        const dp = wp[b * 3 + k] - wp[a * 3 + k];
        dd += dp * dp; dn += (wn[b * 3 + k] - wn[a * 3 + k]) * dp;
      }
      if (dd <= 0) return;
      const c = dn / dd;
      sum[a] += c; sum[b] += c;
      if (cnt[a] < 65535) cnt[a]++;
      if (cnt[b] < 65535) cnt[b]++;
    };
    for (let t = 0; t < idx.length; t += 3) {
      const a = weld[idx[t]], b = weld[idx[t + 1]], c = weld[idx[t + 2]];
      edge(a, b); edge(b, c); edge(c, a);
    }
    const curv = new Float32Array(nv);
    for (let i = 0; i < nv; i++) { const w = weld[i]; curv[i] = cnt[w] ? sum[w] / cnt[w] : 0; }
    const gl = this.gl;
    gl.bindVertexArray(this.vao);
    gl.bindBuffer(gl.ARRAY_BUFFER, this.bufs.curv);
    gl.bufferData(gl.ARRAY_BUFFER, curv, gl.STATIC_DRAW);
    gl.enableVertexAttribArray(this.loc.curv);
    gl.vertexAttribPointer(this.loc.curv, 1, gl.FLOAT, false, 0, 0);
    gl.bindVertexArray(null);
  }

  /** The chosen matcap as a texture (drawn when first needed). */
  bindMatcap() {
    const gl = this.gl;
    gl.activeTexture(gl.TEXTURE5);
    gl.bindTexture(gl.TEXTURE_2D, this.matcapTex);
    if (this.matcapMade === this.matcap) return;
    this.matcapMade = this.matcap;
    const n = 256;
    gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, true);   // row 0 of the pixels is the top of the sphere
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, n, n, 0, gl.RGBA, gl.UNSIGNED_BYTE, matcapPixels(MATCAPS[this.matcap], n));
    gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false);
    gl.generateMipmap(gl.TEXTURE_2D);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
  }

  /** Fetch and show the geometry of a catalog item. Resolves to the header info. */
  async load(id, onProgress = () => {}) {
    const token = ++this.token;
    this.n = 0;
    this.freeTextures();
    this.draw();
    if (!this.ok) throw new Error('This browser has no WebGL 2 - the 3D view is not available.');
    onProgress(0, 0);   // 0 of unknown: the server is still reading (or Blender converting) the file
    const r = await fetch(`/api/mesh/${id}`);
    if (!r.ok) {
      let msg = r.statusText;
      try { msg = (await r.json()).detail || msg; } catch { /* binary */ }
      throw new Error(msg);
    }
    const total = +(r.headers.get('X-Mesh-Bytes') || 0);
    const parts = [];
    let got = 0;
    const reader = r.body.getReader();
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      if (token !== this.token) { reader.cancel(); return null; }
      parts.push(value);
      got += value.length;
      onProgress(got, total);
    }
    const all = new Uint8Array(got);
    let o = 0;
    for (const p of parts) { all.set(p, o); o += p.length; }
    const buf = all.buffer;
    if (token !== this.token) return null;
    const dv = new DataView(buf);
    if (dv.getUint32(0, true) !== 0x48534d4b) throw new Error('bad mesh data');   // 'KMSH'
    const hl = dv.getUint32(4, true);
    const head = JSON.parse(new TextDecoder().decode(new Uint8Array(buf, 8, hl)));
    const nv = head.vertices;
    let off = 8 + hl;
    const take = (Type, n) => { const a = new Type(buf, off, n); off += a.byteLength; return a; };
    const pos = take(Float32Array, nv * 3);
    const nrm = take(Int8Array, nv * 4);
    const uv = head.uv ? take(Float32Array, nv * 2) : null;
    const col = take(Uint8Array, nv * 4);
    const idx = take(Uint32Array, head.triangles * 3);
    const gl = this.gl;
    gl.bindVertexArray(this.vao);
    const attr = (b, loc, data, size, type, normalized) => {
      gl.bindBuffer(gl.ARRAY_BUFFER, b);
      gl.bufferData(gl.ARRAY_BUFFER, data, gl.STATIC_DRAW);
      gl.enableVertexAttribArray(loc);
      gl.vertexAttribPointer(loc, size, type, normalized, 0, 0);
    };
    attr(this.bufs.pos, this.loc.pos, pos, 3, gl.FLOAT, false);
    attr(this.bufs.nrm, this.loc.nrm, nrm, 4, gl.BYTE, true);
    attr(this.bufs.col, this.loc.col, col, 4, gl.UNSIGNED_BYTE, true);
    if (uv && this.loc.uv >= 0) attr(this.bufs.uv, this.loc.uv, uv, 2, gl.FLOAT, false);
    else if (this.loc.uv >= 0) { gl.disableVertexAttribArray(this.loc.uv); gl.vertexAttrib2f(this.loc.uv, 0, 0); }
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, this.bufs.idx);
    gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, idx, gl.STATIC_DRAW);
    if (this.loc.curv >= 0) { gl.disableVertexAttribArray(this.loc.curv); gl.vertexAttrib1f(this.loc.curv, 0); }
    if (this.loc.insp >= 0) { gl.disableVertexAttribArray(this.loc.insp); gl.vertexAttrib1f(this.loc.insp, 0); }
    gl.bindVertexArray(null);
    this.insp = null;
    this.geo = { pos, nrm, idx };   // for the cavity, worked out when first wanted
    this.curvFor = null;
    this.n = idx.length;
    this.head = head;
    this.id = id;
    this.mats = head.materials || [];
    this.groups = head.groups?.length ? head.groups : [{ start: 0, count: head.triangles, material: -1 }];
    this.texs = new Array(head.textures || 0).fill(null);
    this.smooth = this.smoothPref ?? head.normals === 'file';
    this.center = [0, 1, 2].map((k) => (head.min[k] + head.max[k]) / 2);
    this.radius = Math.max(1e-9, Math.hypot(...[0, 1, 2].map((k) => head.max[k] - head.min[k])) / 2);
    this.reset();
    if (head.uv) this.loadTextures(id, token);
    return head;
  }

  /** Textures arrive after the geometry: the model shows in plain colours first. */
  loadTextures(id, token) {
    const gl = this.gl;
    const roleOf = new Map();
    for (const m of this.mats) for (const [role, e] of Object.entries(m.maps || {})) if (e.tex != null) roleOf.set(e.tex, role);
    for (let k = 0; k < this.texs.length; k++) {
      const role = roleOf.get(k);
      if (!(role in ROLE_SLOT)) continue;   // maps the viewer doesn't use (height, specular...) aren't fetched
      const img = new Image();
      img.decoding = 'async';
      img.onload = () => {
        if (token !== this.token) return;
        const t = gl.createTexture();
        gl.bindTexture(gl.TEXTURE_2D, t);
        const srgb = role === 'base' || role === 'emissive';
        gl.pixelStorei(gl.UNPACK_COLORSPACE_CONVERSION_WEBGL, gl.NONE);
        gl.texImage2D(gl.TEXTURE_2D, 0, srgb ? gl.SRGB8_ALPHA8 : gl.RGBA8, gl.RGBA, gl.UNSIGNED_BYTE, img);
        gl.generateMipmap(gl.TEXTURE_2D);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.REPEAT);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.REPEAT);
        const ext = gl.getExtension('EXT_texture_filter_anisotropic');
        if (ext) gl.texParameterf(gl.TEXTURE_2D, ext.TEXTURE_MAX_ANISOTROPY_EXT, 8);
        this.texs[k] = t;
        this.draw();
        this.onChange();
      };
      img.onerror = () => { if (token === this.token) { this.texs[k] = false; this.onChange(); } };
      img.src = `/api/mesh/${id}/tex/${k}`;
    }
  }

  freeTextures() {
    if (!this.ok) return;
    for (const t of this.texs) if (t) this.gl.deleteTexture(t);
    this.texs = [];
  }

  texUrl(k, size = 256) { return `/api/mesh/${this.id}/tex/${k}?s=${size}`; }

  clear() { this.token++; this.n = 0; this.freeTextures(); this.draw(); }

  reset() {
    this.yaw = 0.61; this.pitch = 0.42;   // same 3/4 view as the thumbnails
    this.target = [...(this.center || [0, 0, 0])];
    this.dist = (this.radius || 1) / Math.sin((35 * Math.PI) / 360) * 1.05;
    this.draw();
  }

  set(opts) {
    if (opts.mode) { this.mode = opts.mode; this.showMap = null; }
    if (opts.showMap !== undefined) { this.showMap = opts.showMap; }
    if (opts.lights) this.lights = opts.lights;
    if (opts.behind != null) this.envBehind = opts.behind;
    if (opts.smooth != null) { this.smooth = opts.smooth; this.smoothPref = opts.smooth; }
    if (opts.dx != null) this.dxNormals = opts.dx;
    if (opts.matcap && MATCAPS[opts.matcap]) { this.matcap = opts.matcap; if (!opts.mode) { this.mode = 'matcap'; this.showMap = null; } }
    if (opts.cavity != null) this.cavity = opts.cavity;
    if (opts.inspMask && INSP_MASKS[opts.inspMask]) this.inspMask = opts.inspMask;
    if (opts.inspRef) this.inspRef = opts.inspRef;
    this.savePrefs();
    this.draw();
    this.onChange();
  }

  /** Matcap mode, or its next matcap; returns the matcap's name. */
  nextMatcap() {
    const keys = Object.keys(MATCAPS);
    this.set(this.mode === 'matcap' ? { matcap: keys[(keys.indexOf(this.matcap) + 1) % keys.length] } : { mode: 'matcap' });
    return MATCAPS[this.matcap].name;
  }

  cycleLights() {
    const keys = [...Object.keys(LIGHTS), ...(hdriList || []).map((h) => `hdri:${h.id}`)];
    this.set({ lights: keys[(keys.indexOf(this.lights) + 1) % keys.length] });
    return LIGHTS[this.lights]?.name || (hdriList || []).find((h) => `hdri:${h.id}` === this.lights)?.name || 'HDRI';
  }

  draw() {
    if (!this.ok) return;
    if (this._raf) return;
    this._raf = requestAnimationFrame(() => { this._raf = 0; this.render(); });
  }

  render() {
    const gl = this.gl, c = this.canvas;
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const w = Math.max(1, Math.round(c.clientWidth * dpr)), h = Math.max(1, Math.round(c.clientHeight * dpr));
    if (c.width !== w || c.height !== h) { c.width = w; c.height = h; }
    gl.viewport(0, 0, w, h);
    gl.clearColor(0, 0, 0, 0);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    if (!this.n) return;
    const hdri = /^hdri:(\d+)$/.exec(this.lights || '');
    if (hdri && this.env?.id !== +hdri[1]) this.loadEnv(+hdri[1]);
    const env = hdri && this.env?.id === +hdri[1] ? this.env : null;
    const cam = mat.orbit(this.target, this.dist, this.yaw, this.pitch);
    const toWorld = new Float32Array([...cam.x, ...cam.y, ...cam.z]);
    const envScale = env ? 0.6 / env.mean : 1;
    if (env && this.envBehind && this.mode !== 'matcap') {       // the HDRI behind the model, a little soft
      const b = this.bg;
      gl.disable(gl.DEPTH_TEST);
      gl.useProgram(b.prog);
      gl.activeTexture(gl.TEXTURE6);
      gl.bindTexture(gl.TEXTURE_2D, this.envTex);
      gl.uniform1i(b.map, 6);
      gl.uniformMatrix3fv(b.toWorld, false, toWorld);
      gl.uniform1f(b.yaw, this.lightYaw); gl.uniform1f(b.lod, 1.0); gl.uniform1f(b.scale, envScale);
      gl.uniform1f(b.tanY, Math.tan((35 * Math.PI) / 360)); gl.uniform1f(b.aspect, w / h);
      gl.bindVertexArray(b.vao);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
      gl.bindVertexArray(null);
    }
    gl.enable(gl.DEPTH_TEST);
    gl.useProgram(this.prog);
    const L = this.loc;
    this.cam = cam;
    const near = Math.max(this.dist - this.radius * 2, this.dist * 0.001);
    gl.uniformMatrix4fv(L.view, false, cam.m);
    gl.uniformMatrix4fv(L.proj, false, mat.persp((35 * Math.PI) / 180, w / h, near, this.dist + this.radius * 2));
    gl.uniform1i(L.env, env ? 1 : 0);
    gl.activeTexture(gl.TEXTURE6);
    gl.bindTexture(gl.TEXTURE_2D, env ? this.envTex : this.white);
    gl.uniform1i(L.envMap, 6);
    if (env) {
      gl.uniform3fv(L.sh, env.sh);
      gl.uniformMatrix3fv(L.toWorld, false, toWorld);
      gl.uniform1f(L.envYaw, this.lightYaw);
      gl.uniform1f(L.envLod, env.levels.length - 1);
      gl.uniform1f(L.envScale, envScale);
    }
    // lights: world space (turned by Alt+drag), or fixed to the camera for the headlight
    const preset = LIGHTS[this.lights] || LIGHTS.studio;
    const cy = Math.cos(this.lightYaw), sy = Math.sin(this.lightYaw);
    const dirs = [], cols = [];
    for (let i = 0; i < 3; i++) {
      let d = preset.dirs[i];
      if (preset.head) d = norm(d);
      else {
        d = [d[0] * cy + d[2] * sy, d[1], -d[0] * sy + d[2] * cy];
        d = [dot(cam.x, d), dot(cam.y, d), dot(cam.z, d)];   // to view space
      }
      dirs.push(...d);
      cols.push(...preset.cols[i]);
    }
    gl.uniform3fv(L.lightDir, dirs);
    gl.uniform3fv(L.lightCol, cols);
    gl.uniform3fv(L.sky, preset.sky.map((x) => x ** 2.2 * 2.2));
    gl.uniform3fv(L.ground, preset.ground.map((x) => x ** 2.2 * 2.2));
    gl.uniform1f(L.exposure, 1.0);
    gl.uniform1i(L.mode, this.showMap != null ? MODE_ID.map : MODE_ID[this.mode] ?? 0);
    gl.uniform1i(L.smooth, this.smooth ? 1 : 0);
    gl.uniform1f(L.normalY, this.dxNormals ? 1 : -1);
    gl.uniform1i(L.showMap, ROLE_SLOT[this.showMap] ?? 0);
    L.samplers.forEach((s, k) => gl.uniform1i(s, k));
    if (this.cavity) this.ensureCurvature();
    if (INSPECT.has(this.mode) && this.showMap == null) this.ensureInspect();
    gl.uniform4f(L.inspCol, 0, 0, 0, 0);
    gl.uniform1f(L.ref, this.densityRef());
    gl.uniform1i(L.cavity, this.cavity ? 1 : 0);
    gl.uniform1f(L.radius, this.radius || 1);
    this.bindMatcap();
    gl.bindVertexArray(this.vao);
    this.groups.forEach((g, gi) => {
      const m = this.mats[g.material] || null;
      const has = [0, 0, 0, 0, 0];
      for (const [role, slot] of Object.entries(ROLE_SLOT)) {
        const e = m?.maps?.[role];
        const t = e?.tex != null ? this.texs[e.tex] : null;
        gl.activeTexture(gl.TEXTURE0 + slot);
        gl.bindTexture(gl.TEXTURE_2D, t || this.white);
        has[slot] = t ? 1 : 0;
      }
      gl.uniform1iv(L.has, has);
      gl.uniform1i(L.vcol, m ? 0 : 1);   // per-face colours only where no material says otherwise
      const c = m?.color || [1, 1, 1, 1];
      gl.uniform4f(L.color, c[0], c[1], c[2], c[3] ?? 1);
      const e = m?.emissive || [0, 0, 0];
      gl.uniform3f(L.emissive, e[0], e[1], e[2]);
      gl.uniform1f(L.metalF, m?.metal ?? -1);
      gl.uniform1f(L.roughF, m?.rough ?? -1);
      gl.uniform3fv(L.partCol, partColour(gi));
      gl.drawElements(gl.TRIANGLES, g.count * 3, gl.UNSIGNED_INT, g.start * 12);
    });
    if (this.mode === 'problems' && this.showMap == null && this.insp?.flags) {   // the problem triangles on top
      const ranges = this.inspectRanges();
      gl.bindVertexArray(this.vao);
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, this.bufs.inspIdx);
      gl.enable(gl.POLYGON_OFFSET_FILL);
      gl.polygonOffset(-1, -2);
      gl.depthFunc(gl.LEQUAL);
      for (const r of ranges) {
        gl.uniform4f(L.inspCol, r.col[0], r.col[1], r.col[2], 1);
        gl.drawElements(gl.TRIANGLES, r.count, gl.UNSIGNED_INT, r.start * 4);
      }
      gl.disable(gl.POLYGON_OFFSET_FILL);
      gl.depthFunc(gl.LESS);
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, this.bufs.idx);       // the VAO's own triangles back
    }
    gl.bindVertexArray(null);
  }

  /** The control strip: view mode, lights, shading, and the maps each material uses. */
  controls() {
    const box = el('div', { class: 'mv-controls' });
    const paint = () => {
      const head = this.head;
      if (!head) { setKids(box); return; }
      const sel = (opts, v, on) => { const s = el('select', {}, opts.map(([k, t]) => el('option', { value: k, text: t }))); s.value = v; s.onchange = () => on(s.value); return s; };
      const mapsRows = [];
      const seen = new Set();
      for (const m of this.mats) {
        for (const [role, e] of Object.entries(m.maps || {})) {
          const key = `${role}:${e.tex ?? e.name}`;
          if (seen.has(key)) continue;
          seen.add(key);
          const usable = role in ROLE_SLOT && e.tex != null;
          const state = !e.found ? 'missing' : usable && this.texs[e.tex] === false ? 'unreadable' : '';
          mapsRows.push(el('button', {
            class: 'mv-map' + (this.showMap === role ? ' on' : '') + (state ? ' bad' : ''), type: 'button',
            title: `${ROLE_LABEL[role] || role}: ${e.name}${e.embedded ? ' (inside the model)' : ''}${state === 'missing' ? ' - not found next to the model' : state ? ' - this format can\'t be shown' : usable ? ' - click to show only this map' : ''}`,
            onclick: () => { if (usable) this.set({ showMap: this.showMap === role ? null : role }); } },
          e.found && e.tex != null && state === '' ? el('img', { src: this.texUrl(e.tex, 96), alt: '' }) : el('span', { class: 'mv-nomap', text: state === 'missing' ? '?' : '–' }),
          el('span', { class: 'mv-role', text: ROLE_LABEL[role] || role }), el('span', { class: 'mv-name', text: e.name })));
        }
      }
      setKids(box,
        el('div', { class: 'mv-row' },
          sel(VIEW_MODES, this.mode, (v) => this.set({ mode: v })),
          this.mode === 'matcap' ? sel(Object.entries(MATCAPS).map(([k, m]) => [k, m.name]), this.matcap, (v) => this.set({ matcap: v }))
            : this.lightsSelect()),
        INSPECT.has(this.mode) ? this.inspectControls(sel) : null,
        /^hdri:/.test(this.lights) && this.mode !== 'matcap' ? el('div', { class: 'mv-row' },
          el('label', { class: 'chk', title: 'The HDRI behind the model (else the viewer\'s background)' },
            (() => { const c = el('input', { type: 'checkbox' }); c.checked = this.envBehind; c.onchange = () => this.set({ behind: c.checked }); return c; })(), 'Show it behind'),
          this.envLoading ? el('span', { class: 'mv-hint', text: 'reading the HDRI…' }) : null) : null,
        el('div', { class: 'mv-row' },
          el('label', { class: 'chk', title: 'Ridges lighter, hollows darker - like Blender\'s cavity (C)' },
            (() => { const c = el('input', { type: 'checkbox' }); c.checked = this.cavity; c.onchange = () => this.set({ cavity: c.checked }); return c; })(), 'Cavity'),
          el('label', { class: 'chk', title: 'Smooth shading with the normals of the file (or averaged ones)' },
            (() => { const c = el('input', { type: 'checkbox' }); c.checked = this.smooth; c.onchange = () => this.set({ smooth: c.checked }); return c; })(), 'Smooth'),
          mapsRows.some((r) => r.textContent.includes('Normal')) ? el('label', { class: 'chk', title: 'Normal maps made for DirectX / Unreal (green channel down)' },
            (() => { const c = el('input', { type: 'checkbox' }); c.checked = this.dxNormals; c.onchange = () => this.set({ dx: c.checked }); return c; })(), 'DirectX normals') : null),
        mapsRows.length ? el('div', { class: 'mv-maps' }, mapsRows)
          : el('div', { class: 'mv-hint', text: head.uv ? 'No texture maps assigned.' : 'No texture coordinates: shown in material colours.' }),
        el('div', { class: 'mv-hint', text: /^hdri:/.test(this.lights) ? 'Alt+drag: turn the HDRI · L: next light' : 'Alt+drag: turn the lights · L: next light' }));
    };
    this.onChange = paint;
    paint();
    return box;
  }

  /** Inspect modes: which problems, or what the texel density is compared with, and a legend. */
  inspectControls(sel) {
    const st = this.insp;
    if (!st || st.loading) return el('div', { class: 'mv-hint', text: 'Inspecting the model (all its triangles)…' });
    if (st.error) return el('div', { class: 'mv-hint err', text: `Inspect: ${st.error}` });
    const h = st.head;
    if (this.mode === 'problems') {
      const counts = h.flag_counts || {}, mask = INSP_MASKS[this.inspMask][1];
      return el('div', { class: 'mv-insp' },
        el('div', { class: 'mv-row' }, sel(Object.entries(INSP_MASKS).map(([k, [t]]) => [k, t]), this.inspMask, (v) => this.set({ inspMask: v }))),
        [...INSP_LEGEND].reverse().filter((x) => x[3] & mask).map(([c, t, keys]) => {
          const n = keys.reduce((a, k) => a + (counts[k] || 0), 0);
          return el('div', { class: 'mv-leg' + (n ? '' : ' none'), title: 'triangles' }, el('i', { style: { background: c } }), el('span', { text: t }), el('b', { text: n ? fmtNum(n) : '–' }));
        }),
        h.thinned ? el('div', { class: 'mv-hint', text: 'Shown on the thinned model; counted on all triangles.' }) : null);
    }
    if (!h.density) return el('div', { class: 'mv-hint', text: 'No texture coordinates: no texel density.' });
    const med = fmtDensity(h.per_m ?? h.median, h.per_m != null ? 'm' : h.per).replace(/ \(.*/, '');
    const opts = [['median', `Median of the model: ${med}`],
      ...(h.per_m != null ? DENSITY_REFS.map((v) => [String(v), `${fmtNum(v)} px/m (${v / 100} px/cm)`]) : [])];
    return el('div', { class: 'mv-insp' },
      el('div', { class: 'mv-row' }, sel(opts, h.per_m != null ? this.inspRef : 'median', (v) => this.set({ inspRef: v }))),
      el('div', { class: 'insp-ramp' }),
      el('div', { class: 'hdr-ticks' }, ['¼×', '½×', '1×', '2×', '4×'].map((t) => el('span', { text: t }))),
      el('div', { class: 'mv-hint', text: 'Texture pixels per length of surface: blue fewer, red more than that. Dark grey: no UVs.' }));
  }

  /** Built-in lights, then the HDRIs in the library (2:1 EXR / HDR panoramas). */
  lightsSelect() {
    const s = el('select', {}, Object.entries(LIGHTS).map(([k, l]) => el('option', { value: k, text: l.name })));
    if (hdriList?.length) {
      s.append(el('optgroup', { label: 'HDRIs in the library' }, hdriList.map((h) => el('option', { value: `hdri:${h.id}`, text: h.name, title: h.folder }))));
    } else if (hdriList === null) {
      hdriList = [];
      fetch('/api/hdris').then((r) => r.json()).then((d) => { hdriList = d.hdris || []; this.onChange(); }).catch(() => {});
    }
    if (/^hdri:/.test(this.lights) && ![...s.options].some((o) => o.value === this.lights)) {
      s.append(el('option', { value: this.lights, text: 'HDRI' }));
    }
    s.value = this.lights;
    s.onchange = () => this.set({ lights: s.value });
    return s;
  }

  bind() {
    const c = this.canvas;
    let drag = null, menuAt = null;
    c.addEventListener('contextmenu', (e) => e.preventDefault());
    c.addEventListener('pointerdown', (e) => {
      e.stopPropagation();
      menuAt = e.button === 2 ? [e.clientX, e.clientY] : null;
      drag = { x: e.clientX, y: e.clientY, pan: e.button === 2 || e.button === 1 || e.shiftKey, light: e.altKey,
        yaw: this.yaw, pitch: this.pitch, lightYaw: this.lightYaw, target: [...(this.target || [0, 0, 0])] };
      c.setPointerCapture(e.pointerId);
    });
    c.addEventListener('pointermove', (e) => {
      if (!drag || !this.n) return;
      e.stopPropagation();
      const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
      if (menuAt && Math.abs(dx) + Math.abs(dy) > 4) menuAt = null;   // right-drag moves the model
      if (drag.light) {
        this.lightYaw = drag.lightYaw + dx * 0.01;
      } else if (drag.pan) {
        const k = (2 * this.dist * Math.tan((35 * Math.PI) / 360)) / c.clientHeight;
        const { x, y } = this.cam;
        this.target = [0, 1, 2].map((i) => drag.target[i] - (x[i] * dx - y[i] * dy) * k);
      } else {
        this.yaw = drag.yaw - dx * 0.008;
        this.pitch = Math.max(-1.55, Math.min(1.55, drag.pitch + dy * 0.008));
      }
      this.draw();
    });
    const end = (e) => { if (drag) { e.stopPropagation(); drag = null; } };
    c.addEventListener('pointerup', (e) => {
      const at = e.button === 2 ? menuAt : null;
      menuAt = null;
      end(e);
      if (at) this.onMenu?.(e.clientX, e.clientY);   // a right-click that didn't move anything
    });
    c.addEventListener('pointercancel', end);
    c.addEventListener('wheel', (e) => {
      e.preventDefault(); e.stopPropagation();
      this.dist *= Math.exp(e.deltaY * (e.deltaMode === 1 ? 0.05 : 0.0015));
      this.dist = Math.max(this.radius * 0.05, Math.min(this.radius * 50, this.dist));
      this.draw();
    }, { passive: false });
    c.addEventListener('dblclick', (e) => { e.stopPropagation(); this.reset(); });
  }
}
