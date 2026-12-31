#pragma once
// Immutable local-space bind volumes, loaded once per shot. No project code.
struct Run {
  V center, size;
  int color;
};
vector<vector<Run>> models;
vector<Box> scenery;
void defineModel() {
  int n = code();
  if (n <= 0 || n > 100000 || models.size() >= 1024)
    throw runtime_error("invalid prototype size");
  auto &model = models.emplace_back();
  model.reserve(n);
  for (int i = 0; i < n; ++i) {
    V p = xyz(), s = xyz();
    int c = code();
    if (min({s.x, s.y, s.z}) <= 0 || c < 0 || c > 0xffffff)
      throw runtime_error("bad volume");
    model.push_back({p, s, c});
  }
}
void instance(M m) {
  // The low ten bits select a model. Zero high bits preserve the 4.5 solver.
  int token = code();
  if(token<0 || token>=4096) throw runtime_error("bad material or model");
  int material=token/1024;
  const auto &model = models.at(token%1024);
  constexpr uint8_t finish[] = {MAT_AUTO,MAT_WOOD,MAT_DEFAULT,MAT_METAL};
  constexpr int span[] = {1,4,2,3};
  constexpr float launch[] = {1.f,1.13f,.66f,.89f};
  constexpr float restitution[] = {0.f,.21f,.09f,.43f};
  float dt = number(), floorY = number(), impulse = number();
  int seed = code();
  if (dt < 0 || impulse < 0 || impulse > 50)
    throw runtime_error("bad fracture");
  for (const auto &r : model) {
    int parts = dt > 0 ? max(1, int(roundf(r.size.x / r.size.y))) : 1;
    if (parts > 256)
      throw runtime_error("invalid run");
    parts = (parts+span[material]-1)/span[material];
    V size = {r.size.x / parts, r.size.y, r.size.z};
    for (int cell = 0; cell < parts; ++cell) {
      M a = m.at(r.center + V{size.x * (cell - .5f * (parts - 1)), 0, 0});
      // At t=0 these are the exact posed runs. After handoff the socket no
      // longer drives them. Integrate to the first floor intersection, then
      // rest.
      if (dt > 0) {
        float vy = impulse * (.35f + .65f * rnd(seed++)) * launch[material];
        float angle = 2 * PI * rnd(seed++);
        float speed = impulse * (.3f + .5f * rnd(seed++)) * launch[material];
        float support = .5f * (abs(a.x.y) * size.x + abs(a.y.y) * r.size.y +
                               abs(a.z.y) * r.size.z);
        float h = max(0.f, a.p.y - floorY - support);
        float t = min(dt, (vy + sqrtf(vy * vy + 19.62f * h)) / 9.81f);
        a.p = a.p + V{cosf(angle) * speed * t, vy * t - 4.905f * t * t,
                      sinf(angle) * speed * t};
        a.p.y = max(a.p.y, floorY + support);
        if (material && dt > t) {
          float rebound=(9.81f*t-vy)*restitution[material];
          float u=min(dt-t,2.f*rebound/9.81f);
          float travel=speed*restitution[material]*u;
          a.p=a.p+V{cosf(angle)*travel,0,sinf(angle)*travel};
          a.p.y=floorY+support+max(0.f,u*(rebound-4.905f*u));
        }
      }
      box(a, 0, 0, 0, size.x, size.y, size.z, r.color,0,1,finish[material]);
    }
  }
}
