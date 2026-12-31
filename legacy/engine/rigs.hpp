#pragma once
float age;
const int gold = 0xffba42, bronze = 0xb7652e, ink = 0x18132d, red = 0xff193d,
          hot = 0xffdf76, teal = 0x19ced0, navy = 0x1b2343, iron = 0x46547b,
          steel = 0xb8cada;
enum Role { NICO, FELIX, LUCY, OLD, DAREN, EMPEROR, OTHER, GUARD, MOTHER, ARCHER, PRIEST };
void crystal(M m, float r, int c, float g = 1) {
  box(m.rz(.7854), 0, 0, 0, r, r, r * .48, c, g);
  box(m.rz(.7854), -.12 * r, .16 * r, r * .29, r * .32, r * .35, r * .12,
      0xfffadc, g);
}
void ring(M m, float r, float w, float d, int c, int n = 12, float g = 0,
          float angle = 0) {
  for (int i = 0; i < n; i++)
    box(m.rz(angle + 2 * PI * i / n), 0, r, 0, r * 2 * tanf(PI / n) + .002, w,
        d, c, g);
}
void hammer(M m, float h = 1) {
  m = m.sc(h);
  box(m, 0, .08, 0, .06, .55, .06, 0x743c2a);
  for (int i : {-1, 1})
    box(m, 0, .23 * i + .06, 0, .075, .048, .075, gold);
  box(m, 0, .36, 0, .36, .17, .17, iron);
  for (int i : {-1, 1})
    box(m, .175 * i, .36, 0, .065, .195, .19, steel);
  box(m, 0, .36, 0, .085, .19, .18, bronze);
  crystal(m.move(0, .36, .105), .054, hot);
}
void sword(M m, float h = 1, float g = 1) {
  m = m.sc(h);
  box(m, 0, .04, 0, .086, .68, .091, navy);
  for (int i = 0; i < 7; i++)
    box(m, 0, -.22 + i * .074, 0, .095, .016, .097, bronze);
  box(m, 0, -.29, 0, .14, .14, .14, gold);
  box(m, 0, .31, 0, .86, .12, .17, iron);
  for (int i : {-1, 1}) {
    box(m.move(.36 * i, .35, 0).rz(-i * .42), 0, 0, 0, .22, .16, .20, bronze);
    box(m, .16 * i, 1.08, 0, .04, 1.49, .1, steel);
  }
  box(m, 0, 1.05, 0, .29, 1.52, .14, 0x303651);
  box(m, 0, 1.04, 0, .094, 1.42, .158, 0x15182c);
  box(m, 0, 1.02, 0, .024, 1.36, .161, red, g);
  for (int i = 0; i < 4; i++)
    box(m, 0, 1.825 + .053 * i, 0, .30 - .072 * i, .053, .105, steel);
  box(m.rz(0), 0, .31, 0, .26, .23, .19, gold);
  crystal(m.move(0, .32, .122), .135, red, g);
}
void bottle(M m, bool full) {
  box(m, 0, 0, 0, .145, .18, .145, 0x96ced8);
  box(m, 0, 0, .012, .117, .14, .13, full ? 0x22eac4 : 0x648293,
      full ? .74 : 0);
  box(m, 0, .1, 0, .07, .055, .07, 0xbbedef);
  box(m, 0, .14, 0, .082, .043, .08, 0xa05c36);
  box(m, -.053, .033, .079, .016, .084, .008, 0xefffff, .35);
  box(m, 0, 0, .081, .08, .026, .01, 0xfffaf1);
  box(m, 0, 0, .082, .026, .08, .01, 0xfffaf1);
}
void ingot(M m) {
  box(m, 0, 0, 0, .32, .094, .183, 0x21263a);
  box(m, 0, .059, 0, .274, .031, .156, iron);
  for (int i = -1; i <= 1; i++)
    box(m.move(.056 * i, 0, .094).rz(-.31), 0, 0, 0, .021, .05, .014, hot, .92);
}
void hand(M m, int skin, float k = 1) {
  m = m.sc(k);
  box(m, 0, 0, 0, .145, .145, .154, skin);
  for (int i = 0; i < 3; i++)
    box(m, -.048 + i * .048, -.028, .063, .044, .098, .042, skin, 0,
        .93 + i * .03);
  box(m, .057, .04, .068, .06, .066, .068, skin);
}
vector<M> faceChecks;
bool scouting = false;
struct ScoutFace { M pose; bool canine; };
vector<ScoutFace> scoutFaces;
struct Wear { int kind, side, seed; float strength; };
// Offline QA traces the resolved rig, including the native joint solve.
bool tracePose = false;
void tracePoint(V v) { cout << " " << v.x << " " << v.y << " " << v.z; }
struct Pose {
  bool planted=false, tracking=false;
  V ankles[2], focusPoint;
  float focusWeight=0;
  float kneel=0, twist=0;
  vector<Wear> marks;
  bool checkFace=false;
  bool solved=false, held[2]={};
  float support=.355f, blinkPhase=0;
  V grip[2];
  float sit=0, gait=0, stride=0, wrist=0, nod=0;
  float yaw = 0, pitch = 0, tilt = 0, mood = 0, talk = 0, closed = 0, tear = 0,
        step = 0, lean = 0, gaze = 0, raise = 0, shock = 0, arch = 0, damage = 0;
  V l = {-.338, .49, .05}, r = {.338, .49, .05};
  bool pack = false;
  float roundness = 0;
  bool fixed[2] = {false, false};
  V targets[2];
};
int skinof(int role) {
  int c[] = {0xf5a776, 0xbb6949, 0xffb085, 0xdc8456,
             0xffad6d, 0xb96245, 0x995039, 0xf0ad7a,
             0xe8a47c, 0xf4b692, 0xdc9268};
  return c[role];
}
float sizeOf(int role) {
  float s[] = {1, 1.13, .75, 1.11, 1.1, 1.15, 1.05, 1.14, 1.04, 0.98, 1.12};
  return s[role];
}
#include "wear.hpp"
M human(M base, int role, Pose p, int outfit, int customHair, int customSkin) {
  int skin = skinof(role), hair[] = {0x19182c, 0x492334, 0x652e29, 0xc5c1ca,
                                     0xe55917, 0x241729, 0x462330, 0x36241d,
                                     0x3c2824, 0xcce0ee, 0xdedee6};
  int shirts[] = {0x157592, 0x345775, 0xffda95, 0x592948,
                  0x96abbc, 0x6d1c38, 0x248571, 0xe8b935,
                  0x8a5648, 0x3b7a9e, 0xd8cdb8};
  bool child = role == LUCY, old = role == OLD || role == PRIEST,
       armor = role == DAREN || role == GUARD,
       emp = role == EMPEROR, isGuard = role == GUARD,
       isMother = role == MOTHER, isArcher = role == ARCHER,
       isPriest = role == PRIEST;
  if (customSkin >= 0)
    skin = customSkin;
  int shirt = outfit < 0 ? shirts[role] : outfit,
      h = customHair < 0 ? hair[role] : customHair,
      edge = child           ? 0xc85836
             : armor         ? 0xee3530
             : role == FELIX ? 0xf59b39
             : role == NICO  ? 0x27cdc8
                             : gold;
  float bob = .008f * sinf(age * 3.7f + role)*(1-p.sit) + p.nod;
  M m = base.sc(sizeOf(role));
  if (tracePose) cout << age << " " << role << " " << p.talk;
  for (int i : {-1, 1}) {
    if(p.planted || p.sit>0 || p.kneel>0 || p.stride>0 || (p.solved && p.step==0)){
     // IK targets are in the lowered root frame. The sole stays at floor height.
     float phase=fract(p.gait+(i==1?.5f:0.f)), support=p.support;
     float f=sat((phase-support)/(1-support)),air=sinf(PI*f),travel=(support<.5f?.46f:.38f)*p.stride;
     float z=travel*(.5f-phase/support+ease(0,1,f)/support);
     float lift=(support<.5f?.172f:.094f)*air*(1+.36f*cosf(PI*f))*p.stride;
     V hip{.123f*i,.495f+p.nod,0}, ankle{hip.x,.114f+lift,z};
     ankle=ankle+V{.052f*i,.355f,(i==1?.42f:.36f)}*p.sit+V{.032f*i,.19f,-.21f}*p.kneel;
     if (p.planted) {
       ankle = p.ankles[i > 0];
       if ((ankle-hip).len() > .48001f) throw runtime_error("unreachable foot plant");
     }
     V axis=(ankle-hip).norm(),knee=(hip+ankle)*.5f+(Z-axis*axis.z).norm()*sqrtf(max(0.f,.0576f-(ankle-hip).dot(ankle-hip)*.25f));
     knee=mix(knee,{.16f*i,.285f,.15f},p.kneel);
     if(p.sit>0) box(m.at(hip),0,-.05,0,.21,.18,.21,0x302841);
     for(auto mark:p.marks) if(mark.kind==11 && mark.side==i)
       box(m.at(knee),0,.006,.093,.15*mark.strength,.078,.016,0x977d66);
     bar(m,hip,knee,.185,0x33304a);bar(m,knee,ankle,.168,0x26223a);cube(m.at(knee),0,0,0,.177,0x33304a);
     M foot=m.at(ankle).rx(p.stride*air*(support<.5f?.64f:.32f)*cosf(PI*f));
     if (tracePose) tracePoint(foot({0,-.114f,0}));
     box(foot,0,-.008,.021,.211,.16,.273,0x502e32);
     box(foot,0,-.084,.038,.217,.06,.295,0x231b2f);
     box(foot,0,.058,0,.214,.039,.22,bronze);
     continue;
    }
    M b = m.move(.12 * i, .53, 0).rx(.52 * p.step * i-1.49*p.sit);
    box(b, 0, -.13, 0, .196, .28, .207, 0x33304a);
    b = b.move(0, -.255, 0).rx(.49 * max(0.f, -i * p.step)+.2*p.sit);
    box(b, 0, -.133, 0, .193, .269, .194, 0x26223a);
    box(b, 0, -.182, .015, .208, .181, .254, 0x502e32);
    if (tracePose) tracePoint(b({0,-.271f,0}));
    box(b, 0, -.24, .024, .218, .062, .279, 0x231b2f);
    box(b, 0, -.11, .008, .211, .04, .229, bronze);
  }
  M b = m.move(0, .52 + bob, 0).ry(p.twist).rx(p.lean).move(0, -.52, 0);
  box(b, 0, .752, 0, .448, .514, .3, shirt);
  box(b, 0, .989, 0, .327, .085, .325, edge);
  box(b, 0, .97, .02, .468, .074, .345, edge);
  if (role == NICO || role == FELIX || old) {
    box(b, 0, .66, .155, .355, .38, .037, old ? 0x83353b : 0x764031);
    for (int i : {-1, 1}) {
      box(b.move(.148 * i, .887, .162).rz(-.32 * i), 0, 0, 0, .05, .208, .032,
          0x573034);
      cube(b, .135 * i, .84, .191, .037, gold);
    }
    box(b, 0, .711, .18, .16, .086, .019, 0x995232);
  }
  if (armor || emp || old || isArcher) {
    box(b, 0, .66, -.201, .57, .70, .087,
        isGuard    ? 0xc42034
        : isPriest ? 0xebe3d2
        : isArcher ? 0x275778
        : emp      ? 0x49132d
        : old      ? 0x8e2437
                   : 0xd22736);
    for (int i : {-1, 1}) {
      box(b, .242 * i, .645, -.229, .133, .77, .096,
          isGuard ? 0xf0be3c : isPriest ? gold : isArcher ? 0x8ce2ff : 0x9e233a);
      box(b, .22 * i, .31, -.195, .13, .037, .03, gold);
    }
  }
  if (isGuard) {
    // Gleaming golden Royal Guard breastplate & emblem
    box(b, 0, .77, .162, .42, .38, .06, 0xf2c544);
    box(b, 0, .79, .198, .12, .22, .03, 0xc42034);
    crystal(b.move(0, .82, .22), .06, 0xfff0a0, .75);
  }
  if (isMother) {
    // Layered cottage apron & warm shawl
    box(b, 0, .58, .158, .36, .34, .035, 0xd4c3ab);
    box(b, 0, .94, .02, .50, .11, .35, 0xa86652);
  }
  if (isArcher) {
    // Ranger quiver with feathered arrows on back
    M qv = b.move(.16, .84, -.26).rz(-.32);
    box(qv, 0, 0, 0, .11, .42, .11, 0x5c3726);
    for (int k = -1; k <= 1; k++)
      box(qv, .025 * k, .26, .01 * k, .024, .16, .024, 0xdff8ff, .4);
  }
  if (isPriest) {
    // Ceremonial gold-trimmed stole
    for (int i : {-1, 1})
      box(b, .11 * i, .68, .168, .085, .52, .03, 0xb82436);
    for (int i : {-1, 1})
      box(b, .11 * i, .44, .178, .09, .05, .035, gold);
  }
  if (child)
    box(b, 0, .57, 0, .514, .29, .37, 0xffe2a9);
  else {
    box(b, 0, .562, .01, .49, .092, .35, 0x472335);
    box(b, 0, .563, .196, .123, .105, .036, gold);
    box(b, 0, .563, .217, .067, .051, .01, 0x6f3a2a);
  }
  crystal(b.move(.092, .95, .207), .064, role == NICO ? 0x74fbff : gold, .62);
  if (p.pack) {
    box(b, 0, .905, -.39, .75, .915, .42, 0x975137);
    for (int i : {-1, 1}) {
      box(b, i * .25, .91, -.392, .06, .95, .46, 0x4a2430);
      box(b, i * .2, .82, .18, .062, .42, .04, bronze);
    }
    box(b, 0, 1.42, -.385, .91, .18, .32, 0x95775b);
    hammer(b.move(.445, .887, -.34).rz(-.18), .86);
  }
  for (int i : {-1, 1}) {
    V a{.309f * i, .925, .005}, q = i < 0 ? p.l : p.r;
    if (!p.solved) {
      q.z += p.step * i * .22f;
      q.y += .06f * abs(p.step);
    }
    int side = i > 0;
    if (p.fixed[side]) {
      V delta = p.targets[side] - b.p;
      q = {delta.dot(b.x) / b.x.dot(b.x), delta.dot(b.y) / b.y.dot(b.y),
           delta.dot(b.z) / b.z.dot(b.z)};
    }
    if ((p.fixed[side] || p.solved) && (q-a).len() > .492f)
      throw runtime_error(string("unreachable hand target ") + (side?"right":"left") +
                          " at " + to_string(age) + " s, reach " + to_string((q-a).len()));
    V mid = (a + q) * .5f, dir = (q - a).norm(), out = V{.43f * i, -1, -.6f};
    V elbow = mid + (out - dir * dir.dot(out)).norm() *
                        sqrtf(max(0.f, .059f - (q - a).dot(q - a) * .25f));
    if (tracePose) { tracePoint(b(a)); tracePoint(b(elbow)); tracePoint(b(q)); }
    bar(b, a, elbow, .18, shirt);
    cube(b, a.x, a.y, a.z, .183, shirt);
    cube(b, elbow.x, elbow.y, elbow.z, .165, shirt);
    if (armor || old || emp)
      box(b, .324 * i, .93, 0, .24, .16, .29, isGuard ? gold : armor ? steel : gold);
    for(auto w:p.marks) if(w.side==i && w.kind==8) {
      M seam=b*between(a,elbow);
      for(int j=-1;j<=1;j++) box(seam,j*.053,.062,.004,.05,
          (.095+.054*rnd(w.seed+j))*w.strength,.193,j?shirt:0x463742);
    }
    bar(b, elbow, q, .145, child ? shirt : armor ? iron : skin);
    bar(b, mix(a, elbow, .64), mix(a, elbow, .88), .191, edge);
    bar(b, mix(elbow, q, .48), mix(elbow, q, .81), .166,
        child ? 0xf2ca85 : 0x5e3540);
    bar(b, mix(elbow, q, .75), mix(elbow, q, .84), .17, gold);
    M palm=b.at(q).rz(p.wrist*i).ry(.13*i);
    if(p.held[side]){
      V r=p.grip[side];
      palm=M{b(q)}.ry(r.y).rx(r.x).rz(r.z).sc(b.x.len());
    }
    hand(palm,skin,child?.92f:1.f);
  }
  float blink = 1-ease(.004f,.032f,abs(fract(age*.279f+(p.solved?p.blinkPhase:role*.144f))-.5f));
  float open = 1 - sat(max(blink*(1-sat(p.shock)), p.closed));
  if (p.damage > .1f) {
    float dmg = clamp(p.damage, 0.f, 1.f);
    box(b, -.11f, .86f, .198f, .09f * dmg, .035f, .015f, 0x2b1d1a);
    if (dmg > .38f)
      box(b, .12f, .71f, .198f, .11f * dmg, .04f, .015f, 0x3a2620);
    if (dmg > .68f)
      box(b, -.04f, .96f, -.198f, .12f * dmg, .045f, .015f, 0x261a18);
  }
  M face = b.move(0, 1.285, 0)
               .ry(p.yaw)
               .rx(p.pitch + .023f * sinf(2.8f * age))
               .rz(p.tilt)
               .sc(child ? 1.125 : 1);
  float vertical = 0;
  if (p.tracking) {
    V ray = (p.focusPoint - face({0,-.016f,.26f})).norm();
    float horizontal = clamp(ray.dot(face.x.norm()) * 1.65f, -1.f, 1.f);
    p.gaze += (horizontal - p.gaze) * p.focusWeight;
    vertical = clamp(ray.dot(face.y.norm()) * .044f, -.021f, .021f) * p.focusWeight;
  }
  if (tracePose) cout << " " << p.gaze << " " << vertical << " " << p.held[0] << " " << p.held[1] << "\n";
  if(p.checkFace) faceChecks.push_back(face);
  if(scouting) scoutFaces.push_back({face,false});
  if(draft) draftHeads.push_back(face);
  surfaceMarks(b,face,p,role);
  box(face, 0, 0, 0, .61, .51, .508, skin);
  box(face, 0, -.214, -.003, .548, .105, .497, skin);
  for (int i : {-1, 1}) {
    box(face, i * .312, -.051, .022, .072, .131, .114, skin);
    box(face, i * .319, -.061, .086, .047, .064, .029, 0xbd5c49);
    box(face, .196 * i, -.111, .257, .079, .034, .008,
        child ? 0xfa7361 : 0xde765c);
    M eyeM = face.move(.139 * i, -.016, .26);
    int iris = role == NICO     ? 0xd88121
               : role == FELIX  ? 0x4bb2a9
               : role == GUARD  ? 0xd49b2a
               : role == MOTHER ? 0x8c5a38
               : role == ARCHER ? 0x2f9e6a
               : role == PRIEST ? 0x6888b8
               : armor          ? 0x3864a8
                                : 0x743b3f;
    float eo = clamp(open * (1.f + .26f * clamp(p.shock, 0.f, 1.f)), 0.f, 1.32f);
    float ps = clamp(1.f - .42f * clamp(p.shock, 0.f, 1.f), .45f, 1.f);
    if (eo > .08f) {
      box(eyeM, 0, 0, 0, .107, .124 * eo, .013, 0xfff3de);
      float gx = clamp(p.gaze * .023f - i * .008f, -.023f, .023f);
      M pupil = eyeM.move(0, vertical * open, 0);
      if (p.tracking) ps *= 1.f - .24f * fabsf(vertical) / .021f;
      box(pupil, gx, 0, .01, .072 * ps, .126 * eo * (.72f + .28f * ps), .011, ink);
      box(pupil, gx, -.033 * eo, .018, .063 * ps, .051 * eo * (.72f + .28f * ps), .008, iris, .19);
      box(pupil, gx + .012, .029 * open, .024, .029, .031 * open, .008, 0xffffff,
          .64);
      box(pupil, gx - .019, -.039 * open, .024, .017, .014 * open, .006,
          0xffe9b6, .57);
    }
    box(eyeM, 0, .066 * open - .009, .018, .131, .021, .01, ink);
    if (child)
      box(eyeM, .066 * i, .078 * open - .013, .018, .028, .023, .01, ink);
    float browLift = clamp(p.raise, -.022f, .042f);
    float browAng = clamp(((role == FELIX || role == LUCY || role == OLD) && p.mood > 0
                               ? -.05f
                               : p.mood * .26f),
                          -.28f, .28f);
    float archLift = (i * p.arch > 0.f) ? min(.048f, fabsf(p.arch) * .044f) : 0.f;
    M brow = eyeM.move(0, .118f + browLift + archLift + .012f * (i > 0 && armor), .012f)
                 .rz(browAng * i);
    box(brow, 0, 0, 0, .143, old ? .037 : .029, .028,
        old     ? 0xf6efdd
        : armor ? 0x943015
                : 0x342030);
    if (p.tear > 0) {
      float y = .15 * p.tear;
      box(eyeM, 0, -.061 - y * .5, .022, .026, y, .023, 0x9aebff, .5);
      cube(eyeM, 0, -.061 - y, .029, .037, 0xc4faff, .8);
    }
  }
  float jaw=sat(p.talk),round=sat(p.roundness)*jaw;
  float w=.102f+.037f*jaw-.049f*round, heightM=.014f+.066f*jaw;
  float cy=-.151f-.017f*jaw;
  float smile=ease(.38,.65,p.mood)*(1-ease(.74,.82,p.mood));
  float curve=(smile*.014f+min(p.mood,0.f)*.013f)*(1-.78f*jaw);
  box(face,0,cy,.267,w,heightM,.013,0x451b2c);
  for(int side:{-1,1}){
   box(face,side*w*.51,cy+curve*.51,.268,.015,heightM*.78,.015,0x451b2c);
   box(face,side*(w*.51+.011),cy+curve,.268,.011,heightM*.55,.015,0x451b2c);}
  float teeth=.012f*ease(.21,.67,jaw)*(1-round);
  if(teeth>.0005)box(face,0,cy+heightM*.45-teeth*.5,.278,w*.78,teeth,.007,0xffebda);
  if(jaw>.12)box(face,0,cy-heightM*.32,.277,w*.62,.015*jaw,.007,0xa84151);
  if (old || emp) {
    int beard = old ? 0xeeeeea : h;
    box(face, 0, -.256, .194, .473, .135, .141, beard);
    for (int i = -2; i <= 2; i++)
      box(face, i * .08, -.333 + .032 * abs(i), .205, .081, old ? .201 : .086,
          .094, beard, 0, .85 + .08 * rnd(i));
    for (int i : {-1, 1}) {
      box(face, .18 * i, -.177, .23, .079, .167, .085, beard);
      box(face, .075 * i, -.118, .263, .15, .048, .045, beard);
    }
  }
  box(face, 0, .229, -.019, .663, .162, .581, h);
  box(face, 0, .043, -.216, .646, .365, .178, h);
  for (int i : {-1, 1}) {
    box(face, .288 * i, .111, .002, .087, .245, .489, h);
    box(face, .27 * i, .106, .25, .084, .155, .078, h);
    if (child) {
      cube(face, i * .355, .027, -.177, .162, 0xe65b42);
      box(face.move(.381 * i, -.112, -.164).rz(.22 * i + .09 * sin(age * 4)), 0,
          0, 0, .188, .274, .211, h);
    }
  }
  for (int i = -4; i <= 4; i++) {
    float height = .08 + .06 * rnd(i + role * 66);
    if (role == NICO || armor)
      height += .066 * (i == -2 || i == 3);
    M lock = face.move(i * .071, .294 - height * .5, .264 + .02 * rnd(i))
                 .rz(old ? 0 : (armor ? -.17 : .13));
    box(lock, 0, 0, 0, .079, height, .096, h, 0, .83 + .36 * rnd(i * 7 + 4));
    box(face, i * .07, .299 + .021 * rnd(i + 67), .08, .087, .079, .38, h, 0,
        1 + .1 * rnd(i));
  }
  if (!old && !emp)
    for (int i = -2; i <= 2; i++)
      box(face.move(.11 * i, .331, -.006).rz(.1 * i), 0, 0, 0, .129,
          .074 + .07 * rnd(i * 6), .301, h);
  if (emp) {
    box(face, 0, .291, 0, .727, .131, .64, gold);
    for (int i = -2; i <= 2; i++) {
      box(face, .154 * i, .385, .293, .087, .142 - (i % 2) * .035, .061, gold);
      crystal(face.move(.154 * i, .293, .335), .058, red);
    }
  }
  if (isGuard) {
    // Golden Royal Guard crested helmet & crimson plume
    box(face, 0, .24, .02, .70, .26, .62, 0xf2c544);
    box(face, 0, .06, -.26, .68, .44, .16, 0xdba528);
    box(face, 0, .39, -.02, .14, .16, .58, gold);
    box(face, 0, .52, -.10, .11, .20, .44, 0xd42238);
    box(face, 0, .42, -.34, .10, .24, .16, 0xb01a2e);
  }
  if (isMother) {
    // Gathered hair bun + wooden hairpin
    box(face, 0, .14, -.34, .28, .26, .22, h);
    box(face.move(0, .18, -.35).rz(.28), 0, 0, 0, .44, .035, .035, 0xa86b3e);
  }
  if (isArcher) {
    // Long flowing silver-ice hair locks down back & shoulders
    box(face, 0, -.26, -.26, .58, .54, .14, h);
    for (int i : {-1, 1})
      box(face, .28 * i, -.18, .04, .10, .38, .14, h);
  }
  if (isPriest) {
    // Ceremonial ivory-gold mitre crown
    box(face, 0, .36, 0, .64, .22, .56, 0xf2ebd9);
    box(face, 0, .49, 0, .46, .16, .42, 0xe8dec8);
    box(face, 0, .30, .29, .66, .06, .04, gold);
    crystal(face.move(0, .42, .26), .07, gold, .65);
  }
  return b;
}
void gauntlet(M b) {
  box(b, 0, 0, 0, .328, .265, .297, 0x22213b);
  for (int i = -1; i <= 1; i++) {
    box(b, .103 * i, -.054, .111, .092, .261, .16, iron);
    box(b, .103 * i, -.131, .116, .093, .06, .166, navy);
    box(b, .103 * i, .035, .19, .076, .066, .034, 0x847390);
  }
  box(b, .155, 0, .085, .118, .114, .206, 0x364069);
}
void rune(M m, float power = 1, float crack = 0, bool goldmode = false) {
  box(m, 0, 0, 0, .568, .49, .08, 0x14162b);
  for (int i = -1; i <= 1; i++) {
    M k = m.move(i * .119, .173, .054).rz(-.31);
    box(k, 0, 0, 0, .071, .131, .033, bronze);
    box(k, 0, 0, .021, .039, .101, .02, hot, .78);
  }
  M c = m.move(0, -.078, .075);
  ring(c, .172, .046, .064, 0xb06438, 4, 0, .7854);
  int color = goldmode ? hot : red;
  box(c.rz(.7854), 0, 0, .022, .187, .187, .061, color, 1.23 * power);
  crystal(c.move(0, 0, .067), .089, goldmode ? 0xfffbd2 : 0xff9888,
          1.46 * power);
  if (crack > 0) {
    V pts[] = {{.059, .138, .13},   {-.03, .044, .13}, {.022, .01, .13},
               {-.036, -.038, .13}, {.003, -.08, .13}, {-.059, -.14, .13}};
    for (int i = 0; i < 5; i++)
      bar(c, pts[i], pts[i + 1], .017, crack > 1 ? 0xffed87 : 0x260f31,
          crack > 1 ? 1.9 : 0);
  }
}
struct KPose {
  float knee = 0, pitch = 0, yaw = 0, tilt = 0, power = 1, crack = 0, fall = 0;
  V l = {-.785, 1.01, .31}, r = {.785, 1.01, .31};
  bool swordOn = true, goldmode = false;
  float angle = .15, rot = 0;
};
void knight(M m, KPose p = {}) {
  for (int i : {-1, 1}) {
    V foot = {.325f * i, .18f, i > 0 ? -.48f * p.knee : .51f * p.knee};
    V knee = {i * .325f, .599f - (i > 0 ? .37f : .07f) * p.knee, .44f * p.knee};
    V hip = {i * .298f, 1.11f - .65f * p.knee, 0};
    bar(m, hip, knee, .369, navy);
    bar(m, knee, foot, .365, 0x30375a);
    box(m, foot.x, .15, foot.z + .046, .44, .291, .592, 0x16162c);
    box(m, foot.x, .088, foot.z + .071, .45, .079, .588, iron);
    cube(m, knee.x, knee.y, knee.z, .425, 0x342f4d);
    box(m, knee.x, knee.y, knee.z + .207, .314, .059, .047, bronze);
  }
  M b = m.move(0, 1.12 - .65 * p.knee, 0)
            .rx(.086 * p.knee + p.fall)
            .move(0, -1.12, 0);
  box(b, 0, 1.57, 0, 1.03, 1.13, .628, 0x19192b);
  box(b, 0, 1.271, -.39, 1.26, 1.626, .106, 0x6e1834);
  for (int i = -3; i <= 3; i++)
    box(b.move(.178 * i, 1.87, -.457).rx(.13 + .12 * sin(age * 2 + i)), 0,
        -.674, 0, .174, 1.53 + .17 * rnd(i), .052, 0x82152d);
  for (int k = 0; k < 3; k++) {
    box(b, 0, 1.147 + k * .143, .32, .856 + .038 * k, .126, .082, 0x303047);
    box(b, 0, 1.183 + k * .143, .365, .842, .022, .013, 0x5b5570);
  }
  box(b, 0, 1.02, 0, 1.044, .114, .741, bronze);
  for (int i : {-1, 1}) {
    M wing = b.move(.367 * i, 1.742, .298).rz(.344 * i);
    box(wing, 0, 0, 0, .389, .62, .169, 0x313250);
    for (int j = 0; j < 3; j++)
      box(wing, 0, .207 - .136 * j, .097, .343, .051, .045,
          j == 0 ? bronze : 0x504c68);
    V sh = {i * .693f, 1.953, .0}, h = i < 0 ? p.l : p.r;
    V elbow = mix(sh, h, .5) + V{i * .147f, -.056f, -.107f};
    bar(b, sh, elbow, .358, navy);
    bar(b, elbow, h, .332, iron);
    cube(b, elbow.x, elbow.y, elbow.z, .353, navy);
    for (int k = 0; k < 3; k++)
      bar(b, mix(elbow, h, .11 + .22 * k), mix(elbow, h, .28 + .22 * k), .381,
          k == 2 ? bronze : 0x242641);
    gauntlet(b.at(h));
    M pad = b.move(i * .697, 2.056, 0).rz(-i * .17);
    box(pad, 0, 0, 0, .538, .344, .799, 0x353556);
    box(pad, 0, .157, 0, .481, .112, .72, 0x515276);
    box(pad, 0, -.111, 0, .568, .061, .812, bronze);
    box(pad, .118 * i, .242, .003, .155, .241, .26, 0x222137);
    box(pad, .118 * i, .382, .003, .088, .099, .143, gold);
  }
  rune(b.move(0, 1.748, .422), p.power, p.crack, p.goldmode);
  M head = b.move(0, 2.519, 0)
               .ry(p.yaw)
               .rx(p.pitch + .022 * sin(3 * age))
               .rz(p.tilt);
  box(head, 0, 0, 0, .926, .744, .801, 0x141428);
  box(head, 0, .221, 0, .994, .304, .837, 0x333251);
  box(head, 0, .392, -.01, .789, .09, .682, 0x53516d);
  box(head, 0, -.203, .354, .775, .317, .183, 0x27293d);
  for (int i : {-1, 1}) {
    M brow = head.move(.231 * i, .078, .41).rz(.187 * i);
    box(brow, 0, 0, 0, .469, .138, .134, 0x4a4d72);
    box(brow, 0, -.067, .065, .46, .025, .034, bronze);
    box(brow, -.035 * i, -.123, .01, .259, .046, .045, p.goldmode ? hot : red,
        p.power * 2.25);
    box(brow, -.074 * i, -.125, .036, .084, .049, .018, 0xffedde,
        p.power * 1.88);
    box(head, .406 * i, -.167, .385, .128, .426, .166, 0x363654);
    for (int k = 1; k < 4; k++)
      box(head, .081 * k * i, -.233, .454, .034, .175 - .013 * k, .027,
          0x0a0c23);
    M horn = head.move(i * .466, .253, 0).rz(-i * .30);
    box(horn, 0, 0, 0, .221, .262, .357, bronze);
    for (int k = 0; k < 3; k++)
      box(horn, 0, .153 + k * .112, .012, .162 - .039 * k, .144,
          .289 - .057 * k, 0x3c3859);
    box(horn, 0, .489, .012, .073, .099, .153, gold);
  }
  box(head, 0, .007, .442, .114, .821, .142, iron);
  box(head, 0, .008, .518, .026, .77, .024, gold);
  crystal(head.move(0, .198, .541), .129, p.goldmode ? hot : red, p.power);
  if (p.swordOn)
    sword(b.at(p.l).ry(p.rot).rz(p.angle), 1, p.power);
  if (p.power > .1)
    light(b({0, 1.707, .832}), p.goldmode ? 0xffb544 : 0xff1240, .56,
          .85 * p.power);
}

