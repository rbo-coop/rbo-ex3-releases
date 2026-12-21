#include <string.h>
// Native interpolation for EX3 English. Only short angle arcs take this path.
#include <unicorn/unicorn.h>
#include <math.h>
#include <stdlib.h>
static float ceiling, angleUnit, scaleUnit, coordUnit;
typedef struct { float x,y; int pivot[2]; float scale[2]; int size[2],pos[2]; float angle; } Pose;
static void interpolate(uc_engine *u,uint64_t pc,uint32_t size,void *unused){
    uint32_t sp,p[7];
    if(uc_reg_read(u,UC_X86_REG_ESP,&sp)||uc_mem_read(u,sp,p,sizeof p))return;
    if(pc==0x44dd30){
        int a[18],b[18];float t,xy[2];
        if(uc_mem_read(u,p[1],a,sizeof a)||uc_mem_read(u,p[2],b,sizeof b)||
           uc_mem_read(u,p[5]+12,&t,4)||!(t>=0 && t<=1))return;
        for(int k=0;k<18;k++){
            if(k<=7||k>=16){
                if(llabs((long long)a[k])>1000000||llabs((long long)b[k])>1000000)return;
            }
        }
        if(abs(b[7]-a[7])>=5000)return;
        memcpy(xy,p+3,8);
        Pose v={.x=xy[0]*coordUnit,.y=xy[1]*coordUnit};
        for(int i=0;i<2;i++){
            int pivot=v.pivot[i]=a[16+i]+(int)((b[16+i]-a[16+i])*t);
            float scale=v.scale[i]=(a[5+i]+(b[5+i]-a[5+i])*t)*scaleUnit;
            float extent=a[2+i]*scale;
            int base=a[i]+(int)((b[i]-a[i])*t);
            float position=base+pivot-pivot*scale;
            if(fabs(extent)>2e9||fabs(position)>2e9)return;
            v.size[i]=(int)extent;
            v.pos[i]=(int)position;
        }
        v.angle=(a[7]+(b[7]-a[7])*t)*angleUnit;
        if(uc_mem_write(u,p[6],&v,sizeof v))return;
    }else if(pc==0x44df40){
        uint32_t at,bt,color=0;
        int32_t shift[3];
        unsigned char a[3],b[3];float t;
        if(uc_mem_read(u,p[1],&at,4)||uc_mem_read(u,p[2],&bt,4)||
           uc_mem_read(u,at+36,a,3)||uc_mem_read(u,bt+36,b,3)||
           uc_mem_read(u,p[3]+16,shift,12)||uc_mem_read(u,p[4]+12,&t,4)||!(t>=0&&t<=1))return;
        for(int i=0;i<3;i++){
            float channel=(a[i]+(b[i]-a[i])*t)+shift[i];
            if(channel<0)return;
            color=color<<8|(unsigned)fminf(channel,ceiling);
        }
        uc_reg_write(u,UC_X86_REG_EAX,&color);
    }else if(pc==0x44e150){
        Pose v;
        if(uc_mem_read(u,p[2],&v,sizeof v))return;
        float x=v.scale[0]*v.pivot[0],y=v.scale[1]*v.pivot[1];
        if(!(fabsf(x)<2e9f && fabsf(y)<2e9f))return;
        int d[]={v.pos[0],v.pos[1],0,v.size[0],v.size[1],(int)x,(int)y};
        float r[]={0,0,v.angle};
        if(uc_mem_write(u,p[1]+16,d,sizeof d)||uc_mem_write(u,p[1]+60,r,sizeof r))return;
    }else{
        uint32_t at,bt,color=0;
        unsigned char a[4],b[4];float factor[4],t;
        if(uc_mem_read(u,p[1],&at,4)||uc_mem_read(u,p[2],&bt,4)||
           uc_mem_read(u,at+32,a,4)||uc_mem_read(u,bt+32,b,4)||
           uc_mem_read(u,p[3],factor,16)||uc_mem_read(u,p[4]+12,&t,4)||!(t>=0&&t<=1))return;
        for(int i=0;i<4;i++){
            float x=(a[i]+(b[i]-a[i])*t)*factor[(i+3)%4];
            if(!(x>=0&&x<=65535))return;
            color=color<<8|(unsigned)x;
        }
        uc_reg_write(u,UC_X86_REG_EAX,&color);
    }
    sp+=4;
    uc_reg_write(u,UC_X86_REG_ESP,&sp);
    uc_reg_write(u,UC_X86_REG_EIP,p);
}
// Prepare the same 84-byte transform descriptor as EX3's sprite draw routine.
// Both animation indices have already been resolved by EX3.
static void prepare(uc_engine *u,uint64_t pc,uint32_t size,void *unused){
    uint32_t sp,src,first,second;
    int32_t s[33];uint32_t angles[3];
    struct {float scale[3],local[3];uint32_t first[3];float pos[3];uint32_t second[3];float rot[3],offset[3];} v;
    if(uc_reg_read(u,UC_X86_REG_ESP,&sp)||uc_reg_read(u,UC_X86_REG_ESI,&src)||
       uc_reg_read(u,UC_X86_REG_EAX,&second)||uc_reg_read(u,UC_X86_REG_EDI,&first)||
       uc_mem_read(u,src,s,sizeof s)||uc_mem_read(u,first,angles,12)||
       uc_mem_read(u,second,v.second,12))return;
    memcpy(v.scale,s+30,12);
    v.local[0]=s[11];v.local[1]=s[12];v.local[2]=s[6];
    for(int i=0;i<3;i++)v.first[i]=angles[i]+s[27+i];
    v.first[2]+=s[25];
    v.pos[0]=(float)s[4]+s[9];v.pos[1]=(float)s[5]+s[10];v.pos[2]=0;
    memcpy(v.rot,s+15,12);
    v.offset[0]=s[2];v.offset[1]=s[3];v.offset[2]=0;
    uint32_t args[]={sp+0x188,sp+0x28},resume=0x44e69f;
    if(uc_mem_write(u,args[1],&v,sizeof v)||uc_mem_write(u,sp-8,args,sizeof args))return;
    sp-=8;
    uc_reg_write(u,UC_X86_REG_ESP,&sp);
    uc_reg_write(u,UC_X86_REG_EIP,&resume);
}
// EX3 sorts 40 animation layers by (priority, original slot). Preserve its
// final swap scratch entry because that storage is visible to the guest.
static void orderLayers(uc_engine *u,uint64_t pc,uint32_t size,void *unused){
    typedef struct {uint32_t index,ptr,key;} Layer;
    uint32_t sp,p[5],special=0,count=0,src[40][23];
    if(uc_reg_read(u,UC_X86_REG_ESP,&sp)||uc_mem_read(u,sp,p,sizeof p)||
       uc_mem_read(u,p[1],src,sizeof src))return;
    Layer items[40],last;
    int swapped=0;
    for(unsigned i=0;i<40;i++){
        if(!src[i][13]||!src[i][14])continue;
        uint32_t ptr=p[1]+92*i;
        if(src[i][10]==65535){special=ptr;continue;}
        items[count++]=(Layer){i,ptr,(src[i][15]&255)*256+i};
    }
    for(unsigned i=0;i<count;i++)for(unsigned j=i+1;j<count;j++){
        if(items[i].key>items[j].key){
            swapped=1;last=items[i];items[i]=items[j];items[j]=last;
        }
    }
    if((swapped&&uc_mem_write(u,0x24b41c8,&last,sizeof last))||
       (count&&uc_mem_write(u,p[2],items,count*sizeof(Layer)))||
       uc_mem_write(u,p[3],&count,4)||uc_mem_write(u,p[4],&special,4))return;
    uc_reg_write(u,UC_X86_REG_EAX,p+3);
    sp+=4;
    uc_reg_write(u,UC_X86_REG_ESP,&sp);
    uc_reg_write(u,UC_X86_REG_EIP,p);
}
// Visible sprite only. Leave clipping, layer insertion and pool management in EX3.
typedef struct { float x,y,z,rhw; uint32_t diffuse,spec; float u,v; } Vertex;
typedef struct { Vertex corners[4]; uint32_t texture; } Sprite;
static float depthScale, reciprocal;
static void finishSprite(uc_engine *u,uint64_t pc,uint32_t size,void *unused){
    uint32_t sprite,base,vertices,s[20];
    Sprite out;
    if(uc_reg_read(u,UC_X86_REG_ESI,&sprite)||uc_reg_read(u,UC_X86_REG_EBX,&base)||
       uc_reg_read(u,UC_X86_REG_EDI,&vertices)||vertices!=base+128||
       uc_mem_read(u,sprite,s,sizeof s)||uc_mem_read(u,vertices,&out,sizeof out))return;
    int16_t rect[4];memcpy(rect,s+13,sizeof rect);
    float left=rect[0]*coordUnit,top=rect[1]*coordUnit;
    float right=left+rect[2]*coordUnit,bottom=top+rect[3]*coordUnit;
    Vertex *v=out.corners;
    float cross=(v[2].y-v[0].y)*(v[1].x-v[0].x)-(v[1].y-v[0].y)*(v[2].x-v[0].x);
    for(int i=0;i<4;i++){
        v[i].u=(i&1)?right:left;v[i].v=(i&2)?bottom:top;
        v[i].diffuse=s[18];v[i].spec=s[19];
        v[i].rhw=v[i].z==0?1:reciprocal/v[i].z;
        v[i].z*=depthScale;
    }
    if(cross<=0){
        for(int i=0;i<4;i+=2){Vertex tmp=v[i];v[i]=v[i+1];v[i+1]=tmp;}
    }
    out.texture=s[1];
    if(uc_mem_write(u,vertices,&out,sizeof out))return;
    uint32_t resume=0x44e96a;
    uc_reg_write(u,UC_X86_REG_EIP,&resume);
}
int installMotion(uc_engine *u){
    uc_hook h;
    return uc_hook_add(u,&h,UC_HOOK_CODE,finishSprite,0,0x44e8d5,0x44e8d5)||
        uc_mem_read(u,0x4862a8,&depthScale,4)||uc_mem_read(u,0x4862ac,&reciprocal,4)||
        uc_hook_add(u,&h,UC_HOOK_CODE,orderLayers,0,0x44e030,0x44e030)||
        uc_hook_add(u,&h,UC_HOOK_CODE,prepare,0,0x44e5e3,0x44e5e3)||
        uc_hook_add(u,&h,UC_HOOK_CODE,interpolate,0,0x44df40,0x44df40)||
        uc_hook_add(u,&h,UC_HOOK_CODE,interpolate,0,0x44e150,0x44e150)||
        uc_mem_read(u,0x4862ec,&ceiling,4)||
        uc_mem_read(u,0x487100,&angleUnit,4)||uc_mem_read(u,0x487104,&scaleUnit,4)||
        uc_mem_read(u,0x4862a0,&coordUnit,4)||
        uc_hook_add(u,&h,UC_HOOK_CODE,interpolate,0,0x44dd30,0x44dd30)||
        uc_hook_add(u,&h,UC_HOOK_CODE,interpolate,0,0x44de60,0x44de60);
}
