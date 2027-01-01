// M5 uses the pinned triangle rasterizer and numeric packet reader unchanged.
#define main legacy_main
#include "../legacy/engine/main.cpp"
#undef main
#include <array>

namespace picture {
int width, height, aa;
float mirrorWeight;
float ramp(float x) {
  float t=sat(x);
  return t*t*(3-2*t);
}
vector<V> image, reflection, defocus, scatter;
vector<float> waveX, waveY;

void buffers(int w, int h) {
  ww=w; hh=h; sz=w*h;
  depth.resize(sz);
  mat.resize(sz);
}

void material(Box &o) {
  int c=(int(o.c.x)<<16)|(int(o.c.y)<<8)|int(o.c.z);
  switch(c) {
    case 0x995138: case 0xeca470: case 0xd28b5d: case 0x925136:
      o.matKind=MAT_SKIN; break;
    case 0xedac4c: case 0xffc967: case 0x995124: case 0x6886aa:
    case 0xc3ddfa: case 0xf6f8fd: case 0xf4b45c: case 0xdaa25a:
      o.matKind=MAT_METAL; break;
    case 0x135056: case 0x205cc9: case 0xe73515: case 0x192d7b:
    case 0x282539: case 0x332742: case 0xefd5a6:
      o.matKind=MAT_CLOTH; break;
  }
}

// Reflect geometry across the platform at y=0. One quarter-resolution
// depth buffer uses the main raster allocation before it is filled again.
void mirror() {
  auto original=move(objs);
  objs.clear();
  for (Box b:original) {
    if(b.m.p.y<.012f) continue;
    b.m.p.y*=-1; b.m.x.y*=-1; b.m.y.y*=-1; b.m.z.y*=-1;
    b.glow+=.12f; // Skip secondary shadow casters.
    objs.push_back(b);
  }
  buffers(bw,bh);
  float originalFocal=focal;
  focal*=float(bh)/(height*aa);
  setEnd=0;
  raster();
  for(int i=0;i<sz;i++){
    if(depth[i]<=0) reflection[i]=sky;
    else {
      const auto &s=surf[mat[i]];
      reflection[i]=s.base*(.57f+.33f*max(0.f,s.n.z)+s.g*1.4f)+V{3,10,19};
    }
  }
  soft(reflection,1);
  objs=move(original);
  focal=originalFocal;
}

// Continuous tent PCF. Smoothly move a three-texel footprint across the map.
inline float visibility(V p,V n,float nd) {
  V q=ortho(p+n*.009f);
  int x=int(q.x),y=int(q.y);
  if(x<1||y<1||x>=SS-2||y>=SS-2) return 1;
  float u=q.x-x, v=q.y-y;
  float bias=.009f+(13.f/SS)/max(.18f,nd), blocked=0;
  for(int j=-1;j<=2;j++) {
    const float* a=&sm[(y+j)*SS+x];
    float w=j<0 ? 1-v : (j==2 ? v : 1);
    float d=q.z+bias;
    blocked+=w*((a[-1]>d)*(1-u)+(a[0]>d)+(a[1]>d)+(a[2]>d)*u);
  }
  return 1-.086f*blocked;
}

// Seamless studio cyclorama. Project each shoe onto the floor for contact shade.
vector<V> shoes;
bool studio=false;
struct Grade {
  float exposure=1, intensity=1, key=1, fill=1, rim=1, lamps=1, emission=1;
  float bloomGain=.33f, threshold=1, radius=1;
  float volume=0, sunAngle=0, shadowStrength=1;
  bool story=false;
};
Grade grade;
Grade readGrade(bool extended) {
  auto param=[](float lo,float hi){
    float v=number();
    if(!isfinite(v)||v<lo||v>hi) throw runtime_error("invalid grade");
    return v;
  };
  Grade g;
  g.story=true;
  // The legacy shader stores square-root encoded radiance.
  g.exposure=exp2f(.5f*param(-3,3));
  g.intensity=param(0,3);
  g.key=param(0,3); g.fill=param(0,3); g.rim=param(0,3);
  g.lamps=param(0,3); g.emission=param(0,3);
  g.bloomGain=param(0,1.5f); g.threshold=255.f*param(.25f,2);
  g.radius=param(.25f,3);
  if(extended) {
    g.volume=param(0,1);
    g.sunAngle=param(-75,75);
    g.shadowStrength=param(0,1.25f);
  }
  return g;
}
inline float brightPass(V c, float glow) {
  // A soft shoulder avoids hard on/off halos as an actor crosses a light.
  float luminance=c.dot(V{.2126f,.7152f,.0722f});
  // Emissive geometry can seed a halo even when its hue is saturated.
  // Keep the threshold continuous and respect the artist's cut-off.
  float emitting=sat(glow*grade.emission*1.35f);
  float threshold=grade.threshold*(1.f-.47f*emitting);
  float knee=threshold*.18f;
  float above=luminance-threshold;
  float u=clamp(above+knee,0.f,2*knee);
  return (1.f+emitting)*max(above,u*u/(4*knee))/max(1.f,luminance);
}
inline V backdrop(int x, int y, V ray) {
  float u=float(x)/ww-.50f,v=float(y)/hh;
  float glow=sat(1-2.7f*abs(v-.48f))*(1-.65f*u*u);
  V c=mix(V{114,202,235},V{217,243,254},glow);
  if(ray.y<-.01f) {
    V p=eye+ray*(-eye.y/ray.y);
    if(abs(p.z)<4){
      float shade=0;
      for(auto q:shoes){
        float dx=p.x-q.x,dz=p.z-q.z;
        float a=dx*dx+dz*dz;
        if(a>1.9f)continue;
        float near=1.f/(1.f+24.f*a);
        float far=1.f/(1.f+4.f*((dx-.14f)*(dx-.14f)+dz*dz));
        shade+=near*near*.62f+far*far*.21f;
      }
      c=mix(c,V{21,66,107},sat(shade));
    }
  }
  return c;
}

inline V shade(int x,int y,int i,V ray) {
  const float iz=depth[i];
  if(iz<=0 && studio) return backdrop(x,y,ray);
  if(iz<=0) return mix(sky,fog,sat(.55f-ray.y*.84f))+V{3,4,10};
  const Surf &s=surf[mat[i]];
  float z=1/iz;
  V p=eye+ray*z, n=s.n;
  bool floor=abs(p.y)<.006f && n.y>.99f;
  bool metal=s.matKind==MAT_METAL, skin=s.matKind==MAT_SKIN;
  float sh=s.nd>.01f ? visibility(p,n,s.nd) : 1;
  if(grade.shadowStrength!=1) sh=1-grade.shadowStrength*(1-sh);
  float angle=1-sat(-ray.dot(n)*.93f);
  float rim=angle*angle;
  V light=amb*(.95f+.21f*n.y)+key*(s.diffuse*sh)+bounce*(.58f*s.bounceFactor);
  float spec=0;
  for(const auto& lamp:lamps) {
    V d=lamp.p-p;
    float dist=d.dot(d), fall=lamp.range/(lamp.range+dist);
    fall*=fall;
    float l=d.dot(n)/sqrtf(dist+.001f);
    light=light+lamp.c*(fall*(.14f+.87f*max(0.f,l)));
    spec+=fall*.08f*grade.lamps;
  }
  // Continuous moonlight on the back-facing planes and brushed blade.
  float back=max(0.f,n.dot(V{.59f,.43f,-.68f}));
  float edge=back*(.25f+.75f*angle)+rim*.35f;
  V c=s.base*light+rimLight*(edge*(metal?84.f:48.f));
  if(metal) {
    float h=max(0.f,n.dot((sun-ray).norm()));
    h*=h; h*=h; h*=h; h*=h;
    c=c*.87f+mix(sky,V{173,204,239},sat(n.y*.6f+.4f))*(.12f+rim*.18f)
      +key*((spec+sh*h)*66.f);
  }
  if(skin) c=c*V{.82f,.87f,.93f}+V{22,10,5};
  if(skin && s.base.x<180) c=c+V{21,10,5};
  if(s.matKind==MAT_CLOTH)
    c=c+V{6,8,13}*((.5f+rim)*ramp((focus+.75f-z)/.4f));
  // Depth discontinuities give contact shade, restricted to nearby geometry.
  float ao=0;
  int r=clamp(int(.047f*focal*iz),2,32);
  if(x>=r && y>=r && x<ww-r && y<hh-r) {
    int d=r*ww, k=r/2, j=k*ww;
    for(int step:{-r,r,-d,d,j+k,j-k,-j+k,-j-k}){
      float dz=(depth[i+step]-iz)*z;
      ao+=sat((dz-.008f)*65.f)*sat(1-dz*6.f);
    }
  }
  c=c*(1-.042f*ao);
  if(studio){
    float fill=.58f+.07f*n.y+.045f*n.x;
    float gain=fill+max(0.f,n.dot(sun))*(.23f+.47f*sh);
    return s.base*(gain*(1-.032f*ao))+V{7,13,19}*(.17f+rim*.6f);
  }
  if(floor) {
    int px=x/aa, py=y/aa;
    float ripple=waveY[py]+waveX[px];
    V reflected=sample(reflection,clamp(px+int(ripple*3),0,width-1),
                                  clamp(py+int(ripple*1.7f),0,height-1));
    float wet=sat(.14f+.35f*rim+.04f*ripple);
    c=mix(c*.85f,mix(sky,reflected,mirrorWeight),wet);
  }
  if(grade.story) c=c*grade.intensity;
  if(s.g>.01f) {
    float g=s.g*grade.emission;
    c=mix(c,s.base*(1+g*.52f),sat(g*1.8f));
  }
  float haze=max(0.f,z-focus*.86f)*fograte;
  if(s.g>.2f) haze*=.65f;
  return mix(c,fog,haze/(1+haze));
}

// Deterministic single scattering. Integrate to the first visible surface
// or the far cap, then interpolate this low-frequency field at full size.
void atmosphere() {
  scatter.resize(bw*bh);
  bands(bh,[&](int lo,int hi){
    for(int y=lo;y<hi;y++) for(int x=0;x<bw;x++) {
      int u=4*x*aa, v=4*y*aa;
      V ray=cz+(cx*(u-ww*.5f)+cy*(v-hh*.5f))*(1/focal);
      float iz=depth[v*ww+u];
      constexpr int steps=12;
      float dz=1.f/(max(iz,1.f/13)*steps);
      V sum{};
      for(int j=0;j<steps;j++){
        float z=(j+.5f)*dz;
        V p=eye+ray*z;
        V q=ortho(p);
        float transmission=1;
        if(q.x>=0 && q.y>=0 && q.x<SS && q.y<SS &&
           sm[int(q.y)*SS+int(q.x)]>q.z+.02f) transmission=.09f;
        V flux=key*(transmission*5.2f);
        for(const auto& l:lamps) {
          V delta=l.p-p;
          float fall=l.range/(l.range+delta.dot(delta));
          flux=flux+l.c*(fall*fall*26.f);
        }
        sum=sum+flux*(dz/(1+.085f*z));
      }
      scatter[y*bw+x]=sum*(grade.volume*grade.intensity);
    }
  });
}

void drawFrame() {

  if(studio) {
    shoes.clear();
    for(auto& b:objs)
      if(b.c.x==38 && b.c.y==28 && b.c.z==36 && b.m.p.y<.075f)
        shoes.push_back(b.m.p);
  }
  // Compute only nonzero contributions. Both weights are independent of seek order.
  mirrorWeight=studio ? 0 : ramp((2.4f-eye.y)/.6f)*ramp((focus-2.7f)/.6f);
  const float blur=studio ? 0 : ramp((3.3f-focus)/.6f);
  if(mirrorWeight>0) mirror();
  else fill(reflection.begin(),reflection.end(),sky);
  buffers(width*aa,height*aa);
  setEnd=scenery.size();
  raster();
  if(grade.volume>0) atmosphere();
  if(grade.bloomGain>0)fill(bloom.begin(),bloom.end(),V{});
  if(blur>0) fill(defocus.begin(),defocus.end(),V{});
  bands(height,[&](int lo,int hi){
    for(int y=lo;y<hi;y++) {
      int sy=y*aa;
      V start=cz+cy*((sy-hh*.5f+(aa-1)*.5f)/focal);
      for(int x=0;x<width;x++) {
        int sx=x*aa,i=sy*ww+sx;
        V ray=start+cx*((sx-ww*.5f+(aa-1)*.5f)/focal);
        V c;
        // Share expensive lighting for interior samples. Shade all four
        // coverage samples at silhouettes, including the background.
        auto id=[](int at){return depth[at]>0 ? mat[at] : -1;};
        if(aa==1 || (id(i)==id(i+1)&&id(i)==id(i+ww)&&id(i)==id(i+ww+1)))
          c=shade(sx,sy,i,ray);
        else {
          c={};
          for(int j=0;j<2;j++) for(int k=0;k<2;k++)
            c=c+shade(sx+k,sy+j,i+j*ww+k,ray+(cx*(k-.5f)+cy*(j-.5f))*(1/focal))*.25f;
        }
        if(grade.volume>0)c=c+sample(scatter,x,y);
        if(grade.story)c=c*grade.exposure;
        image[y*width+x]=c;
        auto& b=bloom[(y/4)*bw+x/4];
        if(blur>0) defocus[(y/4)*bw+x/4]=defocus[(y/4)*bw+x/4]+c*(1.f/16);
        if(grade.bloomGain>0){
          float weight=grade.story?brightPass(c,depth[i]>0?surf[mat[i]].g:0):sat((max({c.x,c.y,c.z})-155.f)/165.f);
          b=b+c*(weight/16.f);
        }
      }
    }
  });
  if(blur>0) soft(defocus,1);
  if(grade.bloomGain>0){
    int edge=grade.story ? min(width,height) : height;
    soft(bloom,max(1,int(edge*grade.radius/110)));
    soft(bloom,max(1,int(edge*grade.radius/150)));
  }
  const auto& lut=v33Lut();
  bands(height,[&](int lo,int hi){
    for(int y=lo;y<hi;y++) for(int x=0;x<width;x++){
      int i=y*width+x;
      float u=(x-width*.5f)/width, v=(y-height*.5f)/height;
      V base=image[i];
      if(blur>0) {
        float iz=depth[(y*ww+x)*aa];
        float amount=iz>0 ? sat((1/iz-focus-.39f)*.53f) : 1.f;
        base=mix(base,sample(defocus,x,y),amount*.78f*blur);
      }
      V c=base;
      if(grade.bloomGain>0)c=c+sample(bloom,x,y)*grade.bloomGain;
      c=c*(1-.48f*(u*u+v*v));
      if(studio)c=base*(1-.13f*(u*u+v*v));
      auto film=[&](float a){ a*=fade; if(studio)return (unsigned char)clamp(a+.5f,0.f,255.f); return lut.aces[clamp(int(8*a),0,4095)]; };
      rgb[i*3]=film(c.x);rgb[i*3+1]=film(c.y);rgb[i*3+2]=film(c.z);
    }
  });
  cout.write((char*)rgb.data(),rgb.size());
  if(!cout) throw runtime_error("output error");
}

void render(int w,int h,int coverage) {
  if(w<90||h<90||w>1920||h>1920||w*h>2073600||(coverage!=1&&coverage!=2))
    throw runtime_error("invalid picture size");
  width=w;height=h;aa=coverage;
  buffers(w*aa,h*aa);
  SS=min(1536,max(512,min(w,h)*2));
  sm.resize(SS*SS); image.resize(w*h); rgb.resize(w*h*3);
  bw=(w+3)/4;bh=(h+3)/4;
  bloom.resize(bw*bh); temp.resize(bw*bh); defocus.resize(bw*bh); reflection.resize(bw*bh);
  for(int i=0;i<w;i++) waveX.push_back(.54f*sinf(i*14.f/w));
  for(int j=0;j<h;j++) waveY.push_back(sinf(j*.68f)+.39f*sinf(j*.27f));
  if(code()!=-4) throw runtime_error("missing set");
  auto batch=[](){
    int count=code();
    if(count<0||count>65536) throw runtime_error("invalid batch");
    for(int j=0;j<count;j++) {
      size_t start=objs.size();
      cin >> ws;
      if(cin.peek()=='-') {
        // M9 prefix for an explicitly typed box. Leave the pinned reader intact.
        if(number()!=-9) throw runtime_error("unknown object prefix");
        float kind=number();
        if(kind<0 || kind>5 || floorf(kind)!=kind || number()!=4)
          throw runtime_error("bad material box");
        M m=transform();
        V dim=xyz();
        int c=code();
        float glow=number();
        box(m,0,0,0,dim.x,dim.y,dim.z,c,glow,1,(uint8_t)kind);
      } else {
        object();
        for(size_t k=start;k<objs.size();k++) material(objs[k]);
      }
    }
  };
  batch();
  if(code()!=-4) throw runtime_error("missing architecture");
  batch();scenery.swap(objs);
  int tag;
  while(cin>>tag) {
    if(tag!=-6 && tag!=-7 && tag!=-8) throw runtime_error("missing lights");
    grade=tag==-6?Grade{}:readGrade(tag==-8);
    auto rig=readLighting();
    if(grade.story) {
      if(grade.sunAngle!=0) {
        float a=grade.sunAngle*(3.14159265f/180.f);
        V d=rig.direction;
        rig.direction={d.x*cosf(a)+d.z*sinf(a),d.y,d.z*cosf(a)-d.x*sinf(a)};
      }
      rig.key=rig.key*grade.key;
      rig.fill=rig.fill*grade.fill;
      rig.rim=rig.rim*grade.rim;
    }
    int frame=code();
    age=number();
    int sceneId=code(); studio=sceneId==6;
    if(frame<0||(!studio && sceneId!=5)) throw runtime_error("unknown pilot");
    V from=xyz(), to=xyz();
    float height=number(),bank=number();
    if(height<.1f||(from-to).cross(Y).len()<.01f) throw runtime_error("invalid lens");
    buffers(w*aa,h*aa);
    camera(from,to,height,bank);setbuild(5,&rig);
    fade=sat(number());objs=scenery; lamps.clear();
    batch();
    if(grade.story) for(auto& lamp:lamps) lamp.c=lamp.c*grade.lamps;
    drawFrame();
  }
  if(!cin.eof()) throw runtime_error("invalid stream");
}
}
int main(int argc,char**argv){
  if(argc!=5) return 2;
#ifdef _WIN32
  _setmode(_fileno(stdout),_O_BINARY);
#endif
  ios::sync_with_stdio(false);cin.tie(nullptr);
  try {
    renderLanes=clamp(stoi(argv[4]),1,2);
    picture::render(stoi(argv[1]),stoi(argv[2]),stoi(argv[3]));
    return 0;
  } catch(const exception& e) {cerr<<e.what()<<endl;return 1;}
}