// --- Voxel Studio 2.0 Extended Fantasy Asset Library ---
void motes(M, int, float, float, float, int, float, float, float, float);
void rustyBell(M m, float g = 0) {
  // V3.1 Fix: Pivot (0,0,0) is centered on the wooden handle grip (matching woodSword/infernalSword)
  // so closed-fist hand sockets wrap around the handle shaft and the brass dome hangs cleanly below.
  box(m, 0, 0, 0, .054, .155, .054, 0x5c3720);
  // Leather grip wrap rings seated inside the palm
  box(m, 0, .035, 0, .060, .016, .060, 0x3a2012);
  box(m, 0, -.035, 0, .060, .016, .060, 0x3a2012);
  // Brass pommel cap above fist & ferrule collar below fist
  box(m, 0, .088, 0, .076, .034, .076, 0x855a28);
  box(m, 0, -.082, 0, .100, .042, .100, 0x7d5627);
  // Multi-tier flared tarnished brass bell dome hanging below grip
  box(m, 0, -.124, 0, .144, .058, .144, 0xb8863e, g * .35);
  box(m, 0, -.176, 0, .190, .062, .190, 0x9c6e32, g * .28);
  box(m, 0, -.222, 0, .240, .054, .240, 0x785022);
  // Ancient echo rune inlay band (illuminates when charged)
  if (g > .08f)
    box(m, 0, -.150, 0, .196, .018, .196, 0xffd24c, g * .85f);
  // Rust & verdigris patina flecks
  box(m, .078, -.160, .062, .038, .040, .028, 0x5a6e54);
  box(m, -.074, -.185, -.064, .044, .034, .030, 0x6e3620);
  box(m, .034, -.125, -.072, .034, .030, .026, 0x63331e);
  // Hanging iron clapper inside bell mouth
  box(m, 0, -.252, 0, .026, .052, .026, 0x3b3d4f);
  cube(m, 0, -.282, 0, .056, 0x4b4e63);
}

