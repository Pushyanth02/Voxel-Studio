// Voxel Studio 2 CPU worker. Input is a compiled stream of numeric scene
// commands. No shell, network, dynamic plugins or project code execution.
#include "raster.hpp"
#include "rigs.hpp"
#include "sets.hpp"

float number() {
  float v;
  if (!(cin >> v) || !isfinite(v) || abs(v) > 20000000)
    throw runtime_error("invalid numeric field");
  return v;
}
int code() { return static_cast<int>(number()); }
V xyz() { return {number(), number(), number()}; }
M transform() {
  V p = xyz(), angles = xyz();
  float scale = number();
  if (scale <= 0)
    throw runtime_error("invalid object scale");
  return M{p}.ry(angles.y).rx(angles.x).rz(angles.z).sc(scale);
}

#include "volume.hpp"
#include "dog.hpp"
#include "environment.hpp"

void anvil(M m) {
  box(m, 0, .294, 0, .45, .574, .379, navy);
  box(m, 0, .088, 0, .67, .147, .498, iron);
  box(m, 0, .57, 0, .69, .143, .449, iron);
  box(m, 0, .657, 0, .818, .06, .489, steel);
  for (int i : {-1, 1}) {
    box(m, .182 * i, .38, .19, .043, .33, .042, bronze);
    cube(m, .181 * i, .456, .216, .039, gold);
  }
  ring(m.move(0, .369, .211), .092, .018, .023, bronze, 4, 0, .7854);
}
void blade(M m, float bend) {
  for (int i = -9; i <= 9; i++) {
    float x = i * .031f, y = bend * (1 - i * i / 81.f);
    M segment = m.move(x, .025 + y, 0).rz(-2 * bend * i / (81 * .031));
    box(segment, 0, 0, 0, .038, .05, .098, 0xff7926, .81);
    box(segment, 0, .022, .049, .037, .009, .009, hot, 1.04);
  }
  light(m({0, .19, .12}), 0xff7b2f, .52, .61);
}
void sparks(M m, float q, int c) {
  if (q < 0 || q > 1)
    return;
  for (int i = 1; i <= 59; i++) {
    float a = PI * rnd(i), speed = .55 + 1.03 * rnd(i + 157);
    V pos = {q * cosf(a) * speed, q * (.66f + sinf(a) * speed - 2.1f * q),
             q * (rnd(i + 333) - .35f)};
    if (pos.y < -.02)
      continue;
    box(m.at(pos).rz(a - PI / 2).ry(i), 0, 0, 0, .009, .045 * (1 - q), .009,
        i % 3 ? c : hot, 1.57);
  }
  light(m.p, c, .67, (1 - sat(q * 4)) * 1.14);
}
void burst(M m, float q, int c) {
  if (q < 0 || q > 1) return;
  float grow = 0.25f + 1.15f * q, fadek = 1.f - q;
  for (int i = 0; i < 12; i++) {
    float a = i * (2.f * PI / 12.f);
    float len = (.28f + .16f * (i % 2)) * grow;
    float thick = .034f * fadek + .008f;
    M ray = m.rz(a).move(0, len * .55f, 0);
    box(ray, 0, 0, 0, thick, len, thick, i % 3 ? c : hot, 1.45f * fadek + .25f);
  }
  ring(m, .22f * grow, .028f * fadek + .006f, .028f * fadek + .006f, c, 8, 0, .39f);
  light(m.p, c, .95f * grow + .4f, fadek * 1.45f);
}
void wave(M m, float q, int c) {
  if (q < 0 || q > 1) return;
  for (int k = 0; k < 3; k++) {
    float qk = q - k * .14f;
    if (qk <= 0 || qk >= 1) continue;
    float r = .16f + 1.05f * qk;
    float w = .032f * (1.f - qk) + .006f;
    ring(m.move(0, 0, k * .08f * qk), r, w, w, k == 0 ? hot : c, 12, 0, 0);
  }
  light(m.p, c, 1.15f * q + .5f, (1.f - q) * 1.1f);
}
void trail(V p0, V p1, int c, float w) {
  V d = p1 - p0;
  float len = d.len();
  if (len < .015f) return;
  int steps = clamp(int(len * 18.f), 3, 14);
  for (int i = 0; i < steps; i++) {
    float t = (i + .5f) / steps;
    V pos = mix(p0, p1, t);
    float thick = w * (.35f + .65f * t);
    box(M{pos}, 0, 0, 0, thick, thick, thick, i == steps - 1 ? hot : c, .9f * t + .2f);
  }
}
void residue(M m, float q, int c, int style) {
  if (q < 0 || q > 1) return;
  float fadek = 1.f - q;
  int count = style == 2 ? 14 : 18;
  for (int i = 1; i <= count; i++) {
    float a = 2.f * PI * rnd(i + 41);
    float rad = (.12f + .55f * rnd(i + 83)) * (.4f + .8f * q);
    float rise = q * (.45f + .95f * rnd(i + 129));
    V pos = {cosf(a) * rad, rise, sinf(a) * rad};
    float sz = (style == 2 ? .085f : .026f) * (.55f + .65f * fadek);
    int col = style == 2 ? 0x5c5866 : (style == 1 ? (i % 2 ? c : 0xd8f8ff) : (i % 3 ? c : hot));
    float g = style == 2 ? .05f * fadek : 1.15f * fadek;
    box(m.at(pos).ry(i + q * 3.f), 0, 0, 0, sz, style == 1 ? sz * 2.4f : sz, sz, col, g);
  }
  if (style != 2) light(m.p, c, .65f, fadek * .55f);
}
void object() {
  int type = code();
  M m = transform();
  switch (type) {
  case 0:
  case 29:
  case 34:
  case 35:
  case 32: {
    int role = code(), shirt = code(), hair = code(), skin = code();
    if (role < 0 || role > 10)
      throw runtime_error("unknown rig");
    Pose p;
    if (type == 35) {
      // Optional targets precede the unchanged 4.1 pose record.
      int flags = code();
      if (flags < 1 || flags > 3) throw runtime_error("bad target flags");
      p.planted = flags & 1;
      p.tracking = flags & 2;
      if (p.planted) {
        p.ankles[0] = xyz();
        p.ankles[1] = xyz();
      }
      if (p.tracking) {
        p.focusPoint = xyz();
        p.focusWeight = number();
        if (p.focusWeight < 0 || p.focusWeight > 1) throw runtime_error("bad eye weight");
      }
      type = 34;
    }
    p.yaw = number();
    p.pitch = number();
    p.tilt = number();
    p.mood = number();
    p.talk = number();
    p.closed = number();
    p.tear = number();
    p.step = number();
    p.lean = number();
    p.gaze = number();
    p.raise = number();
    p.roundness = number();
    p.pack = code();
    if (type == 29 || type == 32 || type == 34) {
      p.shock = number();
      p.arch = number();
      p.damage = number();
    }
    if (type == 32 || type == 34) {
      p.gait=number(); p.stride=number(); p.support=number(); p.nod=number();
      p.sit=number(); p.blinkPhase=number();
      m=m.move(0,-.355f*p.sit*sizeOf(role),0);
      p.solved=true; p.checkFace=code()!=0;
    }
    if (type==34) {
      p.kneel=number(); p.twist=number();
      m=m.move(0,-.19f*p.kneel*sizeOf(role),0);
      int count=code();
      if(count<0 || count>64) throw runtime_error("bad mark count");
      for(int j=0;j<count;j++) p.marks.push_back({code(),code(),code(),number()});
    }
    for (int i = 0; i < 2; i++) {
      int mode = code();
      V goal = xyz();
      if (type==32 || type==34) {
        p.held[i]=code();
        p.grip[i]=xyz();
      }
      if (mode == 2) {
        p.fixed[i] = true;
        p.targets[i] = goal;
      } else if (mode == 1) {
        if (i)
          p.r = goal;
        else
          p.l = goal;
      }
    }
    human(m, role, p, shirt, hair, skin);
    break;
  }
  case 1:
    hammer(m);
    break;
  case 2:
    anvil(m);
    break;
  case 3:
    blade(m, number());
    break;
  case 4: {
    V dim = xyz();
    int c = code();
    float glow = number();
    box(m, 0, 0, 0, dim.x, dim.y, dim.z, c, glow);
    break;
  }
  case 5: {
    int c = code();
    float radius = number();
    light(m.p, c, radius, number());
    break;
  }
  case 6:
    fire(m);
    break;
  case 7:
    sword(m, 1, number());
    break;
  case 8:
    bottle(m, code());
    break;
  case 9:
    ingot(m);
    break;
  case 10: {
    int c = code();
    sparks(m, number(), c);
    break;
  }
  case 11: {
    KPose p;
    p.knee = number();
    p.pitch = number();
    p.yaw = number();
    p.power = number();
    p.angle = number();
    knight(m, p);
    break;
  }
  case 12:
    seal(m, number());
    break;
  case 13: {
    int c = code();
    crystal(m, 1, c, number());
    break;
  }
  case 14:
    brazier(m);
    break;
  case 15:
    rustyBell(m, number());
    break;
  case 16:
    woodSword(m, number());
    break;
  case 17:
    infernalSword(m, number());
    break;
  case 18:
    thunderDagger(m, number());
    break;
  case 19: {
    float g = number(), d = number();
    frostBow(m, g, d, code()!=0);
    break;
  }
  case 20:
    registryBook(m, number());
    break;
  case 21:
    dragonRig(m, number());
    break;
  case 22:
    goddessStatue(m, number());
    break;
  case 23:
    shadowMonster(m, number());
    break;
  case 24:
    instance(m);
    break;
  case 25: {
    int c = code();
    burst(m, number(), c);
    break;
  }
  case 26: {
    int c = code();
    wave(m, number(), c);
    break;
  }
  case 27: {
    V p0 = xyz(), p1 = xyz();
    int c = code();
    float w = number();
    trail(p0, p1, c, w);
    break;
  }
  case 28: {
    int c = code(), style = code();
    residue(m, number(), c, style);
    break;
  }
  case 37:
    activity(m);
    break;
  case 38:
    waterSurface(m);
    break;
  case 36:
    dog(m);
    break;
  case 33:
    arrow(m,number());
    break;
  case 30:
    woodAxe(m);
    break;
  case 31:
    woodLog(m, number());
    break;
  default:
    throw runtime_error("unknown asset");
  }
}
// Report projected landmarks and signed foreground depth at the visible surface.
// A separate mode keeps existing check and render streams byte-compatible.
void scoutPoint(V v) {
  V q = project(v);
  if (q.z <= .03f) { cout << " -1 -1 0"; return; }
  float u = .5f + q.x * focal / (ww*q.z);
  float w = .5f + q.y * focal / (hh*q.z);
  float gap = 0.f;
  if (u >= 0.f && u < 1.f && w >= 0.f && w < 1.f) {
    int x = min(ww-1, int(lround(u*ww))), y = min(hh-1, int(lround(w*hh)));
    float d = depth[y*ww+x];
    if (d > 0.f) gap = q.z - 1.f/d;
  }
  cout << " " << u << " " << w << " " << gap;
}
void scoutFrame(int frame) {
  int count = code();
  if (count < 0 || count > 1024) throw runtime_error("bad probe count");
  raster(true);
  cout << frame << " " << scoutFaces.size() << " " << count;
  for (const auto &item : scoutFaces) {
    const M &m = item.pose;
    const bool dog = item.canine;
    V offset = dog ? V{0,.027f,.216f} : V{0,-.016f,.26f};
    V center = m(offset);
    tracePoint(center);
    tracePoint(m.z.norm());
    cout << " " << m.x.len() << " " << m.z.norm().dot((eye-center).norm());
    for (int side : {-1,1}) scoutPoint(m(offset + X * (side * (dog?.122f:.139f))));
    scoutPoint(m(dog ? V{0,-.133f,.32f} : V{0,-.15f,.27f}));
    scoutPoint(m(dog ? V{0,.31f,.03f} : V{0,.305f,.05f}));
  }
  for (int i=0; i<count; ++i) scoutPoint(xyz());
  cout << "\n";
}
int main(int argc, char **argv) {
  try {
    if (argc != 3 && argc != 4)
      return 2;
#ifdef _WIN32
    _setmode(_fileno(stdout), _O_BINARY);
#endif
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    ww = stoi(argv[1]);
    if (ww < 90 || ww > 3840 || ww % 2 || (argc==3 && ww%18))
      return 2;
    draft = string(argv[2])=="draft";
    if (auto value=getenv("VOXEL_CPU_THREADS"))
      renderLanes=clamp(atoi(value),1,16);
    diagnostics=getenv("VOXEL_RENDER_STATS")!=nullptr;
    tracePose = string(argv[2]) == "joints";
    scouting = string(argv[2]) == "scout";
    if (scouting) cout.precision(9);
    bool geometry = string(argv[2]) == "geometry";
    bool check = geometry || scouting || tracePose || string(argv[2]) == "check";
    if (tracePose) cout.precision(9);
    hh = argc==4 ? stoi(argv[3]) : ww * 16 / 9;
    if (hh < 90 || hh > 3840 || hh%2 || ww*hh>8294400) return 2;
    bw = (ww + 3) / 4;
    bh = (hh + 3) / 4;
    sz = ww * hh;
    int edge = min(ww,hh);
    SS = edge <= 360 ? 384 : (edge >= 1440 ? 2048 : (edge >= 1000 ? 1536 : 1024));
    {
      depth.resize(sz);
      mat.resize(sz);
      sm.resize(SS * SS);
      rgb.resize(sz * 3);
      buf.resize(sz);
      bloom.resize(bw * bh);
      blur.resize(bw * bh);
      temp.resize(bw * bh);
    }
    // Accumulate in linear light after the per-sample display transform.
    // Only a single accumulator is live regardless of the number of samples.
    int samples=1, sub=0;
    vector<float> accumulation;
    static float decode[256];
    static unsigned char encode[65536];
    int frame;
    size_t peak = 0;
    int frames = 0, pendingLook = 0;
    Lighting rig{};
    bool lit=false;
    while (cin >> frame) {
      if (frame==-6) {
        if(lit) throw runtime_error("duplicate lighting");
        rig=readLighting();
        lit=true;
        continue;
      }
      if(frame==-5) {
        samples=code();
        if(frames || sub || samples<2 || samples>8) throw runtime_error("invalid shutter");
        if(!check){
          accumulation.resize(rgb.size());
          for(int i=0;i<256;i++){
            float x=i/255.f;
            decode[i]=x<.081f ? x/4.5f : powf((x+.099f)/1.099f,1.f/.45f);
          }
          for(int i=0;i<65536;i++){
            float x=i/65535.f;
            encode[i]=lroundf(255.f*(x<.018f ? 4.5f*x : 1.099f*powf(x,.45f)-.099f));
          }
        }
        continue;
      }
      if (frame == -1) { defineModel(); continue; }
      if (frame == -3) { pendingLook = code(); continue; }
      if (frame == -2) {
        int count = code();
        if (count < 0 || count > 65536 || frames || !scenery.empty())
          throw runtime_error("bad static batch");
        for (int j=0;j<count;++j) instance(transform());
        scenery.swap(objs);
        continue;
      }
      if (frame == -4) {
        int count = code();
        if (count < 0 || count > 65536 || frames)
          throw runtime_error("bad static object batch");
        objs.clear();
        for (int j = 0; j < count; ++j)
          object();
        scenery.insert(scenery.end(), objs.begin(), objs.end());
        objs.clear();
        continue;
      }
      if (frame < 0) throw runtime_error("bad frame");
      if(!sub) ++frames;
      age = number();
      int scene = code();
      V from = xyz(), to = xyz();
      float height = number(), bank = number();
      if ((to - from).cross(Y).len() < .01 || height < .1)
        throw runtime_error("invalid camera");
      lookMode = pendingLook;
      pendingLook = 0;
      objs = scenery;
      lamps.clear();
      faceChecks.clear();
      draftHeads.clear();
      if (scouting) scoutFaces.clear();
      camera(from, to, height, bank);
      setbuild(scene,lit?&rig:nullptr);
      setEnd=objs.size();
      lit=false;
      fade = number();
      int n = code();
      if (n < 0 || n > 65536)
        throw runtime_error("invalid object count");
      for (int i = 0; i < n; i++)
        object();
      peak = max(peak, objs.size());
      if (geometry) {
        cout.precision(9);
        for(const auto &o : objs) {
          cout << frame << " " << int(o.matKind);
          tracePoint(o.m.p);
          tracePoint(o.s * (2.f*o.m.x.len()));
          cout << "\n";
        }
      }
      else if (scouting) scoutFrame(frame);
      else if(check && !faceChecks.empty()) {
        // Depth-test both eye anchors and the mouth against actual scene geometry.
        raster(true);
        for (size_t k=0;k<faceChecks.size();k++) {
          const M &f=faceChecks[k];
          for (V a : {V{-.139f,-.016f,.26f},V{.139f,-.016f,.26f},V{0,-.15f,.27f}}) {
            V q=project(f(a));
            if(q.z<=.03f || f.z.dot(eye-f.p)<=0)
              throw runtime_error("protected face turned away or behind camera #"+to_string(k+1));
            int x=lround(ww*.5f+q.x*focal/q.z),y=lround(hh*.5f+q.y*focal/q.z);
            if(x<2 || x>=ww-2 || y<2 || y>=hh-2)
              throw runtime_error("protected face out of frame #"+to_string(k+1));
            if(depth[y*ww+x] > 1.f/max(.01f,q.z-.075f*f.x.len()))
              throw runtime_error("protected face occluded #"+to_string(k+1));
          }
        }
      }
      if (!check) {
        draw();
        if(samples>1){
          for(size_t j=0;j<rgb.size();j++) {
            accumulation[j]=(sub ? accumulation[j] : 0.f)+decode[rgb[j]];
            if(sub==samples-1)rgb[j]=encode[clamp(int(accumulation[j]*(65535.f/samples)+.5f),0,65535)];
          }
        }
        if(sub==samples-1) {
          cout.write((char *)rgb.data(), rgb.size());
          if (!cout) return 3;
        }
      }
      sub=(sub+1)%samples;
    }
    if(sub || lit) throw runtime_error("incomplete exposure");
    if (check)
      cerr << frames << " " << peak << " " << scenery.size() << " " << models.size() << endl;
    if (!cin.eof())
      throw runtime_error("bad packet");
    return 0;
  } catch (const exception &e) {
    cerr << "Frame at " << age << " s: " << e.what() << endl;
    return 1;
  }
}
