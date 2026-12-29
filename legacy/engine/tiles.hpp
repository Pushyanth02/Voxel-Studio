#pragma once
// Bands start on a multiple of four rows. One worker owns every bloom cell
// and accumulates its sixteen samples in the same order as the serial path.
#include <atomic>
#include <thread>
#include <chrono>
int renderLanes = 1;
bool draft = false, diagnostics = false;
using Tick = chrono::steady_clock;
template<class Work> void bands(int rows, const Work &work) {
  constexpr int step = 16;
  if (renderLanes <= 1 || sz < 60000) {
    work(0, rows);
    return;
  }
  atomic<int> next{0};
  auto take = [&]() {
    for (;;) {
      int y = next.fetch_add(step, memory_order_relaxed);
      if (y >= rows) return;
      work(y, min(rows, y + step));
    }
  };
  vector<jthread> pool;
  for (int i=1; i<renderLanes; ++i) {
    try { pool.emplace_back(take); }
    catch (const system_error &) { break; } // Host thread limit. Caller drains remaining bands.
  }
  take();
} // jthread joins before the next dependent pass.

struct Region { int left, top, right, bottom; };
vector<M> draftHeads;
vector<Region> regions;
vector<int> exactLeft, exactRight;

void protectHeads() {
  regions.clear();
  exactLeft.assign(hh, ww);
  exactRight.assign(hh, 0);
  for (const M &head : draftHeads) {
    float x0=ww,y0=hh,x1=0,y1=0;
    int front=0;
    for(int i=0; i<8; ++i) {
      V p = project(head({i&1?.38f:-.38f, i&2?.39f:-.31f, i&4?.36f:-.30f}));
      if (p.z <= .03f) continue;
      ++front;
      float x = clamp(ww*.5f+p.x*focal/p.z,0.f,float(ww));
      float y = clamp(hh*.5f+p.y*focal/p.z,0.f,float(hh));
      x0=min(x0,x); x1=max(x1,x); y0=min(y0,y); y1=max(y1,y);
    }
    if (!front) continue;
    if (front<8) { x0=y0=0; x1=ww; y1=hh; }
    if (x1<=x0 || y1<=y0) continue;
    Region r{int(x0),int(y0),int(ceilf(x1)),int(ceilf(y1))};
    regions.push_back(r);
    // The two bloom kernels span seven quarter-size cells. Pad for
    // reconstruction, antialiasing and alignment of the coarse cells.
    constexpr int pad = 40;
    for (int y=max(0,r.top-pad); y<min(hh,r.bottom+pad); ++y) {
      exactLeft[y]=min(exactLeft[y],r.left-pad);
      exactRight[y]=max(exactRight[y],r.right+pad);
    }
  }
}

// The cached map stops at the end of the set. Animated scene objects always
// cast into a fresh copy. Compare every contributing box even if a future set
// introduces a non-emissive moving part.
size_t setEnd = 0;
struct ShadowCache {
  vector<Box> casters;
  vector<float> map;
  V origin, direction, right, up;
  float zoom=0;
  bool hit=false;
  static bool same(V a,V b) {
    return a.x==b.x && a.y==b.y && a.z==b.z;
  }
  bool matches() const {
    if (map.size()!=sm.size() || zoom!=szoom || !same(origin,lc) ||
        !same(direction,sun) || !same(right,lx) || !same(up,ly)) return false;
    size_t k=0;
    for(size_t i=0;i<setEnd;++i) {
      const Box &o=objs[i];
      if(o.glow>=.1) continue;
      if(k>=casters.size()) return false;
      const Box &p=casters[k++];
      if(!same(o.m.p,p.m.p)||!same(o.m.x,p.m.x)||!same(o.m.y,p.m.y)||
         !same(o.m.z,p.m.z)||!same(o.s,p.s)) return false;
    }
    return k==casters.size();
  }
  void begin() {
    hit=setEnd && matches();
    if(hit) copy(map.begin(),map.end(),sm.begin());
    else fill(sm.begin(),sm.end(),0.f);
  }
  void save() {
    origin=lc; direction=sun; right=lx; up=ly; zoom=szoom;
    casters.clear();
    for(size_t i=0;i<setEnd;++i)
      if(objs[i].glow<.1) casters.push_back(objs[i]);
    map=sm;
  }
} staticShadow;