void woodSword(M m, float wear = 0) {
  // Pivot (0,0,0) at wrapped leather grip
  box(m, 0, 0, 0, .055, .26, .055, 0x4d2b1c);
  for (int i = -1; i <= 1; i++)
    box(m, 0, i * .06, 0, .062, .016, .062, 0x361d14);
  box(m, 0, -.145, 0, .085, .055, .085, 0x6b3e24);
  // Heavy notched wooden crossguard
  box(m, 0, .145, 0, .34, .075, .095, 0x6b3f24);
  // Broad heavy oak training blade with wood grain strips
  box(m, 0, .62, 0, .145, .88, .062, 0x8f5d38);
  box(m, 0, .62, 0, .065, .84, .072, 0x784b2c);
  box(m, .058, .58, 0, .028, .76, .05, 0xa37048);
  // Practice bevel tip
  box(m, 0, 1.10, 0, .105, .10, .052, 0x8f5d38);
  box(m, 0, 1.18, 0, .055, .08, .042, 0xa37048);
  if (wear > .2)
    box(m, -.055, .74, .03, .035, .025, .02, 0x452818);
}

void infernalSword(M m, float g = 1.2) {
  // Pivot (0,0,0) at braided two-hand grip
  box(m, 0, -.06, 0, .082, .54, .082, 0x231722);
  for (int i = 0; i < 5; i++)
    box(m, 0, -.26 + i * .095, 0, .095, .022, .095, gold);
  box(m, 0, -.36, 0, .165, .155, .165, 0x3b1f2b);
  box(m, 0, -.43, 0, .105, .085, .105, gold);
  crystal(m.move(0, -.36, .095), .075, 0xff9d2e, g * .9);
  // Sculpted dragon-wing volcanic crossguard
  box(m, 0, .23, 0, .82, .125, .165, 0x291a29);
  box(m, 0, .23, 0, .34, .165, .195, 0x45222e);
  for (int i : {-1, 1}) {
    box(m.move(.36 * i, .32, 0).rz(-i * .42), 0, 0, 0, .28, .135, .175, 0xb82424);
    box(m.move(.49 * i, .43, 0).rz(-i * .68), 0, 0, 0, .18, .095, .125, gold);
    box(m.move(.56 * i, .52, 0).rz(-i * .88), 0, 0, 0, .09, .065, .085, 0xff8c24, g * .7);
  }
  crystal(m.move(0, .25, .115), .145, 0xff5a14, g * 1.0);
  // Layered obsidian & beveled volcanic steel blade
  box(m, 0, 1.06, 0, .34, 1.56, .115, 0x20192b);
  for (int i : {-1, 1}) {
    box(m, .185 * i, 1.05, 0, .065, 1.50, .078, 0x5c506b);
    box(m, .215 * i, 1.05, 0, .028, 1.46, .052, 0x998aa8);
    for (int k = 0; k < 5; k++)
      box(m.move(.225 * i, .44 + k * .30, 0).rz(-i * .48), 0, 0, 0, .095, .052, .062, 0xff6218, g * .85);
  }
  // Recessed magma fuller & inner gold-white core
  box(m, 0, 1.03, 0, .115, 1.44, .128, 0xff4c12, g * .9);
  box(m, 0, 1.03, 0, .048, 1.34, .142, 0xffe066, g * 1.0);
  // Tapered obsidian & flame tip
  for (int i = 0; i < 5; i++) {
    float w = .34f - i * .065f;
    box(m, 0, 1.87 + i * .068, 0, w, .072, .098 - i * .012f, i < 3 ? 0x241c30 : 0xff6618, i < 3 ? 0 : g * .85);
    if (i < 3)
      box(m, 0, 1.87 + i * .068, 0, w * .38f, .070, .112 - i * .012f, 0xff9424, g * .9);
  }
  motes(m.move(0, .48, 0), 14, .58, 1.65, .42, 0xff8c24, .85, .022, g, .12);
}

