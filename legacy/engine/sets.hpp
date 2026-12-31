#pragma once
enum Set { DUNGEON, FORGE, GUILD, HOME, VAULT };
void palette(int setting) {
  sun = V{-.56, .84, .385}.norm();
  amb = {.48, .49, .70};
  key = {.64, .64, .86};
  bounce = {.37, .28, .63};
  fog = {75, 60, 125};
  sky = {49, 39, 93};
  fograte = .152;
  blurAmt = .78;
  fade = 1;
  flash = {};
  if (setting == GUILD || setting == HOME) {
    amb = {.72, .61, .66};
    key = {.79, .74, .5};
    bounce = {.28, .26, .4};
    sky = {133, 208, 255};
    fog = {255, 201, 155};
    fograte = .147;
  }
  if (setting == FORGE) {
    amb = {.562, .442, .587};
    key = {.841, .692, .57};
    bounce = {.338, .274, .663};
    fog = {113, 54, 83};
    sky = {255, 124, 56};
    fograte = .219;
  }
  if (setting == VAULT) {
    amb = {.398, .345, .544};
    key = {.61, .51, .78};
    fog = {98, 29, 75};
  }
}
void motes(M m, int count, float width, float h, float z, int color,
           float speed = .38, float size = .025, float g = 1.45,
           float wind = .14) {
  for (int i = 0; i < count; i++) {
    float t0 = age * (.62 + rnd(i + 8)) * speed / h + rnd(i * 77 + 33);
    float q = fract(t0);
    float x = width * (rnd(i + 814) - .5) + wind * sinf(i + t0 * 6);
    float r = size * (.33 + .86 * rnd(i + 119)) * min(1.f, min(q, 1 - q) * 8);
    if (r > .001)
      cube(m.move(x, h * q, z * (rnd(i + 19) - .5))
               .rz(i + age * 1.72)
               .ry(i + age),
           0, 0, 0, r, color, g);
  }
}
void fire(M m, float k = 1) {
  m = m.sc(k);
  for (int i = 0; i < 13; i++) {
    float v = fract(rnd(i + 20) + age * (.9 + .67 * rnd(i)));
    float x = (rnd(i + 91) - .5) * .64;
    box(m, x, v * .673, .38 * (rnd(i * 3 + 1) - .5), .196 * (1 - v),
        .28 * (1 - v) + .088, .145, v < .41 ? 0xffda4a : 0xff551a, 1.6);
  }
  motes(m, 12, .61, 1.25, .5, 0xffb021, .96, .03);
}
void brazier(M m) {
  box(m, 0, .318, 0, .346, .635, .354, iron);
  for (int i = 0; i < 3; i++)
    box(m, 0, .57 + i * .064, 0, .469 + i * .091, .068, .469 + i * .091,
        i == 2 ? bronze : navy);
  fire(m.move(0, .781, 0));
}
void arch(M m, float r, int c) {
  for (int i : {-1, 1})
    box(m, r * i, 1.32, 0, .274, 2.64, .43, c);
  for (int j = -6; j <= 6; j++)
    box(m.move(0, 2.64, 0).rz(j * PI / 12), 0, r, 0, .264 * r, .287, .43, c);
}
void seal(M b, float broken = 0) {
  for (int i : {-1, 1}) {
    M a = b.move(i * broken, 0, 0);
    box(a, .826 * i, 1.873, 0, 1.648, 3.746, .244, 0x573042);
    for (int j = 0; j < 5; j++)
      box(a, (.161 + j * .327) * i, 1.89, .134, .308, 3.67, .073, 0x8d452b, 0,
          .87 + .19 * rnd(j));
    for (int j = 0; j < 4; j++)
      box(a, .816 * i, .27 + j * 1.053, .219, 1.63, .115, .089, bronze);
    box(a, i * .073, 1.87, .254, .115, 3.74, .084, gold);
    box(a, i * 1.58, 1.87, .255, .169, 3.74, .094, gold);
    for (int j = -5; j <= 5; j++) {
      M r = a.move(0, 1.82, .34).rz(PI * .5 * i + j * PI / 12);
      box(r, 0, 1.24, 0, .33, .098, .104, gold, .35);
      box(r, 0, .88, 0, .24, .039, .09, hot, .7);
      box(r, 0, 1.06, 0, .036, .164, .081, hot, .96);
      box(r.rz(.058), 0, 1.091, 0, .124, .021, .088, hot, .97);
      box(r, 0, .667, 0, .179, .055, .078, bronze);
    }
    box(a, i * .208, 1.82, .358, .39, .757, .089, navy);
    for (int j = -1; j <= 1; j++)
      box(a.move(i * .19, 1.82 + j * .16, .428).rz(i * .28), 0, 0, 0, .227,
          .061, .054, red, 1.3);
  }
}
struct Lighting {
  V direction, key, fill, rim, mist, sky;
  float haze, particles;
};
void setbuild(int s, const Lighting *rig = nullptr) {
  palette(s);
  rimLight = bounce;
  moteDensity = 1.f;
  if (rig) {
    sun = rig->direction.norm();
    key = rig->key;
    amb = rig->fill;
    rimLight = rig->rim;
    bounce = rig->fill * .51f;
    fog = rig->mist;
    sky = rig->sky;
    fograte = rig->haze;
    moteDensity = rig->particles;
  }
  if (s == 5)
    return;
  M o;
  bool lightRoom = s == GUILD || s == HOME, forge = s == FORGE,
       wood = s == HOME;
  // Guild and home have no animated geometry before the final mote pass.
  // Their wall and floor boxes depend solely on the set ID, never the rig.
  static vector<Box> interiors[2];
  size_t begin = objs.size();
  if (lightRoom && !interiors[wood].empty()) {
    const auto &saved = interiors[wood];
    if (begin+saved.size()>1000000) throw runtime_error("box budget exceeded");
    objs.insert(objs.end(),saved.begin(),saved.end());
    motes(o.move(0,0,-.827),int(130*moteDensity),6,4,4,0xffde94,.091,.013,.82);
    return;
  }
  int stone = lightRoom ? 0xf3c587 : forge ? 0x5f3d4b : 0x434369;
  int ground = wood        ? 0x995437
               : lightRoom ? 0xffdda8
               : forge     ? 0x543444
                           : 0x474865;
  for (int j = -7; j < 8; j++)
    for (int i = -7; i < 8; i++)
      box(o, i * .91 + (j % 2) * .455, -.065, j * .78, .903, .128, .772, ground,
          0, .82 + .255 * rnd(i + 117 * j));
  box(o, 0, -.18, 0, 15, .159, 14, 0x212039);
  // Ornate central aisle carpet/runner with golden border trims for richer floor detail
  if (s == DUNGEON || s == VAULT || s == GUILD) {
    int runner = s == GUILD ? 0x9e2438 : 0x3e245c;
    box(o, 0, .006, 0, 2.15, .016, 11.5, runner);
    for (int i : {-1, 1})
      box(o, 1.02 * i, .010, 0, .11, .018, 11.5, gold, .12);
  }
  for (int side = -1; side <= 1; side++) {
    M m = side ? o.move(4.53 * side, 0, 0).ry(-side * PI / 2)
               : o.move(0, 0, -4.38);
    for (int i = -6; i <= 6; i++)
      for (int j = 0; j < 12; j++) {
        float x = i * 1.016 + .509 * (j % 2);
        box(m, x, .244 + .502 * j, -.135, .999, .49, .299,
            wood ? 0x9d563a : stone, 0,
            .75 + .33 * rnd(i + j * 43 + side * 434));
      }
    for (int k = -1; k <= 1; k++) {
      M a = m.move(k * 3.09, 0, .107);
      if (forge || s == DUNGEON || s == VAULT) {
        box(a, 0, 1.921, 0, 2.295, 3.842, .112, 0x181630);
        arch(a.move(0, 0, .018), 1.189, stone);
        if (forge && k == 0) {
          box(a, 0, .82, .104, 2.122, 1.68, .131, 0xff6424, 1.5);
          for (int j = -2; j <= 2; j++)
            fire(a.move(.396 * j, 1.176, .188), 1.65);
        }
        if (!forge) {
          // Glowing stained-glass lancet glow strips + gothic stone mullions
          box(a, 0, 2.25, -.01, 1.55, 2.95, .06, s == VAULT ? 0x3b4e9e : 0x2d356b, .42);
          box(a, 0, 2.35, .02, .52, 2.55, .05, s == VAULT ? 0x7a9cff : 0x5669c4, .55);
          for (int j = -2; j <= 2; j++)
            box(a, .421 * j, 2, .035, .072, 3.53, .175, 0x292a48);
          for (int j = 1; j <= 3; j++)
            box(a, 0, .85 * j, .045, 2.1, .065, .14, bronze);
        }
      } else {
        box(a, 0, 2.522, 0, 1.94, 3.69, .201, wood ? 0xffdf93 : 0x82d9ff, .81);
        for (int j = -2; j <= 2; j++)
          box(a, .461 * j, 2.524, .128, .046, 3.728, .118,
              wood ? 0x643034 : bronze);
        for (int j = 0; j <= 4; j++)
          box(a, 0, .715 + .903 * j, .129, 1.993, .06, .11,
              wood ? 0x643034 : gold);
        ring(a.move(0, 2.506, .172), .626, .075, .089, gold, 4, 0, .785);
      }
    }
    for (int k = -2; k < 2; k++) {
      M a = m.move(1.545 + k * 3.09, 0, .456);
      box(a, 0, 2.9, 0, .597, 5.8, .604, wood ? 0x593039 : stone);
      for (int j = 0; j < 4; j++)
        box(a, 0, .101 + .174 * j, 0, .998 - .098 * j, .168, .974 - .088 * j,
            j == 2 ? bronze : stone);
      for (int j = 1; j <= 3; j++)
        box(a, 0, j * 1.529, 0, .721, .098, .728, lightRoom ? gold : bronze);
      if (!wood) {
        box(a, 0, 3.671, .369, .61, 2, .113, s == GUILD ? 0xbc2947 : 0x611d4c);
        box(a, 0, 2.672, .371, .62, .07, .121, gold);
        ring(a.move(0, 3.401, .442), .207, .042, .065, gold, 4, 0, .7854);
      }
      if (!lightRoom) {
        box(a, 0, 1.59, .448, .393, .22, .43, navy);
        fire(a.move(0, 1.718, .505), .644);
      }
    }
  }
  if (s == DUNGEON || s == VAULT) {
    light({-2.58, 1.433, -1.29}, 0xff5227, 1.59, 2.21);
    light({2.58, 1.633, -1.62}, 0x3669ff, 2, 1.29);
    for (int i : {-1, 1})
      brazier(o.move(i * 2.586, 0, -1.623));
    motes(o.move(0, 0, -.72), int(162*moteDensity), 7, 4, 4.1, 0xac9bff, .19, .016, .63);
  }
  if (forge) {
    light({-.8, 1.16, -1.7}, 0xff7331, 2, 1.11);
    motes(o.move(0, 0, -.81), int(95*moteDensity), 6, 4, 4.15, 0xff9027, .38, .017, 1.02);
  }
  if (lightRoom) interiors[wood].assign(objs.begin()+begin,objs.end());
  if (lightRoom)
    motes(o.move(0, 0, -.827), int(130*moteDensity), 6, 4, 4, 0xffde94, .091, .013, .82);
}
