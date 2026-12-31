#pragma once
// Surface coordinates live on the moving rig. Codes follow staging.MARKS.
void surfaceMarks(M b, M face, const Pose &p, int role) {
  for (auto w : p.marks) {
    float s=w.strength, i=w.side;
    int k=w.seed+w.kind*101;
    float dy=(rnd(k)-.5f)*.028f;
    float chest=(role==GUARD?.201f:role==NICO || role==FELIX?.198f:
                role==MOTHER || role==PRIEST || role==OLD?.188f:.155f);
    auto nick=[&](float x, float y, float dx, float gap, int count) {
      for(int j=0;j<count;j++)
        box(face,(x+j*dx)*i,y+dy-j*gap,.266,.023*s,.017*s,.009,j%3?0x943c32:0xbd6345);
    };
    switch(w.kind) {
      case 0:
        for(int j=0;j<10;j++)
          box(face,i*(.03+.117*rnd(k+j)),.12+dy+.04*rnd(k+j+12),.26,
              .034*s,.019*s,.01,j%3?0xb27a55:0x906449);
        for(int j=0;j<13;j++)
          box(b,-.176+.33*rnd(k+j),.6+.278*rnd(k+j+21),chest,
              (.016+.043*rnd(k+j+72))*s,.023*s,.011,j%2?0x996848:0xc09169);
        break;
      case 1: nick(.181,.105,.014,.012,5); break;
      case 2: nick(.102,-.21,.019,.006,3); break;
      case 3: nick(-.047,.052,.016,.012,6); break;
      case 4:
        for(int j=0;j<12;j++){
          float x=i*(.242+.157*rnd(k+j));
          bool plate=role==GUARD || role==DAREN || role==OLD || role==EMPEROR;
          box(b,x,.88+.105*rnd(k+21+j),plate?.149:.096,.048*s,.026*s,.014,
              j%2?0x443840:0x6d5852);
          if(plate) box(b,x,1.012,.12*rnd(k+10+j),.038*s,.009,.058*s,0x494251);
        }
        break;
      case 5: {
        M m=b.move(0,.778,chest+.01);
        V path[]={{-.2f*i,.135f,0},{-.084f*i,.05f+dy,0},{-.12f*i,-.009f,0},
                  {.005f*i,-.071f,0},{.097f*i,.014f,0},{.165f*i,-.126f,0}};
        for(int j=0;j<5;j++){
          float alpha=sat(s*5-j);
          if(alpha>0.001f) bar(m,path[j],mix(path[j],path[j+1],alpha),.021,0x231b2a);
        }
        if(s>.56)bar(m,path[1],{-.009,.091,0},.012,0xd4844a);
        if(s>.85)bar(m,path[3],{.04,-.146,0},.016,0x322334);
        break;
      }
      case 6:
        for(int j=0;j<4;j++) box(face,i*(.06+.005*j),-.172-.021*j,.275,
                                (.027-.002*j)*s,.026*s,.012,j<2?0x981d2c:0x791729);
        break;
      case 7:
        box(face,.142*i,-.094+dy,.268,.097*s,.023*s,.011,0xad6250);
        box(face,.211*i,-.137+dy,.264,.087*s,.056*s,.01,0x914752);
        box(face,.209*i,-.14+dy,.273,.067*s,.012*s,.009,0xd78360);
        break;
      case 9: nick(.235,.056,-.004,.014,4); break;
      case 10: nick(.229,-.167,-.016,.008,4); break;
      case 12:
        for(int j=0;j<14;j++)
          box(b,.52*rnd(k+j)-.26,.312+.078*rnd(k+17+j),-.28,
              .056*s,.038*s,.013,j%2?0x9a8066:0x795f52);
        break;
      case 13:
        for(int j=0;j<5;j++)box(b,i*(.14-j*.018),.82-j*.024,chest+.009,
                                .024*s,.031*s,.012,j==2?0xcc975f:0x2c202c);
        break;
      case 14:
        for(int j=0;j<17;j++)box(b,i*(.052+.105*rnd(k+j)),.681+.17*rnd(k+33+j),
                            chest+.005,.044*s,.046*s,.012,j%3?0x781524:0x64162a);
        break;
    }
  }
}
