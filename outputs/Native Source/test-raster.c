#include <assert.h>
#include <stdio.h>
#include "EX3Raster.c"
static uint8_t dst[480][640][4];
static void quad(uint32_t *p,int type,int left,int right,int color){
    p[2]=type;p[65]=type==13?6:1;
    for(int j=0;j<4;j++){
        Vertex v={.x=(j&1)?right:left,.y=(j&2)?480:0,.color=color};
        memcpy(p+32+j*8,&v,sizeof v);
    }
}
int main(void){
    uint32_t q[3][67]={0},cmd[2][6]={{1000,0,14,1,3,7},{1536,0,14,0}};
    quad(q[0],13,0,50,-1);q[0][0]=1268;
    quad(q[1],3,0,100,0xffff0000);q[1][0]=124;
    quad(q[2],3,0,20,0xff00ff00);
    Strip out[5];
    int n=buildBatch((void*)q,1000,sizeof q,NULL,0,0,NULL,0,0,NULL,0,0,NULL,0,0,(void*)cmd,100,sizeof cmd,100,NULL,0,out,5);
    assert(n==4);
    drawBatch((void*)dst,out,n);
    for(int y=0;y<480;y++){
        assert(dst[y][10][1]==255);
        assert(dst[y][35][2]==0);
        assert(dst[y][65][2]==255);
    }
    static uint8_t hd[960][1280][4];
    drawBatchHD((void*)hd,out,n);
    for(int y=0;y<960;y++){
        assert(hd[y][19][1]==255 && hd[y][70][2]==0 && hd[y][130][2]==255);
    }
    // A single logical pixel must sample two distinct texels in HD.
    const uint8_t hdPair[]={255,255,255,255, 0,0,0,255};
    Strip corners={.tex=hdPair,.w=2,.h=1};
    for(int k=0;k<4;k++)corners.q[k]=(Vertex){.x=639+(k&1),.y=479+(k>>1),.u=k&1,.v=k>>1,.color=0xffffffff};
    drawBatchHD((void*)hd,&corners,1);
    assert(hd[959][1278][0]==255 && hd[959][1279][0]==0);
    puts("PASS: HD stencil and independent subpixel texture samples at lower right");
    uint32_t line[16]={0,0,6};float end=479;
    memcpy(line+7,&end,4);line[9]=0xff0000ff;line[10]=0xffff0000;
    assert(paintNode((void*)dst,(void*)line,64,NULL,0,0)==8);
    assert(dst[0][0][0]==255 && dst[479][0][2]==255);
    for(int y=0;y<480;y++)assert(dst[y][0][3]==255);
    puts("PASS: mask, unmask, later draws and gradient line across eight bands");
    uint8_t src[]={0x0f,0x80, 0xcd,0xab, 1,2,3,4};
    uint8_t image[8];
    assert(blitImage(image,4,src,2,1,1,0)==1);
    assert(image[0]==0 && image[1]==0 && image[2]==120 && image[3]==255);
    assert(blitImage(image,4,src+2,2,1,1,1)==1);
    assert(image[0]==0xb0 && image[1]==0xc0 && image[2]==0xd0 && image[3]==0xa0);
    assert(blitImage(image,4,src+4,4,1,1,2)==1);
    assert(image[0]==3 && image[1]==2 && image[2]==1 && image[3]==4);
    puts("PASS: 16-bit and RGBA effect sheets expand to BGRA");
    uint8_t screen[480][640][4];
    memset(screen,0,sizeof screen);
    screen[2][2][0]=screen[2][2][1]=screen[2][2][2]=100;
    uint8_t texel[4]={255,255,255,255};
    Strip glow={.tex=texel,.w=1,.h=1|(3<<16)};
    for(int i=0;i<4;i++)glow.q[i].color=0xff808080;
    glow.q[1].x=8;glow.q[2].y=8;glow.q[3].x=8;glow.q[3].y=8;
    assert(drawBatch((void*)screen,&glow,1)>0);
    assert(screen[2][2][0]==178 && screen[2][2][1]==178 && screen[2][2][2]==178);
    puts("PASS: screen blend keeps the source term");
    uint8_t sheet[480][640][4];
    memset(sheet,0,sizeof sheet);
    uint8_t pair[8]={0,0,255,255, 255,0,0,255};
    Strip wrap={.tex=pair,.w=2|(1<<16),.h=1};
    for(int i=0;i<4;i++){wrap.q[i].color=0xffffffff;wrap.q[i].u=1;wrap.q[i].v=0;}
    wrap.q[1].x=1;wrap.q[2].y=1;wrap.q[3].x=1;wrap.q[3].y=1;
    Strip edge={.tex=pair,.w=2,.h=1};
    for(int i=0;i<4;i++){edge.q[i].color=0xffffffff;edge.q[i].u=1;edge.q[i].v=0;edge.q[i].x=4;edge.q[i].y=0;}
    edge.q[1].x=5;edge.q[2].y=1;edge.q[3].x=5;edge.q[3].y=1;
    uint8_t rows[8]={0,0,255,255, 0,255,0,255};
    Strip vwrap={.tex=rows,.w=1|(1<<17),.h=2};
    for(int i=0;i<4;i++){vwrap.q[i].color=0xffffffff;vwrap.q[i].u=0;vwrap.q[i].v=1;vwrap.q[i].y=4;}
    vwrap.q[1].x=1;vwrap.q[2].y=5;vwrap.q[3].x=1;vwrap.q[3].y=5;
    uint8_t ramp[8]={0,0,255,255, 0,0,0,255};
    Strip lin={.tex=ramp,.w=2|(1<<18),.h=1};
    for(int i=0;i<4;i++)lin.q[i].color=0xffffffff;
    lin.q[0].x=8;lin.q[1].x=9;lin.q[1].u=1;lin.q[2].x=8;lin.q[2].y=1;lin.q[2].v=1;
    lin.q[3].x=9;lin.q[3].y=1;lin.q[3].u=1;lin.q[3].v=1;
    Strip batch[4]={wrap,edge,vwrap,lin};
    assert(drawBatch((void*)sheet,batch,4)==4);
    assert(sheet[0][0][2]==255 && sheet[0][0][0]==0);
    assert(sheet[0][4][0]==255 && sheet[0][4][2]==0);
    assert(sheet[4][0][2]==255 && sheet[4][0][1]==0);
    assert(sheet[0][8][2]==128 && sheet[0][8][0]==0);
    puts("PASS: wrap repeats and linear filters the midpoint");
    uint8_t soft[480][640][4];
    memset(soft,0,sizeof soft);
    soft[2][2][0]=soft[2][2][1]=soft[2][2][2]=100;
    Strip mixed={.tex=ramp,.w=2|(1<<18),.h=1|(3<<16)};
    for(int i=0;i<4;i++)mixed.q[i].color=0xffffffff;
    mixed.q[0].x=2;mixed.q[0].y=2;mixed.q[1].x=3;mixed.q[1].y=2;mixed.q[1].u=1;
    mixed.q[2].x=2;mixed.q[2].y=3;mixed.q[2].v=1;
    mixed.q[3].x=3;mixed.q[3].y=3;mixed.q[3].u=1;mixed.q[3].v=1;
    assert(drawBatch((void*)soft,&mixed,1)>0);
    assert(soft[2][2][2]==178 && soft[2][2][0]==100 && soft[2][2][1]==100);
    puts("PASS: screen blend still adds the filtered source");
}