void thunderDagger(M m, float g = 1.0) {
  // Pivot (0,0,0) at handle
  box(m, 0, -.02, 0, .045, .20, .045, 0x1b2642);
  box(m, 0, -.13, 0, .068, .05, .068, gold);
  // Angular lightning crossguard
  for (int i : {-1, 1})
    box(m.move(.10 * i, .10, 0).rz(i * .42), 0, 0, 0, .18, .045, .065, 0x3b86d6);
  crystal(m.move(0, .10, .045), .055, 0x5ce1ff, g);
  // Sleek curved silver blade with electric cyan core
  box(m.move(0, .30, 0).rz(.06), 0, 0, 0, .11, .38, .038, 0xd8e8f8);
  box(m.move(-.02, .54, 0).rz(.16), 0, 0, 0, .085, .22, .034, 0xe8f4ff);
  box(m.move(-.05, .67, 0).rz(.24), 0, 0, 0, .045, .11, .028, 0xffffff);
  box(m.move(0, .34, 0).rz(.08), 0, 0, 0, .032, .42, .048, 0x38d2ff, g);
  motes(m.move(0, .25, 0), 6, .28, .5, .2, 0x4cd8ff, 1.2, .016, g, .08);
}

void arrow(M m, float g) {
  float ax = .39f;
  box(m, ax, 0, .028, .78, .026, .026, 0xb4f4ff, g * .8);
  box(m.move(ax + .40f, 0, .028).rz(.7854), 0, 0, 0, .095, .095, .026, 0xe6fdff, g * 1.1);
  // Fletching feathers near nock
  box(m, ax - .34f, .028, .028, .09, .024, .016, 0xd8f8ff, g * .7);
  box(m, ax - .34f, -.028, .028, .09, .024, .016, 0xd8f8ff, g * .7);
}

