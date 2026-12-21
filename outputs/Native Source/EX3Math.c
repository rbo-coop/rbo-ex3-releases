#include <unicorn/unicorn.h>
#include <string.h>
static float sn[360],cs[360];
static void mul(float *out,const float *a,const float *b){
    for(int i=0;i<4;i++)for(int j=0;j<4;j++){
        double sum=0;
        for(int k=0;k<4;k++)sum+=(double)b[i*4+k]*a[4*k+j];
        out[4*i+j]=sum;
    }
}
#include <math.h>
static float unit,depth;
static void rotation(float *out,const int *angles,const float *r){
    float c[3],s[3];
    for(int i=0;i<3;i++){
        if(angles){
            int a=(angles[i]%360+360)%360;
            s[i]=sn[a];c[i]=cs[a];
        }else{
            double a=(double)r[i]*unit;
            s[i]=sin(a);c[i]=cos(a);
        }
    }
    float X[]={1,0,0,0,0,c[0],s[0],0,0,-s[0],c[0],0,0,0,0,1};
    float Y[]={c[1],0,s[1],0,0,1,0,0,-s[1],0,c[1],0,0,0,0,1};
    float Z[]={c[2],s[2],0,0,-s[2],c[2],0,0,0,0,1,0,0,0,0,1};
    float tmp[16];mul(tmp,X,Z);mul(out,Y,tmp);
}
// EX3 441cd0 combines scale, three rotations and actor placement.
static void transform(uc_engine *u,uint64_t pc,uint32_t size,void *ctx){
    uint32_t sp,p[3];
    struct {float scale[3],local[3];int first[3];float pos[3];int second[3];float rot[3],offset[3];} v;
    if(uc_reg_read(u,UC_X86_REG_ESP,&sp)||uc_mem_read(u,sp,p,12)||uc_mem_read(u,p[2],&v,sizeof v))return;
    float a[16]={0},b[16],t[16],out[16];
    a[0]=v.scale[0];a[5]=v.scale[1];a[10]=v.scale[2];a[15]=1;
    rotation(b,v.first,NULL);mul(t,a,b);
    // Local translation is in the rotated basis, including left-facing effects.
    for(int i=0;i<3;i++)t[12+i]=(double)v.local[0]*t[i]+(double)v.local[1]*t[4+i]+(double)v.local[2]*t[8+i];
    rotation(b,v.second,NULL);mul(a,t,b);
    rotation(b,NULL,v.rot);
    for(int i=0;i<3;i++){a[12+i]+=v.offset[i];b[12+i]=v.pos[i];}
    a[14]+=depth;
    mul(out,a,b);
    // 441e60 also applies EX3's camera translation and publishes the view.
    if(pc==0x441e60){
        int32_t pos[3];float cam[16];
        if(uc_mem_read(u,0x48fb10,pos,12)||uc_mem_read(u,0x8058d8,cam,64))return;
        cam[12]-=(float)pos[0];cam[13]-=(float)pos[1];cam[14]+=(float)pos[2];
        mul(t,cam,out);
        memcpy(out,t,sizeof t);
        if(uc_mem_write(u,0xadd830,cam,64)||uc_mem_write(u,0x804fc8,out,64))return;
    }
    int zero[2]={0},focal=500;
    if(uc_mem_write(u,0x805928,zero,8)||uc_mem_write(u,0xa28ad4,&focal,4)||uc_mem_write(u,p[1],out,64))return;
    sp+=4;uc_reg_write(u,UC_X86_REG_ESP,&sp);uc_reg_write(u,UC_X86_REG_EIP,p);
}
static void geometry(uc_engine *u,uint64_t pc,uint32_t size,void *ctx){
    uint32_t sp,p[4];
    if(uc_reg_read(u,UC_X86_REG_ESP,&sp)||uc_mem_read(u,sp,p,16))return;
    if(pc==0x412d60){
        float a[16],b[16],out[16];
        if(uc_mem_read(u,p[2],a,64)||uc_mem_read(u,p[3],b,64))return;
        mul(out,a,b);
        if(uc_mem_write(u,p[1],out,64))return;
    }else{
        uint32_t addr;
        int center[2],f;
        float m[16],src[32],dst[32];
        if(p[1]!=4 || p[2]==p[3] || uc_mem_read(u,0xa2edc0,&addr,4)||
            uc_mem_read(u,addr,m,64)||uc_mem_read(u,0x805928,center,8)||
            uc_mem_read(u,0xa28ad4,&f,4)||uc_mem_read(u,p[3],src,128)||
            uc_mem_read(u,p[2],dst,128)||!m[14])return;
        for(int i=0;i<32;i+=8){
            for(int j=0;j<3;j++)
                dst[i+j]=(double)m[j]*src[i]+(double)m[j+4]*src[i+1]+(double)m[j+8]*src[i+2]+(j==2?m[14]:0);
            if(!dst[i+2])return;
            for(int j=0;j<2;j++){
                double c=center[1-j];
                float t=(dst[i+j]-c)*f/dst[i+2]+c;
                dst[i+j]=t+((double)m[12+j]-center[1])*f/m[14]+center[1];
            }
        }
        if(uc_mem_write(u,p[2],dst,128))return;
    }
    sp+=4;uc_reg_write(u,UC_X86_REG_ESP,&sp);uc_reg_write(u,UC_X86_REG_EIP,p);
}
// The inner pair walk at 44c77f has no side effects when every
// node in the current attack tree has a zero attack flag (44c6e1).
static void inactive(uc_engine *u,uint64_t pc,uint32_t size,void *ctx){
    uint32_t node,links[3],active;
    if(uc_reg_read(u,UC_X86_REG_EDI,&node))return;
    // Only take this shortcut for a single leaf. Keep composite actors
    // and all active attacks on EX3's full collision path.
    if(uc_mem_read(u,node+12,links,sizeof links)||links[0]||links[1]||links[2]||
       uc_mem_read(u,node+0x768,&active,4)||active)return;
    uint32_t next=0x44c796;
    uc_reg_write(u,UC_X86_REG_EIP,&next);
}
// EX3 44e6ac has already allocated its quad and built the camera matrix.
// Compute the four corners in one pass. Leave clipping, UVs and ordering
// to EX3. Unusual camera modes and singular projections use the guest.
static float origin,screenX,screenY;
static void projectQuad(uc_engine *u,uint64_t pc,uint32_t size,void *ctx){
    uint32_t quad,sprite,matrix;
    int32_t v[20];
    float m[16],dst[32];
    if(uc_reg_read(u,UC_X86_REG_EAX,&quad)||!quad||
       uc_reg_read(u,UC_X86_REG_ESI,&sprite)||uc_mem_read(u,sprite+28,v,sizeof v)||
       uc_mem_read(u,0xa2edc0,&matrix,4)||matrix!=0x804fc8||
       uc_mem_read(u,matrix,m,64)||m[14]==0||
       uc_mem_read(u,quad+128,dst,sizeof dst))return;
    for(int k=0;k<4;k++){
        float x=origin-v[2]+((k&1)?v[0]:0),y=origin-v[3]+((k&2)?v[1]:0);
        float *d=dst+8*k;
        for(int j=0;j<3;j++)d[j]=(double)m[j]*x+(double)m[j+4]*y+(j==2||!v[19]?m[12+j]:0);
        if(!d[2])return;
        for(int j=0;j<2;j++){
            if(v[19]){
                float t=(double)d[j]*500/d[2];
                d[j]=t+(double)m[12+j]*500/m[14];
            }else d[j]=(double)d[j]*500/d[2];
        }
        d[0]+=screenX;d[1]+=screenY;
    }
    uint32_t vertices=quad+128,resume=0x44e798;
    if(uc_mem_write(u,vertices,dst,128))return;
    uc_reg_write(u,UC_X86_REG_EBX,&quad);
    uc_reg_write(u,UC_X86_REG_EDI,&vertices);
    uc_reg_write(u,UC_X86_REG_EIP,&resume);
}
int installMath(uc_engine *u){
    if(uc_mem_read(u,0x4862a4,&origin,4)||uc_mem_read(u,0x4862bc,&screenY,4)||
       uc_mem_read(u,0x4862c0,&screenX,4))return -4;
    if(uc_mem_read(u,0xa37730,sn,sizeof sn)||uc_mem_read(u,0xa385e0,cs,sizeof cs)||cs[0]!=1)return -1;
    if(uc_mem_read(u,0x4862e8,&unit,4)||uc_mem_read(u,0x497a1c,&depth,4))return -2;
    uc_hook h;
    if(uc_hook_add(u,&h,UC_HOOK_CODE,projectQuad,0,0x44e6ac,0x44e6ac)||
       uc_hook_add(u,&h,UC_HOOK_CODE,inactive,0,0x44c77f,0x44c77f)||
       uc_hook_add(u,&h,UC_HOOK_CODE,transform,0,0x441e60,0x441e60)||
       uc_hook_add(u,&h,UC_HOOK_CODE,geometry,0,0x412d60,0x412d60)||
       uc_hook_add(u,&h,UC_HOOK_CODE,geometry,0,0x4121c0,0x4121c0))return -3;
    return uc_hook_add(u,&h,UC_HOOK_CODE,transform,0,0x441cd0,0x441cd0);
}
