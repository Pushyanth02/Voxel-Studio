#pragma once
// Every zone is a pure function of its local coordinates, seed and absolute time.
Lighting readLighting() {
  Lighting l{xyz(),xyz(),xyz(),xyz(),xyz(),xyz(),number(),number()};
  if (l.direction.y <= 0 || abs(l.direction.y) > .9999f || l.haze < 0 ||
      l.haze > 1 || l.particles < 0 || l.particles > 1)
    throw runtime_error("bad lighting");
  return l;
}

void activity(M root) {
  V size = xyz();
  int kind=code(), count=code(), seed=code(), paint=code();
  float speed=number(), intensity=number();
  if (kind<0 || kind>2 || count<1 || count>(kind==2?16:256) ||
      min({size.x,size.y,size.z})<=0 || speed<0 || intensity<0 || intensity>1)
    throw runtime_error("bad background zone");
  for (int i=0;i<count;i++) {
    int s=seed+i*29;
    if (rnd(s+9)>=intensity) continue;
    float clock=age*speed*(.8f+.4f*rnd(s));
    float z=size.z*(rnd(s+1)-.5f);
    if (kind==2) {
      float sign=(i%2)?-1.f:1.f;
      float x=sign*size.x*(fract(clock/size.x+rnd(s+2))-.5f);
      float scale=size.y*(.82f+.16f*rnd(s+3));
      float step=sinf(clock*9.f/scale);
      M m=root.move(x,0,z).ry(sign*PI*.5f).sc(scale);
      M torso=m.move(0,abs(step)*.025f,0);
      box(torso,0,.48,0,.29,.41,.22,paint,0,.7f+.3f*rnd(s+4),MAT_CLOTH);
      box(torso,0,.798,0,.308,.27,.266,0xc88466);
      box(torso,0,.902,-.021,.332,.133,.314,0x35273e);
      box(torso,0,.776,-.13,.33,.21,.087,0x35273e);
      for(int j : {-1,1}) {
        float stride=step*j;
        V foot{j*.075f,.045f+.053f*max(0.f,-j*cosf(clock*9.f/scale)),.119f*stride};
        bar(m,{j*.075f,.324f,0},foot,.1f,0x292a46);
        box(m.at(foot),0,0,.02,.119,.09,.165,0x281f31);
        bar(torso,{j*.173f,.626f,0},{j*.18f,.338f,-.12f*stride},.09f,paint);
      }
    } else {
      float u=fract(clock/size.y+rnd(s+5));
      float envelope=sat(min(u,1-u)*9.f);
      if(envelope<.04f) continue;
      float x=size.x*(rnd(s+6)-.5f);
      if(kind==1) {
        float len=min(size.y*.1f,.072f+.075f*rnd(s+8))*envelope;
        box(root.move(x,size.y*(1-u),z).rz(-.13),0,0,0,.009,len,.009,paint,.23f);
      } else {
        x+=.12f*sinf(age*1.4f+s%151)*min(1.f,size.x)*(.5f-abs(x/size.x));
        float d=(.012f+.021f*rnd(s+7))*envelope;
        cube(root.move(x,size.y*u,z).rz(age+i),0,0,0,d,paint,.83f);
      }
    }
  }
}

void waterSurface(M m) {
  V size=xyz();
  int nx=code(), nz=code(), tint=code(), seed=code();
  float amplitude=number(), rate=number(), elapsed=number();
  if (nx<2 || nz<2 || nx>64 || nz>64 || nx*nz>2048 ||
      min({size.x,size.y,size.z})<=0 || amplitude<0 || amplitude>size.y*.4f || rate<0)
    throw runtime_error("bad water grid");
  float dx=size.x/nx, dz=size.z/nz, phase=age*rate+6.28f*rnd(seed);
  for(int j=0;j<nz;j++) for(int i=0;i<nx;i++) {
    float x=(i+.5f)*dx-size.x*.5f, z=(j+.5f)*dz-size.z*.5f;
    float wave=.59f*sinf(x*3.f+z*4.2f+phase)+.41f*cosf(z*7.f-x*1.6f-1.33f*phase);
    float crest=0.f;
    if (elapsed>=0 && elapsed<2.4f) {
      float d=sqrtf(x*x+z*z)-elapsed*1.55f;
      crest=cosf(d*14.f)*sat(1.f-abs(d)*2.4f)*sat(elapsed*10.f)*(1.f-elapsed/2.4f);
    }
    float h=size.y+amplitude*(wave+crest);
    float gleam=max(0.f,wave+.55f*crest-.52f);
    float l=.82f+.16f*wave+.08f*rnd(seed+i+j*nx)+gleam*.95f;
    box(m,x,h*.5f-size.y,z,dx,h,dz,tint,0,l,MAT_WATER);
  }
}