void frostBow(M m, float g = 1.0, float draw = 0.0, bool loaded=true) {
  // V3.2: Dynamic archer bow — pivot (0,0,0) at leather-wrapped riser grip; draw in [0,1] pulls string & arrow back!
  float d = max(0.0f, min(1.0f, draw));
  box(m, 0, 0, 0, .068, .25, .068, 0x3b2a22);
  box(m, 0, .08, 0, .074, .03, .074, 0x9ed8f0);
  box(m, 0, -.08, 0, .074, .03, .074, 0x9ed8f0);
  box(m, .02, 0, .042, .072, .072, .03, 0x6ce8ff, g);
  // Sculpted recurve crystalline ice limbs that flex backward slightly under draw
  float flex = d * 0.07f;
  for (int s : {-1, 1}) {
    V root{0,.10f*s,0}, mid{-.14f-flex*.4f,.38f*s,0};
    V bend{-.30f-flex*.8f,.594f*s,0}, tip{-.34f-flex,.72f*s,0};
    bar(m,root,mid,.072f,0x62d8f5,g*.55f);
    bar(m,mid,bend,.058f,0x9cf2ff,g*.75f);
    bar(m,bend,tip,.042f,0xdbfbff,g*.9f);
    crystal(m.move(-.14f - flex * .4f, .36f * s, .04), .06, 0xaef6ff, g * .9);
  }
  // Dynamic V-bent glowing bowstring from limb tips to nock point
  V tipTop = {-.34f - flex, .72f, 0.0f};
  V tipBot = {-.34f - flex, -.72f, 0.0f};
  V nock   = {-.32f - 0.34f * d, 0.0f, 0.0f};
  bar(m, tipTop, nock, .018f, 0xe8fcff);
  bar(m, tipBot, nock, .018f, 0xe8fcff);
  // Nocked frost arrow retracting cleanly with draw
  if (!loaded) return;
  arrow(m.move(nock.x,0,0),g);
}

