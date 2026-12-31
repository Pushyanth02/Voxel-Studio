#pragma once
// Four planted chains in root space. The weight shift moves the body, never the anchors.
void dog(M root) {
  int coat=code(), bib=code(), collar=code(), earColor=code();
  float bob=number(), sway=number(), wag=number(), perk=number(), blink=number();
  V turn=xyz();
  M torso=root.move(sway,bob,0);
  M head=torso.move(0,.647f,.347f).ry(turn.y).rx(turn.x).rz(turn.z);
  V bite=head({0,-.133f,.348f});
  if(scouting) scoutFaces.push_back({head,true});
  if(draft) draftHeads.push_back(head);
  if(tracePose) {
    cout << age << " 36";
    tracePoint(bite);
  }
  for(int end : {1,-1}) for(int side : {-1,1}) {
    V foot=xyz();
    V hip{side*.119f+sway,.392f+bob,end*.221f};
    V ankle=foot+V{0,.082f,-.022f};
    V axis=(ankle-hip).norm();
    float d=(ankle-hip).len();
    if(d>.421f || d<.04f || foot.y<-.0001f)
      throw runtime_error("invalid canine paw target");
    V bend=(Z-axis*axis.z).norm()*float(-end);
    V joint=(ankle+hip)*.5f+bend*sqrtf(max(0.f,.0441f-.25f*d*d));
    bar(root,hip,joint,.123f,coat);
    cube(root.at(joint),0,0,0,.108f,coat);
    bar(root,joint,ankle,.088f,end==1?bib:coat);
    box(root.at(foot),0,.045,.012,.122,.09,.157,bib);
    for(int j : {-1,1}) box(root.at(foot),j*.028,.03,.09,.047,.05,.022,bib);
    if(tracePose) tracePoint(root(foot));
  }
  if(tracePose) cout << "\n";
  box(torso,0,.419,0,.349,.306,.661,coat);
  box(torso,0,.402,-.266,.352,.282,.194,coat);
  box(torso,0,.4,.276,.34,.291,.184,bib);
  box(torso,0,.537,.267,.345,.105,.246,collar);
  box(torso,0,.49,.4,.074,.084,.022,0xffc341,.13);
  box(head,0,0,0,.446,.381,.373,coat);
  box(head,0,-.085,.061,.462,.178,.27,bib);
  box(head,0,.051,.19,.086,.272,.018,bib);
  box(head,0,-.073,.231,.255,.132,.168,bib);
  box(head,0,-.151,.237,.211,.038,.146,0x462333);
  box(head,0,-.187,.224,.221,.042,.138,bib);
  box(head,0,-.043,.317,.117,.078,.058,0x241c2d);
  box(head,-.021,-.022,.348,.041,.014,.009,0x72657c);
  for(int i : {-1,1}) {
    M ear=head.move(.201*i,.136,-.039).rz(-i*(.67f-.48f*perk+.06f*sinf(age*4+i)));
    box(ear,0,.048,0,.142,.208,.119,earColor);
    box(ear,0,.18,-.008,.094,.094,.099,earColor);
    box(ear,0,.093,.061,.069,.143,.018,0xe19783);
    box(head,i*.126,.106,.19,.096,.032,.024,bib);
    float open=1-sat(blink);
    box(head,i*.122,.027,.198,.078,.015+.087*open,.031,0x241a28);
    if(open>.15f) {
      box(head,i*.122,.005,.216,.061,.037*open,.008,0x844529);
      cube(head,i*.122-.014,.047,.219,.026*open,0xffffff,.4);
    }
  }
  V start{0,.485,-.319};
  for(int j=0;j<6;j++){
    float phi=wag*sinf(11.f*age-j*.37f)*.93f;
    float lift=.53f+.153f*j;
    V next=start+V{sinf(phi)*cosf(lift),sinf(lift),-cosf(phi)*cosf(lift)}*.078f;
    bar(torso,start,next,.116f-.008f*j,j<4?coat:bib);
    cube(torso.at(next),0,0,0,.111f-.008f*j,j<4?coat:bib);
    start=next;
  }
}
