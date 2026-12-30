/* The picture behind the sign-in page of 我的申請: blue light that rises from the bottom of the page to its top, drawn in
   characters that scramble under the pointer. Loaded only when that page opens (member-space.js), and never needed to read or use it.

   Adapted from "Gradient ASCII" by React Bits (https://reactbits.dev/backgrounds/gradient-ascii) without React, with its
   own rising light in place of the shapes, and a calm area behind the words, a pause and a lower idle frame rate added.

   MIT + Commons Clause License Condition v1.0

   Copyright (c) 2026 David Haz

   Permission is hereby granted, free of charge, to any person obtaining a copy
   of this software and associated documentation files (the "Software"), to deal
   in the Software without restriction, including without limitation the rights
   to use, copy, modify, merge, publish, and distribute the Software **as part of an application, website, or product**, subject to the following conditions:

   The above copyright notice and this permission notice shall be included in all
   copies or substantial portions of the Software.

   ## Commons Clause Restriction

   You may use this Software, including for any commercial purpose, **so long as you do not sell, sublicense, or redistribute the components themselves-whether alone, in a bundle, or as a ported version.**

   The same restriction covers the React Bits tools (Background Studio, Texture Lab, Shape Magic, Center Stage, Sound Lab and any tools added later) and the sounds in the sound library. **You may not sell, sublicense, or redistribute the tools or the sounds themselves, or offer the tools or a substantially similar copy of them as a hosted service-whether alone, in a bundle, or as a ported version.**

   What you make with the tools is yours to use. You can use exported code, images, videos, and audio files in any personal or commercial application, website, or product, including paid ones. **You may not sell or redistribute the exports on their own, either individually or as the product itself, such as a sound, texture, background, or template pack.**

   ## No Warranty

   THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
   IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
   FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
   AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
   LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
   OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
   SOFTWARE.
*/
window.UniWayGradientAscii = (() => {
  "use strict";
  const COLORS = ["#1e3fd8", "#2a6cf0", "#38bdf8", "#8fd6ff"];
  const CHARACTERS = [..." =+xX0S8#@"];
  const FONT = 'ui-monospace, SFMono-Regular, Menlo, Consolas, "Liberation Mono", monospace';
  const CELL = 18; // the height of one character, in CSS pixels
  const ATLAS_W = 60;
  const ATLAS_H = 100;
  const DENSITY = 0.8;
  const GLYPH_OPACITY = 0.85;
  const GLOW = 0.2;
  const FLICKER = 0.45;
  const FLOW = 0.5;
  const GRADIENT_OPACITY = 0.9;
  const GRAIN = 0.08;
  const SCRAMBLE_RADIUS = 0.16;
  const INTRO_SECONDS = 0.7;
  const MAX_CALM = 3;
  const MAX_CLICKS = 4;
  const CLICK_LIFE = 1.2;
  const MAX_TRAIL = 24;
  const TRAIL_LIFE = 0.7;
  const TRAIL_STEP = 0.015;
  const IDLE_FRAME = 1000 / 30; // the sky drifts slowly: half the frames look the same and cost half the battery
  const MAX_PIXELS = 2_600_000;
  const SLOW_GAP = 45; // milliseconds between two frames from which a device counts as struggling
  const SLOW_LIMIT = 12;

  const VERTEX = `#version 300 es
out vec2 vUv;
void main() {
  vec2 p = vec2(float((gl_VertexID << 1) & 2), float(gl_VertexID & 2));
  vUv = p;
  gl_Position = vec4(p * 2.0 - 1.0, 0.0, 1.0);
}`;

  const COMMON = `
float hash12(vec2 p) {
  vec3 q = fract(vec3(p.xyx) * 0.1031);
  q += dot(q, q.yzx + 33.33);
  return fract((q.x + q.y) * q.z);
}
`;

  const FIELD = `#version 300 es
precision highp float;
precision highp int;
uniform float uAspect;
uniform float uTime;
uniform vec4 uCalm[3];
uniform vec3 uRamp[8];
uniform int uCount;
uniform float uFlow;
uniform vec4 uTrail[24];
uniform float uRadius;
uniform vec4 uClicks[4];
uniform float uIntro;
uniform float uFrame;
in vec2 vUv;
layout(location = 0) out vec4 outColor;
layout(location = 1) out vec4 outAux;
${COMMON}
vec2 hash22(vec2 p) {
  vec3 q = fract(vec3(p.xyx) * vec3(0.1031, 0.103, 0.0973));
  q += dot(q, q.yzx + 33.33);
  return fract((q.xx + q.yz) * q.zy) * 2.0 - 1.0;
}

float noise(vec2 p) {
  vec2 i = floor(p);
  vec2 f = fract(p);
  vec2 u = f * f * f * (f * (f * 6.0 - 15.0) + 10.0);
  float a = dot(hash22(i), f);
  float b = dot(hash22(i + vec2(1.0, 0.0)), f - vec2(1.0, 0.0));
  float c = dot(hash22(i + vec2(0.0, 1.0)), f - vec2(0.0, 1.0));
  float d = dot(hash22(i + vec2(1.0, 1.0)), f - vec2(1.0, 1.0));
  return 0.5 + 0.5 * mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
}

vec3 labToRgb(vec3 lab) {
  float l = lab.x + 0.3963377774 * lab.y + 0.2158037573 * lab.z;
  float m = lab.x - 0.1055613458 * lab.y - 0.0638541728 * lab.z;
  float s = lab.x - 0.0894841775 * lab.y - 1.2914855480 * lab.z;
  l = l * l * l;
  m = m * m * m;
  s = s * s * s;
  return vec3(
    4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
    -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
    -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s
  );
}

vec3 encode(vec3 c) {
  c = clamp(c, 0.0, 1.0);
  return mix(c * 12.92, 1.055 * pow(c, vec3(1.0 / 2.4)) - 0.055, step(0.0031308, c));
}

// crest after crest climbs the page, bent from side to side, with clouds that climb with it
float light(vec2 p, float time, vec2 warp) {
  float x = p.x / (0.5 * max(uAspect, 1.0));
  float height = p.y + 0.5;
  float bend = 0.15 * sin(x * 2.1 + time * 0.55) + 0.07 * sin(x * 4.7 - time * 0.8);
  float crest = 0.5 + 0.5 * sin(6.2832 * ((height - bend - time * 0.22) * 1.2 + warp.y * uFlow * 1.4));
  float cloud = noise(vec2(p.x * 2.4, p.y * 2.4 - time * 0.6) + warp * 1.5) - 0.5;
  return clamp(0.13 + 0.52 * crest * crest + 0.75 * cloud + 0.14 * x * x + 0.2 * smoothstep(0.4, 0.0, height), 0.0, 1.0);
}

// 1 behind the words, falling slowly to 0 away from them
float calm(vec2 p) {
  float fade = clamp(uAspect * 0.2, 0.16, 0.34);
  float most = 0.0;
  for (int i = 0; i < 3; i++) {
    vec4 box = uCalm[i];
    if (box.z <= 0.0) continue;
    most = max(most, 1.0 - smoothstep(0.0, fade, length(max(abs(p - box.xy) - box.zw, 0.0))));
  }
  return most;
}

vec4 tone(float t) {
  float x = smoothstep(0.3, 1.0, t) * float(uCount - 1);
  int index = int(floor(x));
  return vec4(mix(uRamp[index], uRamp[min(index + 1, uCount - 1)], fract(x)), smoothstep(0.0, 0.38, t));
}

void main() {
  vec2 p = (vUv - 0.5) * vec2(uAspect, 1.0);
  float time = uTime;
  vec2 warp = vec2(
    noise(p * 1.6 + vec2(0.0, -time * 0.4)),
    noise(p * 1.6 + vec2(4.3, -time * 0.3))
  ) - 0.5;
  float quiet = calm(p);

  float reveal = clamp((uIntro * 1.45 - vUv.y) / 0.45, 0.0, 1.0); // opens from the bottom too
  reveal = reveal * reveal * (3.0 - 2.0 * reveal);

  float scramble = 0.0;
  for (int i = 0; i < 24; i++) {
    vec4 point = uTrail[i];
    if (point.z <= 0.0) continue;
    vec2 d = p - point.xy;
    scramble = max(scramble, point.z * exp(-dot(d, d) / (uRadius * uRadius)));
  }
  for (int i = 0; i < 4; i++) {
    vec4 c = uClicks[i];
    if (c.w <= 0.0) continue;
    float d = length(p - c.xy);
    scramble = max(scramble, exp(-pow((d - c.z * 0.75) / 0.06, 2.0)) * c.w);
  }
  float t = light(p, time, warp);
  vec4 mixed = tone(mix(t, 0.4 * (1.0 - exp(-2.4 * t)), quiet)); // still moving there, never bright
  vec3 color = encode(labToRgb(mixed.rgb));
  float alpha = mixed.a * reveal;
  float dither = (hash12(gl_FragCoord.xy + uFrame * 13.7) - 0.5) / 255.0;
  outColor = clamp(vec4(color * alpha + dither, alpha + dither), 0.0, 1.0);
  outAux = vec4(reveal, scramble, quiet, 1.0);
}`;

  const GLYPHS = `
uniform sampler2D uField;
uniform sampler2D uAux;
uniform sampler2D uAtlas;
uniform vec2 uResolution;
uniform vec2 uCell;
uniform vec2 uOffset;
uniform vec2 uAtlasGrid;
uniform float uCount;
uniform float uDensity;
uniform float uOpacity;
uniform float uFlicker;
uniform float uGlyphTime;
${COMMON}
float sampleGlyph(float index, vec2 local, vec2 coord) {
  float column = mod(index, uAtlasGrid.x);
  float row = floor(index / uAtlasGrid.x);
  vec2 atlasUv = vec2((column + local.x) / uAtlasGrid.x, (row + 1.0 - local.y) / uAtlasGrid.y);
  vec2 continuous = coord / uAtlasGrid;
  return textureGrad(uAtlas, atlasUv, dFdx(continuous), dFdy(continuous)).a;
}

vec4 glyphAt(vec2 px) {
  vec2 coord = (px - uOffset) / uCell;
  vec2 cell = floor(coord);
  vec2 local = coord - cell;
  vec2 uv = clamp(((cell + 0.5) * uCell + uOffset) / uResolution, vec2(0.0), vec2(1.0));
  vec4 field = texture(uField, uv);
  vec4 aux = texture(uAux, uv);
  float value = dot(field.rgb, vec3(0.2126, 0.7152, 0.0722));
  float pick = hash12(cell);
  float level = hash12(cell * 1.73 + 4.1);
  float tick = floor(uGlyphTime * 9.0 + level * 9.0);
  float wobble = (hash12(cell * 2.31 + tick * 17.7) - 0.5) * uFlicker * 0.4 + (level - 0.5) * 0.1;
  float tone = clamp(pow(value, 0.75) + wobble, 0.0, 1.0);
  float index = floor(tone * (uCount - 1.0) + 0.5);
  float decode = max(aux.g, 1.0 - aux.r);
  if (decode > 0.02) {
    float frame = floor(uGlyphTime * 20.0);
    if (hash12(cell * 3.7 + frame * 5.3) < decode * 1.25) index = 1.0 + floor(hash12(cell + frame * 1.37) * (uCount - 1.0));
  }
  float present = step(pick, uDensity * mix(1.0, 0.3 + tone * 1.1, 0.55));
  float cutoff = smoothstep(0.03, 0.1, value);
  float coverage = sampleGlyph(index, local, coord);
  float alpha = uOpacity * present * cutoff * coverage * mix(1.0, 0.35 + 0.65 * level, 0.55) * (1.0 - 0.55 * aux.b);
  vec3 light = field.rgb * 0.55 + vec3(0.03) * field.a;
  return vec4(light * alpha, 0.6 * field.a * alpha);
}
`;

  const HALO = `#version 300 es
precision highp float;
uniform float uDownscale;
in vec2 vUv;
out vec4 outColor;
${GLYPHS}
void main() {
  outColor = glyphAt(gl_FragCoord.xy * uDownscale);
}`;

  const BLUR = `#version 300 es
precision highp float;
uniform sampler2D uSource;
uniform vec2 uStep;
in vec2 vUv;
out vec4 outColor;
void main() {
  vec4 sum = texture(uSource, vUv) * 0.2270270270;
  sum += texture(uSource, vUv + uStep * 1.3846153846) * 0.3162162162;
  sum += texture(uSource, vUv - uStep * 1.3846153846) * 0.3162162162;
  sum += texture(uSource, vUv + uStep * 3.2307692308) * 0.0702702703;
  sum += texture(uSource, vUv - uStep * 3.2307692308) * 0.0702702703;
  outColor = sum;
}`;

  const COMPOSITE = `#version 300 es
precision highp float;
uniform sampler2D uHalo;
uniform float uGlow;
uniform float uGradient;
uniform float uGrain;
uniform float uFrame;
in vec2 vUv;
out vec4 outColor;
${GLYPHS}
void main() {
  vec4 base = texture(uField, vUv) * uGradient;
  vec4 glyph = glyphAt(gl_FragCoord.xy);
  vec4 halo = texture(uHalo, vUv) * uGlow;
  vec4 color = base + glyph + halo;
  float grain = (hash12(gl_FragCoord.xy + uFrame * vec2(17.0, 59.0)) + hash12(gl_FragCoord.xy * 1.31 + uFrame * 7.0) - 1.0) * uGrain;
  float body = clamp(color.a, 0.0, 1.0);
  color.rgb += grain * (0.25 + body) * 0.5;
  color.a = clamp(color.a, 0.0, 1.0);
  color.rgb = clamp(color.rgb, 0.0, color.a);
  outColor = color;
}`;

  const clamp = (value, min, max) => Math.min(max, Math.max(min, value));

  const toLinear = value => (value <= 0.04045 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4);

  const toLab = ([r, g, b]) => {
    const lr = toLinear(r);
    const lg = toLinear(g);
    const lb = toLinear(b);
    const l = Math.cbrt(0.4122214708 * lr + 0.5363325363 * lg + 0.0514459929 * lb);
    const m = Math.cbrt(0.2119034982 * lr + 0.6806995451 * lg + 0.1073969566 * lb);
    const s = Math.cbrt(0.0883024619 * lr + 0.2817188376 * lg + 0.6299787005 * lb);
    return [
      0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s,
      1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s,
      0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s
    ];
  };

  const compile = (gl, type, source) => {
    const shader = gl.createShader(type);
    if (!shader) return null;
    gl.shaderSource(shader, source);
    gl.compileShader(shader);
    return shader;
  };

  const link = (gl, fragmentSource) => {
    const vertex = compile(gl, gl.VERTEX_SHADER, VERTEX);
    const fragment = compile(gl, gl.FRAGMENT_SHADER, fragmentSource);
    const program = gl.createProgram();
    if (!vertex || !fragment || !program) return null;
    gl.attachShader(program, vertex);
    gl.attachShader(program, fragment);
    gl.linkProgram(program);
    gl.deleteShader(vertex);
    gl.deleteShader(fragment);
    return { program, uniforms: {} };
  };

  const resolve = (gl, item) => {
    if (!gl.getProgramParameter(item.program, gl.LINK_STATUS)) return false;
    const count = gl.getProgramParameter(item.program, gl.ACTIVE_UNIFORMS);
    for (let i = 0; i < count; i++) {
      const info = gl.getActiveUniform(item.program, i);
      if (!info) continue;
      const name = info.name.replace(/\[0\]$/, "");
      item.uniforms[name] = gl.getUniformLocation(item.program, name);
    }
    return true;
  };

  const createTarget = (gl, count) => {
    const textures = Array.from({ length: count }, () => {
      const texture = gl.createTexture();
      gl.bindTexture(gl.TEXTURE_2D, texture);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
      return texture;
    });
    return { textures, framebuffer: gl.createFramebuffer(), width: 0, height: 0 };
  };

  const sizeTarget = (gl, target, width, height) => {
    if (target.width === width && target.height === height) return;
    target.width = width;
    target.height = height;
    gl.bindFramebuffer(gl.FRAMEBUFFER, target.framebuffer);
    target.textures.forEach((texture, i) => {
      gl.bindTexture(gl.TEXTURE_2D, texture);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, width, height, 0, gl.RGBA, gl.UNSIGNED_BYTE, null);
      gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0 + i, gl.TEXTURE_2D, texture, 0);
    });
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
  };

  // failIfMajorPerformanceCaveat is meant for this, but Chrome lets its own software drawing through.
  const drawnByProcessor = (gl) => {
    const info = gl.getExtension("WEBGL_debug_renderer_info");
    return Boolean(info) && /swiftshader|llvmpipe|softpipe|software|basic render/i.test(gl.getParameter(info.UNMASKED_RENDERER_WEBGL));
  };

  const buildAtlas = (gl) => {
    const canvas = document.createElement("canvas");
    canvas.width = ATLAS_W * CHARACTERS.length;
    canvas.height = ATLAS_H;
    const context = canvas.getContext("2d");
    context.font = `300 78px ${FONT}`;
    context.textAlign = "center";
    context.textBaseline = "middle";
    context.fillStyle = "#fff";
    CHARACTERS.forEach((char, index) => context.fillText(char, (index + 0.5) * ATLAS_W, ATLAS_H / 2 + 3));
    const texture = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, texture);
    gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, gl.RGBA, gl.UNSIGNED_BYTE, canvas);
    gl.generateMipmap(gl.TEXTURE_2D);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    return texture;
  };

  /* Draws into `host` until dispose() is called. `calm` gives the elements (three at most) whose words the light must
     stay dim behind. Returns null, and leaves the host as it was, where WebGL 2 is missing or drawn by the processor,
     which would hold up the whole page.
     The browser prepares the drawing beside the page where it can; `onOpen` is called when the opening is over, and `onLost`
     if it cannot be prepared or the browser takes the context away. */
  function mount(host, { calm = () => [], onOpen, onLost } = {}) {
    const canvas = document.createElement("canvas");
    const gl = canvas.getContext("webgl2", { alpha: true, premultipliedAlpha: true, antialias: false, depth: false, stencil: false });
    if (!gl) return null;
    if (drawnByProcessor(gl)) {
      gl.getExtension("WEBGL_lose_context")?.loseContext();
      return null;
    }
    const programs = [FIELD, HALO, BLUR, COMPOSITE].map((source) => link(gl, source));
    const parallel = gl.getExtension("KHR_parallel_shader_compile");
    let picture = null;
    let waiting = 0;
    let gone = false;
    let resting = false;
    const prepare = () => {
      waiting = 0;
      if (parallel && !programs.every((item) => !item || gl.getProgramParameter(item.program, parallel.COMPLETION_STATUS_KHR))) {
        waiting = window.setTimeout(prepare, 8);
        return;
      }
      if (gl.isContextLost() || !programs.every((item) => item && resolve(gl, item))) {
        gl.getExtension("WEBGL_lose_context")?.loseContext();
        gone = true;
        onLost?.();
        return;
      }
      picture = paint(host, canvas, gl, programs, { calm, onOpen, onLost });
      if (resting) picture.pause(true);
    };
    waiting = window.setTimeout(prepare, 0);
    return {
      dispose() {
        if (gone) return;
        gone = true;
        window.clearTimeout(waiting);
        if (picture) picture.dispose();
        else gl.getExtension("WEBGL_lose_context")?.loseContext();
      },
      pause(value) {
        resting = value;
        picture?.pause(value);
      },
    };
  }

  function paint(host, canvas, gl, [field, halo, blur, composite], { calm, onOpen, onLost }) {
    host.append(canvas);
    const vao = gl.createVertexArray();
    const fieldTarget = createTarget(gl, 2);
    const haloA = createTarget(gl, 1);
    const haloB = createTarget(gl, 1);
    const atlas = buildAtlas(gl);
    const ramp = new Float32Array(24);
    const calmData = new Float32Array(MAX_CALM * 4);
    COLORS.forEach((color, i) => ramp.set(toLab([1, 3, 5].map((at) => parseInt(color.slice(at, at + 2), 16) / 255)), i * 3));

    let still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const view = { width: 1, height: 1, ratio: 1 };
    const clickData = new Float32Array(MAX_CLICKS * 4);
    const clicks = [];
    const trailData = new Float32Array(MAX_TRAIL * 4);
    const trail = [];
    let time = 0;
    let glyphTime = 0;
    let intro = still ? 1 : 0;
    let frameSeed = 0;
    let grainClock = 0;
    let raf = 0;
    let last = 0;
    let tick = 0;
    let slow = 0;
    let quality = 1;
    let paused = false;
    let disposed = false;

    const bindGlyphs = ({ uniforms: u }) => {
      const cellH = CELL * view.ratio;
      const cellW = cellH * (ATLAS_W / ATLAS_H);
      [[fieldTarget.textures[0], u.uField], [fieldTarget.textures[1], u.uAux], [atlas, u.uAtlas]].forEach(([texture, uniform], unit) => {
        gl.activeTexture(gl.TEXTURE0 + unit);
        gl.bindTexture(gl.TEXTURE_2D, texture);
        gl.uniform1i(uniform, unit);
      });
      gl.uniform2f(u.uResolution, canvas.width, canvas.height);
      gl.uniform2f(u.uCell, cellW, cellH);
      gl.uniform2f(u.uOffset, (canvas.width - Math.ceil(canvas.width / cellW) * cellW) / 2, (canvas.height - Math.ceil(canvas.height / cellH) * cellH) / 2);
      gl.uniform2f(u.uAtlasGrid, CHARACTERS.length, 1);
      gl.uniform1f(u.uCount, CHARACTERS.length);
      gl.uniform1f(u.uDensity, DENSITY);
      gl.uniform1f(u.uOpacity, GLYPH_OPACITY);
      gl.uniform1f(u.uFlicker, still ? 0 : FLICKER);
      gl.uniform1f(u.uGlyphTime, glyphTime);
    };

    const into = (target, program, buffers = [gl.COLOR_ATTACHMENT0]) => {
      gl.bindFramebuffer(gl.FRAMEBUFFER, target ? target.framebuffer : null);
      if (target) gl.drawBuffers(buffers);
      gl.viewport(0, 0, target ? target.width : canvas.width, target ? target.height : canvas.height);
      gl.useProgram(program.program);
    };

    const blurInto = (target, source, x, y) => {
      into(target, blur);
      gl.activeTexture(gl.TEXTURE0);
      gl.bindTexture(gl.TEXTURE_2D, source.textures[0]);
      gl.uniform1i(blur.uniforms.uSource, 0);
      gl.uniform2f(blur.uniforms.uStep, x, y);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
    };

    let opened = false;
    const draw = () => {
      if (intro === 1 && !opened) {
        opened = true;
        onOpen?.();
      }
      gl.bindVertexArray(vao);
      gl.disable(gl.BLEND);

      into(fieldTarget, field, [gl.COLOR_ATTACHMENT0, gl.COLOR_ATTACHMENT1]);
      const f = field.uniforms;
      gl.uniform1f(f.uAspect, view.width / view.height);
      gl.uniform1f(f.uTime, time);
      gl.uniform4fv(f.uCalm, calmData);
      gl.uniform3fv(f.uRamp, ramp);
      gl.uniform1i(f.uCount, COLORS.length);
      gl.uniform1f(f.uFlow, FLOW);
      gl.uniform4fv(f.uTrail, trailData);
      gl.uniform1f(f.uRadius, SCRAMBLE_RADIUS);
      gl.uniform4fv(f.uClicks, clickData);
      gl.uniform1f(f.uIntro, intro);
      gl.uniform1f(f.uFrame, frameSeed);
      gl.drawArrays(gl.TRIANGLES, 0, 3);

      into(haloA, halo);
      bindGlyphs(halo);
      gl.uniform1f(halo.uniforms.uDownscale, canvas.width / haloA.width);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
      blurInto(haloB, haloA, 1 / haloA.width, 0);
      blurInto(haloA, haloB, 0, 1 / haloA.height);

      into(null, composite);
      bindGlyphs(composite);
      const c = composite.uniforms;
      gl.activeTexture(gl.TEXTURE3);
      gl.bindTexture(gl.TEXTURE_2D, haloA.textures[0]);
      gl.uniform1i(c.uHalo, 3);
      gl.uniform1f(c.uGlow, GLOW);
      gl.uniform1f(c.uGradient, GRADIENT_OPACITY);
      gl.uniform1f(c.uGrain, GRAIN);
      gl.uniform1f(c.uFrame, frameSeed);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
    };

    const age = (points, life, seconds) => {
      points.forEach((point) => { point.age += seconds; });
      while (points.length && points[points.length - 1].age > life) points.pop();
    };
    const updateInput = (seconds) => {
      age(trail, TRAIL_LIFE, seconds);
      for (let i = 0; i < MAX_TRAIL; i++) {
        const point = trail[i];
        const k = point ? 1 - point.age / TRAIL_LIFE : 0;
        trailData.set([point?.x || 0, point?.y || 0, k * k, 0], i * 4);
      }
      age(clicks, CLICK_LIFE, seconds);
      for (let i = 0; i < MAX_CLICKS; i++) {
        const click = clicks[i];
        const k = click ? 1 - click.age / CLICK_LIFE : 0;
        clickData.set(click ? [click.x, click.y, click.age, Math.min(1, click.age / 0.08) * k * k] : [0, 0, 0, 0], i * 4);
      }
    };

    const frame = (now) => {
      raf = 0;
      if (disposed || paused || document.hidden || gl.isContextLost()) return;
      if (struggling(now)) return ease();
      const lively = intro < 1 || trail.length || clicks.length;
      if (!lively && last && now - last < IDLE_FRAME - 2) return wake();
      const seconds = last ? clamp((now - last) / 1000, 0.001, 0.05) : 1 / 60;
      time += seconds * 0.8;
      glyphTime += seconds;
      intro = Math.min(1, intro + (last ? now - last : 16) / 1000 / INTRO_SECONDS); // by the clock, also where frames are few
      last = now;
      grainClock += seconds;
      if (grainClock > 1 / 24) {
        grainClock = 0;
        frameSeed = (frameSeed + 1) % 97;
      }
      updateInput(seconds);
      draw();
      wake();
    };
    const struggling = (now) => {
      const gap = tick ? now - tick : 0;
      tick = now;
      slow = Math.max(0, slow + (gap > SLOW_GAP ? 1 : -1));
      return slow > SLOW_LIMIT;
    };
    // Fewer pixels first; a device that cannot keep up even then gets one finished picture.
    const ease = () => {
      slow = 0;
      quality /= 2;
      if (quality < 0.2) {
        still = true;
        intro = 1;
        trailData.fill(0);
        clickData.fill(0);
      }
      resize();
    };
    // Someone who asked for less motion gets one finished picture, drawn again only when the window changes size.
    function wake() {
      if (!raf && !disposed && !paused && !still && !document.hidden) raf = requestAnimationFrame(frame);
    }

    const resize = () => {
      if (disposed || gl.isContextLost()) return;
      view.width = Math.max(1, host.clientWidth);
      view.height = Math.max(1, host.clientHeight);
      view.ratio = clamp(Math.sqrt((MAX_PIXELS * quality) / (view.width * view.height)), 0.5, Math.min(window.devicePixelRatio || 1, 2));
      canvas.width = Math.max(1, Math.round(view.width * view.ratio));
      canvas.height = Math.max(1, Math.round(view.height * view.ratio));
      const frameBox = host.getBoundingClientRect();
      calmData.fill(0);
      calm().slice(0, MAX_CALM).forEach((element, i) => {
        const box = element.getBoundingClientRect();
        const h = view.height;
        calmData.set([((box.left + box.right) / 2 - frameBox.left - view.width / 2) / h, 0.5 - ((box.top + box.bottom) / 2 - frameBox.top) / h, box.width / 2 / h, box.height / 2 / h], i * 4);
      });
      const part = (divisor) => [Math.max(1, Math.round(canvas.width / divisor)), Math.max(1, Math.round(canvas.height / divisor))];
      sizeTarget(gl, fieldTarget, ...part(2));
      sizeTarget(gl, haloA, ...part(4));
      sizeTarget(gl, haloB, ...part(4));
      draw();
      wake();
    };

    const locate = (event) => {
      const box = host.getBoundingClientRect();
      const x = (event.clientX - box.left) / Math.max(1, box.width);
      const y = 1 - (event.clientY - box.top) / Math.max(1, box.height);
      if (still || paused || x < 0 || x > 1 || y < 0 || y > 1) return null;
      return { x: (x - 0.5) * (box.width / Math.max(1, box.height)), y: y - 0.5, age: 0 };
    };
    const onPointerMove = (event) => {
      const point = locate(event);
      if (!point) return;
      const head = trail[0];
      const gap = head ? Math.hypot(point.x - head.x, point.y - head.y) : Infinity;
      if (gap < TRAIL_STEP) return;
      if (head && head.age < 0.1) {
        const steps = Math.min(6, Math.floor(gap / (TRAIL_STEP * 2)));
        for (let i = 1; i <= steps; i++) {
          const k = i / (steps + 1);
          trail.unshift({ x: head.x + (point.x - head.x) * k, y: head.y + (point.y - head.y) * k, age: 0 });
        }
      }
      trail.unshift(point);
      trail.length = Math.min(trail.length, MAX_TRAIL);
      wake();
    };
    const onPointerDown = (event) => {
      const point = locate(event);
      if (!point) return;
      clicks.unshift(point);
      clicks.length = Math.min(clicks.length, MAX_CLICKS);
      wake();
    };
    const onVisibility = () => { last = 0; tick = 0; wake(); };

    function dispose() {
      if (disposed) return;
      disposed = true;
      cancelAnimationFrame(raf);
      observer.disconnect();
      window.removeEventListener("pointermove", onPointerMove);
      window.removeEventListener("pointerdown", onPointerDown);
      document.removeEventListener("visibilitychange", onVisibility);
      gl.getExtension("WEBGL_lose_context")?.loseContext(); // frees everything this context holds
      canvas.remove();
    }

    const observer = new ResizeObserver(resize);
    observer.observe(host);
    window.addEventListener("pointermove", onPointerMove, { passive: true });
    window.addEventListener("pointerdown", onPointerDown, { passive: true });
    document.addEventListener("visibilitychange", onVisibility);
    canvas.addEventListener("webglcontextlost", () => {
      if (disposed) return;
      dispose();
      onLost?.();
    });
    resize();
    return { dispose, pause(value) { paused = value; last = 0; tick = 0; wake(); } };
  }

  return { mount };
})();