void woodAxe(M m) {
  // V3.2: Realistic hickory-handled woodcutting axe — pivot (0,0,0) at hand grip
  box(m, 0, -.06, 0, .052, .26, .058, 0x6b4226);   // lower grip
  box(m, 0, -.20, -.01, .064, .07, .072, 0x52311b); // curved pommel swell
  box(m, 0, .24, .01, .048, .38, .056, 0x7d4e2d);   // upper hickory shaft
  box(m, 0, .44, .015, .054, .08, .064, 0x5c371f);  // neck collar
  // Forged dark-iron axe eye & poll
  box(m, 0, .46, -.03, .086, .14, .11, 0x3b404a);
  // Tapered steel cheek & bright honed cutting edge extending along +Z
  box(m, 0, .46, .09, .062, .18, .14, 0x5e6775);
  box(m, 0, .46, .19, .036, .24, .10, 0x9aa6b8);
  box(m, 0, .46, .25, .018, .27, .045, 0xd8e2f0);
}

void woodLog(M m, float split = 0.0) {
  // V3.2: Detailed octagonal bark timber log with pale heartwood growth rings & optional split halves
  float sp = max(0.0f, min(1.0f, split));
  if (sp < 0.02f) {
    // Whole upright/resting timber log (centered at y=0, height=0.46, radius=0.18)
    box(m, 0, 0, 0, .34, .46, .34, 0x5a3922);
    box(m.ry(.7854f), 0, 0, 0, .34, .46, .34, 0x4d301c);
    // Bark texture ridges
    for (int k = 0; k < 4; k++)
      box(m.ry(k * 1.5708f), .165, 0, 0, .03, .44, .06, 0x3d2415);
    // Pale heartwood end-grain caps + darker concentric growth rings
    box(m, 0, .232, 0, .28, .016, .28, 0xdcb482);
    box(m.ry(.7854f), 0, .232, 0, .28, .016, .28, 0xdcb482);
    box(m, 0, .236, 0, .18, .012, .18, 0xb88b58);
    box(m, 0, .239, 0, .09, .012, .09, 0xe8c79b);
  } else {
    // Two split halves separating outward & tilting with exposed pale inner wood grain
    for (int s : {-1, 1}) {
      M h = m.move(s * (0.09f + 0.48f * sp), -0.14f * sp * sp, 0.06f * sp)
             .rz(-s * (0.18f + 1.12f * sp))
             .rx(s * 0.16f * sp);
      box(h, s * .035f, 0, 0, .15, .44, .30, 0x54341e);       // outer bark shell
      box(h, -s * .035f, 0, 0, .04, .44, .28, 0xdfb988);      // exposed pale split face
      box(h, -s * .045f, 0, 0, .016, .42, .14, 0xc79d6b);     // inner grain streak
      box(h, 0, .222, 0, .13, .014, .26, 0xdcb482);           // top end-grain
    }
  }
}

