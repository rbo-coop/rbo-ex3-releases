// LAN-only. Back fixed guest mappings with anonymous pages shared by the
// emulator and the renderer. Dynamic regions always go through Unicorn.
#include <unicorn/unicorn.h>
#include <stdint.h>
#include <string.h>
typedef struct {uint64_t start, end; unsigned char *bytes;} Region;
static Region ranges[6];
static uc_engine *owner;
int shareRegion(uc_engine *u,unsigned slot,uint32_t address,uint32_t length,void *ptr){
    if(slot>=6||!ptr||(owner&&owner!=u))return 1;
    owner=u;
    ranges[slot]=(Region){address,(uint64_t)address+length,ptr};
    return 0;
}
static inline unsigned char *mapped(uc_engine *u,uint64_t a,size_t size){
    if(u!=owner||!size||a>UINT32_MAX)return NULL;
    for(unsigned i=0;i<6;i++){
        const Region *r=&ranges[i];
        if(a>=r->start&&a+size<=r->end)return r->bytes+(a-r->start);
    }
    return NULL;
}
static inline uc_err loadBytes(uc_engine *u,uint64_t a,void *out,size_t size){
    unsigned char *b=mapped(u,a,size);
    if(!b)return uc_mem_read(u,a,out,size);
    memcpy(out,b,size);
    return UC_ERR_OK;
}
static inline uc_err storeBytes(uc_engine *u,uint64_t a,const void *in,size_t size){
    // Never bypass the translation cache for code.
    unsigned char *b=(a>=0x4a0000)?mapped(u,a,size):NULL;
    if(!b)return uc_mem_write(u,a,in,size);
    memcpy(b,in,size);
    return UC_ERR_OK;
}
#define uc_mem_read loadBytes
#define uc_mem_write storeBytes
// The game owns one emulator on its main thread. Fold the existing stage
// callbacks together using private scratch registers inside the sprite pass.
static uint32_t *scratch;
static inline uc_err readReg(uc_engine *u,int r,void *out){
    if(!scratch)return uc_reg_read(u,r,out);
    memcpy(out,scratch+r,4);return UC_ERR_OK;
}
static inline uc_err writeReg(uc_engine *u,int r,const void *src){
    if(!scratch)return uc_reg_write(u,r,src);
    memcpy(scratch+r,src,4);return UC_ERR_OK;
}
#define uc_reg_read readReg
#define uc_reg_write writeReg
#include "EX3Math.c"
#include "motion.c"
#undef uc_reg_read
#undef uc_reg_write
static uint32_t orientation(uint32_t mode){
    switch(mode){
        case 2:return 0xa2ed64;
        case 4:return 0xa2ed70;
        case 0x100001:return 0xa2ed7c;
        case 0x100003:return 0xa2eda0;
        case 0x200001:return 0xa2ed88;
        case 0x400001:return 0xa2ed94;
        case 0x400003:return 0xa2edac;
        default:return 0xa2ed58;
    }
}
static void spritePass(uc_engine *u,uint64_t pc,uint32_t size,void *unused){
    uint32_t sp,p[2],count,mode[3],matrix;
    if(uc_reg_read(u,UC_X86_REG_ESP,&sp)||sp<0x14000200||sp>=0x14100000||
       uc_mem_read(u,sp,p,8)||uc_mem_read(u,p[1]+80,mode,sizeof mode)||mode[2]>=256||
       uc_mem_read(u,0x4b7e48,&count,4)||count>=10000||
       uc_mem_read(u,0xa2edc0,&matrix,4)||matrix!=0x804fc8)return;
    uint32_t base=0x4d7e08+268*count,layer=0x7662d0+12*mode[2];
    uint8_t *quad=mapped(u,base,268),*head=mapped(u,layer,4),*flags=mapped(u,0x808630,2);
    if(!quad||!head||!flags)return;
    uint32_t regs[UC_X86_REG_ESP+1]={0};
    regs[UC_X86_REG_ESP]=sp-0x1c8;
    regs[UC_X86_REG_ESI]=p[1];
    regs[UC_X86_REG_EDI]=orientation(mode[0]);
    regs[UC_X86_REG_EAX]=orientation(mode[1]);
    scratch=regs;
    prepare(u,0,0,NULL);
    if(regs[UC_X86_REG_EIP]!=0x44e69f)goto retry;
    regs[UC_X86_REG_ESP]-=4;
    uint32_t ret=0x44e6a4;
    uc_mem_write(u,regs[UC_X86_REG_ESP],&ret,4);
    transform(u,0x441e60,0,NULL);
    if(regs[UC_X86_REG_EIP]!=ret)goto retry;
    regs[UC_X86_REG_EAX]=base;
    projectQuad(u,0,0,NULL);
    if(regs[UC_X86_REG_EIP]!=0x44e798)goto retry;
    Vertex v[4];
    memcpy(v,quad+128,sizeof v);
    unsigned outside=15;
    for(int i=0;i<4;i++){
        float x=v[i].x,y=v[i].y;
        if(!isfinite(x)||!isfinite(y))goto retry;
        outside&=(x<0)|((x>640)<<1)|((y<0)<<2)|((y>480)<<3);
    }
    if(!outside){
        finishSprite(u,0,0,NULL);
        if(regs[UC_X86_REG_EIP]!=0x44e96a)goto retry;
    }
    scratch=NULL;
    uint32_t type=3,src=flags[0],dst=flags[1],ok=!outside;
    memcpy(quad+8,&type,4);
    quad[126]=src|(dst<<4);
    memcpy(quad+260,&src,4);memcpy(quad+264,&dst,4);
    if(ok){memcpy(quad,head,4);memcpy(head,&base,4);}
    else memset(quad,0,4);
    count++;
    uc_mem_write(u,0x4b7e48,&count,4);
    sp+=4;
    uc_reg_write(u,UC_X86_REG_EAX,&ok);
    uc_reg_write(u,UC_X86_REG_ESP,&sp);
    uc_reg_write(u,UC_X86_REG_EIP,p);
    return;
retry:
    scratch=NULL;
}
int installSpritePass(uc_engine *u){
    uc_hook h;
    return uc_hook_add(u,&h,UC_HOOK_CODE,spritePass,0,0x44e5b0,0x44e5b0);
}
