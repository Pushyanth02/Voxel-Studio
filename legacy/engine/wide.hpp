#pragma once
#if defined(__AVX2__) && defined(__GNUC__)
#include <immintrin.h>
// Eight adjacent samples of one material face. Keep scalar order, including
// ambient occlusion taps. The compiler must not contract multiply and add.
namespace wide {
using F = __m256;
using I = __m256i;
inline F splat(float x) {return _mm256_set1_ps(x);}
inline F positive(F x) {return _mm256_max_ps(x,splat(0));}
inline F unit(F x) {return _mm256_min_ps(positive(x),splat(1));}
inline F absolute(F x) {return _mm256_andnot_ps(splat(-0.f),x);}
inline F choose(F mask,F x,F other) {return _mm256_blendv_ps(other,x,mask);}
struct Vec {
  F x,y,z;
  Vec(F a,F b,F c):x(a),y(b),z(c){}
  Vec(V v):x(splat(v.x)),y(splat(v.y)),z(splat(v.z)){}
  Vec operator+(Vec v) const {return {x+v.x,y+v.y,z+v.z};}
  Vec operator-(Vec v) const {return {x-v.x,y-v.y,z-v.z};}
  Vec operator*(F a) const {return {x*a,y*a,z*a};}
  Vec operator*(Vec a) const {return {x*a.x,y*a.y,z*a.z};}
  F dot(Vec a) const {return x*a.x+y*a.y+z*a.z;}
  Vec norm() const {return *this*(splat(1)/_mm256_max_ps(_mm256_sqrt_ps(dot(*this)),splat(1e-6f)));}
};
inline Vec lerp(Vec a,Vec b,F t){return a+(b-a)*t;}

inline F shadow(Vec point,float nd){
  Vec v=point-Vec(lc);
  I x=_mm256_cvttps_epi32(splat(SS*.5f)+v.dot(lx)*szoom);
  I y=_mm256_cvttps_epi32(splat(SS*.5f)+v.dot(ly)*szoom);
  I zero=_mm256_setzero_si256(), hi=_mm256_set1_epi32(SS-2);
  I ok=_mm256_cmpgt_epi32(x,zero)&_mm256_cmpgt_epi32(hi,x)&
       _mm256_cmpgt_epi32(y,zero)&_mm256_cmpgt_epi32(hi,y);
  if(!_mm256_movemask_epi8(ok)) return splat(1);
  I idx=_mm256_blendv_epi8(_mm256_set1_epi32(SS+1),
        _mm256_add_epi32(x,_mm256_mullo_epi32(y,_mm256_set1_epi32(SS))),ok);
  F threshold=v.dot(sun)+40.f+.028f/max(.25f,nd);
  F occ=splat(0);
  for(int row=-1;row<=1;++row) for(int col=-1;col<=1;++col){
    I tap=_mm256_add_epi32(idx,_mm256_set1_epi32(row*SS+col));
    F value=_mm256_i32gather_ps(sm.data(),tap,4);
    F weight=splat((row?1.f:2.f)*(col?1.f:2.f));
    occ+=_mm256_and_ps(_mm256_cmp_ps(value,threshold,_CMP_GT_OQ),weight);
  }
  return splat(1)-(.78f/16.f)*_mm256_and_ps(occ,_mm256_castsi256_ps(ok));
}

struct Offsets {I tap[4][8];};
inline void prepare(Offsets &out,const int (&offsets)[16][8]){
  for(int row=0;row<4;++row)for(int k=0;k<8;++k){
    int r=row*4;
    out.tap[row][k]=_mm256_add_epi32(_mm256_setr_epi32(0,1,2,3,4,5,6,7),
        _mm256_setr_epi32(offsets[r][k],offsets[r+1][k],offsets[r+2][k],offsets[r+3][k],
                          offsets[r][k],offsets[r+1][k],offsets[r+2][k],offsets[r+3][k]));
  }
}

// Only the common, fixed-radius, interior paths enter this kernel.
inline bool shade(int x,int y,int i,V ray0,float invFocal,const Offsets &ao,
                  V fogCol,V horizon,V envGround) {
  const auto mid=mat[i];
  I ids=_mm256_loadu_si256(reinterpret_cast<const I*>(mat.data()+i));
  if (_mm256_movemask_epi8(_mm256_cmpeq_epi32(ids,_mm256_set1_epi32(mid)))!=-1) return false;
  F di=_mm256_loadu_ps(depth.data()+i);
  if(_mm256_movemask_ps(_mm256_cmp_ps(di,splat(0),_CMP_GT_OQ))!=255) return false;
  F z=splat(1)/di;
  F radius=splat(.24f*focal)/_mm256_max_ps(splat(.5f),z);
  if(_mm256_movemask_ps(_mm256_cmp_ps(radius,splat(18),_CMP_GE_OQ))!=255) return false;
  const Surf &s=surf[mid];
  const auto &props=MAT_TABLE[s.matKind];
  F xs=splat(float(x))+_mm256_setr_ps(0,1,2,3,4,5,6,7);
  Vec ray=Vec(ray0)+Vec(cx)*((xs-ww*.5f)*invFocal);
  Vec p=Vec(eye)+ray*z, n=s.n;
  F sh=s.nd>0 ? shadow(p+Vec(s.n*.022f),s.nd) : splat(0);
  F diffuse=s.nd>0 ? sh : splat(props.wrap>0?.35f:0.f);
  Vec l=Vec(amb*s.ambient)+Vec(key)*(s.diffuse*diffuse)+Vec(bounce*s.bounceFactor);
  F spec=splat(0);
  for(const auto &lamp:lamps) {
    Vec dir=Vec(lamp.p)-p;
    F d=dir.dot(dir);
    F k=splat(lamp.range)/(lamp.range+d);
    F fall=_mm256_and_ps(k*k,_mm256_cmp_ps(d,splat(9.f*lamp.range),_CMP_LE_OQ));
    F angle=dir.dot(n)/_mm256_sqrt_ps(d+.001f);
    l=l+Vec(lamp.c)*(fall*(.22f+.92f*positive(angle)));
    spec+=fall*.11f;
  }
  F occlusion=splat(1);
  for(int k=0;k<8;++k) {
    F d=(_mm256_i32gather_ps(depth.data()+i,ao.tap[y&3][k],4)-di)*z;
    F mask=_mm256_and_ps(_mm256_cmp_ps(d,splat(.022f),_CMP_GT_OQ),
                         _mm256_cmp_ps(d,splat(.26f),_CMP_LT_OQ));
    occlusion-=_mm256_and_ps(mask,.056f*(splat(1)-d*(1.f/.26f)));
  }
  occlusion=_mm256_max_ps(splat(.54f),occlusion);
  Vec base=s.base;
  if(s.matKind==MAT_WOOD){
    F v=p.y*4.2f+(p.x+p.z)*1.6f;
    F phase=v-_mm256_floor_ps(v);
    base=base*(.945f+.09f*(splat(1)-absolute(phase*2.f-1.f)));
  }
  Vec view=ray.norm();
  F sunSpec=splat(0);
  if(s.nd>0){
    F h=positive(n.dot((Vec(sun)-view).norm()));
    h*=h; h*=h; h*=h;
    for(int j=0;j<props.specShift;++j) h*=h;
    constexpr float gains[]={.24f,.26f,.30f,.42f};
    sunSpec=h*sh*gains[props.specShift];
  }
  F fresnel=unit(1.f+view.dot(n)*.92f);
  F rim=fresnel*fresnel*(.55f+.45f*max(0.f,s.n.y));
  Vec tint=key, edge=Vec(rimLight)*(rim*props.rimGain), env=V{}, sss=V{};
  if(props.metallic>0) {
    Vec metal=base*splat(1.f/255.f);
    tint=lerp(key,Vec(key)*metal*splat(1.45f),splat(props.metallic));
    Vec refl=view-n*(2.f*view.dot(n));
    F t=unit(refl.y*.85f+.35f);
    env=lerp(envGround,lerp(horizon,sky,t),t)*metal*(props.envReflect*(.45f+.55f*fresnel))*occlusion;
    edge=lerp(edge,Vec(sky)*metal*(rim*.42f),splat(.55f));
  }
  if(props.sssWarmth>0){
    float band=sat(1.f-abs(s.nd-.08f)*2.2f);
    sss=Vec(V{1,.36f,.16f})*(band*band*props.sssWarmth*occlusion);
  }
  Vec c=base*(l*(occlusion*props.diffScale))+env+sss+edge+tint*((spec+sunSpec)*props.specGain);
  if(s.g>0) c=lerp(c,s.base*(1.f+.36f*s.g),splat(min(1.f,s.g*1.75f)));
  F attenuation=splat(1)/(1.f+positive(p.y-.6f)*.14f);
  F haze=positive(z-focus*.78f)*fograte*attenuation;
  c=lerp(c,fogCol,(haze/(1.f+haze))*.86f);
  for(int j=0;j<8;++j) buf[i+j]={{c.x[j],c.y[j],c.z[j]},s.g};
  return true;
}
} // namespace wide
#endif