void registryBook(M m, float openAmt = 0.8) {
  // Pivot (0,0,0) at spine underside so left palm cradles the book cleanly.
  // Fractional part of openAmt drives a natural right-to-left page-turning arc!
  // V2.5 collision clearance: offset book cleanly ABOVE left palm (+0.105 Y) so hand cradles underside without penetrating pages
  m = m.move(0.055f, 0.105f, 0.035f);
  float coverSpread = 0.22f;
  // Embossed leather spine with gold bands
  box(m, 0, 0, 0, .068, .044, .36, 0x4f1c18);
  for (int k : {-1, 0, 1})
    box(m, 0, -.005, k * .11, .074, .046, .022, gold);
  // Left & right leather covers, brass corner clasps, gilded page stacks & ink text
  for (int s : {-1, 1}) {
    M side = m.move(.024 * s, .012, 0).rz(-s * coverSpread);
    box(side, .14 * s, 0, 0, .28, .026, .36, 0x63241e);
    for (int z : {-1, 1})
      box(side, .25 * s, .004, .15 * z, .052, .034, .052, gold);
    // Thick cream page stack with gilded outer edge
    box(side, .135 * s, .028, 0, .248, .036, .32, 0xf3ebd8);
    box(side, .258 * s, .028, 0, .012, .034, .316, 0xdcb450);
    // Illuminated crimson header + neat registry lines
    box(side, .135 * s, .049, .105, .17, .005, .022, 0xa82828);
    for (int k = -2; k <= 1; k++)
      box(side, .135 * s, .049, k * .045, .185, .004, .011, 0x4a3d34);
  }
  // Animated turning parchment page driven by fract(openAmt)
  float turn = fract(max(0.f, openAmt));
  if (turn > .02f && turn < .98f) {
    // Arc from right (+coverSpread) over top (PI/2) to left (PI - coverSpread)
    float pageAng = coverSpread + turn * (PI - 2.f * coverSpread);
    M pg = m.move(0, .048, 0).rz(pageAng);
    box(pg, .125, .004, 0, .242, .008, .31, 0xfbf5e6);
    box(pg, .125, .009, .09, .15, .003, .018, 0xa82828);
    for (int k = -2; k <= 1; k++)
      box(pg, .125, .009, k * .044, .17, .003, .010, 0x5c4f44);
  }
  // Twin crimson silk bookmark ribbons
  box(m, -.01, .024, -.185, .022, .008, .12, 0xc42034);
  box(m, .018, .024, -.178, .018, .008, .09, gold);
}

void dragonRig(M m, float flap = 0) {
  float wAng = 0.52f * sinf(flap);
  // Layered armored torso & ribbed golden belly plates
  box(m, 0, .02, 0, 1.08, .76, 1.98, 0x8f1a24);
  box(m, 0, .24, .12, .86, .42, 1.55, 0xa8222e);
  for (int i = -3; i <= 3; i++)
    box(m, 0, -.30, i * .26, .74 - abs(i) * .05, .18, .22, i % 2 ? 0xdba33b : 0xc48b2b);
  // Sharp dorsal ridge spikes along spine
  for (int i = -3; i <= 3; i++) {
    box(m, 0, .48, i * .28, .11, .26 - abs(i) * .02, .16, 0x3b1018);
    box(m, 0, .58, i * .28, .06, .12, .09, 0xd49b38);
  }
  // Tucked clawed hind legs
  for (int i : {-1, 1}) {
    M leg = m.move(.56 * i, -.18, -.55).rx(.42);
    box(leg, 0, -.25, 0, .34, .56, .42, 0x7a151e);
    box(leg, 0, -.58, .18, .26, .42, .28, 0x5e1018);
    for (int c = -1; c <= 1; c++)
      box(leg, c * .08, -.78, .32, .055, .10, .16, 0xe8dfd0);
  }
  // Segmented S-curve plated neck
  M neck1 = m.move(0, .22, 1.05).rx(-.34);
  box(neck1, 0, 0, 0, .56, .52, .72, 0x851620);
  box(neck1, 0, -.22, 0, .42, .14, .64, 0xd49b38);
  box(neck1, 0, .30, 0, .09, .20, .42, 0x3b1018);
  M neck2 = neck1.move(0, .14, .64).rx(.16);
  box(neck2, 0, 0, 0, .48, .44, .62, 0x7d141e);
  box(neck2, 0, -.18, 0, .36, .12, .54, 0xc48b2b);
  // Sculpted dragon skull: brow ridge, elongated snout, articulated jaw, fangs, nostrils & curved horns
  M head = neck2.move(0, .10, .58).rx(.20);
  box(head, 0, .10, .06, .66, .42, .68, 0x78131d);
  box(head, 0, .02, .54, .44, .26, .56, 0x8f1a24); // snout
  box(head, 0, -.18, .34, .38, .14, .72, 0x590f17); // lower jaw
  box(head, 0, -.09, .36, .28, .08, .42, 0xff6a1a, .9); // inner throat glow
  for (int i : {-1, 1}) {
    box(head, .27 * i, .16, .28, .14, .11, .16, 0xffe347, 1.3); // glowing eyes
    box(head, .26 * i, .25, .26, .18, .08, .26, 0x450d15); // brow ridge
    box(head, .14 * i, .14, .76, .07, .06, .08, 0x300a10); // nostrils
    box(head, .15 * i, -.10, .68, .055, .13, .055, 0xf7f0e4); // front fangs
    box(head, .16 * i, -.09, .48, .048, .10, .048, 0xf7f0e4); // mid fangs
    // Twin swept curved horns
    M h1 = head.move(.24 * i, .32, -.12).rx(-.52).rz(-i * .24);
    box(h1, 0, .18, 0, .13, .42, .14, 0x3b2c36);
    box(h1.move(0, .38, -.06).rx(-.28), 0, .14, 0, .085, .32, .095, 0xd49b38);
  }
  // Multi-spar articulated bat-like wings with crimson/amber membranes
  for (int i : {-1, 1}) {
    M w1 = m.move(.54 * i, .28, .22).rz(i * wAng);
    box(w1, .95 * i, .08, .66, 1.92, .15, .16, 0x420e16); // leading wing bone
    box(w1, .95 * i, 0, .06, 1.88, .07, 1.22, 0x731420); // inner membrane
    box(w1, .95 * i, -.02, -.48, 1.65, .05, .38, 0xb83628); // warm membrane edge
    for (int f = 0; f < 3; f++)
      box(w1.move((.6 + f * .55) * i, .04, .12).ry(-i * (.18 + f * .12)), 0, 0, -.32, .07, .08, 1.15, 0x380b12);
    M w2 = w1.move(1.88 * i, 0, .02).rz(i * (wAng * .62f - .28f));
    box(w2, .88 * i, .06, .52, 1.78, .12, .13, 0x380b12);
    box(w2, .88 * i, 0, .02, 1.72, .055, 1.02, 0x5c101a);
    box(w2, .88 * i, -.02, -.42, 1.52, .045, .32, 0xa82e24);
  }
  // Tapered 7-segment spiked tail with arrow tip
  for (int k = 1; k <= 7; k++) {
    float ty = .04f * k + .06f * sinf(flap + k * .6f);
    float s = max(.16f, .58f - k * .065f);
    box(m, 0, ty, -.95f - k * .42f, s, s * .82f, .46f, k % 2 ? 0x871620 : 0x6b121b);
    box(m, 0, ty + s * .55f, -.95f - k * .42f, .07f, .14f, .11f, 0x3b1018);
  }
  box(m.move(0, .28, -4.15).ry(.7854), 0, 0, 0, .42, .09, .42, 0xd49b38);
}

