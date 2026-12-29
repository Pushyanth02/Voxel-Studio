#pragma once
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <string>
#include <vector>
#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#endif
using namespace std;
const float PI = 3.14159265;
float sat(float x) { return min(1.f, max(0.f, x)); }
float ease(float a, float b, float t) {
  t = sat((t - a) / (b - a));
  return t * t * (3 - 2 * t);
}
float fract(float v) { return v - floorf(v); }
float rnd(int n) {
  unsigned x = n * 2654435761u;
  x = (x ^ (x >> 16)) * 0x7feb352dU;
  x = (x ^ (x >> 15)) * 0x846ca68bU;
  return (x ^ (x >> 16)) * 2.3283064e-10f;
}
struct V {
  float x = 0, y = 0, z = 0;
  V operator+(V a) const { return {x + a.x, y + a.y, z + a.z}; }
  V operator-(V a) const { return {x - a.x, y - a.y, z - a.z}; }
  V operator-() const { return {-x, -y, -z}; }
  V operator*(float a) const { return {x * a, y * a, z * a}; }
  V operator*(V a) const { return {x * a.x, y * a.y, z * a.z}; }
  float dot(V a) const { return x * a.x + y * a.y + z * a.z; }
  V cross(V a) const {
    return {y * a.z - z * a.y, z * a.x - x * a.z, x * a.y - y * a.x};
  }
  float len() const { return sqrtf(dot(*this)); }
  V norm() const { return *this * (1 / max(1e-6f, len())); }
};
V X{1, 0, 0}, Y{0, 1, 0}, Z{0, 0, 1}, W{1, 1, 1};
V mix(V a, V b, float t) { return a + (b - a) * t; }
V col(int c) {
  return {float(c >> 16 & 255), float(c >> 8 & 255), float(c & 255)};
}
struct M {
  V p = {}, x = X, y = Y, z = Z;
  V dir(V a) const { return x * a.x + y * a.y + z * a.z; }
  V operator()(V a) const { return p + dir(a); }
  M operator*(M a) const {
    return {(*this)(a.p), dir(a.x), dir(a.y), dir(a.z)};
  }
  M move(float a, float b, float c) const {
    return {(*this)({a, b, c}), x, y, z};
  }
  M at(V a) const { return {(*this)(a), x, y, z}; }
  M rx(float a) const {
    float s = sinf(a), c = cosf(a);
    return {p, x, y * c + z * s, z * c - y * s};
  }
  M ry(float a) const {
    float s = sinf(a), c = cosf(a);
    return {p, x * c - z * s, y, z * c + x * s};
  }
  M rz(float a) const {
    float s = sinf(a), c = cosf(a);
    return {p, x * c + y * s, y * c - x * s, z};
  }
  M sc(float a) const { return {p, x * a, y * a, z * a}; }
};
M between(V a, V b) {
  V y = (b - a).norm(), x = y.cross(abs(y.z) > .97 ? Y : Z).norm();
  return {(a + b) * .5f, x, y, x.cross(y)};
}
// V3.3 Per-material presets (packed into 1 byte per box/surface)
enum MatKind : uint8_t {
  MAT_DEFAULT = 0, // stone / plaster / neutral matte
  MAT_METAL = 1,   // steel / iron / gold / bronze / armor / bell
  MAT_WOOD = 2,    // timber / logs / handles / fences
  MAT_SKIN = 3,    // faces / hands (wrap diffuse + warm SSS)
  MAT_CLOTH = 4,   // tunics / capes / hair (soft grazing sheen)
  MAT_WATER = 5,
  MAT_AUTO = 255
};
struct MatProps {
  float diffScale;
  float wrap;
  float specGain;
  float rimGain;
  float metallic;
  float envReflect;
  float sssWarmth;
  int specShift; // 0: nh^8, 1: nh^16, 2: nh^32, 3: nh^64
};
static constexpr MatProps MAT_TABLE[6] = {
    // diffScale, wrap, specGain, rimGain, metallic, envReflect, sssWarmth, specShift
    {1.00f, 0.00f, 14.f, 26.f, 0.00f, 0.00f, 0.00f, 1}, // MAT_DEFAULT (stone/matte)
    {0.78f, 0.00f, 76.f, 52.f, 0.80f, 0.34f, 0.00f, 3}, // MAT_METAL (steel/gold/iron)
    {0.98f, 0.06f, 10.f, 18.f, 0.00f, 0.00f, 0.00f, 0}, // MAT_WOOD (timber/bark)
    {1.02f, 0.28f,  7.f, 22.f, 0.00f, 0.00f, 16.0f, 1}, // MAT_SKIN (soft wrap + warm SSS)
    {0.96f, 0.12f,  5.f, 34.f, 0.00f, 0.00f, 0.00f, 0}, // MAT_CLOTH (velvet rim)
    {.76f, .00f, 85.f, 42.f, .38f, .92f, 0.f, 2}, // opaque water
};
inline uint8_t classifyMat(int c, float g) {
  if (g > 0.25f)
    return MAT_DEFAULT;
  // Exact engine metal palette hits (gold, bronze, iron, steel, dark blade steel)
  switch (c) {
  case 0xffba42:
  case 0xb7652e:
  case 0x46547b:
  case 0xb8cada:
  case 0x303651:
  case 0x96abbc:
  case 0xd6dee8:
  case 0xc8a951:
  case 0x8b6c38:
  case 0x6e7b8b:
    return MAT_METAL;
  // Exact engine skin palette hits (skinof(0..10))
  case 0xf5a776:
  case 0xbb6949:
  case 0xffb085:
  case 0xdc8456:
  case 0xffad6d:
  case 0xb96245:
  case 0x995039:
  case 0xf0ad7a:
  case 0xe8a47c:
  case 0xf4b692:
  case 0xdc9268:
    return MAT_SKIN;
  default:
    break;
  }
  int r = (c >> 16) & 255, gr = (c >> 8) & 255, b = c & 255;
  int mx = max(r, max(gr, b)), mn = min(r, min(gr, b));
  int satRange = mx - mn;
  // Warm brown wood / timber / bark heuristic
  if (r >= 68 && r <= 185 && gr >= 34 && gr <= 122 && b >= 14 && b <= 82 &&
      r > gr + 12 && gr >= b + 4 && (r - b) >= 32)
    return MAT_WOOD;
  // Cool bright metallic silver/steel heuristic
  if (b >= gr && gr >= r && b >= 150 && satRange >= 12 && satRange <= 48)
    return MAT_METAL;
  // Saturated fabrics / hair
  if (satRange >= 42)
    return MAT_CLOTH;
  return MAT_DEFAULT;
}
struct Box {
  M m;
  V s, c;
  float glow;
  uint8_t matKind;
};
vector<Box> objs;
void box(M m, float x, float y, float z, float w, float h, float d, int c,
         float g = 0, float l = 1, uint8_t matKind = MAT_AUTO) {
  if (objs.size() >= 1000000) throw runtime_error("box budget exceeded");
  uint8_t mk = (matKind == MAT_AUTO) ? classifyMat(c, g) : matKind;
  objs.push_back({m.move(x, y, z), V{w, h, d} * .5f, col(c) * l, g, mk});
}
void bar(M m, V a, V b, float w, int c, float g = 0, float d = 0,
         uint8_t matKind = MAT_AUTO) {
  box(m * between(a, b), 0, 0, 0, w, (b - a).len(), d ? d : w, c, g, 1, matKind);
}
void cube(M m, float x, float y, float z, float w, int c, float g = 0,
          uint8_t matKind = MAT_AUTO) {
  box(m, x, y, z, w, w, w, c, g, 1, matKind);
}
int ww, hh, sz, SS = 768;
vector<float> depth, sm;
vector<int> mat;
vector<unsigned char> rgb;
struct Surf {
  V base, n;
  float g;
  uint8_t matKind;
  float nd, diffuse, ambient, bounceFactor;
};
vector<Surf> surf;
struct Lamp {
  V p, c;
  float range;
};
vector<Lamp> lamps;
void light(V p, int c, float r, float gain) {
  if (lamps.size() >= 512) throw runtime_error("lamp budget exceeded");
  lamps.push_back({p, col(c) * (gain / 255.f), r * r});
}
V eye, look, sun, amb, key, fog, sky, bounce, cx, cy, cz, lx, ly, lc, flash;
float fograte, focal, focus, szoom, blurAmt, fade, roll;
V rimLight;
float moteDensity = 1.f;
int lookMode = 0;
void camera(V a, V b, float height, float bank = 0) {
  eye = a;
  look = b;
  focus = (b - a).len();
  focal = hh * focus / height;
  roll = bank;
}
V project(V v) {
  v = v - eye;
  return {v.dot(cx), v.dot(cy), v.dot(cz)};
}
V ortho(V v) {
  v = v - lc;
  return {SS * .5f + v.dot(lx) * szoom, SS * .5f + v.dot(ly) * szoom,
          v.dot(sun) + 40};
}
template <bool shadow> void tri(V a, V b, V c, int mid) {
  int width = shadow ? SS : ww, H = shadow ? SS : hh;
  if (a.y > b.y)
    swap(a, b);
  if (a.y > c.y)
    swap(a, c);
  if (b.y > c.y)
    swap(b, c);
  int start = max(0, (int)ceilf(a.y)), end = min(H, (int)ceilf(c.y));
  if (start >= end)
    return;
  float det = (b.x - a.x) * (c.y - a.y) - (c.x - a.x) * (b.y - a.y);
  if (abs(det) < 1e-7)
    return;
  float dx = ((b.z - a.z) * (c.y - a.y) - (c.z - a.z) * (b.y - a.y)) / det;
  float dy = ((c.z - a.z) * (b.x - a.x) - (b.z - a.z) * (c.x - a.x)) / det;
  float slope = (c.x - a.x) / (c.y - a.y);
  float *db = shadow ? sm.data() : depth.data();
  for (int k = 0; k < 2; k++) {
    V p = k ? b : a, q = k ? c : b;
    int j = max(start, (int)ceilf(p.y)), j1 = min(end, (int)ceilf(q.y));
    if (j >= j1)
      continue;
    float slope2 = (q.x - p.x) / (q.y - p.y);
    for (; j < j1; j++) {
      float x = a.x + (j - a.y) * slope, x2 = p.x + (j - p.y) * slope2;
      if (x > x2)
        swap(x, x2);
      int i = max(0, (int)ceilf(x)), e = min(width, (int)ceilf(x2));
      float z = a.z + (j - a.y) * dy + (i - a.x) * dx;
      int off = j * width;
      for (; i < e; i++, z += dx) {
        if (z > db[off + i]) {
          db[off + i] = z;
          if (!shadow)
            mat[off + i] = mid;
        }
      }
    }
  }
}
#include "tiles.hpp"
void raster(bool depthOnly = false) {
  cz = (look - eye).norm();
  cx = cz.cross(Y).norm();
  cy = cz.cross(cx);
  V x = cx;
  cx = x * cosf(roll) + cy * sinf(roll);
  cy = cy * cosf(roll) - x * sinf(roll);
  lx = sun.cross(Y).norm();
  ly = lx.cross(sun);
  szoom = SS / 10.f;
  float texelStep = 1.f / szoom;
  float ux = floorf(look.dot(lx) / texelStep) * texelStep;
  float uy = floorf(look.dot(ly) / texelStep) * texelStep;
  float uz = look.dot(sun);
  lc = lx * ux + ly * uy + sun * uz;
  if (!depthOnly) staticShadow.begin();
  fill_n(depth.data(), sz, 0);
  surf.clear();
  size_t index=0;
  for (auto &o : objs) {
    if (!depthOnly && index==setEnd && setEnd && !staticShadow.hit) staticShadow.save();
    bool cached = index++ < setEnd && staticShadow.hit;
    M m = o.m;
    V e = eye - m.p;
    V v[3] = {m.x * o.s.x, m.y * o.s.y, m.z * o.s.z};
    V cam = project(m.p);
    float r = sqrtf(v[0].dot(v[0]) + v[1].dot(v[1]) + v[2].dot(v[2]));
    bool vis = cam.z + r > .03f &&
               abs(cam.x) < (cam.z + r) * ww * .51f / focal + r &&
               abs(cam.y) < (cam.z + r) * hh * .51f / focal + r;
    V l = ortho(m.p);
    bool shadow = !depthOnly && !cached && o.glow < .1 && abs(l.x - SS * .5) < SS * .5 + r * szoom &&
                  abs(l.y - SS * .5) < SS * .5 + r * szoom;
    if (!vis && !shadow)
      continue;
    for (int k = 0; k < 3; k++) {
      V u = v[(k + 1) % 3], w = v[(k + 2) % 3], n = v[k];
      if (shadow) {
        V p = m.p + n * (n.dot(sun) > 0 ? 1 : -1);
        V a = ortho(p - u - w), b = ortho(p + u - w), c = ortho(p + u + w),
          d = ortho(p - u + w);
        tri<true>(a, b, c, 0);
        tri<true>(c, d, a, 0);
      }
      if (!vis)
        continue;
      if (n.dot(e) < 0)
        n = -n;
      if (n.dot(e) < n.dot(n))
        continue;
      V p = m.p + n;
      V pt[] = {project(p - u - w), project(p + u - w), project(p + u + w),
                project(p - u + w)},
        out[8];
      int cnt = 0;
      for (int j = 0; j < 4; j++) {
        V a = pt[j], b = pt[(j + 1) % 4];
        if (a.z >= .03f)
          out[cnt++] = a;
        if ((a.z >= .03f) != (b.z >= .03f))
          out[cnt++] = mix(a, b, (.03f - a.z) / (b.z - a.z));
      }
      if (cnt < 3)
        continue;
      for (int j = 0; j < cnt; j++) {
        V &a = out[j];
        a.z = 1.f / a.z;
        a.x = ww * .5f + a.x * focal * a.z;
        a.y = hh * .5f + a.y * focal * a.z;
      }
      int id = surf.size();
      if (!depthOnly) {
        // Constant over a flat face. Keep shadow and lamp sampling per pixel.
        V normal = n.norm();
        float nd = normal.dot(sun);
        float wrap = MAT_TABLE[o.matKind].wrap;
        float diffuse = wrap > 0.f ? sat((nd + wrap) / (1.f + wrap)) : max(0.f, nd);
        surf.push_back({o.c, normal, o.glow, o.matKind, nd, diffuse,
                        .87f + .18f * normal.y, max(0.f, normal.dot(V{.76f, .38f, -.52f}))});
      }
      for (int i = 2; i < cnt; i++)
        tri<false>(out[0], out[i - 1], out[i], id);
    }
  }
  if (!depthOnly && setEnd && index==setEnd && !staticShadow.hit) staticShadow.save();
}
struct Pixel {
  V c;
  float glow;
};
vector<Pixel> buf;
vector<V> bloom, blur, temp;
vector<float> blurDepth;
vector<unsigned char> preFxaa, lumaBuf;
int bw, bh;
void soft(vector<V> &ar, int r) {
  for (int y = 0; y < bh; y++) {
    V sum{};
    int off = y * bw;
    for (int i = -2 * r; i < bw; i++) {
      sum = sum + ar[off + clamp(i + r, 0, bw - 1)];
      if (i > 0)
        sum = sum - ar[off + clamp(i - r - 1, 0, bw - 1)];
      if (i >= 0)
        temp[off + i] = sum * (1.f / (2 * r + 1));
    }
  }
  for (int x = 0; x < bw; x++) {
    V sum{};
    for (int y = -2 * r; y < bh; y++) {
      sum = sum + temp[x + clamp(y + r, 0, bh - 1) * bw];
      if (y > 0)
        sum = sum - temp[x + clamp(y - r - 1, 0, bh - 1) * bw];
      if (y >= 0)
        ar[x + y * bw] = sum * (1.f / (2 * r + 1));
    }
  }
}
inline V sample(const vector<V> &a, int x, int y) {
  int i = min(bw - 2, x >> 2), j = min(bh - 2, y >> 2), k = j * bw + i;
  float u = (x & 3) * .25f, v = (y & 3) * .25f;
  return mix(mix(a[k], a[k + 1], u), mix(a[k + bw], a[k + bw + 1], u), v);
}
inline float sampleF(const vector<float> &a, int x, int y) {
  int i = min(bw - 2, x >> 2), j = min(bh - 2, y >> 2), k = j * bw + i;
  float u = (x & 3) * .25f, v = (y & 3) * .25f;
  return (a[k] * (1.f - u) + a[k + 1] * u) * (1.f - v) +
         (a[k + bw] * (1.f - u) + a[k + bw + 1] * u) * v;
}
inline float sampleShadowPCF(const float *__restrict__ smp, float ax, float ay,
                             float d) {
  int j = int(ax), k = int(ay);
  if ((unsigned)(j - 1) >= (unsigned)(SS - 3) ||
      (unsigned)(k - 1) >= (unsigned)(SS - 3))
    return 1.f;
  const float *r0 = smp + (k - 1) * SS + j;
  const float *r1 = r0 + SS;
  const float *r2 = r1 + SS;
  float occ =
      float(r0[-1] > d) + 2.f * float(r0[0] > d) + float(r0[1] > d) +
      2.f * float(r1[-1] > d) + 4.f * float(r1[0] > d) + 2.f * float(r1[1] > d) +
      float(r2[-1] > d) + 2.f * float(r2[0] > d) + float(r2[1] > d);
  return 1.f - (.78f / 16.f) * occ;
}
struct V33Tables {
  unsigned char aces[4096];
  float aoX[16][8];
  float aoY[16][8];
  V33Tables() {
    for (int i = 0; i < 4096; i++) {
      float x = (i * 0.125f) / 255.f;
      float lin = x * x * 0.80f;
      float mapped = (lin * (2.51f * lin + 0.03f)) /
                     (lin * (2.43f * lin + 0.59f) + 0.14f);
      float out = sqrtf(sat(mapped)) * 255.f;
      aces[i] = (unsigned char)clamp(out + 0.5f, 0.f, 255.f);
    }
    static constexpr float baseX[8] = {0.38f, -0.38f, 0.0f,  0.0f,
                                       0.72f, -0.72f, 0.65f, -0.65f};
    static constexpr float baseY[8] = {0.0f,  0.0f,   0.38f, -0.38f,
                                       0.65f, -0.65f, -0.72f, 0.72f};
    for (int py = 0; py < 4; py++) {
      for (int px = 0; px < 4; px++) {
        int slot = (py << 2) | px;
        float ang = 6.2831853f *
                    fract(52.9829189f * fract(0.06711056f * px + 0.00583715f * py));
        float ca = cosf(ang), sa = sinf(ang);
        for (int k = 0; k < 8; k++) {
          aoX[slot][k] = baseX[k] * ca - baseY[k] * sa;
          aoY[slot][k] = baseX[k] * sa + baseY[k] * ca;
        }
      }
    }
  }
};
inline const V33Tables &v33Lut() {
  static const V33Tables t;
  return t;
}
#include "wide.hpp"
void draw() {
  auto start=Tick::now();
  raster();
  if (draft) protectHeads();
  auto geometryDone=Tick::now();
  const auto &lut = v33Lut();
  if ((int)blurDepth.size() != bw * bh)
    blurDepth.resize(bw * bh);
  if ((int)preFxaa.size() != sz * 3)
    preFxaa.resize(sz * 3);
  if ((int)lumaBuf.size() != sz)
    lumaBuf.resize(sz);
  fill_n(bloom.data(), bloom.size(), V{});
  fill_n(blur.data(), blur.size(), V{});
  fill_n(blurDepth.data(), blurDepth.size(), 0.f);
  const float *__restrict__ dp = depth.data();
  const float *__restrict__ smp = sm.data();
  const int *__restrict__ mp = mat.data();
  const V zenith = sky * V{.74f, .80f, .96f};
  const V horizon = mix(fog, sky, .38f);
  const V fogCol = mix(fog, horizon, .35f);
  const V envGround = bounce * 95.f;
  const float invFocal = 1.f / focal;
  const float halfW = ww * .5f, halfH = hh * .5f;
  const int nLamps = (int)lamps.size();
  const Lamp *__restrict__ lp = lamps.data();
  // Near surfaces clamp to the same 18-pixel radius. Keep the same tap order.
  int offsets[16][8];
  for (int slot = 0; slot < 16; ++slot)
    for (int k = 0; k < 8; ++k)
      offsets[slot][k] = int(lut.aoY[slot][k] * 18.f) * ww + int(lut.aoX[slot][k] * 18.f);
#if defined(__AVX2__) && defined(__GNUC__)
  wide::Offsets taps;
  wide::prepare(taps,offsets);
#endif
  bands(hh, [&](int lo,int hi) {
  for (int y = lo; y < hi; y++) {
    V ray0 = cz + cy * ((y - halfH) * invFocal);
    const int rowOff = y * ww;
    const int ySlot = (y & 3) << 2;
    const bool ySafe = (y >= 18 && y < hh - 18);
    const int jRow = (y >> 2) * bw;
    int shadedEnd=0;
    for (int x = 0; x < ww; x++) {
      const int i = rowOff + x;
      const float di = dp[i];
      V ray = ray0 + cx * ((x - halfW) * invFocal);
      V c;
      float g = 0.f;
      // Outside the padded face area reuse shading only within a 2x2 cell
      // on the exact same rasterized face. Never cross a silhouette.
#if defined(__AVX2__) && defined(__GNUC__)
      if (!(x&7) && ySafe && x>=18 && x+7<ww-18 && di>0 &&
          (!draft || (x>=exactLeft[y] && x+7<exactRight[y])) &&
          wide::shade(x,y,i,ray0,invFocal,taps,fogCol,horizon,envGround))
        shadedEnd=x+8;
#endif
      int reuse = x<shadedEnd ? i : -1;
      if (draft && (x < exactLeft[y] || x >= exactRight[y])) {
        auto sameSurface = [&](int j) {
          return di>0 ? dp[j]>0 && mp[j]==mp[i] : dp[j]==0;
        };
        if ((x&1) && sameSurface(i-1)) reuse=i-1;
        else if ((y&1) && sameSurface(i-ww)) reuse=i-ww;
      }
      if (reuse >= 0) {
        c=buf[reuse].c;
        g=buf[reuse].glow;
      } else if (di > 0.f) {
        const float z = 1.f / di;
        const V p = eye + ray * z;
        const Surf &s = surf[mp[i]];
        const MatProps &mp_ = MAT_TABLE[s.matKind];
        const V n = s.n;
        const float nd = s.nd;
        float sh = 0.f;
        if (nd > 0.f) {
          V a = ortho(p + n * .022f);
          float d = a.z + .028f / max(.25f, nd);
          sh = sampleShadowPCF(smp, a.x, a.y, d);
        }
        // Per-material wrap diffuse (softer terminator for skin/cloth, crisp for metal/stone)
        const float shDiff = (nd > 0.f) ? sh : (mp_.wrap > 0.f ? 0.35f : 0.f);
        V l = amb * s.ambient + key * (s.diffuse * shDiff) + bounce * s.bounceFactor;
        float spec = 0.f;
        for (int li = 0; li < nLamps; li++) {
          const Lamp &a = lp[li];
          V dir = a.p - p;
          float d = dir.dot(dir);
          if (d > 9.f * a.range)
            continue;
          float k = a.range / (a.range + d);
          float fall = k * k;
          float angle = dir.dot(n) / sqrtf(d + .001f);
          l = l + a.c * (fall * (.22f + .92f * max(0.f, angle)));
          spec += fall * .11f;
        }
        // Zero-trig 4x4 pre-rotated perspective-scaled SSAO
        float ao = 1.f;
        const float rad = clamp(0.24f * focal / max(0.5f, z), 3.f, 18.f);
        const int slot = ySlot | (x & 3);
        const float *ax = lut.aoX[slot];
        const float *ay = lut.aoY[slot];
        const bool interior = ySafe && x >= 18 && x < ww - 18;
        if (interior && rad == 18.f) {
          for (int k = 0; k < 8; k++) {
            float d = (dp[i + offsets[slot][k]] - di) * z;
            if (d > .022f && d < .26f)
              ao -= .056f * (1.f - d * (1.f / .26f));
          }
        } else if (interior) {
          for (int k = 0; k < 8; k++) {
            int sx = x + int(ax[k] * rad);
            int sy = y + int(ay[k] * rad);
            float d = (dp[sy * ww + sx] - di) * z;
            if (d > .022f && d < .26f)
              ao -= .056f * (1.f - d * (1.f / .26f));
          }
        } else {
          for (int k = 0; k < 8; k++) {
            int sx = clamp(x + int(ax[k] * rad), 0, ww - 1);
            int sy = clamp(y + int(ay[k] * rad), 0, hh - 1);
            float d = (dp[sy * ww + sx] - di) * z;
            if (d > .022f && d < .26f)
              ao -= .056f * (1.f - d * (1.f / .26f));
          }
        }
        ao = max(.54f, ao);
        // Subtle procedural world-space grain for wood surfaces
        V baseCol = s.base;
        if (s.matKind == MAT_WOOD) {
          float phase = fract(p.y * 4.2f + (p.x + p.z) * 1.6f);
          float grain = 0.945f + 0.09f * (1.f - abs(phase * 2.f - 1.f));
          baseCol = baseCol * grain;
        }
        const V viewDir = ray.norm();
        float sunSpec = 0.f;
        if (sh > 0.f) {
          V halfVec = (sun - viewDir).norm();
          float nh = max(0.f, n.dot(halfVec));
          float nh2 = nh * nh, nh4 = nh2 * nh2, nh8 = nh4 * nh4;
          if (mp_.specShift == 0)
            sunSpec = nh8 * sh * .24f;
          else if (mp_.specShift == 1)
            sunSpec = (nh8 * nh8) * sh * .26f;
          else if (mp_.specShift == 2) {
            float nh16 = nh8 * nh8;
            sunSpec = (nh16 * nh16) * sh * .30f;
          } else {
            float nh16 = nh8 * nh8, nh32 = nh16 * nh16;
            sunSpec = (nh32 * nh32) * sh * .42f;
          }
        }
        float fresnel = sat(1.f + viewDir.dot(n) * .92f);
        float rim = fresnel * fresnel * (.55f + .45f * max(0.f, n.y));
        // Metallic specular tinting + subtle sky/ground environment reflection
        V specTint = key;
        V rimCol = rimLight * (rim * mp_.rimGain);
        V envCol{};
        if (mp_.metallic > 0.f) {
          V metalTint = baseCol * (1.f / 255.f);
          specTint = mix(key, key * metalTint * 1.45f, mp_.metallic);
          V refl = viewDir - n * (2.f * viewDir.dot(n));
          float reflT = sat(refl.y * 0.85f + 0.35f);
          V envSky = mix(envGround, mix(horizon, sky, reflT), reflT);
          envCol = envSky * metalTint * (mp_.envReflect * (0.45f + 0.55f * fresnel)) * ao;
          rimCol = mix(rimCol, sky * metalTint * (rim * 0.42f), 0.55f);
        }
        // Subtle warm subsurface terminator scatter on skin
        V sssCol{};
        if (mp_.sssWarmth > 0.f) {
          float band = sat(1.f - abs(nd - 0.08f) * 2.2f);
          sssCol = V{1.0f, 0.36f, 0.16f} * (band * band * mp_.sssWarmth * ao);
        }
        c = baseCol * (l * (ao * mp_.diffScale)) + envCol + sssCol + rimCol +
            specTint * ((spec + sunSpec) * mp_.specGain);
        g = s.g;
        if (g > 0.f)
          c = mix(c, s.base * (1.f + .36f * g), min(1.f, g * 1.75f));
        float hAtten = 1.f / (1.f + max(0.f, p.y - 0.6f) * 0.14f);
        float haze = max(0.f, z - focus * .78f) * fograte * hAtten;
        haze = haze / (1.f + haze);
        c = mix(c, fogCol, haze * .86f);
      } else {
        const V viewDir = ray.norm();
        float skyT = sat(viewDir.y * 1.45f + 0.18f);
        float skyCurve = skyT * 0.35f + sqrtf(skyT) * 0.65f;
        c = mix(horizon, mix(sky, zenith, skyT), skyCurve);
        float s1 = max(0.f, viewDir.dot(sun));
        if (s1 > 0.25f) {
          float s2 = s1 * s1, s4 = s2 * s2, s8 = s4 * s4, s16 = s8 * s8;
          float s32 = s16 * s16, s96 = s32 * s32 * s32;
          c = c + key * (s16 * 54.f + s96 * 90.f);
        }
      }
      buf[i] = {c, g};
      const int j = jRow + (x >> 2);
      blur[j] = blur[j] + c * .0625f;
      blurDepth[j] += di * .0625f;
      if (g > .02f) {
        V bc = {min(c.x, 420.f), min(c.y, 420.f), min(c.z, 420.f)};
        bloom[j] = bloom[j] + bc * (g * .036f);
      }
    }
  }
  });
  auto shadeDone=Tick::now();
  soft(blur, 1);
  soft(bloom, 3);
  soft(bloom, 4);
  unsigned char *__restrict__ pf = preFxaa.data();
  unsigned char *__restrict__ lb = lumaBuf.data();
  const float invW2 = 2.f / ww, invH2 = 2.f / hh;
  bands(hh, [&](int lo,int hi) {
  for (int y = lo; y < hi; y++) {
    const float v = y * invH2 - 1.f;
    const float v2 = v * v;
    const int rowOff = y * ww;
    for (int x = 0; x < ww; x++) {
      const int i = rowOff + x;
      const float di = dp[i];
      const float f = di * focus;
      float b = sat((abs(f - 1.f) - .30f) * blurAmt);
      if (b > 0.f) {
        float bd = sampleF(blurDepth, x, y);
        if (di > bd * 1.15f && abs(f - 1.f) < .32f)
          b = 0.f;
      }
      V c = (b > 0.f ? mix(buf[i].c, sample(blur, x, y), b * .92f) : buf[i].c) +
            sample(bloom, x, y);
      const float u = x * invW2 - 1.f;
      float vig = 1.075f - .117f * (u * u + v2);
      if (lookMode) {
        if (lookMode == 1) {
          float lum = c.x * .299f + c.y * .587f + c.z * .114f;
          float k = lum > 118.f ? 1.38f : 0.62f;
          c = {c.x * k + 18.f, c.y * k + 10.f, c.z * k};
        } else if (lookMode == 2) {
          float lum = c.x * .299f + c.y * .587f + c.z * .114f;
          V mem = {lum * 1.06f + 6.f, lum * 0.98f + 4.f, lum * 0.88f + 10.f};
          c = mix(c, mem, .52f);
          vig = 1.04f - .26f * (u * u + v2);
        } else if (lookMode == 3) {
          c = {c.x * 1.06f + 4.f, c.y * 1.01f, c.z * 0.94f + 5.f};
        } else if (lookMode == 4) {
          c = {c.x * 0.88f + 4.f, c.y * 0.89f + 2.f, c.z * 1.08f + 10.f};
        } else if (lookMode == 5) {
          c = {c.x * 0.94f + 8.f, c.y * 0.90f + 4.f, c.z * 0.86f};
        }
      }
      c = (c * vig + flash) * fade;
      const unsigned char r8 = lut.aces[clamp(int(c.x * 8.f), 0, 4095)];
      const unsigned char g8 = lut.aces[clamp(int(c.y * 8.f), 0, 4095)];
      const unsigned char b8 = lut.aces[clamp(int(c.z * 8.f), 0, 4095)];
      const int idx = i * 3;
      pf[idx] = r8;
      pf[idx + 1] = g8;
      pf[idx + 2] = b8;
      lb[i] = (unsigned char)((77 * r8 + 150 * g8 + 29 * b8) >> 8);
    }
  }
  });
  unsigned char *__restrict__ out = rgb.data();
  copy_n(pf, ww * 3, out);
  copy_n(pf + (hh - 1) * ww * 3, ww * 3, out + (hh - 1) * ww * 3);
  auto fetchBilin = [&](float fx, float fy) -> V {
    int x0 = clamp(int(fx), 0, ww - 2), y0 = clamp(int(fy), 0, hh - 2);
    float tx = fx - x0, ty = fy - y0;
    const unsigned char *p00 = pf + (y0 * ww + x0) * 3;
    const unsigned char *p10 = p00 + 3;
    const unsigned char *p01 = p00 + ww * 3;
    const unsigned char *p11 = p01 + 3;
    float w00 = (1.f - tx) * (1.f - ty), w10 = tx * (1.f - ty);
    float w01 = (1.f - tx) * ty, w11 = tx * ty;
    return {p00[0] * w00 + p10[0] * w10 + p01[0] * w01 + p11[0] * w11,
            p00[1] * w00 + p10[1] * w10 + p01[1] * w01 + p11[1] * w11,
            p00[2] * w00 + p10[2] * w10 + p01[2] * w01 + p11[2] * w11};
  };
  bands(hh, [&](int lo,int hi) {
  for (int y = max(1,lo); y < min(hi,hh-1); y++) {
    const int rowOff = y * ww;
    copy_n(pf + rowOff * 3, 3, out + rowOff * 3);
    copy_n(pf + (rowOff + ww - 1) * 3, 3, out + (rowOff + ww - 1) * 3);
    const unsigned char *lPrev = lb + rowOff - ww;
    const unsigned char *lCurr = lb + rowOff;
    const unsigned char *lNext = lb + rowOff + ww;
    for (int x = 1; x < ww - 1; x++) {
      const int lM = lCurr[x];
      const int lNW = lPrev[x - 1], lNE = lPrev[x + 1];
      const int lSW = lNext[x - 1], lSE = lNext[x + 1];
      const int lMin = min(lM, min(min(lNW, lNE), min(lSW, lSE)));
      const int lMax = max(lM, max(max(lNW, lNE), max(lSW, lSE)));
      const int idx = (rowOff + x) * 3;
      if (lMax - lMin < max(10, (lMax * 22) >> 8)) {
        out[idx] = pf[idx];
        out[idx + 1] = pf[idx + 1];
        out[idx + 2] = pf[idx + 2];
        continue;
      }
      float dirX = float(-((lNW + lNE) - (lSW + lSE)));
      float dirY = float((lNW + lSW) - (lNE + lSE));
      float dirReduce = max((lNW + lNE + lSW + lSE) * 0.03125f, 1.f / 128.f);
      float rcpDirMin = 1.f / (min(abs(dirX), abs(dirY)) + dirReduce);
      dirX = clamp(dirX * rcpDirMin, -4.f, 4.f);
      dirY = clamp(dirY * rcpDirMin, -4.f, 4.f);
      V rgbA = (fetchBilin(x + dirX * (1.f / 3.f - 0.5f),
                           y + dirY * (1.f / 3.f - 0.5f)) +
                fetchBilin(x + dirX * (2.f / 3.f - 0.5f),
                           y + dirY * (2.f / 3.f - 0.5f))) *
               0.5f;
      V rgbB = rgbA * 0.5f +
               (fetchBilin(x + dirX * -0.5f, y + dirY * -0.5f) +
                fetchBilin(x + dirX * 0.5f, y + dirY * 0.5f)) *
                   0.25f;
      float lB = 0.299f * rgbB.x + 0.587f * rgbB.y + 0.114f * rgbB.z;
      V finalC = (lB < float(lMin) || lB > float(lMax)) ? rgbA : rgbB;
      out[idx] = (unsigned char)clamp(finalC.x, 0.f, 255.f);
      out[idx + 1] = (unsigned char)clamp(finalC.y, 0.f, 255.f);
      out[idx + 2] = (unsigned char)clamp(finalC.z, 0.f, 255.f);
    }
  }
  });
  if (diagnostics) {
    auto done=Tick::now();
    using ms=chrono::duration<double,milli>;
    cerr<<"{\"raster_ms\":"<<ms(geometryDone-start).count()
        <<",\"shade_ms\":"<<ms(shadeDone-geometryDone).count()
        <<",\"post_ms\":"<<ms(done-shadeDone).count()
        <<",\"shadow_hit\":"<<int(staticShadow.hit)<<",\"regions\":[";
    for(size_t k=0;k<regions.size();++k) {
      const auto &r=regions[k];
      if(k) cerr<<",";
      cerr<<"["<<r.left<<","<<r.top<<","<<r.right<<","<<r.bottom<<"]";
    }
    cerr<<"]}\n";
  }
}