void goddessStatue(M m, float g = 0.5) {
  // Multi-tiered octagonal marble plinth with gold trim & glowing runic frieze
  box(m, 0, .22, 0, 3.2, .44, 2.2, 0x7d7870);
  box(m, 0, .46, 0, 3.05, .07, 2.05, gold, g * .35);
  box(m, 0, .72, 0, 2.55, .44, 1.72, 0x9e998e);
  box(m, 0, .96, 0, 2.42, .08, 1.62, gold, g * .45);
  for (int i = -2; i <= 2; i++)
    box(m, i * .46, .72, .88, .18, .22, .06, 0xd9c27e, g * .4);
  // Sculpted draped Greco-fantasy marble robe with deep vertical pleats & mantle
  box(m, 0, 2.22, 0, 1.48, 2.48, 1.06, 0xc2bcb0);
  for (int i = -3; i <= 3; i++)
    box(m, i * .21, 2.20, .53, .12, 2.42, .10, i % 2 ? 0xdcd7cc : 0xb0aaa0);
  for (int i : {-1, 1})
    box(m.move(.78 * i, 2.15, -.12).rz(-i * .12), 0, 0, 0, .36, 2.25, .68, 0xb5afa4);
  // Golden waist sash & sculpted bodice
  box(m, 0, 3.36, .46, .98, .15, .12, gold, g * .5);
  box(m, 0, 2.75, .56, .20, 1.15, .08, gold, g * .4);
  box(m, 0, 3.72, 0, 1.18, .92, .78, 0xcfc9be);
  box(m, 0, 3.92, .41, .76, .22, .10, 0xded9ce);
  // Graceful draped arms & cupped palms cradling the floating crystal
  for (int i : {-1, 1}) {
    box(m.move(.76 * i, 3.74, .18).rx(-.25).rz(-i * .24), 0, 0, 0, .34, .58, .34, 0xc9c3b8);
    box(m.move(.86 * i, 3.32, .56).rx(-.85).rz(-i * .12), 0, 0, 0, .28, .62, .28, 0xd6d1c6);
    box(m, .72 * i, 3.08, .96, .26, .16, .34, 0xe3ded4);
  }
  // Serene carved face (brow, nose bridge, peaceful closed eyes, marble hair & draped veil)
  M head = m.move(0, 4.54, .06);
  box(head, 0, 0, 0, .62, .66, .62, 0xded9ce);
  box(head, 0, -.04, .32, .09, .22, .08, 0xe8e4da); // sculpted nose
  for (int i : {-1, 1}) {
    box(head, .15 * i, .07, .31, .14, .04, .04, 0x999288); // serene closed eyes
    box(head, .15 * i, .16, .31, .15, .045, .05, 0xb8b2a6); // brow
    box(head, .34 * i, -.12, .08, .14, .58, .32, 0xbdb7ab); // flowing marble locks
  }
  box(head, 0, .10, -.12, .78, .82, .56, 0xb5afa3); // draped veil
  // 5-point golden sunburst crown & concentric radiant halo
  box(head, 0, .38, .04, .68, .12, .66, gold, g * .7);
  for (int k = -2; k <= 2; k++)
    box(head.move(k * .15, .52 - abs(k) * .04, .22).rz(-k * .20), 0, 0, 0, .07, .24 - abs(k) * .03, .06, gold, g * .85);
  ring(m.move(0, 4.58, -.40), 1.12, .085, .085, gold, 20, g * .75);
  ring(m.move(0, 4.58, -.42), .78, .055, .055, 0xffe28a, 16, g * .65);
  // Sweeping 6-feather layered angel wings with golden filigree trim
  for (int i : {-1, 1}) {
    for (int f = 0; f < 6; f++) {
      M wg = m.move((.92 + f * .32) * i, 4.08 - f * .22, -.44 - f * .03).ry(i * .16).rz(i * (.46 - f * .11));
      box(wg, 0, 0, 0, .34, 2.05 - f * .22, .16, f % 2 ? 0xd6d1c6 : 0xbdb7ab);
      box(wg, 0, .95 - f * .10, .08, .36, .09, .05, gold, g * .45);
    }
  }
}

void shadowMonster(M m, float g = 1.0) {
  // High-detail Armored Obsidian Dungeon Golem (layered plates, magma fissures, spikes & helm)
  // Wide-stance armored greaves & glowing knee runes
  for (int i : {-1, 1}) {
    box(m, .42 * i, .16, .04, .44, .32, .52, 0x171324);
    box(m, .42 * i, .48, 0, .38, .44, .42, 0x251e38);
    box(m, .42 * i, .48, .22, .18, .14, .06, 0xd42aff, g * 1.1);
  }
  // Waist belt & magma buckle
  box(m, 0, .74, 0, .96, .22, .68, 0x1c172b);
  box(m, 0, .74, .35, .26, .18, .08, 0x52406e);
  // Layered V-tapered obsidian torso with recessed glowing rib fissures
  box(m, 0, 1.24, 0, 1.28, .86, .84, 0x1f1930);
  box(m, 0, 1.32, .38, 1.08, .66, .18, 0x2e2445);
  for (int i : {-1, 1}) {
    for (int r = 0; r < 2; r++)
      box(m.move(.34 * i, 1.16 + r * .24, .48).rz(i * .22), 0, 0, 0, .28, .065, .04, 0xd42aff, g * 1.2);
  }
  // Faceted glowing crystal core
  box(m, 0, 1.28, .46, .34, .38, .12, 0x151121);
  crystal(m.move(0, 1.28, .50), .20, 0xe038ff, g * 1.2);
  // Towering spiked shoulder pauldrons & dorsal crystal spikes
  for (int i : {-1, 1}) {
    M pad = m.move(.84 * i, 1.62, 0).rz(-i * .24);
    box(pad, 0, 0, 0, .54, .36, .66, 0x2e2445);
    box(pad, 0, .18, 0, .44, .12, .54, 0x453666);
    box(pad.move(.12 * i, .34, 0).rz(-i * .28), 0, 0, 0, .14, .34, .14, 0xc832ff, g * .9);
    // Articulated upper arm & massive clawed rune gauntlet
    M arm = m.move(.88 * i, 1.18, .16).rx(.32);
    box(arm, 0, 0, 0, .34, .58, .36, 0x221b33);
    M fist = arm.move(.04 * i, -.44, .18).rx(.18);
    box(fist, 0, 0, 0, .44, .42, .44, 0x33284d);
    box(fist, 0, 0, .23, .28, .10, .05, 0xe038ff, g * 1.1);
    for (int c = -1; c <= 1; c++)
      box(fist, c * .12, -.24, .14, .07, .16, .10, 0x5c4a7a);
  }
  // Dorsal back crystal spikes
  for (int k = -1; k <= 1; k++)
    box(m.move(k * .28, 1.68, -.38).rx(-.45), 0, 0, 0, .14, .42 - abs(k) * .08, .14, 0x9b24db, g * .8);
  // Sculpted horned knight-beast helm with visor eyes & jaw fangs
  M head = m.move(0, 1.88, .16);
  box(head, 0, 0, 0, .66, .54, .62, 0x1a1429);
  box(head, 0, .20, .06, .72, .18, .66, 0x31264a); // brow crest
  box(head, 0, -.20, .24, .54, .16, .34, 0x241d38); // armored jaw
  for (int i : {-1, 1}) {
    box(head, .17 * i, .04, .32, .17, .085, .06, 0xff2950, g * 1.4); // glowing eyes
    box(head, .14 * i, -.12, .38, .055, .10, .055, 0xd8d0e8); // fangs
    // Swept jagged obsidian horns
    M horn = head.move(.32 * i, .28, .02).rz(-i * .42).rx(-.22);
    box(horn, 0, .18, 0, .14, .38, .14, 0x453563);
    box(horn.move(.04 * i, .36, 0).rz(-i * .24), 0, .12, 0, .09, .24, .09, 0xe038ff, g * .8);
  }
}
